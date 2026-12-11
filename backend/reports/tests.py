"""Report access, anonymity and the reporter's own view.

The rules these tests pin down:

* an anonymous reporter is never named in a staff payload, a filename, a
  notification or an audit entry;
* a report is readable only by the offices routed to it;
* a confidential reporter is named to the office responsible for the case and
  not to a merely coordinating one;
* the reporter sees their own report and nobody else's.
"""

import io
import shutil
import tempfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APITestCase

from accounts.models import Notification, Role, User
from audit.models import AuditLog
from reports.coordination import setup_involvements
from reports.catalog import routing_for
from reports.models import (
    Category,
    Report,
    ReportDepartment,
    ReportMessage,
    ReportStatus,
    ReportType,
    SenderRole,
)


def make_user(username, role, department="", full_name=None):
    return User.objects.create_user(
        username=username,
        password="StrongPass!2026",
        role=role,
        department=department,
        full_name=full_name or username.replace(".", " ").title(),
    )


def make_report(student, categories, *, report_type=ReportType.CONFIDENTIAL, status=ReportStatus.SUBMITTED, staff_involved=False, title="Concern"):
    if not isinstance(categories, (list, tuple)):
        categories = [categories]
    owning, involved = routing_for([c.slug for c in categories], staff_involved)
    report = Report.objects.create(
        report_type=report_type,
        title=title,
        description="A detailed description of the concern for testing.",
        submitted_by=student,
        owning_department=owning,
        staff_involved=staff_involved,
        status=status,
    )
    report.categories.set(categories)
    setup_involvements(report, owning, involved)
    return report


