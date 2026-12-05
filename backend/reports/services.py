"""Assignment workflow services: claim, release, transfer, reassignment.

Concurrency note (important, and deliberately written down):

* The winner of a claim is decided by a single conditional ``UPDATE`` whose
  ``WHERE`` clause requires the report to still be unassigned. The database
  evaluates that predicate and the write as one statement, and the affected-row
  count tells us whether *we* were the one who flipped it. On PostgreSQL this is
  a row-locked read-modify-write; on SQLite it happens under the database write
  lock. Neither engine can hand the same report to two claimants.
* ``ReportAssignment`` additionally carries a partial unique constraint on
  ``(report) WHERE ended_at IS NULL``, so a second "active" assignment cannot be
  stored even if application logic were wrong.
* On SQLite a competing writer can still surface ``database is locked`` instead
  of losing cleanly. That is translated into the same 409 the losing claimant
  gets, because from the caller's point of view it means "someone else changed
  this report first". SQLite remains suitable for development only; see
  ``docs`` in the completion report.

Nothing here writes an assignment without also writing history and an audit
entry: the three are made in one transaction.
"""

import time

from django.db import IntegrityError, OperationalError, connection, transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError

from accounts.models import STAFF_ROLES, User
from accounts.permissions import has_permission
from audit.services import record
from reports.models import (
    CLOSED_REPORT_STATUSES,
    AssignmentAction,
    AssignmentStatus,
    Report,
    ReportAssignment,
    ReportStatus,
    ReportTransfer,
    TransferStatus,
)
from reports.notifications import notify, notify_oversight
from reports.permissions import (
    eligible_claimers,
    is_excluded,
    needs_independent_assignment,
)


class ClaimConflict(APIException):
    """HTTP 409: someone else changed the report first."""

    status_code = 409
    default_detail = "Another person has already claimed this report."
    default_code = "conflict"


def _locked(report):
    """Re-read the report under a row lock where the engine provides one."""
    queryset = Report.objects.all()
    if connection.features.has_select_for_update:
        # SQLite accepts this call but does not lock rows; the conditional
        # UPDATE below is what actually arbitrates there.
        queryset = queryset.select_for_update()
    return queryset.get(pk=report.pk)


def _close_active_assignment(report, actor, reason):
    return ReportAssignment.objects.filter(
        report=report, ended_at__isnull=True
    ).update(
        ended_at=timezone.now(),
        ended_by=actor if getattr(actor, "pk", None) else None,
        end_reason=(reason or "")[:255],
    )


def _write_assignment(report, *, previous, assignee, actor, action, reason):
    _close_active_assignment(report, actor, reason or "Assignment changed")
    return ReportAssignment.objects.create(
        report=report,
        from_user=previous,
        to_user=assignee,
        assigned_by=actor,
        assigned_by_name=getattr(actor, "display_name", "") or "",
        action=action,
        reason=(reason or "")[:255],
    )


def cancel_pending_transfers(
    report, actor, note, request=None, notify_recipients=True
):
    """Void open transfer offers on a report that changed hands or closed.

    An offer only means something while the sender still holds the report and
    the case is open. When either stops being true the offer becomes a dead end:
    the recipient is left with a notification that leads to a refusal. Closing
    it here, and telling the recipient, keeps notifications truthful.
    """
    pending = list(
        ReportTransfer.objects.filter(report=report, status=TransferStatus.PENDING)
    )
    if not pending:
        return []

    now = timezone.now()
    note = (note or "")[:255]
    ReportTransfer.objects.filter(pk__in=[t.pk for t in pending]).update(
        status=TransferStatus.CANCELLED,
        decided_at=now,
        decided_by=actor if getattr(actor, "pk", None) else None,
        decision_note=note,
    )
    for transfer in pending:
        record(
            "report.transfer_cancelled",
            actor=actor,
            target=report,
            request=request,
            transfer_id=transfer.pk,
            note=note,
        )
        if notify_recipients:
            notify(
                transfer.to_user,
                "transfer_cancelled",
                f"Transfer cancelled for report {report.report_number}",
                note or "This offer is no longer open.",
                report,
            )
    return pending


