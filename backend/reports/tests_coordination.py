"""Department coordination.

The rules under test:

* only the office responsible for a case may ask another office to help;
* the invited office gains nothing until it accepts;
* accepting grants read and conversation access, never ownership;
* a declined or duplicate invitation is recorded, not silently dropped;
* every decision is audited, and the request itself cannot be duplicated.
"""

from rest_framework.test import APITestCase

from accounts.models import Notification, Role, User
from audit.models import AuditLog
from reports.catalog import routing_for
from reports.coordination import setup_involvements
from reports.models import (
    Category,
    DepartmentRole,
    InvolvementStatus,
    Report,
    ReportDepartment,
    ReportStatus,
    ReportType,
)


def make_user(username, role, department="", full_name=None):
    return User.objects.create_user(
        username=username,
        password="StrongPass!2026",
        role=role,
        department=department,
        full_name=full_name or username.replace(".", " ").title(),
    )


class CoordinationTests(APITestCase):
    def setUp(self):
        self.facility = Category.objects.get(slug="facility-safety")  # OSAS only
        self.student = make_user("2023-00101", Role.STUDENT, full_name="Ana Reyes")
        self.osas = make_user("STF-2026-0004", Role.PERSONNEL, "OSAS", "OSAS One")
        self.guidance = make_user("STF-2026-0001", Role.PERSONNEL, "GUIDANCE", "Guidance One")
        self.registrar = make_user("STF-2026-0003", Role.PERSONNEL, "REGISTRAR", "Registrar One")
        self.admin = make_user("ADM-2026-001", Role.ADMIN, "DEANS", "Admin One")

        owning, involved = routing_for([self.facility.slug])
        self.report = Report.objects.create(
            report_type=ReportType.ANONYMOUS,
            title="Broken railing on the third floor",
            description="The railing is loose and a student nearly fell through it.",
            submitted_by=self.student,
            owning_department=owning,
        )
        self.report.categories.set([self.facility])
        setup_involvements(self.report, owning, involved)

    def request_help(self, department="GUIDANCE", user=None):
        client_user = user or self.osas
        self.client.force_authenticate(user=client_user)
        return self.client.post(
            f"/api/reports/staff/{self.report.pk}/coordination/",
            {"department": department, "reason": "Needs a counsellor to speak to the student."},
            format="json",
        )

    def test_owner_can_invite_and_the_invited_office_gains_no_access_yet(self):
        response = self.request_help()
        self.assertEqual(response.status_code, 201, response.data)

        row = ReportDepartment.objects.get(
            report=self.report, department="GUIDANCE", status=InvolvementStatus.PENDING
        )
        self.assertEqual(row.role, DepartmentRole.COORDINATING)
        self.assertTrue(row.reason)
        self.assertEqual(
            Report.objects.get(pk=self.report.pk).owning_department, "OSAS"
        )

        # The invitation itself does not open the report.
        self.client.force_authenticate(user=self.guidance)
        self.assertEqual(
            self.client.get(f"/api/reports/staff/{self.report.pk}/").status_code, 403
        )

    def test_invited_office_sees_the_request_and_can_accept(self):
        self.request_help()
        row = ReportDepartment.objects.get(report=self.report, department="GUIDANCE")

        self.client.force_authenticate(user=self.guidance)
        inbox = self.client.get("/api/reports/staff/coordination/?direction=incoming")
        self.assertEqual(inbox.status_code, 200)
        self.assertEqual(len(inbox.data["results"]), 1)
        self.assertTrue(inbox.data["results"][0]["can_decide"])

        accepted = self.client.post(
            f"/api/reports/staff/coordination/{row.pk}/accept/",
            {"note": "Guidance will take the student interview."},
            format="json",
        )
        self.assertEqual(accepted.status_code, 200, accepted.data)

        detail = self.client.get(f"/api/reports/staff/{self.report.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertFalse(detail.data["permissions"]["can_update_status"])
        self.assertTrue(detail.data["permissions"]["can_reply"])
        self.assertEqual(detail.data["department"], "OSAS")

    def test_declining_keeps_the_record_and_grants_nothing(self):
        self.request_help()
        row = ReportDepartment.objects.get(report=self.report, department="GUIDANCE")

        self.client.force_authenticate(user=self.guidance)
        response = self.client.post(
            f"/api/reports/staff/coordination/{row.pk}/decline/",
            {"note": "This is OSAS's case."},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        row.refresh_from_db()
        self.assertEqual(row.status, InvolvementStatus.DECLINED)
        self.assertEqual(
            self.client.get(f"/api/reports/staff/{self.report.pk}/").status_code, 403
        )

    def test_duplicate_request_is_refused(self):
        self.assertEqual(self.request_help().status_code, 201)
        self.assertEqual(self.request_help().status_code, 409)

    def test_non_owner_cannot_invite(self):
        response = self.request_help(user=self.guidance)
        self.assertEqual(response.status_code, 403)

    def test_invited_office_cannot_invite_another_office(self):
        self.request_help()
        row = ReportDepartment.objects.get(report=self.report, department="GUIDANCE")
        self.client.force_authenticate(user=self.guidance)
        self.client.post(
            f"/api/reports/staff/coordination/{row.pk}/accept/", {}, format="json"
        )
        response = self.client.post(
            f"/api/reports/staff/{self.report.pk}/coordination/",
            {"department": "REGISTRAR", "reason": "Records needed."},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_only_the_invited_office_can_answer(self):
        self.request_help()
        row = ReportDepartment.objects.get(report=self.report, department="GUIDANCE")
        self.client.force_authenticate(user=self.registrar)
        response = self.client.post(
            f"/api/reports/staff/coordination/{row.pk}/accept/", {}, format="json"
        )
        self.assertEqual(response.status_code, 403)

    def test_decisions_are_audited_and_the_requester_is_notified(self):
        self.request_help()
        row = ReportDepartment.objects.get(report=self.report, department="GUIDANCE")
        self.client.force_authenticate(user=self.guidance)
        self.client.post(f"/api/reports/staff/coordination/{row.pk}/accept/", {}, format="json")

        actions = set(
            AuditLog.objects.filter(target_id=str(self.report.pk)).values_list(
                "action", flat=True
            )
        )
        self.assertIn("report.coordination_requested", actions)
        self.assertIn("report.coordination_accepted", actions)
        self.assertTrue(
            Notification.objects.filter(
                user=self.osas, kind=Notification.Kind.COORDINATION_ACCEPTED
            ).exists()
        )

    def test_invited_office_is_notified_when_asked(self):
        self.request_help()
        self.assertTrue(
            Notification.objects.filter(
                user=self.guidance, kind=Notification.Kind.COORDINATION_REQUESTED
            ).exists()
        )

    def test_owner_can_withdraw_an_unanswered_request(self):
        self.request_help()
        row = ReportDepartment.objects.get(report=self.report, department="GUIDANCE")
        self.client.force_authenticate(user=self.osas)
        response = self.client.post(
            f"/api/reports/staff/coordination/{row.pk}/cancel/", {}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            ReportDepartment.objects.filter(pk=row.pk).exists()
        )

    def test_a_closed_case_cannot_gain_an_office(self):
        self.report.status = ReportStatus.RESOLVED
        self.report.save(update_fields=["status"])
        self.assertEqual(self.request_help().status_code, 403)

    def test_inviting_the_owner_office_is_refused(self):
        response = self.request_help(department="OSAS")
        self.assertEqual(response.status_code, 400)

    def test_accepted_office_joins_the_conversation(self):
        self.request_help()
        row = ReportDepartment.objects.get(report=self.report, department="GUIDANCE")
        self.client.force_authenticate(user=self.guidance)
        self.client.post(f"/api/reports/staff/coordination/{row.pk}/accept/", {}, format="json")
        reply = self.client.post(
            f"/api/reports/staff/{self.report.pk}/messages/",
            {"body": "Guidance has spoken with the student."},
            format="json",
        )
        self.assertEqual(reply.status_code, 201, reply.data)

        self.client.force_authenticate(user=self.student)
        thread = self.client.get(f"/api/reports/{self.report.pk}/messages/")
        self.assertEqual(
            thread.data[0]["sender_department_name"], "Guidance Office"
        )


class StaffInvolvedRoutingTests(APITestCase):
    def setUp(self):
        self.registrar = Category.objects.get(slug="academic-concerns")
        self.student = make_user("2023-00101", Role.STUDENT, full_name="Ana Reyes")
        self.deans = make_user("STF-2026-0005", Role.PERSONNEL, "DEANS", "Dean Staff")
        self.registrar_staff = make_user(
            "STF-2026-0003", Role.PERSONNEL, "REGISTRAR", "Registrar One"
        )
        self.client.force_authenticate(user=self.student)

    def test_staff_involved_report_is_owned_by_the_deans_office(self):
        response = self.client.post(
            "/api/reports/",
            {
                "report_type": "anonymous",
                "categories": [self.registrar.pk],
                "title": "A teacher shouted at a student",
                "description": "This happened in front of the whole class yesterday.",
                "staff_involved": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        report = Report.objects.get()
        self.assertEqual(report.owning_department, "DEANS")
        self.assertTrue(report.staff_involved)
        # The tagged office is not involved: the case goes straight to the Dean.
        self.assertEqual(report.active_department_codes(), ["DEANS"])

        self.client.force_authenticate(user=self.deans)
        self.assertEqual(
            self.client.get(f"/api/reports/staff/{report.pk}/").status_code, 200
        )

        # The registrar cannot read a case it was not routed to.
        self.client.force_authenticate(user=self.registrar_staff)
        self.assertEqual(
            self.client.get(f"/api/reports/staff/{report.pk}/").status_code, 403
        )
        listed = self.client.get("/api/reports/staff/").data["results"]
        self.assertEqual([row["id"] for row in listed], [])

    def test_a_report_without_staff_involvement_keeps_the_tagged_owner(self):
        self.client.post(
            "/api/reports/",
            {
                "report_type": "confidential",
                "categories": [self.registrar.pk],
                "title": "Wrong grade posted",
                "description": "My grade for last semester is still incorrect.",
            },
            format="json",
        )
        report = Report.objects.get()
        # Academic concerns concern the Registrar first and the Dean's Office
        # as a matter of policy; the toggle is not what put it there.
        self.assertEqual(report.owning_department, "REGISTRAR")
        self.assertFalse(report.staff_involved)
