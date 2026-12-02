from rest_framework import serializers

from accounts.models import Role
from disclosure.models import DisclosureRequest, DisclosureStatus
from disclosure.services import can_decide, can_view_identity


class DisclosureRequestSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    effective_status = serializers.CharField(read_only=True)
    report_reference = serializers.SerializerMethodField()
    report_title = serializers.SerializerMethodField()
    can_decide = serializers.SerializerMethodField()
    can_view_identity = serializers.SerializerMethodField()
    can_revoke = serializers.SerializerMethodField()
    access_log_count = serializers.SerializerMethodField()

    class Meta:
        model = DisclosureRequest
        fields = (
            "id", "report", "report_reference", "report_title", "reason",
            "status", "status_label", "effective_status",
            "requested_by_name", "requested_by_account", "created_at",
            "decided_by_name", "decided_by_account", "decision_note", "decided_at",
            "access_expires_at", "revoked_by_name", "revoked_at", "revoke_reason",
            "can_decide", "can_view_identity", "can_revoke", "access_log_count",
        )

    def get_report_reference(self, obj):
        return obj.report.reference

    def get_report_title(self, obj):
        return obj.report.title

    def get_can_decide(self, obj):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return bool(user and can_decide(user, obj))

    def get_can_view_identity(self, obj):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return bool(user and can_view_identity(user, obj))

    def get_can_revoke(self, obj):
        """Mirror of the revoke endpoint's rule, so the button is not shown to
        an approver who would only receive a 403."""
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if not user or not getattr(user, "is_authenticated", False):
            return False
        if obj.effective_status not in {
            DisclosureStatus.APPROVED,
            DisclosureStatus.PENDING,
        }:
            return False
        return user.role == Role.ADMIN or user.pk in {
            obj.requested_by_id,
            obj.decided_by_id,
        }

    def get_access_log_count(self, obj):
        return obj.access_logs.count()


class DisclosureCreateSerializer(serializers.Serializer):
    report = serializers.IntegerField()
    reason = serializers.CharField(max_length=1000, allow_blank=False)


class DisclosureDecisionSerializer(serializers.Serializer):
    note = serializers.CharField(max_length=1000, required=False, allow_blank=True)


class DisclosureRevokeSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=1000, allow_blank=False)


class DisclosureAccessLogSerializer(serializers.Serializer):
    user_name = serializers.CharField()
    user_account = serializers.CharField()
    created_at = serializers.DateTimeField()


class IdentitySerializer(serializers.Serializer):
    """The only payload that names an anonymous reporter."""

    full_name = serializers.CharField()
    student_id = serializers.CharField(allow_null=True)
    account_id = serializers.CharField()
    program = serializers.CharField(allow_null=True)
    year_level = serializers.CharField(allow_null=True)
    enrollment_status = serializers.CharField(allow_null=True)
    disclosure = serializers.IntegerField()
    access_expires_at = serializers.DateTimeField()
    status = serializers.CharField(default=DisclosureStatus.APPROVED)