def _apply_assignment(report, *, expected_assignee_id, assignee, action, actor, reason):
    """Conditionally move the report, then record history.

    ``expected_assignee_id`` is part of the WHERE clause, so a report that
    changed hands between the check and the write is not stolen.
    """
    now = timezone.now()
    previous = report.assigned_to
    update = Report.objects.filter(pk=report.pk, assigned_to_id=expected_assignee_id)
    fields = {
        "assigned_to": assignee,
        "assigned_at": now if assignee else None,
        "assignment_status": (
            AssignmentStatus.ASSIGNED if assignee else AssignmentStatus.UNASSIGNED
        ),
        "acknowledged_at": None,
        "acknowledged_by": None,
        "last_activity_at": now,
        "updated_at": now,
    }
    changed = update.update(**fields)
    if changed != 1:
        raise ClaimConflict(
            "This report changed while you were working on it. Refresh and try again."
        )

    _write_assignment(
        report,
        previous=previous,
        assignee=assignee,
        actor=actor,
        action=action,
        reason=reason,
    )
    report.refresh_from_db()
    return report


def claim_report(user, report, request=None):
    """First-come, first-served claim of an unassigned report."""
    if is_excluded(user, report):
        raise PermissionDenied("You are named in this report and cannot claim it.")
    if not has_permission(user, "reports.claim"):
        raise PermissionDenied("Your role cannot claim reports.")

    if report.status in {ReportStatus.RESOLVED, ReportStatus.CLOSED}:
        raise ClaimConflict("This report is already resolved and cannot be claimed.")

    current = None
    for attempt in range(3):
        try:
            with transaction.atomic():
                current = _locked(report)
                if is_excluded(user, current):
                    raise PermissionDenied(
                        "You are named in this report and cannot claim it."
                    )
                if current.assigned_to_id == user.pk:
                    # Idempotent: a double-click is not an error.
                    return current, False
                if current.assigned_to_id is not None:
                    raise ClaimConflict(
                        "Another person has already claimed this report."
                    )

                now = timezone.now()
                changed = Report.objects.filter(
                    pk=current.pk, assigned_to__isnull=True
                ).update(
                    assigned_to=user,
                    assigned_at=now,
                    assignment_status=AssignmentStatus.ASSIGNED,
                    acknowledged_at=None,
                    acknowledged_by=None,
                    last_activity_at=now,
                    updated_at=now,
                )
                if changed != 1:
                    # Lost the race between the read and the write.
                    raise ClaimConflict(
                        "Another person has already claimed this report."
                    )

                _write_assignment(
                    current,
                    previous=None,
                    assignee=user,
                    actor=user,
                    action=AssignmentAction.CLAIM,
                    reason="Claimed from the unassigned pool.",
                )
                # A pending transfer request for a report that was in the pool
                # is now meaningless; close it rather than leave a stale offer.
                cancel_pending_transfers(
                    current,
                    user,
                    "The report was claimed from the pool.",
                    request=request,
                )
                record(
                    "report.claimed",
                    actor=user,
                    target=current,
                    request=request,
                    from_user=None,
                    to_user=user.pk,
                )
            break
        except IntegrityError as exc:
            # The partial unique index rejected a second active assignment.
            raise ClaimConflict(
                "Another person has already claimed this report."
            ) from exc
        except OperationalError as exc:
            # SQLite can refuse the write while another transaction holds the
            # database lock. Retry briefly: the winner commits, and the loser
            # then sees an assigned report and gets the same 409 as any other
            # losing claimant.
            if attempt == 2:
                raise ClaimConflict(
                    "The report was being changed at the same moment. "
                    "Refresh and try again."
                ) from exc
            time.sleep(0.05 * (attempt + 1))
            report.refresh_from_db()

    current.refresh_from_db()

    notify(
        user,
        "report_claimed",
        f"You claimed report {current.report_number}",
        current.title,
        current,
    )
    notify_oversight(
        "report_claimed",
        f"Report {current.report_number} was claimed by {user.display_name}",
        current.title,
        current,
    )
    return current, True


