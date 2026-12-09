"""Tag routing is stored, editable by an administrator and never rewrites history.

The rules these tests pin down:

* each tag's offices are rows in the database, seeded from the catalogue, so an
  existing install keeps the routing it had;
* only an administrator can read or change the stored routing;
* a new report follows the stored routing, including which office owns it;
* a report that already exists keeps its owning office and its involvements;
* the directory every staff member sees reports the stored routing.
"""

from rest_framework.test import APITestCase

from accounts.models import Role
from audit.models import AuditLog
from reports.models import Category, CategoryDepartment, ReportDepartment
from reports.tests import make_report, make_user


class TagRoutingTests(APITestCase):
    def setUp(self):
        self.admin = make_user("ADM-2026-900", Role.ADMIN, department="OSAS")
        self.guidance_staff = make_user("STF-2026-0901", Role.PERSONNEL, department="GUIDANCE")
        self.student = make_user("2023-00101", Role.STUDENT, full_name="Ana Reyes")
        self.bullying = Category.objects.get(slug="bullying")
        self.list_url = "/api/reports/categories/manage/"
        self.url = f"/api/reports/categories/manage/{self.bullying.slug}/"

    def test_seeded_routing_is_in_the_database(self):
        codes = list(
            CategoryDepartment.objects.filter(category=self.bullying)
            .order_by("position")
            .values_list("department", flat=True)
        )
        self.assertEqual(codes, ["GUIDANCE", "OSAS"])
        self.assertEqual(self.bullying.departments, ["GUIDANCE", "OSAS"])

    def test_admin_reads_the_routing_table(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["departments"]), 5)
        rows = {row["slug"]: row for row in response.data["categories"]}
        self.assertEqual(rows["bullying"]["departments"], ["GUIDANCE", "OSAS"])
        self.assertEqual(
            rows["harassment"]["departments"], ["GAD", "GUIDANCE"]
        )

    def test_only_an_administrator_may_read_or_change_routing(self):
        self.client.force_authenticate(user=self.guidance_staff)
        self.assertEqual(self.client.get(self.list_url).status_code, 403)
        response = self.client.put(
            self.url, {"departments": ["REGISTRAR"]}, format="json"
        )
        self.assertEqual(response.status_code, 403)

        self.client.force_authenticate(user=self.student)
        self.assertEqual(self.client.get(self.list_url).status_code, 403)
        self.assertEqual(
            self.client.put(
                self.url, {"departments": ["REGISTRAR"]}, format="json"
            ).status_code,
            403,
        )
        self.assertEqual(self.bullying.departments, ["GUIDANCE", "OSAS"])

    def test_new_reports_follow_the_new_routing(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.put(
            self.url, {"departments": ["REGISTRAR", "DEANS"]}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["departments"], ["REGISTRAR", "DEANS"])

        report = make_report(self.student, self.bullying)
        self.assertEqual(report.owning_department, "REGISTRAR")
        self.assertEqual(
            list(
                ReportDepartment.objects.filter(report=report).values_list(
                    "department", flat=True
                )
            ),
            ["REGISTRAR", "DEANS"],
        )

        # The public category list shows the stored mapping too.
        self.client.force_authenticate(user=self.student)
        rows = {
            row["slug"]: row
            for row in self.client.get("/api/reports/categories/").data
        }
        self.assertEqual(rows["bullying"]["departments"], ["REGISTRAR", "DEANS"])

    def test_existing_reports_keep_their_routing(self):
        report = make_report(self.student, self.bullying)
        before = list(
            ReportDepartment.objects.filter(report=report).values_list(
                "department", "status"
            )
        )

        self.client.force_authenticate(user=self.admin)
        self.assertEqual(
            self.client.put(
                self.url, {"departments": ["OSAS"]}, format="json"
            ).status_code,
            200,
        )

        report.refresh_from_db()
        self.assertEqual(report.owning_department, "GUIDANCE")
        self.assertEqual(
            list(
                ReportDepartment.objects.filter(report=report).values_list(
                    "department", "status"
                )
            ),
            before,
        )

    def test_invalid_payloads_are_refused(self):
        self.client.force_authenticate(user=self.admin)
        for body in (
            {"departments": []},
            {"departments": ["GUIDANCE", "GUIDANCE"]},
            {"departments": ["NOPE"]},
            {"departments": "GUIDANCE"},
            {},
        ):
            with self.subTest(body=body):
                response = self.client.put(self.url, body, format="json")
                self.assertEqual(response.status_code, 400)
        self.assertEqual(self.bullying.departments, ["GUIDANCE", "OSAS"])

    def test_a_deans_led_tag_refuses_a_second_office(self):
        deans_tag = Category.objects.get(slug="personnel-concerns")
        url = f"/api/reports/categories/manage/{deans_tag.slug}/"
        self.assertEqual(deans_tag.departments, ["DEANS"])

        self.client.force_authenticate(user=self.admin)
        response = self.client.put(
            url, {"departments": ["DEANS", "GUIDANCE"]}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Dean's Office", response.data["departments"][0])
        self.assertEqual(deans_tag.departments, ["DEANS"])

        # The same tag still saves as a Dean's Office case on its own.
        self.assertEqual(
            self.client.put(url, {"departments": ["DEANS"]}, format="json").status_code,
            200,
        )

        report = make_report(self.student, deans_tag)
        self.assertEqual(report.owning_department, "DEANS")
        self.assertEqual(
            list(
                ReportDepartment.objects.filter(report=report).values_list(
                    "department", flat=True
                )
            ),
            ["DEANS"],
        )

    def test_a_deans_led_tag_can_move_to_another_office(self):
        deans_tag = Category.objects.get(slug="personnel-concerns")
        self.client.force_authenticate(user=self.admin)
        self.assertEqual(
            self.client.put(
                f"/api/reports/categories/manage/{deans_tag.slug}/",
                {"departments": ["GUIDANCE"]},
                format="json",
            ).status_code,
            200,
        )

        report = make_report(self.student, deans_tag)
        self.assertEqual(report.owning_department, "GUIDANCE")
        self.assertEqual(
            list(
                ReportDepartment.objects.filter(report=report).values_list(
                    "department", flat=True
                )
            ),
            ["GUIDANCE"],
        )

    def test_the_change_is_audited(self):
        self.client.force_authenticate(user=self.admin)
        self.client.put(self.url, {"departments": ["OSAS", "GUIDANCE"]}, format="json")
        entry = AuditLog.objects.get(action="tag.routing_updated")
        self.assertEqual(entry.actor, self.admin)
        self.assertIn("OSAS", entry.metadata.get("current", []))

    def test_department_directory_lists_stored_tags(self):
        self.client.force_authenticate(user=self.admin)
        self.client.put(self.url, {"departments": ["REGISTRAR"]}, format="json")

        offices = {
            row["code"]: row
            for row in self.client.get("/api/manage/departments/").data
        }
        registrar_tags = [tag["slug"] for tag in offices["REGISTRAR"]["tags"]]
        guidance_tags = [tag["slug"] for tag in offices["GUIDANCE"]["tags"]]
        self.assertIn("bullying", registrar_tags)
        self.assertNotIn("bullying", guidance_tags)
        self.assertTrue(all(tag["slug"] for tag in offices["OSAS"]["tags"]))
