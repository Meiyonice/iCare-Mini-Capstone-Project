"""
The built-in Django administration site must stay a superuser-only back office.

The iCare dashboard already has its own role rules; these tests make sure the
low-level site cannot become a second way in for ordinary staff or students.
"""

from django.core.exceptions import ValidationError
from django.test import TestCase

from accounts.models import Role, User
from config.admin_site import SuperuserAdminAuthenticationForm


def make_user(username, role=Role.PERSONNEL, **extra):
    return User.objects.create_user(
        username=username,
        password=extra.pop("password", "StrongPass!2026"),
        role=role,
        full_name=extra.pop("full_name", username.title()),
        **extra,
    )


class DjangoAdminAccessTests(TestCase):
    def setUp(self):
        self.superuser = make_user(
            "admin.super",
            role=Role.ADMIN,
            is_staff=True,
            is_superuser=True,
        )
        # An administrator-role account that is staff but not a Django
        # superuser: it must still be refused by the built-in site.
        self.staff_admin = make_user("admin.staff", role=Role.ADMIN, is_staff=True)
        self.personnel = make_user("personnel.one", role=Role.PERSONNEL)
        self.student = make_user("student.one", role=Role.STUDENT)

    def test_anonymous_visitor_is_sent_to_the_login_page(self):
        response = self.client.get("/django-admin/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/django-admin/login/", response.headers["Location"])

    def test_superuser_can_open_the_admin_index(self):
        self.client.force_login(self.superuser)
        response = self.client.get("/django-admin/")
        self.assertEqual(response.status_code, 200)

    def test_non_superuser_staff_is_refused(self):
        self.client.force_login(self.staff_admin)
        response = self.client.get("/django-admin/")
        self.assertEqual(response.status_code, 302)

    def test_personnel_is_refused(self):
        self.client.force_login(self.personnel)
        response = self.client.get("/django-admin/")
        self.assertEqual(response.status_code, 302)

    def test_student_is_refused(self):
        self.client.force_login(self.student)
        response = self.client.get("/django-admin/")
        self.assertEqual(response.status_code, 302)

    def test_dashboard_admin_path_is_not_the_django_site(self):
        # `/admin` belongs to the iCare dashboard. The back office must not
        # capture it, or administrators would land on raw Django instead.
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 404)

    def test_login_form_allows_only_superusers(self):
        form = SuperuserAdminAuthenticationForm()
        form.confirm_login_allowed(self.superuser)
        with self.assertRaises(ValidationError):
            form.confirm_login_allowed(self.staff_admin)
        with self.assertRaises(ValidationError):
            form.confirm_login_allowed(self.personnel)
        with self.assertRaises(ValidationError):
            form.confirm_login_allowed(self.student)
