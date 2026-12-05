"""Assignment workflow, exclusion and role-permission tests.

These tests are the contract for the new behaviour:

* claiming is atomic and first-come, first-served,
* releasing and transferring keep all history,
* a report-specific exclusion beats every role, including administrator,
* role permissions are enforced by the backend, never by the interface.

The concurrency test runs on SQLite, which serialises writers. It proves the
*losing* claimant is refused cleanly; it does not prove PostgreSQL behaviour.
Simultaneous claiming must be re-run against PostgreSQL before production.
"""

import threading

from django.db import connections
from django.test import TransactionTestCase
from rest_framework.test import APITestCase

from accounts.models import Notification, Role, RolePermission, User
from audit.models import AuditLog
from reports.models import (
    AssignmentAction,
    AssignmentStatus,
    Category,
    Report,
    ReportMessage,
    ReportStatus,
    ReportTransfer,
    ReportType,
)
from reports.services import ClaimConflict, claim_report


def make_user(username, role, full_name=None, **extra):
    return User.objects.create_user(
        username=username,
        password="StrongPass!2026",
        role=role,
        full_name=full_name or username.replace(".", " ").title(),
        **extra,
    )


def make_report(student, category, *, assigned_to=None, report_type=ReportType.CONFIDENTIAL):
    report = Report.objects.create(
        report_type=report_type,
        category=category,
        title="A concerning incident",
        description="A detailed description of the concern for testing.",
        submitted_by=student,
        assigned_to=assigned_to,
    )
    if assigned_to is not None:
        report.assignment_status = AssignmentStatus.ASSIGNED
        report.save(update_fields=["assignment_status"])
    return report


class WorkflowSetup(APITestCase):
    def setUp(self):
        self.category = Category.objects.get_or_create(
            slug="bullying", defaults={"name": "Bullying", "order": 1}
        )[0]
        self.student = make_user("student.ana", Role.STUDENT, "Ana Reyes")
        self.other_student = make_user("student.bea", Role.STUDENT, "Bea Santos")
        self.staff = make_user("staff.one", Role.PERSONNEL, "Staff One", department="Guidance")
        self.staff_two = make_user("staff.two", Role.PERSONNEL, "Staff Two", department="Guidance")
        self.coordinator = make_user("coord.one", Role.COORDINATOR, "Coord One")
        self.admin = make_user("admin.one", Role.ADMIN, "Admin One")
        self.report = make_report(self.student, self.category)


class ClaimTests(WorkflowSetup):
    def test_eligible_staff_can_claim_an_unassigned_report(self):
        self.client.force_authenticate(user=self.staff)
        response = self.client.post(f"/api/reports/staff/{self.report.pk}/claim/")

        self.assertEqual(response.status_code, 201)
        self.report.refresh_from_db()
        self.assertEqual(self.report.assigned_to, self.staff)
        self.assertIsNotNone(self.report.assigned_at)
        self.assertEqual(self.report.assignment_status, AssignmentStatus.ASSIGNED)

        history = self.report.assignment_history.get()
        self.assertEqual(history.action, AssignmentAction.CLAIM)
        self.assertEqual(history.to_user, self.staff)
        self.assertIsNone(history.ended_at)
        self.assertTrue(
            AuditLog.objects.filter(action="report.claimed", target_id=str(self.report.pk)).exists()
        )

    def test_claiming_twice_returns_conflict_and_keeps_first_handler(self):
        self.client.force_authenticate(user=self.staff)
        self.client.post(f"/api/reports/staff/{self.report.pk}/claim/")

        self.client.force_authenticate(user=self.staff_two)
        response = self.client.post(f"/api/reports/staff/{self.report.pk}/claim/")

        self.assertEqual(response.status_code, 409)
        self.report.refresh_from_db()
        self.assertEqual(self.report.assigned_to, self.staff)
        self.assertEqual(self.report.assignment_history.count(), 1)

    def test_ineligible_role_cannot_claim(self):
        RolePermission.objects.create(role=Role.PERSONNEL, codename="reports.claim", enabled=False)
        self.client.force_authenticate(user=self.staff)
        response = self.client.post(f"/api/reports/staff/{self.report.pk}/claim/")
        self.assertEqual(response.status_code, 403)
        self.report.refresh_from_db()
        self.assertIsNone(self.report.assigned_to)

    def test_student_cannot_claim(self):
        self.client.force_authenticate(user=self.student)
        response = self.client.post(f"/api/reports/staff/{self.report.pk}/claim/")
        self.assertEqual(response.status_code, 403)

    def test_excluded_staff_cannot_claim(self):
        self.report.involved_staff.add(self.staff)
        self.client.force_authenticate(user=self.staff)
        response = self.client.post(f"/api/reports/staff/{self.report.pk}/claim/")
        self.assertEqual(response.status_code, 403)
        self.report.refresh_from_db()
        self.assertIsNone(self.report.assigned_to)

    def test_excluded_administrator_cannot_claim(self):
        self.report.involved_staff.add(self.admin)
        self.client.force_authenticate(user=self.admin)
        response = self.client.post(f"/api/reports/staff/{self.report.pk}/claim/")
        self.assertEqual(response.status_code, 403)

    def test_released_report_can_be_claimed_again(self):
        self.client.force_authenticate(user=self.staff)
        self.client.post(f"/api/reports/staff/{self.report.pk}/claim/")
        self.client.post(
            f"/api/reports/staff/{self.report.pk}/release/",
            {"reason": "Conflict of schedule."},
            format="json",
        )

        self.client.force_authenticate(user=self.staff_two)
        response = self.client.post(f"/api/reports/staff/{self.report.pk}/claim/")
        self.assertEqual(response.status_code, 201)
        self.report.refresh_from_db()
        self.assertEqual(self.report.assigned_to, self.staff_two)


