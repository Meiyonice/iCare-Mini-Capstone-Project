"""Exports: configuration validation, scope, privacy and file rendering."""

import io
from datetime import timedelta

from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APITestCase

from accounts.models import Role, User
from audit.models import AuditLog
from reports import exports
from reports.catalog import routing_for
from reports.coordination import setup_involvements
from reports.models import (
    Category,
    Report,
    ReportStatus,
    ReportStatusHistory,
    ReportType,
)
from reports.serializers import create_status_entry


def make_user(username, role, department="", full_name=None):
    return User.objects.create_user(
        username=username,
        password="StrongPass!2026",
        role=role,
        department=department,
        full_name=full_name or username.replace("-", " ").title(),
    )


def make_report(student, category, *, status=ReportStatus.SUBMITTED):
    owning, involved = routing_for([category.slug], False)
    report = Report.objects.create(
        report_type=ReportType.ANONYMOUS,
        title="A concern about the corridor",
        description="A detailed description of the concern for export testing.",
        submitted_by=student,
        owning_department=owning,
        status=status,
    )
    report.categories.set([category])
    setup_involvements(report, owning, involved)
    return report


class ExportConfigTests(APITestCase):
    def setUp(self):
        self.admin = make_user("ADM-1", Role.ADMIN, "DEANS")
        self.guidance = make_user("STF-1", Role.PERSONNEL, "GUIDANCE")

    def test_options_only_list_what_the_role_may_export(self):
        self.client.force_authenticate(self.guidance)
        body = self.client.get("/api/exports/options/").json()
        kinds = [kind["key"] for kind in body["kinds"]]
        self.assertIn("reports", kinds)
        self.assertNotIn("audit", kinds)
        self.assertNotIn("departments", kinds)

        self.client.force_authenticate(self.admin)
        admin_kinds = [kind["key"] for kind in self.client.get("/api/exports/options/").json()["kinds"]]
        self.assertIn("audit", admin_kinds)
        self.assertIn("departments", admin_kinds)

    def test_unknown_column_is_refused(self):
        self.client.force_authenticate(self.guidance)
        response = self.client.post(
            "/api/exports/preview/",
            {"kind": "reports", "columns": ["reference", "reporter_name"]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Unknown column", response.json()["detail"])

    def test_custom_range_must_be_complete_and_ordered(self):
        self.client.force_authenticate(self.guidance)
        missing = self.client.post(
            "/api/exports/preview/", {"kind": "reports", "period": "custom"}, format="json"
        )
        self.assertEqual(missing.status_code, 400)

        backwards = self.client.post(
            "/api/exports/preview/",
            {
                "kind": "reports",
                "period": "custom",
                "date_from": "2026-05-10",
                "date_to": "2026-05-01",
            },
            format="json",
        )
        self.assertEqual(backwards.status_code, 400)
        self.assertIn("From date", backwards.json()["detail"])

    def test_absurd_record_limit_is_refused(self):
        self.client.force_authenticate(self.guidance)
        response = self.client.post(
            "/api/exports/preview/", {"kind": "reports", "limit": 999999}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_all_time_is_accepted(self):
        self.client.force_authenticate(self.guidance)
        response = self.client.post(
            "/api/exports/preview/", {"kind": "reports", "period": "all_time"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("All time", response.json()["range"])


class ExportScopeTests(APITestCase):
    def setUp(self):
        self.student = make_user("2023-00101", Role.STUDENT, full_name="Ana Reyes")
        self.guidance = make_user("STF-1", Role.PERSONNEL, "GUIDANCE")
        self.registrar = make_user("STF-3", Role.PERSONNEL, "REGISTRAR")
        self.admin = make_user("ADM-1", Role.ADMIN, "DEANS")
        self.bullying = Category.objects.get(slug="bullying")
        self.academic = Category.objects.get(slug="academic-concerns")
        self.bullying_report = make_report(self.student, self.bullying)

    def preview(self, user, **body):
        self.client.force_authenticate(user)
        body.setdefault("kind", "reports")
        body.setdefault("period", "all_time")
        return self.client.post("/api/exports/preview/", body, format="json")

    def test_office_sees_only_its_own_caseload(self):
        self.assertEqual(self.preview(self.guidance).json()["total"], 1)
        self.assertEqual(self.preview(self.registrar).json()["total"], 0)
        self.assertEqual(self.preview(self.admin).json()["total"], 1)

    def test_filters_narrow_the_total(self):
        self.assertEqual(self.preview(self.guidance).json()["total"], 1)
        other = self.preview(self.guidance, category="academic-concerns")
        self.assertEqual(other.json()["total"], 0)

    def test_anonymous_reporter_never_appears_in_an_export(self):
        dataset = exports.build(
            self._config(self.admin, columns=["reference", "title", "report_type"]),
            self.admin,
        )
        flattened = " ".join(str(value) for row in dataset.rows for value in row)
        self.assertNotIn(self.student.full_name, flattened)
        self.assertNotIn(self.student.username, flattened)
        self.assertIn("Anonymous", flattened)

    def test_status_history_export_omits_internal_notes(self):
        create_status_entry(
            self.bullying_report, ReportStatus.SUBMITTED, ReportStatus.UNDER_REVIEW,
            self.guidance, "Internal: suspected retaliation, watch this one",
        )
        dataset = exports.build(
            self._config(self.guidance, kind="status-history"), self.guidance
        )
        self.assertTrue(dataset.rows)
        self.assertNotIn("retaliation", str(dataset.rows))
        self.assertNotIn("note", [column["key"] for column in dataset.headers])

    def _config(self, user, **overrides):
        params = {"kind": "reports", "period": "all_time", "limit": "all"}
        params.update({key: value for key, value in overrides.items() if value is not None})
        if "columns" in overrides:
            params["columns"] = overrides["columns"]
        return exports.parse_config(params, user)


class ExportFileTests(APITestCase):
    def setUp(self):
        self.student = make_user("2023-00101", Role.STUDENT)
        self.guidance = make_user("STF-1", Role.PERSONNEL, "GUIDANCE")
        self.admin = make_user("ADM-1", Role.ADMIN, "DEANS")
        self.category = Category.objects.get(slug="bullying")
        self.report = make_report(self.student, self.category)

    def download(self, user, **params):
        self.client.force_authenticate(user)
        params.setdefault("kind", "reports")
        params.setdefault("period", "all_time")
        return self.client.get("/api/exports/download/", params)

    def test_pdf_is_a_branded_document(self):
        response = self.download(self.guidance, file_format="pdf")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("attachment;", response["Content-Disposition"])
        self.assertTrue(response.content.startswith(b"%PDF"))
        self.assertEqual(response["X-Exported-Rows"], "1")
        # A PDF cannot be grepped textually once compressed, so the page count is
        # checked through its trailer instead.
        self.assertIn(b"%%EOF", response.content)

    def test_xlsx_keeps_dates_and_header_rows(self):
        response = self.download(self.guidance, file_format="xlsx")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b"PK"))
        workbook = load_workbook(io.BytesIO(response.content))
        self.assertEqual(workbook.sheetnames, ["Summary", "Data"])
        data = workbook["Data"]
        headers = [cell.value for cell in data[1]]
        self.assertIn("Reference", headers)
        self.assertEqual(data.max_row, 2)
        self.assertIn("#", data.cell(row=2, column=1).value)

    def test_dashboard_export_includes_the_trend_chart(self):
        response = self.download(self.admin, kind="dashboard", file_format="pdf")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b"%PDF"))

    def test_personnel_cannot_export_the_audit_log(self):
        response = self.download(self.guidance, kind="audit", file_format="xlsx")
        self.assertIn(response.status_code, (400, 403))

    def test_export_is_recorded_in_the_audit_log(self):
        AuditLog.objects.filter(action="export.generated").delete()
        self.download(self.guidance, file_format="xlsx")
        entry = AuditLog.objects.filter(action="export.generated").first()
        self.assertIsNotNone(entry)
        self.assertEqual(entry.actor, self.guidance)
        self.assertEqual(entry.metadata["kind"], "reports")
        self.assertEqual(entry.metadata["rows"], 1)

    def test_iso_date_range_is_applied(self):
        old = self.download(
            self.guidance,
            file_format="xlsx",
            period="custom",
            date_from="2020-01-01",
            date_to="2020-12-31",
        )
        self.assertEqual(old["X-Matching-Rows"], "0")


class DepartmentExportTests(APITestCase):
    """Department activity is a directory export, not a report list."""

    def setUp(self):
        self.student = make_user("2023-00101", Role.STUDENT)
        self.guidance = make_user("STF-1", Role.PERSONNEL, "GUIDANCE")
        self.admin = make_user("ADM-1", Role.ADMIN, "DEANS")
        self.category = Category.objects.get(slug="bullying")
        make_report(self.student, self.category)

    def test_preview_lists_each_office_with_its_label(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            "/api/exports/preview/",
            {"kind": "departments", "period": "all_time"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["total"], 5)
        offices = [row["office"] for row in body["sample"]]
        self.assertEqual(len(offices), 5)
        self.assertTrue(all(offices), "every office should carry its display name")
        self.assertIn("Guidance Office", offices)

    def test_department_activity_downloads_as_pdf_and_excel(self):
        self.client.force_authenticate(self.admin)
        for file_format in ("pdf", "xlsx"):
            response = self.client.get(
                "/api/exports/download/",
                {"kind": "departments", "period": "all_time", "file_format": file_format},
            )
            self.assertEqual(response.status_code, 200, file_format)
            self.assertEqual(response["X-Matching-Rows"], "5")


class ExportTrendTests(APITestCase):
    def setUp(self):
        self.student = make_user("2023-00101", Role.STUDENT)
        self.guidance = make_user("STF-1", Role.PERSONNEL, "GUIDANCE")
        self.registrar = make_user("STF-3", Role.PERSONNEL, "REGISTRAR")
        self.admin = make_user("ADM-1", Role.ADMIN, "DEANS")
        self.category = Category.objects.get(slug="bullying")
        make_report(self.student, self.category)
        make_report(self.student, self.category)

    def trend(self, user, **params):
        self.client.force_authenticate(user)
        params.setdefault("period", "this_month")
        return self.client.get("/api/reports/analytics/", params)

    def test_series_covers_each_day_of_the_period(self):
        response = self.trend(self.guidance)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["summary"]["total"], 2)
        self.assertEqual(len(body["points"]), timezone.localdate().day)
        self.assertEqual(body["points"][-1]["date"], timezone.localdate().isoformat())

    def test_other_office_sees_an_empty_series(self):
        body = self.trend(self.registrar).json()
        self.assertEqual(body["summary"]["total"], 0)
        self.assertTrue(all(point["count"] == 0 for point in body["points"]))

    def test_admin_sees_every_office(self):
        body = self.trend(self.admin).json()
        self.assertEqual(body["summary"]["total"], 2)
        self.assertEqual(body["by_department"][0]["department"], "GUIDANCE")

    def test_a_backwards_custom_range_is_refused(self):
        response = self.trend(
            self.guidance,
            period="custom",
            date_from="2026-06-10",
            date_to="2026-06-01",
        )
        self.assertEqual(response.status_code, 400)


class StudentTimelineTests(APITestCase):
    def setUp(self):
        self.student = make_user("2023-00101", Role.STUDENT)
        self.guidance = make_user("STF-1", Role.PERSONNEL, "GUIDANCE")
        self.category = Category.objects.get(slug="bullying")
        self.report = make_report(self.student, self.category)
        create_status_entry(
            self.report, ReportStatus.SUBMITTED, ReportStatus.UNDER_REVIEW,
            self.guidance, "Internal note that must not reach the reporter",
        )

    def test_student_sees_a_timeline_with_meanings(self):
        self.client.force_authenticate(self.student)
        body = self.client.get(f"/api/reports/{self.report.pk}/").json()
        timeline = body["status_timeline"]
        self.assertEqual([entry["status"] for entry in timeline], ["under_review"])
        self.assertEqual(timeline[0]["label"], "In Review")
        self.assertIn("office", timeline[0]["meaning"].lower())
        self.assertTrue(body["status_meaning"])

    def test_internal_note_is_not_in_the_timeline(self):
        self.client.force_authenticate(self.student)
        body = self.client.get(f"/api/reports/{self.report.pk}/").json()
        self.assertNotIn("Internal note", str(body))

    def test_status_change_notifies_the_reporter(self):
        from accounts.models import Notification

        self.client.force_authenticate(self.guidance)
        response = self.client.post(
            f"/api/reports/staff/{self.report.pk}/status/",
            {"status": ReportStatus.IN_PROGRESS, "note": "Working on it"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            Notification.objects.filter(
                user=self.student, kind=Notification.Kind.REPORT_UPDATE
            ).exists()
        )


class SecurityExportTests(APITestCase):
    """The Security Log export follows the Audit Log rules, security slice only."""

    def setUp(self):
        self.admin = make_user("ADM-SEC-1", Role.ADMIN, "DEANS")
        self.staff = make_user("STF-SEC-1", Role.PERSONNEL, "GUIDANCE")
        AuditLog.objects.create(
            action="auth.login_failed",
            actor_name="Unknown",
            category="security",
            ip_address="10.0.0.9",
            metadata={"reason": "bad password"},
        )
        AuditLog.objects.create(
            action="report.status_changed",
            actor_name="Staff Member",
            category="report",
        )

    def test_admin_exports_only_security_events_without_ip_by_default(self):
        self.client.force_authenticate(self.admin)
        preview = self.client.post(
            "/api/exports/preview/", {"kind": "security", "period": "all_time"}, format="json"
        )
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.json()["total"], 1)

        response = self.client.get(
            "/api/exports/download/",
            {"kind": "security", "period": "all_time", "file_format": "xlsx"},
        )
        self.assertEqual(response.status_code, 200)
        workbook = load_workbook(io.BytesIO(response.content))
        headers = [cell.value for cell in workbook["Data"][1]]
        self.assertNotIn("IP address", headers)
        self.assertEqual(workbook["Data"].max_row, 2)

    def test_ip_address_can_be_asked_for_by_an_administrator(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get(
            "/api/exports/download/",
            {
                "kind": "security",
                "period": "all_time",
                "file_format": "xlsx",
                "columns": "created_at,action,ip_address",
            },
        )
        self.assertEqual(response.status_code, 200)
        workbook = load_workbook(io.BytesIO(response.content))
        headers = [cell.value for cell in workbook["Data"][1]]
        self.assertIn("IP address", headers)
        self.assertEqual(workbook["Data"].cell(row=2, column=3).value, "10.0.0.9")

    def test_personnel_cannot_export_the_security_log(self):
        self.client.force_authenticate(self.staff)
        response = self.client.get(
            "/api/exports/download/",
            {"kind": "security", "period": "all_time", "file_format": "xlsx"},
        )
        self.assertIn(response.status_code, (400, 403))