def release_report(user, report, reason, request=None):
    """Return a report to the pool, keeping its whole history."""
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError({"reason": "Give a reason for releasing this report."})

    if is_excluded(user, report):
        raise PermissionDenied("You are named in this report and cannot release it.")
    if not has_permission(user, "reports.release"):
        raise PermissionDenied("Your role cannot release reports.")

    holds_report = report.assigned_to_id == user.pk
    oversight_release = has_permission(user, "oversight.reassign")
    if not holds_report and not oversight_release:
        raise PermissionDenied("Only the current handler can release this report.")
    if report.assigned_to_id is None:
        raise ClaimConflict("This report is already in the unassigned pool.")
    if report.status in CLOSED_REPORT_STATUSES:
        # A resolved or closed case would fall out of every queue, so releasing
        # it would quietly hide it instead of returning it to the pool.
        raise ClaimConflict(
            "This report is resolved or closed and cannot be released to the pool."
        )

    with transaction.atomic():
        current = _locked(report)
        previous = current.assigned_to
        now = timezone.now()
        changed = Report.objects.filter(
            pk=current.pk, assigned_to_id=previous.pk if previous else None
        ).update(
            assigned_to=None,
            assigned_at=None,
            assignment_status=AssignmentStatus.UNASSIGNED,
            acknowledged_at=None,
            acknowledged_by=None,
            last_activity_at=now,
            updated_at=now,
        )
        if changed != 1:
            raise ClaimConflict(
                "This report changed while you were working on it. Refresh and try again."
            )

        ReportAssignment.objects.filter(
            report=current, ended_at__isnull=True
        ).update(
            ended_at=now,
            ended_by=user,
            end_reason=reason[:255],
        )
        ReportAssignment.objects.create(
            report=current,
            from_user=previous,
            to_user=None,
            assigned_by=user,
            assigned_by_name=user.display_name,
            action=AssignmentAction.RELEASE,
            reason=reason[:255],
            ended_at=now,
            ended_by=user,
            end_reason=reason[:255],
        )
        cancel_pending_transfers(
            current,
            user,
            "The report was released to the unassigned pool.",
            request=request,
        )
        record(
            "report.released",
            actor=user,
            target=current,
            request=request,
            from_user=previous.pk if previous else None,
            reason=reason[:255],
        )
        current.refresh_from_db()
        mark_independent_if_needed(current, request=request)

    if previous and previous.pk != user.pk:
        notify(
            previous,
            "report_released",
            f"Report {current.report_number} was released",
            reason,
            current,
        )
    notify(
        user,
        "report_released",
        f"You released report {current.report_number}",
        reason,
        current,
    )
    notify_oversight(
        "report_released",
        f"Report {current.report_number} was released to the pool",
        reason,
        current,
    )
    return current


