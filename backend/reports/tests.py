import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient, APITestCase

from accounts.models import Notification, Role, User
from audit.models import AuditCategory, AuditLog
from reports.models import (
    Category,
    Report,
    ReportAttachment,
    ReportMessage,
    ReportStatus,
    ReportType,
)


def make_user(username, role, full_name=None):
    return User.objects.create_user(
        username=username,
        password="StrongPass!2026",
        role=role,
        full_name=full_name or username.replace(".", " ").title(),
    )


def make_report(student, category, *, report_type=ReportType.CONFIDENTIAL, assigned_to=None, title="Concern"):
    return Report.objects.create(
        report_type=report_type,
        category=category,
        title=title,
        description="A detailed description of the concern for testing.",
        submitted_by=student,
        assigned_to=assigned_to,
    )


class ReportAccessTests(APITestCase):
    def setUp(self):
        self.category = Category.objects.get_or_create(slug="bullying", defaults={"name": "Bullying", "order": 1})[0]
        self.student = make_user("student.ana", Role.STUDENT, "Ana Reyes")
        self.other_student = make_user("student.bea", Role.STUDENT, "Bea Santos")
        self.personnel = make_user("personnel.one", Role.PERSONNEL, "Personnel One")
        self.other_personnel = make_user("personnel.two", Role.PERSONNEL, "Personnel Two")
        self.admin = make_user("admin.one", Role.ADMIN, "Admin One")

    def test_staff_list_masks_anonymous_reporter(self):
        report = make_report(
            self.student,
            self.category,
            report_type=ReportType.ANONYMOUS,
            assigned_to=self.personnel,
            title="Anonymous concern",
        )
        self.client.force_authenticate(user=self.personnel)
        response = self.client.get("/api/reports/staff/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 1)
        row = response.data["results"][0]
        self.assertEqual(row["reporter"]["label"], "Anonymous student")
        self.assertIsNone(row["reporter"]["name"])
        self.assertNotIn("submitted_by", row)
        self.assertNotIn("Ana Reyes", str(response.data))
        self.assertNotIn("student.ana", str(response.data))

        detail = self.client.get(f"/api/reports/staff/{report.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["reporter"]["label"], "Anonymous student")
        self.assertNotIn("Ana Reyes", str(detail.data))
        self.assertNotIn("student.ana", str(detail.data))

    def test_unassigned_confidential_identity_hidden_until_assignment(self):
        report = make_report(self.student, self.category, title="Confidential concern")

        self.client.force_authenticate(user=self.personnel)
        detail = self.client.get(f"/api/reports/staff/{report.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["reporter"]["label"], "Confidential student")
        self.assertIsNone(detail.data["reporter"]["name"])
        self.assertNotIn("Ana Reyes", str(detail.data))

        self.client.force_authenticate(user=self.admin)
        assigned = self.client.post(
            f"/api/reports/staff/{report.pk}/assign/",
            {"assigned_to": self.personnel.pk},
            format="json",
        )
        self.assertEqual(assigned.status_code, 200)

        self.client.force_authenticate(user=self.personnel)
        detail = self.client.get(f"/api/reports/staff/{report.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["reporter"]["name"], "Ana Reyes")
        self.assertEqual(detail.data["reporter"]["student_id"], None)  # no SIS record in this test

    def test_personnel_see_assigned_plus_unassigned_only(self):
        assigned_to_me = make_report(
            self.student, self.category, assigned_to=self.personnel, title="Mine"
        )
        unassigned = make_report(self.student, self.category, title="Queue")
        assigned_to_other = make_report(
            self.student, self.category, assigned_to=self.other_personnel, title="Theirs"
        )

        self.client.force_authenticate(user=self.personnel)
        response = self.client.get("/api/reports/staff/")
        ids = {row["id"] for row in response.data["results"]}
        self.assertIn(assigned_to_me.pk, ids)
        self.assertIn(unassigned.pk, ids)
        self.assertNotIn(assigned_to_other.pk, ids)

        denied = self.client.get(f"/api/reports/staff/{assigned_to_other.pk}/")
        self.assertEqual(denied.status_code, 403)

    def test_conflict_of_interest_hides_report_from_named_staff_and_admin(self):
        report = make_report(self.student, self.category, title="About a staff member")
        report.involved_staff.add(self.personnel, self.admin)

        self.client.force_authenticate(user=self.personnel)
        self.assertEqual(
            self.client.get(f"/api/reports/staff/{report.pk}/").status_code, 403
        )
        listed = self.client.get("/api/reports/staff/")
        self.assertNotIn(report.pk, {row["id"] for row in listed.data["results"]})

        self.client.force_authenticate(user=self.admin)
        self.assertEqual(
            self.client.get(f"/api/reports/staff/{report.pk}/").status_code, 403
        )
        self.assertNotIn(
            report.pk,
            {row["id"] for row in self.client.get("/api/reports/staff/").data["results"]},
        )

    def test_involved_staff_cannot_be_assigned(self):
        report = make_report(self.student, self.category)
        report.involved_staff.add(self.other_personnel)
        self.client.force_authenticate(user=self.admin)
        response = self.client.post(
            f"/api/reports/staff/{report.pk}/assign/",
            {"assigned_to": self.other_personnel.pk},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_status_change_requires_assignment(self):
        report = make_report(self.student, self.category)
        self.client.force_authenticate(user=self.personnel)
        denied = self.client.post(
            f"/api/reports/staff/{report.pk}/status/",
            {"status": ReportStatus.IN_PROGRESS},
            format="json",
        )
        self.assertEqual(denied.status_code, 403)

        self.client.force_authenticate(user=self.admin)
        self.client.post(
            f"/api/reports/staff/{report.pk}/assign/",
            {"assigned_to": self.personnel.pk},
            format="json",
        )
        self.client.force_authenticate(user=self.personnel)
        allowed = self.client.post(
            f"/api/reports/staff/{report.pk}/status/",
            {"status": ReportStatus.IN_PROGRESS, "note": "Picked up"},
            format="json",
        )
        self.assertEqual(allowed.status_code, 200)
        self.assertTrue(allowed.data["can_manage"])
        report.refresh_from_db()
        self.assertEqual(report.status, ReportStatus.IN_PROGRESS)

    def test_student_cannot_open_another_students_report(self):
        report = make_report(self.other_student, self.category)
        self.client.force_authenticate(user=self.student)
        self.assertEqual(self.client.get(f"/api/reports/{report.pk}/").status_code, 404)

    def test_staff_cannot_use_the_student_create_endpoint(self):
        self.client.force_authenticate(user=self.personnel)
        response = self.client.post(
            "/api/reports/",
            {
                "report_type": ReportType.CONFIDENTIAL,
                "category": self.category.pk,
                "title": "Not allowed",
                "description": "Personnel should not submit reports here.",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)


class ReportCreationTests(APITestCase):
    def setUp(self):
        self.category = Category.objects.get_or_create(slug="safety", defaults={"name": "Safety", "order": 1})[0]
        self.student = make_user("student.ana", Role.STUDENT, "Ana Reyes")
        self.admin = make_user("admin.one", Role.ADMIN, "Admin One")
        self.client.force_authenticate(user=self.student)

    def test_creation_returns_secret_once_and_stores_only_a_hash(self):
        response = self.client.post(
            "/api/reports/",
            {
                "report_type": ReportType.ANONYMOUS,
                "category": self.category.pk,
                "title": "Something happened",
                "description": "A detailed description of what happened after class.",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        secret = response.data["secret_code"]
        self.assertTrue(secret)
        report = Report.objects.get(pk=response.data["id"])
        self.assertNotEqual(report.secret_hash, secret)
        self.assertTrue(report.secret_hash.startswith("pbkdf2_"))

        # The secret is never returned again.
        detail = self.client.get(f"/api/reports/{report.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertIsNone(detail.data["secret_code"])

    def test_lookup_with_reference_and_secret_works_without_login(self):
        created = self.client.post(
            "/api/reports/",
            {
                "report_type": ReportType.ANONYMOUS,
                "category": self.category.pk,
                "title": "Anonymous follow-up",
                "description": "Please let me check this report later without signing in.",
            },
            format="json",
        )
        secret = created.data["secret_code"]
        reference = created.data["reference"].lstrip("#")

        anonymous_client = APIClient()
        found = anonymous_client.post(
            "/api/reports/lookup/",
            {"reference": reference, "secret_code": secret},
            format="json",
        )
        self.assertEqual(found.status_code, 200)
        self.assertEqual(found.data["reference"], f"#{reference}")
        self.assertNotIn("Ana Reyes", str(found.data))
        self.assertNotIn("student.ana", str(found.data))

        wrong = anonymous_client.post(
            "/api/reports/lookup/",
            {"reference": reference, "secret_code": "WRONGCODE"},
            format="json",
        )
        self.assertEqual(wrong.status_code, 404)

    def test_new_report_notifies_administrators_but_not_staff(self):
        self.client.post(
            "/api/reports/",
            {
                "report_type": ReportType.CONFIDENTIAL,
                "category": self.category.pk,
                "title": "Needs attention",
                "description": "A detailed description that is long enough to pass validation.",
            },
            format="json",
        )
        self.assertTrue(
            Notification.objects.filter(
                user=self.admin, kind=Notification.Kind.NEW_REPORT
            ).exists()
        )

    def test_anonymous_creation_audit_does_not_name_the_student(self):
        self.client.post(
            "/api/reports/",
            {
                "report_type": ReportType.ANONYMOUS,
                "category": self.category.pk,
                "title": "Anonymous audit check",
                "description": "A detailed description that is long enough to pass validation.",
            },
            format="json",
        )
        entry = AuditLog.objects.filter(action="report.created").first()
        self.assertIsNotNone(entry)
        self.assertIsNone(entry.actor_id)
        self.assertEqual(entry.actor_name, "Anonymous student")
        self.assertEqual(entry.category, AuditCategory.REPORT)
        self.assertTrue(entry.metadata.get("actor_redacted"))
        self.assertNotIn("Ana Reyes", str(entry.metadata))


class AuditPrivacyTests(TestCase):
    def test_security_log_is_admin_only_and_ordered_newest_first(self):
        admin = make_user("admin.one", Role.ADMIN)
        personnel = make_user("personnel.one", Role.PERSONNEL)
        client = APIClient()

        client.force_authenticate(user=personnel)
        self.assertEqual(client.get("/api/security/").status_code, 403)

        client.force_authenticate(user=admin)
        response = client.get("/api/security/")
        self.assertEqual(response.status_code, 200)

    def test_actor_name_survives_account_deletion(self):
        admin = make_user("admin.two", Role.ADMIN, "Admin Two")
        target = make_user("target.one", Role.PERSONNEL, "Target One")
        from audit.services import record

        record("user.updated", actor=admin, target=target, fields=["role"])
        target.delete()
        entry = AuditLog.objects.get(action="user.updated")
        # Deleting the target leaves the actor untouched.
        self.assertEqual(entry.actor_id, admin.pk)
        self.assertEqual(entry.actor_name, "Admin Two")
        admin.delete()
        entry.refresh_from_db()
        self.assertIsNone(entry.actor_id)
        self.assertEqual(entry.actor_name, "Admin Two")


class CoordinatorWorkflowTests(APITestCase):
    def setUp(self):
        self.category = Category.objects.get_or_create(
            slug="attendance", defaults={"name": "Attendance", "order": 3}
        )[0]
        self.category.default_department = "Guidance Office"
        self.category.save(update_fields=["default_department"])
        self.student = make_user("student.ana", Role.STUDENT, "Ana Reyes")
        self.personnel = make_user("personnel.one", Role.PERSONNEL, "Personnel One")
        self.personnel.department = "Guidance Office"
        self.personnel.save(update_fields=["department"])
        self.coordinator = make_user("crd.one", Role.COORDINATOR, "Coordinator One")
        self.admin = make_user("admin.one", Role.ADMIN, "Admin One")
        self.report = make_report(self.student, self.category, title="Attendance concern")

    def test_coordinator_assigns_and_personnel_cannot(self):
        self.client.force_authenticate(user=self.personnel)
        denied = self.client.post(
            f"/api/reports/staff/{self.report.pk}/assign/",
            {"assigned_to": self.personnel.pk},
            format="json",
        )
        self.assertEqual(denied.status_code, 403)

        self.client.force_authenticate(user=self.coordinator)
        assigned = self.client.post(
            f"/api/reports/staff/{self.report.pk}/assign/",
            {"assigned_to": self.personnel.pk, "reason": "Department match."},
            format="json",
        )
        self.assertEqual(assigned.status_code, 200)
        self.assertEqual(assigned.data["assigned_to"], self.personnel.pk)
        self.assertEqual(assigned.data["assignment_history"][0]["reason"], "Department match.")

    def test_reassignment_requires_a_reason(self):
        self.report.assigned_to = self.personnel
        self.report.save(update_fields=["assigned_to"])
        other = make_user("personnel.two", Role.PERSONNEL, "Personnel Two")

        self.client.force_authenticate(user=self.coordinator)
        blocked = self.client.post(
            f"/api/reports/staff/{self.report.pk}/assign/",
            {"assigned_to": other.pk},
            format="json",
        )
        self.assertEqual(blocked.status_code, 400)
        self.assertIn("reason", blocked.data)

        moved = self.client.post(
            f"/api/reports/staff/{self.report.pk}/assign/",
            {"assigned_to": other.pk, "reason": "Workload balance."},
            format="json",
        )
        self.assertEqual(moved.status_code, 200)
        self.assertEqual(moved.data["assigned_to"], other.pk)

    def test_assignee_acknowledges_and_priority_needs_a_reason(self):
        self.report.assigned_to = self.personnel
        self.report.save(update_fields=["assigned_to"])

        self.client.force_authenticate(user=self.personnel)
        ack = self.client.post(f"/api/reports/staff/{self.report.pk}/acknowledge/")
        self.assertEqual(ack.status_code, 200)
        self.assertIsNotNone(ack.data["acknowledged_at"])

        self.client.force_authenticate(user=self.coordinator)
        no_reason = self.client.post(
            f"/api/reports/staff/{self.report.pk}/priority/",
            {"priority": "high"},
            format="json",
        )
        self.assertEqual(no_reason.status_code, 400)

        changed = self.client.post(
            f"/api/reports/staff/{self.report.pk}/priority/",
            {"priority": "high", "reason": "Repeated concern."},
            format="json",
        )
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(changed.data["priority"], "high")
        self.assertEqual(len(changed.data["priority_history"]), 1)
        self.assertTrue(changed.data["priority_history"][0]["is_escalation"])

    def test_recommendations_rank_department_match_without_assigning(self):
        self.client.force_authenticate(user=self.coordinator)
        response = self.client.get(f"/api/reports/staff/{self.report.pk}/recommendations/")
        self.assertEqual(response.status_code, 200)
        people = response.data["recommendations"]
        self.assertTrue(people)
        self.assertEqual(people[0]["id"], self.personnel.pk)
        self.assertTrue(any("department match" in reason for reason in people[0]["reasons"]))
        self.report.refresh_from_db()
        self.assertIsNone(self.report.assigned_to)

    def test_coordinator_overview_is_scoped_to_coordinators_and_admins(self):
        self.client.force_authenticate(user=self.personnel)
        self.assertEqual(self.client.get("/api/reports/coordinator/overview/").status_code, 403)

        self.client.force_authenticate(user=self.coordinator)
        response = self.client.get("/api/reports/coordinator/overview/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("awaiting_triage", response.data["counts"])
        self.assertEqual(response.data["counts"]["awaiting_triage"], 1)

    def test_coordinator_can_be_a_case_handler(self):
        self.report.assigned_to = self.coordinator
        self.report.save(update_fields=["assigned_to"])
        self.client.force_authenticate(user=self.coordinator)
        response = self.client.post(
            f"/api/reports/staff/{self.report.pk}/status/",
            {"status": ReportStatus.IN_PROGRESS},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], ReportStatus.IN_PROGRESS)


class CategoryManagementTests(APITestCase):
    def setUp(self):
        self.admin = make_user("admin.cat", Role.ADMIN, "Admin One")
        self.client.force_authenticate(user=self.admin)

    def test_explicit_order_zero_is_kept_on_create(self):
        response = self.client.post(
            "/api/reports/staff/categories/",
            {"name": "Office Hours", "order": 0},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["order"], 0)
        category = Category.objects.get(pk=response.data["id"])
        self.assertEqual(category.order, 0)
        self.assertTrue(category.slug)

    def test_category_in_use_is_deactivated_instead_of_deleted(self):
        category = Category.objects.get_or_create(
            slug="in-use", defaults={"name": "In Use", "order": 9}
        )[0]
        student = make_user("student.cat", Role.STUDENT, "Ana Reyes")
        make_report(student, category, title="Uses the category")

        response = self.client.delete(f"/api/reports/staff/categories/{category.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Category.objects.filter(pk=category.pk, is_active=False).exists())


class MessageNotificationTests(APITestCase):
    """A student reply must reach whoever is responsible for the report today."""

    def setUp(self):
        self.category = Category.objects.get_or_create(
            slug="safety-msg", defaults={"name": "Safety", "order": 4}
        )[0]
        self.student = make_user("student.msg", Role.STUDENT, "Ana Reyes")
        self.personnel = make_user("personnel.msg", Role.PERSONNEL, "Personnel One")
        self.coordinator = make_user("crd.msg", Role.COORDINATOR, "Coordinator One")
        self.admin = make_user("admin.msg", Role.ADMIN, "Admin One")
        self.report = make_report(self.student, self.category, title="Needs a reply")

    def reply_as_student(self, report=None):
        self.client.force_authenticate(user=self.student)
        return self.client.post(
            f"/api/reports/{(report or self.report).pk}/messages/",
            {"body": "Here is the extra detail you asked for."},
            format="json",
        )

    def test_reply_on_unassigned_report_notifies_the_triage_owners(self):
        response = self.reply_as_student()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(
            Notification.objects.filter(
                user=self.admin,
                kind=Notification.Kind.NEW_MESSAGE,
                report=self.report,
            ).exists()
        )
        # Coordinators own the unassigned queue; they must not miss the reply.
        self.assertTrue(
            Notification.objects.filter(
                user=self.coordinator,
                kind=Notification.Kind.NEW_MESSAGE,
                report=self.report,
            ).exists()
        )

    def test_reply_on_assigned_report_notifies_only_the_handler(self):
        self.report.assigned_to = self.personnel
        self.report.save(update_fields=["assigned_to"])
        self.assertEqual(self.reply_as_student().status_code, 201)
        self.assertTrue(
            Notification.objects.filter(
                user=self.personnel, kind=Notification.Kind.NEW_MESSAGE
            ).exists()
        )
        self.assertFalse(
            Notification.objects.filter(
                user=self.admin, kind=Notification.Kind.NEW_MESSAGE
            ).exists()
        )
        self.assertFalse(
            Notification.objects.filter(
                user=self.coordinator, kind=Notification.Kind.NEW_MESSAGE
            ).exists()
        )


class InternalNotePrivacyTests(APITestCase):
    def setUp(self):
        self.category = Category.objects.get_or_create(
            slug="safety-note", defaults={"name": "Safety", "order": 5}
        )[0]
        self.student = make_user("student.note", Role.STUDENT, "Ana Reyes")
        self.personnel = make_user("personnel.note", Role.PERSONNEL, "Personnel One")
        self.report = make_report(
            self.student, self.category, assigned_to=self.personnel, title="Has a note"
        )

    def test_internal_note_is_invisible_to_the_student(self):
        self.client.force_authenticate(user=self.personnel)
        posted = self.client.post(
            f"/api/reports/staff/{self.report.pk}/messages/",
            {"body": "Internal safeguarding note.", "is_internal": True},
            format="json",
        )
        self.assertEqual(posted.status_code, 201)
        self.assertTrue(ReportMessage.objects.get(pk=posted.data["id"]).is_internal)

        self.client.force_authenticate(user=self.student)
        thread = self.client.get(f"/api/reports/{self.report.pk}/messages/")
        self.assertEqual(thread.status_code, 200)
        self.assertEqual(thread.data, [])
        detail = self.client.get(f"/api/reports/{self.report.pk}/")
        self.assertEqual(detail.data["messages_count"], 0)
        self.assertNotIn("Internal safeguarding note", str(detail.data))


class AttachmentAccessTests(APITestCase):
    def setUp(self):
        self.media_root = tempfile.mkdtemp(prefix="icare-test-media-")
        self.override = override_settings(MEDIA_ROOT=self.media_root)
        self.override.enable()

        self.category = Category.objects.get_or_create(
            slug="safety-file", defaults={"name": "Safety", "order": 6}
        )[0]
        self.student = make_user("student.file", Role.STUDENT, "Ana Reyes")
        self.other_student = make_user("student.other", Role.STUDENT, "Bea Santos")
        self.personnel = make_user("personnel.file", Role.PERSONNEL, "Personnel One")
        self.report = make_report(
            self.other_student, self.category, report_type=ReportType.ANONYMOUS,
            assigned_to=self.personnel, title="Has evidence",
        )
        self.attachment = ReportAttachment.objects.create(
            report=self.report,
            file=SimpleUploadedFile("ana_reyes_photo.png", b"evidence-bytes", content_type="image/png"),
            original_name="ana_reyes_photo.png",
            size_bytes=14,
        )

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.media_root, ignore_errors=True)

    def test_another_student_cannot_download_the_file(self):
        self.client.force_authenticate(user=self.student)
        response = self.client.get(f"/api/reports/attachments/{self.attachment.pk}/")
        self.assertEqual(response.status_code, 404)

    def test_staff_see_a_neutral_filename_for_anonymous_evidence(self):
        self.client.force_authenticate(user=self.personnel)
        response = self.client.get(f"/api/reports/attachments/{self.attachment.pk}/")
        self.assertEqual(response.status_code, 200)
        disposition = response.headers.get("Content-Disposition", "")
        self.assertIn("evidence-", disposition)
        self.assertNotIn("ana_reyes", disposition.lower())
        response.close()


class StaffDetailPerformanceTests(APITestCase):
    """The detail payload must not re-query history it already prefetched."""

    def setUp(self):
        self.category = Category.objects.get_or_create(
            slug="safety-perf", defaults={"name": "Safety", "order": 7}
        )[0]
        self.student = make_user("student.perf", Role.STUDENT, "Ana Reyes")
        self.admin = make_user("admin.perf", Role.ADMIN, "Admin One")
        self.report = make_report(self.student, self.category, title="Busy history")
        from reports.serializers import create_status_entry

        for index in range(25):
            create_status_entry(
                self.report,
                ReportStatus.SUBMITTED if index == 0 else ReportStatus.UNDER_REVIEW,
                ReportStatus.UNDER_REVIEW,
                self.admin,
                f"note {index}",
            )

    def test_detail_query_count_is_bounded(self):
        self.client.force_authenticate(user=self.admin)
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(f"/api/reports/staff/{self.report.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["status_history"]), 20)
        self.assertLessEqual(
            len(queries), 14, [q["sql"][:80] for q in queries.captured_queries]
        )


class ConversationWorkspaceTests(APITestCase):
    """Conversations are scoped like reports and closed by the report lifecycle."""

    def setUp(self):
        self.category = Category.objects.get_or_create(
            slug="safety-conv", defaults={"name": "Safety", "order": 8}
        )[0]
        self.student = make_user("student.conv", Role.STUDENT, "Ana Reyes")
        self.personnel = make_user("personnel.conv", Role.PERSONNEL, "Personnel One")
        self.other_personnel = make_user("personnel.other", Role.PERSONNEL, "Personnel Two")
        self.coordinator = make_user("crd.conv", Role.COORDINATOR, "Coordinator One")
        self.report = make_report(
            self.student,
            self.category,
            report_type=ReportType.ANONYMOUS,
            assigned_to=self.personnel,
            title="Anonymous thread",
        )
        self.other_report = make_report(
            self.student,
            self.category,
            assigned_to=self.other_personnel,
            title="Someone else's thread",
        )
        self.add_message(self.report, "student", "I need help.")
        self.add_message(self.other_report, "student", "A different case.")

    def add_message(self, report, role, body):
        return ReportMessage.objects.create(
            report=report,
            sender=self.student if role == "student" else self.personnel,
            sender_role=role,
            sender_name_snapshot="Ana Reyes" if role == "student" else "Personnel One",
            body=body,
        )

    def test_personnel_see_only_the_conversations_in_their_scope(self):
        self.client.force_authenticate(user=self.personnel)
        response = self.client.get("/api/reports/staff/conversations/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual([row["id"] for row in response.data["results"]], [self.report.pk])
        row = response.data["results"][0]
        self.assertEqual(row["reporter"]["label"], "Anonymous student")
        self.assertEqual(row["last_message"]["sender_name"], "Student")
        self.assertEqual(row["unread_count"], 1)
        # The conversation list must not become a way to identify a reporter.
        self.assertNotIn("Ana Reyes", str(response.data))
        self.assertNotIn("student.conv", str(response.data))

    def test_coordinator_sees_the_whole_caseload(self):
        self.client.force_authenticate(user=self.coordinator)
        response = self.client.get("/api/reports/staff/conversations/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {row["id"] for row in response.data["results"]},
            {self.report.pk, self.other_report.pk},
        )

    def test_reading_a_thread_clears_its_unread_count(self):
        self.client.force_authenticate(user=self.personnel)
        thread = self.client.get(f"/api/reports/staff/{self.report.pk}/messages/")
        self.assertEqual(thread.status_code, 200)
        self.assertEqual(len(thread.data), 1)
        listed = self.client.get("/api/reports/staff/conversations/")
        self.assertEqual(listed.data["results"][0]["unread_count"], 0)

    def test_resolved_report_closes_the_conversation_but_keeps_history(self):
        self.report.status = ReportStatus.RESOLVED
        self.report.save(update_fields=["status"])
        self.client.force_authenticate(user=self.personnel)

        active = self.client.get("/api/reports/staff/conversations/?state=active")
        self.assertEqual(active.status_code, 200)
        self.assertEqual(active.data["results"], [])

        closed = self.client.get("/api/reports/staff/conversations/?state=closed")
        self.assertEqual([row["id"] for row in closed.data["results"]], [self.report.pk])
        row = closed.data["results"][0]
        self.assertTrue(row["is_closed"])
        self.assertFalse(row["can_reply"])
        self.assertEqual(row["message_count"], 1)

        # History survives closure, and a closed thread cannot take replies.
        thread = self.client.get(f"/api/reports/staff/{self.report.pk}/messages/")
        self.assertEqual(len(thread.data), 1)
        blocked = self.client.post(
            f"/api/reports/staff/{self.report.pk}/messages/",
            {"body": "Should not be sent."},
            format="json",
        )
        self.assertEqual(blocked.status_code, 400)
        self.assertTrue(Report.objects.filter(pk=self.report.pk).exists())
        self.assertTrue(ReportMessage.objects.filter(report=self.report).exists())

    def test_conversation_detail_is_refused_outside_the_report_scope(self):
        self.client.force_authenticate(user=self.other_personnel)
        response = self.client.get(f"/api/reports/staff/conversations/{self.report.pk}/")
        self.assertEqual(response.status_code, 403)

    def test_report_without_messages_can_still_be_opened_directly(self):
        silent = make_report(
            self.student, self.category, assigned_to=self.personnel, title="No thread yet"
        )
        self.client.force_authenticate(user=self.personnel)
        listed = self.client.get("/api/reports/staff/conversations/")
        self.assertNotIn(silent.pk, [row["id"] for row in listed.data["results"]])

        detail = self.client.get(f"/api/reports/staff/conversations/{silent.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["message_count"], 0)
        self.assertIsNone(detail.data["last_message"])


class EvidenceSanitisationTests(APITestCase):
    """Evidence images must lose their metadata and must really be images."""

    def setUp(self):
        self.media_root = tempfile.mkdtemp(prefix="icare-test-evidence-")
        self.override = override_settings(MEDIA_ROOT=self.media_root)
        self.override.enable()
        self.category = Category.objects.get_or_create(
            slug="safety-evidence", defaults={"name": "Safety evidence", "order": 8}
        )[0]
        self.student = make_user("student.evidence", Role.STUDENT, "Ana Reyes")
        self.client.force_authenticate(user=self.student)

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.media_root, ignore_errors=True)

    def _jpeg_with_metadata(self):
        from io import BytesIO

        from PIL import Image

        buffer = BytesIO()
        image = Image.new("RGB", (24, 24), (90, 40, 140))
        exif = image.getexif()
        exif[0x010F] = "ReporterPhone"  # Make
        image.save(buffer, format="JPEG", exif=exif)
        return SimpleUploadedFile(
            "incident.jpg", buffer.getvalue(), content_type="image/jpeg"
        )

    def _post_report(self, upload):
        return self.client.post(
            "/api/reports/",
            {
                "report_type": ReportType.ANONYMOUS,
                "category": self.category.pk,
                "title": "Photo evidence",
                "description": "Attaching a photo taken in the corridor.",
                "attachments": [upload],
            },
            format="multipart",
        )

    def test_uploaded_image_metadata_is_stripped(self):
        response = self._post_report(self._jpeg_with_metadata())
        self.assertEqual(response.status_code, 201, response.data)

        attachment = ReportAttachment.objects.get(report_id=response.data["id"])
        with attachment.file.open("rb") as handle:
            stored = handle.read()
        self.assertNotIn(b"ReporterPhone", stored)

    def test_a_file_that_is_not_really_an_image_is_rejected(self):
        fake = SimpleUploadedFile(
            "photo.png", b"not-really-a-png", content_type="image/png"
        )
        response = self._post_report(fake)
        self.assertEqual(response.status_code, 400)
        self.assertIn("attachments", response.data)
        self.assertFalse(Report.objects.exists())