class SimultaneousClaimTests(TransactionTestCase):
    """Two claimants, one report, exactly one winner."""

    reset_sequences = True

    def setUp(self):
        self.category = Category.objects.get_or_create(
            slug="bullying", defaults={"name": "Bullying", "order": 1}
        )[0]
        self.student = make_user("student.ana", Role.STUDENT, "Ana Reyes")
        self.one = make_user("staff.one", Role.PERSONNEL, "Staff One")
        self.two = make_user("staff.two", Role.PERSONNEL, "Staff Two")
        self.report = make_report(self.student, self.category)

    def test_exactly_one_of_two_simultaneous_claims_succeeds(self):
        results = []
        barrier = threading.Barrier(2, timeout=10)

        def attempt(user):
            try:
                barrier.wait()
                claim_report(user, self.report)
                results.append(("claimed", user.pk))
            except ClaimConflict:
                results.append(("conflict", user.pk))
            except Exception as exc:  # pragma: no cover - surfaced as a failure
                results.append(("error", f"{type(exc).__name__}: {exc}"))
            finally:
                connections.close_all()

        threads = [
            threading.Thread(target=attempt, args=(self.one,)),
            threading.Thread(target=attempt, args=(self.two,)),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=20)

        outcomes = [result[0] for result in results]
        self.assertEqual(len(results), 2, results)
        self.assertEqual(outcomes.count("claimed"), 1, results)
        self.assertEqual(outcomes.count("conflict"), 1, results)

        self.report.refresh_from_db()
        self.assertIsNotNone(self.report.assigned_to)
        self.assertEqual(
            self.report.assignment_history.filter(ended_at__isnull=True).count(), 1
        )
        # No duplicate active assignment exists, whatever the engine did.
        self.assertEqual(self.report.assignment_history.count(), 1)