def assign_report(actor, report, assignee, reason, request=None):
    """Oversight reassignment (or clearing). Always keeps a reason and history."""
    if is_excluded(actor, report):
        raise PermissionDenied("You are named in this report and cannot manage it.")
    if not has_permission(actor, "oversight.reassign") and not has_permission(
        actor, "reports.claim"
    ):
        raise PermissionDenied("Your role cannot reassign reports.")

    reason = (reason or "").strip()
    previous = report.assigned_to

    if assignee is not None:
        if is_excluded(assignee, report):
            raise ValidationError(
                {
                    "assigned_to": (
                        "That person is named in this report and cannot be assigned."
                    )
                }
            )
        if not getattr(assignee, "is_active", False) or getattr(
            assignee, "deleted_at", None
        ):
            raise ValidationError(
                {"assigned_to": "That account is disabled and cannot take reports."}
            )
        if not has_permission(assignee, "reports.claim"):
            raise ValidationError(
                {
                    "assigned_to": (
                        "That person's role cannot handle reports. Enable "
                        "\"Claim reports\" for the role first."
                    )
                }
            )

    if previous and previous.pk == (assignee.pk if assignee else None):
        return report, False

    if previous and not reason:
        raise ValidationError({"reason": "Give a reason for reassigning this report."})

    with transaction.atomic():
        current = _locked(report)
        action = (
            AssignmentAction.REASSIGN
            if current.assigned_to_id
            else AssignmentAction.ASSIGN
        )
        _apply_assignment(
            current,
            expected_assignee_id=current.assigned_to_id,
            assignee=assignee,
            action=action,
            actor=actor,
            reason=reason or "Assigned by oversight.",
        )
        cancel_pending_transfers(
            current,
            actor,
            "Assignment was changed by oversight.",
            request=request,
        )
        record(
            "report.assigned",
            actor=actor,
            target=current,
            request=request,
            from_user=previous.pk if previous else None,
            to_user=assignee.pk if assignee else None,
            reason=reason[:255],
        )

    if assignee and assignee.pk != actor.pk:
        notify(
            assignee,
            "report_assigned",
            f"Report {current.report_number} assigned to you",
            current.title,
            current,
        )
    if previous and previous.pk != (assignee.pk if assignee else None):
        notify(
            previous,
            "reassignment",
            f"Report {current.report_number} was reassigned",
            reason or "Oversight moved this report to another handler.",
            current,
        )
    return current, True


def transfer_recipients(report, exclude_user=None):
    """Who may be offered this report: eligible, non-excluded, with a claim right."""
    from accounts.permissions import role_codenames

    # Only a role that can both handle and accept a report is a usable
    # recipient: offering it to somebody who cannot accept would create a
    # notification that ends in a refusal.
    recipients = [
        role
        for role in STAFF_ROLES
        if "reports.claim" in role_codenames(role)
        and "reports.accept_transfer" in role_codenames(role)
    ]
    queryset = (
        User.objects.filter(
            role__in=recipients, is_active=True, deleted_at__isnull=True
        )
        .exclude(reports_involved_in=report)
        .order_by("full_name", "username")
    )
    if exclude_user is not None:
        queryset = queryset.exclude(pk=exclude_user.pk)
    if report.assigned_to_id:
        queryset = queryset.exclude(pk=report.assigned_to_id)
    return queryset


def request_transfer(user, report, to_user, reason, request=None):
    """Ask another eligible person to take the report; ownership does not move."""
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError({"reason": "Give a reason for this transfer."})
    if is_excluded(user, report):
        raise PermissionDenied("You are named in this report and cannot transfer it.")
    if not has_permission(user, "reports.request_transfer"):
        raise PermissionDenied("Your role cannot request transfers.")
    if report.status in CLOSED_REPORT_STATUSES:
        raise ClaimConflict(
            "This report is resolved or closed and cannot be transferred."
        )
    if report.assigned_to_id != user.pk:
        raise PermissionDenied("Only the current handler can transfer this report.")
    if to_user is None:
        raise ValidationError({"to_user": "Choose who should take this report."})
    if to_user.pk == user.pk:
        raise ValidationError({"to_user": "You already hold this report."})
    if is_excluded(to_user, report):
        raise ValidationError(
            {"to_user": "That person is named in this report and cannot receive it."}
        )
    if not getattr(to_user, "is_active", False) or getattr(to_user, "deleted_at", None):
        raise ValidationError({"to_user": "That account is disabled."})
    if not has_permission(to_user, "reports.claim"):
        raise ValidationError(
            {"to_user": "That person's role cannot handle reports."}
        )
    if not has_permission(to_user, "reports.accept_transfer"):
        raise ValidationError(
            {"to_user": "That person's role cannot accept transfers."}
        )

    try:
        with transaction.atomic():
            current = _locked(report)
            if current.assigned_to_id != user.pk:
                raise ClaimConflict(
                    "You no longer hold this report. Refresh before transferring it."
                )
            transfer = ReportTransfer.objects.create(
                report=current,
                from_user=user,
                to_user=to_user,
                requested_by=user,
                reason=reason[:255],
            )
            Report.objects.filter(pk=current.pk).update(
                assignment_status=AssignmentStatus.TRANSFER_PENDING,
                last_activity_at=timezone.now(),
                updated_at=timezone.now(),
            )
            record(
                "report.transfer_requested",
                actor=user,
                target=current,
                request=request,
                to_user=to_user.pk,
                reason=reason[:255],
                transfer_id=transfer.pk,
            )
    except IntegrityError as exc:
        raise ClaimConflict(
            "This report already has a transfer request awaiting an answer."
        ) from exc

    notify(
        to_user,
        "transfer_requested",
        f"Transfer request for report {current.report_number}",
        f"{user.display_name}: {reason}",
        current,
    )
    notify_oversight(
        "transfer_requested",
        f"Report {current.report_number} transfer requested",
        f"{user.display_name} → {to_user.display_name}. {reason}",
        current,
    )
    return transfer


