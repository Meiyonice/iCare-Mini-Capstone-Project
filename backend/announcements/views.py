from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Role
from announcements.models import AUDIENCE_ROLES, Announcement, Audience
from announcements.serializers import AnnouncementSerializer, AnnouncementWriteSerializer
from announcements.services import publish, revoke, sync_audience
from audit.services import record
from reports.permissions import IsStaffMember


def _audiences_for(user):
    return [
        audience for audience, roles in AUDIENCE_ROLES.items() if user.role in roles
    ]


def _require_admin(user):
    if user.role != Role.ADMIN:
        raise PermissionDenied("Only administrators can manage announcements.")


def _serialize(announcement, request, include_counts=True):
    return AnnouncementSerializer(
        announcement,
        context={"request": request, "include_counts": include_counts},
    ).data


class AnnouncementListCreateView(APIView):
    # Students are a delivery audience, so reading is open to any signed-in
    # account. What each account may see is decided per announcement by
    # `is_visible_to`, and creating one stays administrator-only below.
    permission_classes = [IsAuthenticated]

    def get(self, request):
        is_admin = request.user.role == Role.ADMIN
        queryset = Announcement.objects.select_related("created_by", "revoked_by")

        if is_admin:
            state = request.query_params.get("status")
            if state == "draft":
                queryset = queryset.filter(
                    published_at__isnull=True,
                    archived_at__isnull=True,
                    revoked_at__isnull=True,
                )
            elif state == "published":
                queryset = queryset.filter(
                    published_at__isnull=False,
                    archived_at__isnull=True,
                    revoked_at__isnull=True,
                )
            elif state == "archived":
                queryset = queryset.filter(archived_at__isnull=False)
            elif state == "revoked":
                queryset = queryset.filter(revoked_at__isnull=False)
            # "Everything" is the default: no state filter at all.
            audience = request.query_params.get("audience")
            if audience in Audience.values:
                queryset = queryset.filter(audiences__contains=audience)
        else:
            # Archive or revoke hides an announcement from lists. A revoked
            # notice is also removed from the detail view for recipients.
            audiences = _audiences_for(request.user)
            if audiences:
                visible = Q()
                for audience in audiences:
                    visible |= Q(audiences__contains=audience)
            else:
                visible = Q(pk__in=[])
            queryset = queryset.filter(
                published_at__isnull=False,
                archived_at__isnull=True,
                revoked_at__isnull=True,
            ).filter(visible)

        paginator = PageNumberPagination()
        paginator.page_size = 20
        page = paginator.paginate_queryset(queryset, request)
        serializer = AnnouncementSerializer(
            page, many=True, context={"request": request, "include_counts": is_admin}
        )
        return paginator.get_paginated_response(serializer.data)

    def post(self, request):
        _require_admin(request.user)
        serializer = AnnouncementWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        announcement = serializer.save(created_by=request.user)
        record(
            "announcement.created",
            actor=request.user,
            target=announcement,
            request=request,
            audiences=announcement.audience_list,
        )
        if request.data.get("publish") in {True, "true", "1", 1}:
            publish(announcement, actor=request.user, request=request)
        return Response(
            _serialize(announcement, request),
            status=status.HTTP_201_CREATED,
        )


class AnnouncementDetailView(APIView):
    # Same rule as the list: recipients include students; visibility is checked
    # against the audience, and editing remains administrator-only.
    permission_classes = [IsAuthenticated]

    def get_object(self, request, pk):
        announcement = get_object_or_404(Announcement, pk=pk)
        if not announcement.is_visible_to(request.user):
            # 404, not 403: someone outside the audience must not be able to
            # confirm that an announcement exists.
            raise Http404
        return announcement

    def get(self, request, pk):
        announcement = self.get_object(request, pk)
        return Response(
            _serialize(announcement, request, request.user.role == Role.ADMIN)
        )

    def patch(self, request, pk):
        _require_admin(request.user)
        announcement = get_object_or_404(Announcement, pk=pk)
        if announcement.is_revoked:
            return Response(
                {"detail": "A revoked announcement cannot be edited."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        before_audiences = announcement.audience_list
        before = {
            "title": announcement.title,
            "body": announcement.body,
            "kind": announcement.kind,
            "affected_services": announcement.affected_services,
            "audiences": before_audiences,
        }
        serializer = AnnouncementWriteSerializer(
            announcement, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()

        after_audiences = announcement.audience_list
        changed_audience = set(before_audiences) != set(after_audiences)
        added = removed = 0
        if changed_audience and announcement.is_published:
            added, removed = sync_audience(
                announcement,
                actor=request.user,
                request=request,
                before=before_audiences,
            )
        record(
            "announcement.updated",
            actor=request.user,
            target=announcement,
            request=request,
            fields=sorted(request.data.keys()),
            before=before,
            audience_added=added,
            audience_removed=removed,
        )
        return Response(_serialize(announcement, request))

    def delete(self, request, pk):
        # Historical announcements are archived, never deleted.
        return Response(
            {"detail": "Archive or revoke the announcement instead of deleting it."},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )


class AnnouncementPublishView(APIView):
    permission_classes = [IsStaffMember]

    def post(self, request, pk):
        _require_admin(request.user)
        announcement = get_object_or_404(Announcement, pk=pk)
        if announcement.is_archived:
            return Response(
                {"detail": "This announcement is archived."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if announcement.is_revoked:
            return Response(
                {"detail": "This announcement was revoked. Compose a new notice instead."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        publish(announcement, actor=request.user, request=request)
        return Response(_serialize(announcement, request))


class AnnouncementArchiveView(APIView):
    permission_classes = [IsStaffMember]

    def post(self, request, pk):
        _require_admin(request.user)
        announcement = get_object_or_404(Announcement, pk=pk)
        if announcement.archived_at is None:
            announcement.archived_at = timezone.now()
            announcement.save(update_fields=["archived_at", "updated_at"])
            record(
                "announcement.archived",
                actor=request.user,
                target=announcement,
                request=request,
            )
        return Response(_serialize(announcement, request))


class AnnouncementRevokeView(APIView):
    permission_classes = [IsStaffMember]

    def post(self, request, pk):
        _require_admin(request.user)
        announcement = get_object_or_404(Announcement, pk=pk)
        if not announcement.is_published:
            return Response(
                {"detail": "Only a published announcement can be revoked."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        removed = 0
        if not announcement.is_revoked:
            removed = revoke(announcement, actor=request.user, request=request)
        data = _serialize(announcement, request)
        data["notifications_removed"] = removed
        return Response(data)