class ReportAccessTests(APITestCase):
    def setUp(self):
        self.bullying = Category.objects.get(slug="bullying")
        self.academic = Category.objects.get(slug="academic-concerns")
        self.student = make_user("2023-00101", Role.STUDENT, full_name="Ana Reyes")
        self.other_student = make_user("2023-00102", Role.STUDENT, full_name="Bea Santos")
        self.guidance = make_user("STF-2026-0001", Role.PERSONNEL, "GUIDANCE", "Guidance One")
        self.registrar = make_user("STF-2026-0003", Role.PERSONNEL, "REGISTRAR", "Registrar One")
        self.osas = make_user("STF-2026-0004", Role.PERSONNEL, "OSAS", "OSAS One")
        self.admin = make_user("ADM-2026-001", Role.ADMIN, "DEANS", "Admin One")

    def test_staff_list_masks_anonymous_reporter(self):
        report = make_report(
            self.student, self.bullying, report_type=ReportType.ANONYMOUS,
            title="Anonymous concern",
        )
        self.client.force_authenticate(user=self.guidance)

        response = self.client.get("/api/reports/staff/")
        self.assertEqual(response.status_code, 200)
        row = next(item for item in response.data["results"] if item["id"] == report.pk)
        self.assertEqual(row["reporter"]["label"], "Anonymous student")
        self.assertIsNone(row["reporter"]["name"])
        self.assertNotIn("submitted_by", row)
        self.assertNotIn("Ana Reyes", str(response.data))
        self.assertNotIn("2023-00101", str(response.data))

        detail = self.client.get(f"/api/reports/staff/{report.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["reporter"]["label"], "Anonymous student")
        self.assertNotIn("Ana Reyes", str(detail.data))
        self.assertNotIn("2023-00101", str(detail.data))

    def test_anonymous_report_cannot_be_linked_to_the_student_through_messages(self):
        report = make_report(
            self.student, self.bullying, report_type=ReportType.ANONYMOUS
        )
        ReportMessage.objects.create(
            report=report,
            sender=self.student,
            sender_role=SenderRole.STUDENT,
            sender_name_snapshot="Ana Reyes",
            body="Hello, an update please.",
        )
        self.client.force_authenticate(user=self.guidance)
        messages = self.client.get(f"/api/reports/staff/{report.pk}/messages/")
        self.assertEqual(messages.status_code, 200)
        self.assertEqual(messages.data[0]["sender_name"], "Student")
        self.assertNotIn("Ana Reyes", str(messages.data))

    def test_report_is_only_visible_to_routed_offices(self):
        report = make_report(self.student, self.academic)

        self.client.force_authenticate(user=self.registrar)
        self.assertEqual(
            self.client.get(f"/api/reports/staff/{report.pk}/").status_code, 200
        )

        # Bullying reports do not concern the Registrar.
        self.client.force_authenticate(user=self.registrar)
        other = make_report(self.student, self.bullying)
        self.assertEqual(
            self.client.get(f"/api/reports/staff/{other.pk}/").status_code, 403
        )
        listed = self.client.get("/api/reports/staff/")
        ids = {row["id"] for row in listed.data["results"]}
        self.assertNotIn(other.pk, ids)

    def test_administrator_sees_every_report(self):
        report = make_report(self.student, self.bullying)
        self.client.force_authenticate(user=self.admin)
        self.assertEqual(
            self.client.get(f"/api/reports/staff/{report.pk}/").status_code, 200
        )

    def test_confidential_identity_is_for_the_owning_office_only(self):
        report = make_report(self.student, self.bullying, title="Confidential concern")

        # Guidance owns bullying; OSAS coordinates from the start.
        self.client.force_authenticate(user=self.guidance)
        owner_view = self.client.get(f"/api/reports/staff/{report.pk}/")
        self.assertEqual(owner_view.data["reporter"]["name"], "Ana Reyes")

        self.client.force_authenticate(user=self.osas)
        coordinating_view = self.client.get(f"/api/reports/staff/{report.pk}/")
        self.assertEqual(coordinating_view.status_code, 200)
        self.assertEqual(coordinating_view.data["reporter"]["label"], "Confidential student")
        self.assertIsNone(coordinating_view.data["reporter"]["name"])
        self.assertNotIn("Ana Reyes", str(coordinating_view.data))

    def test_student_cannot_open_another_students_report(self):
        report = make_report(self.other_student, self.bullying)
        self.client.force_authenticate(user=self.student)
        self.assertEqual(
            self.client.get(f"/api/reports/{report.pk}/").status_code, 404
        )

    def test_staff_cannot_use_the_student_create_endpoint(self):
        self.client.force_authenticate(user=self.guidance)
        response = self.client.post(
            "/api/reports/",
            {
                "report_type": "anonymous",
                "categories": [self.bullying.pk],
                "title": "A staff attempt",
                "description": "Staff accounts must not submit as students.",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Report.objects.count(), 0)


class ReportCreationTests(APITestCase):
    def setUp(self):
        self.bullying = Category.objects.get(slug="bullying")
        self.personnel = make_user("STF-2026-0001", Role.PERSONNEL, "GUIDANCE", "Guidance One")
        self.registrar = make_user("STF-2026-0003", Role.PERSONNEL, "REGISTRAR", "Registrar One")
        self.admin = make_user("ADM-2026-001", Role.ADMIN, "DEANS", "Admin One")
        self.student = make_user("2023-00101", Role.STUDENT, full_name="Ana Reyes")
        self.client.force_authenticate(user=self.student)

    def submit(self, **overrides):
        payload = {
            "report_type": "anonymous",
            "categories": [self.bullying.pk],
            "title": "Bullying in my section",
            "description": "Several students are being harassed every lunch break.",
        }
        payload.update(overrides)
        return self.client.post("/api/reports/", payload, format="json")

    def test_creation_routes_by_tag_and_returns_a_reference(self):
        response = self.submit()
        self.assertEqual(response.status_code, 201, response.data)
        report = Report.objects.get()
        self.assertEqual(report.report_number, response.data["report_number"])
        self.assertEqual(report.owning_department, "GUIDANCE")
        self.assertEqual(
            set(report.active_department_codes()), {"GUIDANCE", "OSAS"}
        )
        self.assertFalse(report.staff_involved)
        self.assertNotIn("secret", response.data)

    def test_multiple_tags_union_their_offices(self):
        academic = Category.objects.get(slug="academic-concerns")
        response = self.submit(categories=[self.bullying.pk, academic.pk])
        self.assertEqual(response.status_code, 201)
        report = Report.objects.get()
        # The first selected tag owns the case; the other offices coordinate.
        self.assertEqual(report.owning_department, "GUIDANCE")
        self.assertEqual(
            set(report.active_department_codes()),
            {"GUIDANCE", "OSAS", "REGISTRAR", "DEANS"},
        )

    def test_staff_involved_routes_to_the_deans_office(self):
        response = self.submit(staff_involved=True)
        self.assertEqual(response.status_code, 201)
        report = Report.objects.get()
        self.assertTrue(report.staff_involved)
        self.assertEqual(report.owning_department, "DEANS")
        # A Dean's Office case goes to the Dean's Office alone.
        self.assertEqual(report.active_department_codes(), ["DEANS"])

    def test_only_routed_offices_are_notified(self):
        self.submit()
        recipients = set(
            Notification.objects.filter(kind=Notification.Kind.NEW_REPORT).values_list(
                "user_id", flat=True
            )
        )
        self.assertIn(self.personnel.pk, recipients)
        self.assertNotIn(self.registrar.pk, recipients)
        self.assertIn(self.admin.pk, recipients)

    def test_anonymous_creation_audit_does_not_name_the_student(self):
        self.submit()
        entry = AuditLog.objects.get(action="report.created")
        self.assertIsNone(entry.actor_id)
        self.assertEqual(entry.actor_name, "Anonymous student")
        self.assertTrue(entry.metadata.get("actor_redacted"))

    def test_a_tag_is_required(self):
        response = self.submit(categories=[])
        self.assertEqual(response.status_code, 400)


class StaffDetailAndStatusTests(APITestCase):
    def setUp(self):
        self.bullying = Category.objects.get(slug="bullying")
        self.student = make_user("2023-00101", Role.STUDENT, full_name="Ana Reyes")
        self.guidance = make_user("STF-2026-0001", Role.PERSONNEL, "GUIDANCE", "Guidance One")
        self.osas = make_user("STF-2026-0004", Role.PERSONNEL, "OSAS", "OSAS One")
        self.report = make_report(self.student, self.bullying)
        self.client.force_authenticate(user=self.guidance)

    def test_owning_office_changes_status_and_the_reporter_is_told(self):
        response = self.client.post(
            f"/api/reports/staff/{self.report.pk}/status/",
            {"status": "under_review", "note": "Reviewed by Guidance"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.report.refresh_from_db()
        self.assertEqual(self.report.status, ReportStatus.UNDER_REVIEW)
        self.assertTrue(
            Notification.objects.filter(
                user=self.student, kind=Notification.Kind.REPORT_UPDATE
            ).exists()
        )

    def test_coordinating_office_cannot_change_status(self):
        self.client.force_authenticate(user=self.osas)
        response = self.client.post(
            f"/api/reports/staff/{self.report.pk}/status/",
            {"status": "resolved"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.report.refresh_from_db()
        self.assertEqual(self.report.status, ReportStatus.SUBMITTED)

    def test_department_without_involvement_cannot_reply(self):
        registrar = make_user("STF-2026-0003", Role.PERSONNEL, "REGISTRAR", "Registrar One")
        self.client.force_authenticate(user=registrar)
        response = self.client.post(
            f"/api/reports/staff/{self.report.pk}/messages/",
            {"body": "Not my office."},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_coordinating_office_can_reply(self):
        self.client.force_authenticate(user=self.osas)
        response = self.client.post(
            f"/api/reports/staff/{self.report.pk}/messages/",
            {"body": "OSAS has the incident report."},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        message = ReportMessage.objects.get(body="OSAS has the incident report.")
        self.assertEqual(message.sender_department, "OSAS")


class InternalNotePrivacyTests(APITestCase):
    def setUp(self):
        self.bullying = Category.objects.get(slug="bullying")
        self.student = make_user("2023-00101", Role.STUDENT, full_name="Ana Reyes")
        self.guidance = make_user("STF-2026-0001", Role.PERSONNEL, "GUIDANCE", "Guidance One")
        self.report = make_report(self.student, self.bullying)

    def test_internal_note_is_invisible_to_the_student(self):
        self.client.force_authenticate(user=self.guidance)
        created = self.client.post(
            f"/api/reports/staff/{self.report.pk}/messages/",
            {"body": "Internal: speak to the adviser first.", "is_internal": True},
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)

        self.client.force_authenticate(user=self.student)
        thread = self.client.get(f"/api/reports/{self.report.pk}/messages/")
        self.assertEqual(thread.status_code, 200)
        self.assertEqual(thread.data, [])
        self.assertEqual(
            self.client.get(f"/api/reports/{self.report.pk}/").data["messages_count"], 0
        )


class ConversationWorkspaceTests(APITestCase):
    def setUp(self):
        self.bullying = Category.objects.get(slug="bullying")
        self.academic = Category.objects.get(slug="academic-concerns")
        self.student = make_user("2023-00101", Role.STUDENT, full_name="Ana Reyes")
        self.guidance = make_user("STF-2026-0001", Role.PERSONNEL, "GUIDANCE", "Guidance One")
        self.registrar = make_user("STF-2026-0003", Role.PERSONNEL, "REGISTRAR", "Registrar One")
        self.admin = make_user("ADM-2026-001", Role.ADMIN, "DEANS", "Admin One")
        self.mine = make_report(self.student, self.bullying, title="Bullying case")
        self.theirs = make_report(self.student, self.academic, title="Academic case")
        for report in (self.mine, self.theirs):
            ReportMessage.objects.create(
                report=report, sender=self.student, sender_role=SenderRole.STUDENT,
                sender_name_snapshot="Ana Reyes", body="Please look into this.",
            )

    def test_personnel_see_only_their_own_office_conversations(self):
        self.client.force_authenticate(user=self.guidance)
        response = self.client.get("/api/reports/staff/conversations/")
        ids = {row["id"] for row in response.data["results"]}
        self.assertEqual(ids, {self.mine.pk})

    def test_administrator_sees_the_whole_caseload(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.get("/api/reports/staff/conversations/")
        ids = {row["id"] for row in response.data["results"]}
        self.assertEqual(ids, {self.mine.pk, self.theirs.pk})

    def test_reading_a_thread_clears_its_unread_count(self):
        self.client.force_authenticate(user=self.guidance)
        before = self.client.get("/api/reports/staff/conversations/")
        self.assertEqual(before.data["results"][0]["unread_count"], 1)
        self.client.get(f"/api/reports/staff/{self.mine.pk}/messages/")
        after = self.client.get("/api/reports/staff/conversations/")
        self.assertEqual(after.data["results"][0]["unread_count"], 0)


class AttachmentAccessTests(APITestCase):
    def setUp(self):
        self.bullying = Category.objects.get(slug="bullying")
        self.student = make_user("2023-00101", Role.STUDENT, full_name="Ana Reyes")
        self.other_student = make_user("2023-00102", Role.STUDENT, full_name="Bea Santos")
        self.guidance = make_user("STF-2026-0001", Role.PERSONNEL, "GUIDANCE", "Guidance One")

    def test_anonymous_evidence_has_a_neutral_filename(self):
        report = make_report(self.student, self.bullying, report_type=ReportType.ANONYMOUS)
        attachment = self._attachment(report, "ana_reyes_photo.jpg")
        self.client.force_authenticate(user=self.guidance)
        response = self.client.get(f"/api/reports/attachments/{attachment.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("ana_reyes", response["Content-Disposition"].lower())

    def test_another_student_cannot_download_the_file(self):
        report = make_report(self.student, self.bullying)
        attachment = self._attachment(report, "evidence.jpg")
        self.client.force_authenticate(user=self.other_student)
        self.assertEqual(
            self.client.get(f"/api/reports/attachments/{attachment.pk}/").status_code, 404
        )

    def test_an_image_can_be_served_inline_for_preview(self):
        report = make_report(self.student, self.bullying)
        attachment = self._attachment(report, "evidence.png")
        self.client.force_authenticate(user=self.guidance)
        response = self.client.get(
            f"/api/reports/attachments/{attachment.pk}/?inline=1"
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["Content-Disposition"].startswith("inline"))
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response["Content-Security-Policy"], "sandbox")

    def test_without_the_flag_the_file_is_still_a_download(self):
        report = make_report(self.student, self.bullying)
        attachment = self._attachment(report, "evidence.png")
        self.client.force_authenticate(user=self.guidance)
        response = self.client.get(f"/api/reports/attachments/{attachment.pk}/")
        self.assertTrue(response["Content-Disposition"].startswith("attachment"))

    def test_a_document_is_never_served_inline(self):
        report = make_report(self.student, self.bullying)
        attachment = self._attachment(report, "notes.docx", kind="document")
        self.client.force_authenticate(user=self.guidance)
        response = self.client.get(
            f"/api/reports/attachments/{attachment.pk}/?inline=1"
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["Content-Disposition"].startswith("attachment"))

    def test_inline_preview_still_checks_the_report_scope(self):
        report = make_report(self.student, self.bullying)
        attachment = self._attachment(report, "evidence.png")
        self.client.force_authenticate(user=self.other_student)
        self.assertEqual(
            self.client.get(
                f"/api/reports/attachments/{attachment.pk}/?inline=1"
            ).status_code,
            404,
        )

    @staticmethod
    def _attachment(report, name, kind="image"):
        from django.core.files.base import ContentFile
        from reports.models import ReportAttachment

        return ReportAttachment.objects.create(
            report=report,
            kind=kind,
            original_name=name,
            file=ContentFile(b"\x89PNG\r\n\x1a\n", name=name),
            size_bytes=8,
        )


class EvidenceSanitisationTests(APITestCase):
    """Uploaded images lose the metadata that could identify a reporter."""

    def setUp(self):
        self.bullying = Category.objects.get(slug="bullying")
        self.student = make_user("2023-00101", Role.STUDENT, full_name="Ana Reyes")
        self.media_root = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media_root)
        self.override.enable()
        self.client.force_authenticate(user=self.student)

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.media_root, ignore_errors=True)

    def _image(self):
        buffer = io.BytesIO()
        Image.new("RGB", (12, 12), "purple").save(buffer, format="JPEG", comment=b"GPS 14.5,120.9")
        buffer.seek(0)
        return SimpleUploadedFile("evidence.jpg", buffer.read(), content_type="image/jpeg")

    def test_uploaded_image_metadata_is_stripped(self):
        response = self.client.post(
            "/api/reports/",
            {
                "report_type": "anonymous",
                "categories": [self.bullying.pk],
                "title": "Photo evidence",
                "description": "A picture of the incident for the office.",
                "attachments": [self._image()],
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, 201, response.data)
        attachment = Report.objects.get().attachments.first()
        with Image.open(attachment.file.path) as stored:
            self.assertFalse(stored.info.get("comment"))

    def test_a_file_that_is_not_really_an_image_is_rejected(self):
        fake = SimpleUploadedFile("fake.png", b"not an image at all", content_type="image/png")
        response = self.client.post(
            "/api/reports/",
            {
                "report_type": "anonymous",
                "categories": [self.bullying.pk],
                "title": "Fake evidence",
                "description": "This upload is not a valid image file.",
                "attachments": [fake],
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Report.objects.count(), 0)


class CategoryCatalogTests(APITestCase):
    def test_every_tag_states_which_offices_it_reaches(self):
        self.client.force_authenticate(
            user=make_user("2023-00101", Role.STUDENT, full_name="Ana Reyes")
        )
        response = self.client.get("/api/reports/categories/")
        self.assertEqual(response.status_code, 200)
        by_slug = {row["slug"]: row for row in response.data}
        self.assertEqual(by_slug["bullying"]["departments"][0], "GUIDANCE")
        self.assertEqual(
            by_slug["harassment"]["department_names"][0],
            "Gender and Development (GAD) Office",
        )
        self.assertTrue(all(row["departments"] for row in response.data))


class DashboardFilterTests(APITestCase):
    """The dashboard cards must open exactly the reports they counted."""

    def setUp(self):
        self.bullying = Category.objects.get(slug="bullying")
        self.student = make_user("2023-00101", Role.STUDENT, full_name="Ana Reyes")
        self.guidance = make_user("STF-2026-0001", Role.PERSONNEL, "GUIDANCE", "Guidance One")

    def _staff_list(self, query):
        self.client.force_authenticate(user=self.guidance)
        response = self.client.get(f"/api/reports/staff/?{query}")
        self.assertEqual(response.status_code, 200)
        return {row["id"] for row in response.data["results"]}

    def test_awaiting_reply_matches_unread_student_message(self):
        waiting = make_report(self.student, self.bullying)
        answered = make_report(self.student, self.bullying)
        ReportMessage.objects.create(
            report=waiting,
            sender=self.student,
            sender_role=SenderRole.STUDENT,
            body="Any update?",
        )
        ReportMessage.objects.create(
            report=answered,
            sender=self.student,
            sender_role=SenderRole.STUDENT,
            body="Thanks, that helps.",
            read_by_staff_at=timezone.now(),
        )

        ids = self._staff_list("awaiting_reply=true")
        self.assertIn(waiting.pk, ids)
        self.assertNotIn(answered.pk, ids)

    def test_overdue_response_only_includes_open_submitted_past_target(self):
        stale = make_report(self.student, self.bullying)
        fresh = make_report(self.student, self.bullying)
        resolved = make_report(self.student, self.bullying, status=ReportStatus.RESOLVED)
        old = timezone.now() - timedelta(hours=48)
        Report.objects.filter(pk=stale.pk).update(created_at=old)
        Report.objects.filter(pk=resolved.pk).update(created_at=old)

        ids = self._staff_list("overdue=response")
        self.assertIn(stale.pk, ids)
        self.assertNotIn(fresh.pk, ids)
        self.assertNotIn(resolved.pk, ids)

    def test_followup_overdue_uses_last_activity(self):
        quiet = make_report(self.student, self.bullying)
        active = make_report(self.student, self.bullying)
        old = timezone.now() - timedelta(hours=100)
        Report.objects.filter(pk=quiet.pk).update(last_activity_at=old)
        Report.objects.filter(pk=active.pk).update(last_activity_at=timezone.now())

        ids = self._staff_list("overdue=followup")
        self.assertIn(quiet.pk, ids)
        self.assertNotIn(active.pk, ids)


class StatsTagTests(APITestCase):
    """Every active tag is reported, including one with no reports yet."""

    def test_by_category_lists_all_active_tags_and_zero_counts(self):
        admin = make_user("ADM.TAGS", Role.ADMIN, "DEANS")
        self.client.force_authenticate(admin)
        body = self.client.get("/api/reports/stats/").json()
        active = set(Category.objects.filter(is_active=True).values_list("name", flat=True))
        listed = {row["name"]: row["count"] for row in body["by_category"]}
        self.assertEqual(set(listed), active)
        self.assertTrue(any(count == 0 for count in listed.values()))