def _decide(transfer, actor, status_value, note, request, action_name):
    now = timezone.now()
    updated = ReportTransfer.objects.filter(
        pk=transfer.pk, status=TransferStatus.PENDING
    ).update(
        status=status_value,
        decided_at=now,
        decided_by=actor,
        decision_note=(note or "")[:255],
    )
    if updated != 1:
        raise ClaimConflict("This transfer request has already been answered.")
    record(
        action_name,
        actor=actor,
        target=transfer.report,
        request=request,
        transfer_id=transfer.pk,
        note=(note or "")[:255],
    )
    transfer.refresh_from_db()
    return transfer


def accept_transfer(user, transfer, request=None, note=""):
    if not has_permission(user, "reports.accept_transfer"):
        raise PermissionDenied("Your role cannot accept transfers.")
    if transfer.to_user_id != user.pk:
        raise PermissionDenied("Only the person this transfer was offered to can accept it.")
    if transfer.status != TransferStatus.PENDING:
        raise ClaimConflict("This transfer request has already been answered.")

    report = transfer.report
    if is_excluded(user, report):
        raise PermissionDenied("You are named in this report and cannot accept it.")
    if not getattr(user, "is_active", False) or getattr(user, "deleted_at", None):
        raise PermissionDenied("Your account cannot take reports.")
    if not has_permission(user, "reports.claim"):
        # Eligibility is re-checked at acceptance time, not only when the
        # request was created: the role may have changed in between.
        raise PermissionDenied("Your role can no longer handle reports.")

    void_reason = None
    with transaction.atomic():
        current = _locked(report)
        if current.status in CLOSED_REPORT_STATUSES:
            # A closed case must not change hands; the offer ends with the case.
            void_reason = "The report was resolved or closed."
        elif current.assigned_to_id != transfer.from_user_id:
            # The sender no longer holds it, so the offer is void.
            void_reason = "The sender no longer held the report."

        if void_reason:
            # Commit the cancellation instead of rolling it back with the
            # refusal below: a 409 must not leave a pending offer behind. The
            # person answering already learns the outcome from the response.
            cancel_pending_transfers(
                current,
                user,
                void_reason,
                request=request,
                notify_recipients=False,
            )
        else:
            _decide(
                transfer,
                user,
                TransferStatus.ACCEPTED,
                note,
                request,
                "report.transfer_accepted",
            )
            _apply_assignment(
                current,
                expected_assignee_id=transfer.from_user_id,
                assignee=user,
                action=AssignmentAction.TRANSFER_ACCEPT,
                actor=user,
                reason=transfer.reason,
            )
            record(
                "report.transferred",
                actor=user,
                target=current,
                request=request,
                from_user=transfer.from_user_id,
                to_user=user.pk,
                transfer_id=transfer.pk,
            )

    if void_reason:
        raise ClaimConflict(
            "This report is resolved or closed, so the transfer no longer applies."
            if current.status in CLOSED_REPORT_STATUSES
            else "The sender no longer holds this report, so the transfer is void."
        )

    notify(
        transfer.from_user,
        "transfer_accepted",
        f"Transfer accepted for report {current.report_number}",
        f"{user.display_name} now handles this report.",
        current,
    )
    notify_oversight(
        "transfer_accepted",
        f"Report {current.report_number} transferred to {user.display_name}",
        transfer.reason,
        current,
    )
    return transfer