class ReleaseTests(WorkflowSetup):
    def setUp(self):
        super().setUp()
        self.report.assigned_to = self.staff
        self.report.assignment_status = AssignmentStatus.ASSIGNED
        self.report.save(update_fields=["assigned_to", "assignment_status"])
        ReportMessage.objects.create(
            report=self.report,
            sender=self.student,
            sender_role="student",
            body="Adding more detail.",
        )

    def test_release_requires_a_reason(self):
        self.client.force_authenticate(user=self.staff)
        response = self.client.post(
            f"/api/reports/staff/{self.report.pk}/release/", {}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.report.refresh_from_db()
        self.assertEqual(self.report.assigned_to, self.staff)

    def test_handler_can_release_and_history_is_kept(self):
        self.client.force_authenticate(user=self.staff)
        response = self.client.post(
            f"/api/reports/staff/{self.report.pk}/release/",
            {"reason": "I know the family involved."},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.report.refresh_from_db()
        self.assertIsNone(self.report.assigned_to)
        self.assertIsNone(self.report.assigned_at)
        self.assertEqual(self.report.assignment_status, AssignmentStatus.UNASSIGNED)
        # The conversation survives the release.
        self.assertEqual(self.report.messages.count(), 1)

        release = self.report.assignment_history.filter(
            action=AssignmentAction.RELEASE
        ).get()
        self.assertEqual(release.reason, "I know the family involved.")
        self.assertEqual(release.from_user, self.staff)

    def test_released_report_returns_to_the_pool(self):
        self.client.force_authenticate(user=self.staff)
        self.client.post(
            f"/api/reports/staff/{self.report.pk}/release/",
            {"reason": "Handover."},
            format="json",
        )
        self.client.force_authenticate(user=self.staff_two)
        pool = self.client.get("/api/reports/staff/pool/")
        self.assertEqual(pool.status_code, 200)
        self.assertIn(self.report.pk, [row["id"] for row in pool.data["results"]])

    def test_unrelated_staff_cannot_release_someone_elses_report(self):
        self.client.force_authenticate(user=self.staff_two)
        response = self.client.post(
            f"/api/reports/staff/{self.report.pk}/release/",
            {"reason": "Not mine."},
            format="json",
        )
        self.assertEqual(response.status_code, 403)


class TransferTests(WorkflowSetup):
    def setUp(self):
        super().setUp()
        self.report.assigned_to = self.staff
        self.report.assignment_status = AssignmentStatus.ASSIGNED
        self.report.save(update_fields=["assigned_to", "assignment_status"])

    def request_transfer(self, to_user=None):
        return self.client.post(
            f"/api/reports/staff/{self.report.pk}/transfer/",
            {"to_user": (to_user or self.staff_two).pk, "reason": "Specialist needed."},
            format="json",
        )

    def test_handler_keeps_the_report_while_a_transfer_is_pending(self):
        self.client.force_authenticate(user=self.staff)
        response = self.request_transfer()
        self.assertEqual(response.status_code, 201)

        self.report.refresh_from_db()
        self.assertEqual(self.report.assigned_to, self.staff)
        self.assertEqual(self.report.assignment_status, AssignmentStatus.TRANSFER_PENDING)

    def test_recipient_accepting_moves_ownership_and_history(self):
        self.client.force_authenticate(user=self.staff)
        transfer_id = self.request_transfer().data["transfer"]["id"]

        self.client.force_authenticate(user=self.staff_two)
        response = self.client.post(
            f"/api/reports/staff/transfers/{transfer_id}/accept/", {}, format="json"
        )
        self.assertEqual(response.status_code, 200)

        self.report.refresh_from_db()
        self.assertEqual(self.report.assigned_to, self.staff_two)
        self.assertEqual(self.report.assignment_status, AssignmentStatus.ASSIGNED)
        self.assertTrue(
            self.report.assignment_history.filter(
                action=AssignmentAction.TRANSFER_ACCEPT, to_user=self.staff_two
            ).exists()
        )
        self.assertEqual(
            self.report.assignment_history.filter(ended_at__isnull=True).count(), 1
        )

    def test_recipient_declining_keeps_the_original_handler(self):
        self.client.force_authenticate(user=self.staff)
        transfer_id = self.request_transfer().data["transfer"]["id"]

        self.client.force_authenticate(user=self.staff_two)
        response = self.client.post(
            f"/api/reports/staff/transfers/{transfer_id}/decline/",
            {"note": "No capacity this week."},
            format="json",
        )
        self.assertEqual(response.status_code, 200)

        self.report.refresh_from_db()
        self.assertEqual(self.report.assigned_to, self.staff)
        self.assertEqual(self.report.assignment_status, AssignmentStatus.ASSIGNED)

    def test_handler_can_cancel_a_pending_request(self):
        self.client.force_authenticate(user=self.staff)
        transfer_id = self.request_transfer().data["transfer"]["id"]

        response = self.client.post(
            f"/api/reports/staff/transfers/{transfer_id}/cancel/", {}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        transfer = ReportTransfer.objects.get(pk=transfer_id)
        self.assertEqual(transfer.status, "cancelled")
        self.report.refresh_from_db()
        self.assertEqual(self.report.assigned_to, self.staff)

    def test_recipient_can_open_a_report_offered_to_them(self):
        """The offer notification must lead somewhere the recipient can read."""
        self.client.force_authenticate(user=self.staff)
        transfer_id = self.request_transfer().data["transfer"]["id"]

        self.client.force_authenticate(user=self.staff_two)
        detail = self.client.get(f"/api/reports/staff/{self.report.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["pending_transfer"]["id"], transfer_id)
        self.assertTrue(detail.data["pending_transfer"]["can_accept"])

        # Read-only: the report is still the sender's until they accept.
        self.report.refresh_from_db()
        self.assertEqual(self.report.assigned_to, self.staff)
        status = self.client.post(
            f"/api/reports/staff/{self.report.pk}/status/",
            {"status": ReportStatus.IN_PROGRESS},
            format="json",
        )
        self.assertEqual(status.status_code, 403)

    def test_notifications_only_link_to_reports_the_reader_can_open(self):
        self.client.force_authenticate(user=self.staff)
        transfer_id = self.request_transfer().data["transfer"]["id"]

        self.client.force_authenticate(user=self.staff_two)
        inbox = self.client.get("/api/notifications/")
        offer = next(
            row for row in inbox.data["results"] if row["kind"] == "transfer_requested"
        )
        self.assertTrue(offer["can_open"])

        accept = self.client.post(
            f"/api/reports/staff/transfers/{transfer_id}/accept/", {}, format="json"
        )
        self.assertEqual(accept.status_code, 200)

        # The sender no longer holds the report, so their notice is now purely
        # informational and must not send them to a refusal.
        self.client.force_authenticate(user=self.staff)
        inbox = self.client.get("/api/notifications/")
        closed = next(
            row for row in inbox.data["results"] if row["kind"] == "transfer_accepted"
        )
        self.assertFalse(closed["can_open"])

    def test_recipient_sees_the_offered_report_in_their_list(self):
        self.client.force_authenticate(user=self.staff)
        self.request_transfer()

        self.client.force_authenticate(user=self.staff_two)
        response = self.client.get("/api/reports/staff/")
        self.assertEqual(response.status_code, 200)
        ids = [row["id"] for row in response.data["results"]]
        self.assertIn(self.report.pk, ids)

    def test_releasing_the_report_cancels_the_offer(self):
        self.client.force_authenticate(user=self.staff)
        transfer_id = self.request_transfer().data["transfer"]["id"]

        self.client.post(
            f"/api/reports/staff/{self.report.pk}/release/",
            {"reason": "Scheduling conflict."},
            format="json",
        )

        transfer = ReportTransfer.objects.get(pk=transfer_id)
        self.assertEqual(transfer.status, "cancelled")
        # A cancelled offer must not be acceptable afterwards.
        self.client.force_authenticate(user=self.staff_two)
        response = self.client.post(
            f"/api/reports/staff/transfers/{transfer_id}/accept/", {}, format="json"
        )
        self.assertEqual(response.status_code, 409)

    def test_closing_the_report_cancels_the_offer(self):
        self.client.force_authenticate(user=self.staff)
        transfer_id = self.request_transfer().data["transfer"]["id"]

        self.client.post(
            f"/api/reports/staff/{self.report.pk}/status/",
            {"status": ReportStatus.RESOLVED, "note": "Handled."},
            format="json",
        )

        self.assertEqual(
            ReportTransfer.objects.get(pk=transfer_id).status, "cancelled"
        )

    def test_a_closed_report_cannot_be_transferred_or_accepted(self):
        self.client.force_authenticate(user=self.staff)
        transfer_id = self.request_transfer().data["transfer"]["id"]

        Report.objects.filter(pk=self.report.pk).update(status=ReportStatus.CLOSED)
        self.client.force_authenticate(user=self.staff_two)
        response = self.client.post(
            f"/api/reports/staff/transfers/{transfer_id}/accept/", {}, format="json"
        )
        self.assertEqual(response.status_code, 409)
        self.report.refresh_from_db()
        self.assertEqual(self.report.assigned_to, self.staff)
        # The refusal must not leave a pending offer behind.
        self.assertEqual(
            ReportTransfer.objects.get(pk=transfer_id).status, "cancelled"
        )

        self.client.force_authenticate(user=self.staff)
        again = self.request_transfer()
        self.assertEqual(again.status_code, 409)

    def test_only_one_pending_transfer_per_report(self):
        self.client.force_authenticate(user=self.staff)
        self.assertEqual(self.request_transfer().status_code, 201)
        second = self.request_transfer(self.coordinator)
        self.assertEqual(second.status_code, 409)

    def test_excluded_person_cannot_be_a_transfer_recipient(self):
        self.report.involved_staff.add(self.staff_two)
        self.client.force_authenticate(user=self.staff)
        response = self.request_transfer()
        self.assertEqual(response.status_code, 400)
        self.assertFalse(ReportTransfer.objects.exists())

    def test_transfer_recipients_exclude_excluded_and_inactive(self):
        self.report.involved_staff.add(self.staff_two)
        inactive = make_user("staff.away", Role.PERSONNEL, "Staff Away", is_active=False)
        self.client.force_authenticate(user=self.staff)
        response = self.client.get(
            f"/api/reports/staff/{self.report.pk}/transfer-recipients/"
        )
        self.assertEqual(response.status_code, 200)
        ids = [row["id"] for row in response.data]
        self.assertNotIn(self.staff_two.pk, ids)
        self.assertNotIn(inactive.pk, ids)
        self.assertIn(self.coordinator.pk, ids)

    def test_recipient_who_loses_claim_permission_cannot_accept(self):
        self.client.force_authenticate(user=self.staff)
        transfer_id = self.request_transfer().data["transfer"]["id"]
        RolePermission.objects.create(role=Role.PERSONNEL, codename="reports.claim", enabled=False)

        self.client.force_authenticate(user=self.staff_two)
        response = self.client.post(
            f"/api/reports/staff/transfers/{transfer_id}/accept/", {}, format="json"
        )
        self.assertEqual(response.status_code, 403)
        self.report.refresh_from_db()
        self.assertEqual(self.report.assigned_to, self.staff)

    def test_wrong_person_cannot_accept(self):
        self.client.force_authenticate(user=self.staff)
        transfer_id = self.request_transfer().data["transfer"]["id"]
        self.client.force_authenticate(user=self.coordinator)
        response = self.client.post(
            f"/api/reports/staff/transfers/{transfer_id}/accept/", {}, format="json"
        )
        self.assertEqual(response.status_code, 403)


class ExclusionTests(WorkflowSetup):
    def test_personnel_directory_lists_active_staff_only(self):
        make_user("staff.away", Role.PERSONNEL, "Staff Away", is_active=False)
        self.client.force_authenticate(user=self.student)
        response = self.client.get("/api/reports/personnel/")
        self.assertEqual(response.status_code, 200)
        usernames = {row["full_name"] for row in response.data}
        self.assertIn("Staff One", usernames)
        self.assertIn("Coord One", usernames)
        self.assertNotIn("Staff Away", usernames)
        self.assertNotIn("Ana Reyes", usernames)

    def test_search_filters_the_directory(self):
        self.client.force_authenticate(user=self.student)
        response = self.client.get("/api/reports/personnel/?search=Coord")
        self.assertEqual([row["full_name"] for row in response.data], ["Coord One"])

    def test_student_can_submit_multiple_involved_personnel(self):
        self.client.force_authenticate(user=self.student)
        response = self.client.post(
            "/api/reports/",
            {
                "report_type": "confidential",
                "category": self.category.pk,
                "title": "An incident in class",
                "description": "A detailed description of what happened.",
                "involved_staff": [self.staff.pk, self.coordinator.pk],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        report = Report.objects.get(pk=response.data["id"])
        self.assertEqual(
            set(report.involved_staff.values_list("pk", flat=True)),
            {self.staff.pk, self.coordinator.pk},
        )

    def test_student_account_cannot_be_submitted_as_personnel(self):
        self.client.force_authenticate(user=self.student)
        response = self.client.post(
            "/api/reports/",
            {
                "report_type": "anonymous",
                "category": self.category.pk,
                "title": "Another incident",
                "description": "A detailed description of what happened.",
                "involved_staff": [self.other_student.pk],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("involved_staff", response.data)
        self.assertFalse(Report.objects.filter(title="Another incident").exists())

    def test_account_disabled_after_loading_the_list_still_becomes_an_exclusion(self):
        self.client.force_authenticate(user=self.student)
        # The admin disables the account between the student loading the picker
        # and pressing submit.
        target = User.objects.get(pk=self.staff.pk)
        target.is_active = False
        target.save(update_fields=["is_active"])

        response = self.client.post(
            "/api/reports/",
            {
                "report_type": "confidential",
                "category": self.category.pk,
                "title": "Incident with a named staff member",
                "description": "A detailed description of what happened.",
                "involved_staff": [target.pk],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        report = Report.objects.get(pk=response.data["id"])
        self.assertTrue(report.involved_staff.filter(pk=target.pk).exists())

        # Reactivating the account does not erase the exclusion either.
        target.is_active = True
        target.save(update_fields=["is_active"])
        self.client.force_authenticate(user=target)
        detail = self.client.get(f"/api/reports/staff/{report.pk}/")
        self.assertEqual(detail.status_code, 403)

    def test_role_change_does_not_remove_the_exclusion(self):
        self.report.involved_staff.add(self.staff)
        self.staff.role = Role.ADMIN
        self.staff.is_staff = True
        self.staff.save(update_fields=["role", "is_staff"])
        self.client.force_authenticate(user=self.staff)
        self.assertEqual(
            self.client.get(f"/api/reports/staff/{self.report.pk}/").status_code, 403
        )

    def test_excluded_coordinator_cannot_see_the_report_anywhere(self):
        self.report.involved_staff.add(self.coordinator)
        self.client.force_authenticate(user=self.coordinator)

        listing = self.client.get("/api/reports/staff/")
        self.assertEqual(listing.status_code, 200)
        self.assertNotIn(self.report.pk, [row["id"] for row in listing.data["results"]])

        overview = self.client.get("/api/reports/coordinator/overview/")
        self.assertEqual(overview.status_code, 200)
        self.assertNotIn(
            self.report.pk,
            [row["id"] for row in overview.data["awaiting_triage"]]
        )

        detail = self.client.get(f"/api/reports/staff/{self.report.pk}/")
        self.assertIn(detail.status_code, {403, 404})

    def test_excluded_staff_cannot_read_conversation(self):
        self.report.assigned_to = self.staff
        self.report.save(update_fields=["assigned_to"])
        ReportMessage.objects.create(
            report=self.report, sender=self.student, sender_role="student", body="Hello."
        )
        self.report.involved_staff.add(self.staff)

        self.client.force_authenticate(user=self.staff)
        response = self.client.get(f"/api/reports/staff/{self.report.pk}/messages/")
        self.assertEqual(response.status_code, 403)

        conversations = self.client.get("/api/reports/staff/conversations/")
        self.assertNotIn(
            self.report.pk, [row["id"] for row in conversations.data["results"]]
        )

    def test_excluded_staff_receives_no_notification_about_the_report(self):
        self.report.involved_staff.add(self.coordinator)
        self.client.force_authenticate(user=self.student)
        self.client.post(
            f"/api/reports/{self.report.pk}/messages/",
            {"body": "The student replies again."},
            format="json",
        )
        self.assertFalse(
            Notification.objects.filter(user=self.coordinator, report=self.report).exists()
        )

    def test_exclusions_survive_release_and_reassignment(self):
        self.report.assigned_to = self.staff
        self.report.assignment_status = AssignmentStatus.ASSIGNED
        self.report.save(update_fields=["assigned_to", "assignment_status"])
        self.report.involved_staff.add(self.staff_two)

        self.client.force_authenticate(user=self.staff)
        self.client.post(
            f"/api/reports/staff/{self.report.pk}/release/",
            {"reason": "Handover to oversight."},
            format="json",
        )
        self.client.force_authenticate(user=self.coordinator)
        reassign = self.client.post(
            f"/api/reports/staff/{self.report.pk}/assign/",
            {"assigned_to": self.staff.pk, "reason": "Reinstated after review."},
            format="json",
        )
        self.assertEqual(reassign.status_code, 200)
        self.report.refresh_from_db()
        self.assertTrue(self.report.involved_staff.filter(pk=self.staff_two.pk).exists())

    def test_named_personnel_is_never_notified_of_the_new_report(self):
        self.client.force_authenticate(user=self.student)
        response = self.client.post(
            "/api/reports/",
            {
                "report_type": "anonymous",
                "category": self.category.pk,
                "title": "Report naming a coordinator",
                "description": "A detailed description of what happened.",
                "involved_staff": [self.coordinator.pk],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        report = Report.objects.get(pk=response.data["id"])
        self.assertFalse(
            Notification.objects.filter(user=self.coordinator, report=report).exists()
        )
        self.assertFalse(
            Notification.objects.filter(
                user=self.coordinator, kind="pool_report_available", report=report
            ).exists()
        )


class OversightTests(WorkflowSetup):
    def test_overview_reports_the_new_queues(self):
        self.client.force_authenticate(user=self.staff)
        self.client.post(f"/api/reports/staff/{self.report.pk}/claim/")
        self.client.force_authenticate(user=self.coordinator)

        response = self.client.get("/api/reports/coordinator/overview/")
        self.assertEqual(response.status_code, 200)
        for key in (
            "pending_transfers",
            "released_last_30_days",
            "long_unassigned",
            "requires_independent_assignment",
            "assigned",
        ):
            self.assertIn(key, response.data["counts"])
        self.assertTrue(response.data["staff_activity"])
        self.assertIn("can_reassign", response.data["capabilities"])

    def test_reassignment_requires_a_reason(self):
        self.report.assigned_to = self.staff
        self.report.assignment_status = AssignmentStatus.ASSIGNED
        self.report.save(update_fields=["assigned_to", "assignment_status"])

        self.client.force_authenticate(user=self.coordinator)
        response = self.client.post(
            f"/api/reports/staff/{self.report.pk}/assign/",
            {"assigned_to": self.staff_two.pk},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.report.refresh_from_db()
        self.assertEqual(self.report.assigned_to, self.staff)

    def test_reassignment_cannot_target_an_excluded_person(self):
        self.report.involved_staff.add(self.staff_two)
        self.client.force_authenticate(user=self.coordinator)
        response = self.client.post(
            f"/api/reports/staff/{self.report.pk}/assign/",
            {"assigned_to": self.staff_two.pk, "reason": "Load balancing."},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.report.refresh_from_db()
        self.assertIsNone(self.report.assigned_to)

    def test_report_with_no_eligible_claimer_is_flagged_for_oversight(self):
        # Administrators lose the claim permission, and every staff member and
        # coordinator is named in the report, so nobody eligible is left. The
        # observing administrator is not named in it and must see the flag
        # without seeing anything about the report's contents.
        RolePermission.objects.create(role=Role.ADMIN, codename="reports.claim", enabled=False)
        for person in User.objects.filter(role__in=[Role.PERSONNEL, Role.COORDINATOR]):
            self.report.involved_staff.add(person)

        self.client.force_authenticate(user=self.admin)
        response = self.client.get("/api/reports/coordinator/overview/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["counts"]["requires_independent_assignment"], 1)
        self.assertIn(
            self.report.pk, [row["id"] for row in response.data["requires_intervention"]]
        )

    def test_update_request_notifies_the_handler(self):
        self.report.assigned_to = self.staff
        self.report.assignment_status = AssignmentStatus.ASSIGNED
        self.report.save(update_fields=["assigned_to", "assignment_status"])

        self.client.force_authenticate(user=self.coordinator)
        response = self.client.post(
            f"/api/reports/staff/{self.report.pk}/request-update/",
            {"note": "Please send a progress note."},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            Notification.objects.filter(
                user=self.staff, kind="staff_update_requested", report=self.report
            ).exists()
        )


class RolePermissionTests(WorkflowSetup):
    def test_only_administrators_can_read_the_matrix(self):
        self.client.force_authenticate(user=self.staff)
        self.assertEqual(self.client.get("/api/role-permissions/").status_code, 403)
        self.client.force_authenticate(user=self.admin)
        self.assertEqual(self.client.get("/api/role-permissions/").status_code, 200)

    def test_a_change_is_saved_and_audited_with_previous_and_new_values(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.post(
            "/api/role-permissions/",
            {"changes": [{"role": "personnel", "codename": "reports.claim", "enabled": False}]},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["matrix"]["personnel"]["reports.claim"])

        entry = AuditLog.objects.filter(action="role.permission_changed").first()
        self.assertIsNotNone(entry)
        self.assertEqual(entry.metadata["role"], "personnel")
        self.assertEqual(entry.metadata["codename"], "reports.claim")
        self.assertTrue(entry.metadata["previous"])
        self.assertFalse(entry.metadata["new"])

    def test_revoked_permission_is_enforced_by_the_backend(self):
        self.client.force_authenticate(user=self.admin)
        self.client.post(
            "/api/role-permissions/",
            {"changes": [{"role": "personnel", "codename": "reports.view_unassigned", "enabled": False}]},
            format="json",
        )
        self.client.force_authenticate(user=self.staff)
        self.assertEqual(self.client.get("/api/reports/staff/pool/").status_code, 403)

    def test_administrators_cannot_lock_themselves_out(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.post(
            "/api/role-permissions/",
            {
                "changes": [
                    {"role": "admin", "codename": "system.manage_permissions", "enabled": False}
                ]
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(
            RolePermission.objects.filter(
                role="admin", codename="system.manage_permissions", enabled=False
            ).exists()
        )

    def test_unknown_permission_is_refused(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.post(
            "/api/role-permissions/",
            {"changes": [{"role": "admin", "codename": "reports.launch_missiles", "enabled": True}]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_no_permission_lets_an_excluded_admin_view_the_report(self):
        """The highest permission set still loses to a report exclusion."""
        self.report.involved_staff.add(self.admin)
        self.client.force_authenticate(user=self.admin)

        matrix = self.client.get("/api/role-permissions/")
        self.assertEqual(matrix.status_code, 200)
        detail = self.client.get(f"/api/reports/staff/{self.report.pk}/")
        self.assertIn(detail.status_code, {403, 404})
        attachment_route = f"/api/reports/staff/{self.report.pk}/messages/"
        self.assertIn(self.client.get(attachment_route).status_code, {403, 404})


class RecommendationTests(WorkflowSetup):
    def test_recommendations_exclude_the_people_named_in_the_report(self):
        self.report.involved_staff.add(self.staff_two)
        RolePermission.objects.create(role=Role.PERSONNEL, codename="reports.claim", enabled=True)
        self.client.force_authenticate(user=self.coordinator)
        response = self.client.get(
            f"/api/reports/staff/{self.report.pk}/recommendations/"
        )
        self.assertEqual(response.status_code, 200)
        ids = [row["id"] for row in response.data["recommendations"]]
        self.assertNotIn(self.staff_two.pk, ids)
        self.assertIn(self.staff.pk, ids)

    def test_every_recommendation_explains_itself(self):
        self.client.force_authenticate(user=self.coordinator)
        response = self.client.get(
            f"/api/reports/staff/{self.report.pk}/recommendations/"
        )
        for row in response.data["recommendations"]:
            self.assertTrue(row["reasons"])
            self.assertGreaterEqual(row["score"], 0)
            self.assertLessEqual(row["score"], 100)

    def test_recommending_does_not_assign_anything(self):
        self.client.force_authenticate(user=self.coordinator)
        self.client.get(f"/api/reports/staff/{self.report.pk}/recommendations/")
        self.report.refresh_from_db()
        self.assertIsNone(self.report.assigned_to)
        self.assertEqual(self.report.assignment_history.count(), 0)

    def test_pool_recommendations_respect_exclusions(self):
        self.report.involved_staff.add(self.staff)
        self.client.force_authenticate(user=self.staff)
        response = self.client.get("/api/reports/staff/recommended/")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(
            self.report.pk, [row["report"] for row in response.data["recommendations"]]
        )


class AssignmentStatusSeparationTests(WorkflowSetup):
    def test_release_does_not_reset_investigation_progress(self):
        self.report.assigned_to = self.staff
        self.report.assignment_status = AssignmentStatus.ASSIGNED
        self.report.status = ReportStatus.IN_PROGRESS
        self.report.save(update_fields=["assigned_to", "assignment_status", "status"])

        self.client.force_authenticate(user=self.staff)
        self.client.post(
            f"/api/reports/staff/{self.report.pk}/release/",
            {"reason": "Reassigned internally."},
            format="json",
        )
        self.report.refresh_from_db()
        self.assertEqual(self.report.status, ReportStatus.IN_PROGRESS)
        self.assertIsNone(self.report.assigned_to)
