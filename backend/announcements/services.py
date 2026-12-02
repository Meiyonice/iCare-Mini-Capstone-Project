"""Delivery of one announcement to its audience, once per account."""

from django.db import transaction

from accounts.models import Notification
from announcements.models import Kind
from audit.services import record


def _notification_kind(announcement):
    if announcement.kind == Kind.MAINTENANCE:
        return Notification.Kind.MAINTENANCE
    return Notification.Kind.ANNOUNCEMENT


def deliver(announcement):
    """
    Create the in-app notification for every recipient who does not have one.

    ``dedupe_key`` is unique per announcement and account, so re-publishing or
    retrying cannot deliver the same announcement twice. A revoked notice never
    delivers.
    """
    if announcement.is_revoked:
        return 0
    kind = _notification_kind(announcement)
    preview = " ".join(announcement.body.split())
    if len(preview) > 280:
        preview = preview[:277].rstrip() + "…"

    already = set(
        Notification.objects.filter(announcement_id=announcement.pk).values_list(
            "user_id", flat=True
        )
    )
    pending = [
        Notification(
            user_id=user_id,
            kind=kind,
            title=announcement.title,
            body=preview,
            announcement_id=announcement.pk,
            dedupe_key=f"announcement:{announcement.pk}:{user_id}",
        )
        for user_id in announcement.recipients().values_list("id", flat=True)
        if user_id not in already
    ]
    if pending:
        Notification.objects.bulk_create(pending, batch_size=500, ignore_conflicts=True)
    return len(pending)


def prune_delivery(announcement):
    """Remove notifications from accounts that are no longer in the audience."""
    recipient_ids = set(announcement.recipients().values_list("id", flat=True))
    removed, _ = (
        Notification.objects.filter(announcement_id=announcement.pk)
        .exclude(user_id__in=recipient_ids)
        .delete()
    )
    return removed


def publish(announcement, *, actor=None, request=None):
    """Publish once, then deliver. Safe to call on an already-published item."""
    if announcement.is_revoked:
        raise ValueError("A revoked announcement cannot be published.")
    with transaction.atomic():
        announcement.mark_published()
        delivered = deliver(announcement)
        record(
            "announcement.published",
            actor=actor,
            target=announcement,
            request=request,
            audiences=announcement.audience_list,
            recipients=delivered,
        )
    return delivered


def sync_audience(announcement, *, actor=None, request=None, before=None):
    """
    Keep delivery in step when an already-published audience changes.

    Newly included accounts are notified; accounts that left the audience lose
    the notification so a withdrawn notice cannot dead-end in their bell.
    """
    with transaction.atomic():
        removed = prune_delivery(announcement)
        added = deliver(announcement) if announcement.is_published else 0
        record(
            "announcement.audience_changed",
            actor=actor,
            target=announcement,
            request=request,
            before=before or [],
            after=announcement.audience_list,
            added=added,
            removed=removed,
        )
    return added, removed


def revoke(announcement, *, actor=None, request=None):
    """Withdraw a published notice and clear it from every recipient's bell."""
    with transaction.atomic():
        announcement.mark_revoked(actor)
        removed, _ = Notification.objects.filter(
            announcement_id=announcement.pk
        ).delete()
        record(
            "announcement.revoked",
            actor=actor,
            target=announcement,
            request=request,
            audiences=announcement.audience_list,
            notifications_removed=removed,
        )
    return removed