def decline_transfer(user, transfer, request=None, note=""):
    if not has_permission(user, "reports.decline_transfer"):
        raise PermissionDenied("Your role cannot decline transfers.")
    if transfer.to_user_id != user.pk:
        raise PermissionDenied("Only the person this transfer was offered to can decline it.")
    if transfer.status != TransferStatus.PENDING:
        raise ClaimConflict("This transfer request has already been answered.")

    report = transfer.report
    with transaction.atomic():
        _decide(
            transfer, user, TransferStatus.DECLINED, note, request,
            "report.transfer_declined",
        )
        if report.assigned_to_id:
            Report.objects.filter(pk=report.pk).update(
                assignment_status=AssignmentStatus.ASSIGNED,
                updated_at=timezone.now(),
            )
        else:
            Report.objects.filter(pk=report.pk).update(
                assignment_status=AssignmentStatus.UNASSIGNED,
                updated_at=timezone.now(),
            )

    notify(
        transfer.from_user,
        "transfer_declined",
        f"Transfer declined for report {report.report_number}",
        note or f"{user.display_name} declined to take this report.",
        report,
    )
    notify_oversight(
        "transfer_declined",
        f"Report {report.report_number} transfer declined",
        transfer.reason,
        report,
    )
    return transfer


def cancel_transfer(user, transfer, request=None, note=""):
    if transfer.status != TransferStatus.PENDING:
        raise ClaimConflict("This transfer request has already been answered.")
    is_requester = transfer.requested_by_id == user.pk or transfer.from_user_id == user.pk
    if not is_requester and not has_permission(user, "oversight.reassign"):
        raise PermissionDenied("Only the sender or oversight can cancel this request.")

    report = transfer.report
    with transaction.atomic():
        _decide(
            transfer, user, TransferStatus.CANCELLED, note, request,
            "report.transfer_cancelled",
        )
        if report.assigned_to_id:
            Report.objects.filter(pk=report.pk).update(
                assignment_status=AssignmentStatus.ASSIGNED,
                updated_at=timezone.now(),
            )
        else:
            Report.objects.filter(pk=report.pk).update(
                assignment_status=AssignmentStatus.UNASSIGNED,
                updated_at=timezone.now(),
            )

    notify(
        transfer.to_user,
        "transfer_cancelled",
        f"Transfer cancelled for report {report.report_number}",
        note or "The sender withdrew the transfer request.",
        report,
    )
    return transfer


def mark_independent_if_needed(report, request=None):
    """Flag a report nobody eligible can take, without bypassing any exclusion."""
    if not needs_independent_assignment(report):
        return False
    changed = Report.objects.filter(
        pk=report.pk, assigned_to__isnull=True
    ).exclude(assignment_status=AssignmentStatus.REQUIRES_INDEPENDENT).update(
        assignment_status=AssignmentStatus.REQUIRES_INDEPENDENT,
        updated_at=timezone.now(),
    )
    if changed:
        record(
            "report.needs_independent_assignment",
            target=report,
            request=request,
            eligible_claimers=eligible_claimers(report).count(),
        )
        notify_oversight(
            "report_needs_independent",
            f"Report {report.report_number} needs independent assignment",
            (
                "Every person who could normally handle this report is named in it. "
                "An authorized, non-excluded process must intervene."
            ),
            report,
        )
    return bool(changed)


def ensure_can_view(user, report):
    """One-line guard used by endpoints that only need the access decision."""
    from reports.permissions import can_view_report

    if not can_view_report(user, report):
        raise PermissionDenied("That report is not available to you.")
