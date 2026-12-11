from datetime import datetime, time, timedelta
from io import BytesIO

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient, APITestCase
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import Notification, Role, SystemSettings, User
from accounts.services import create_access_notifications, sync_student_access
from accounts.tickets import issue_registration_ticket
from audit.models import AuditCategory, AuditLog
from sis.models import EnrollmentStatus, StudentRecord


def make_user(username, role=Role.PERSONNEL, **extra):
    return User.objects.create_user(
        username=username,
        password=extra.pop("password", "StrongPass!2026"),
        role=role,
        full_name=extra.pop("full_name", username.title()),
        **extra,
    )


def image_upload(name="face.png", size=(900, 600), color=(120, 80, 160)):
    buffer = BytesIO()
    Image.new("RGB", size, color).save(buffer, format="PNG")
    buffer.seek(0)
    return SimpleUploadedFile(name, buffer.read(), content_type="image/png")


class LoginTests(APITestCase):
    def test_successful_login_is_audited(self):
        user = make_user("staff.one", full_name="Staff One")
        response = self.client.post(
            "/api/auth/login/",
            {"username": "staff.one", "password": "StrongPass!2026"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data)
        entry = AuditLog.objects.filter(action="auth.login").first()
        self.assertIsNotNone(entry)
        self.assertEqual(entry.actor_id, user.pk)
        self.assertEqual(entry.category, AuditCategory.SECURITY)
        self.assertEqual(entry.actor_name, "Staff One")

    def test_failed_login_is_audited_without_actor(self):
        make_user("staff.two")
        response = self.client.post(
            "/api/auth/login/",
            {"username": "staff.two", "password": "wrong"},
            format="json",
        )
        self.assertEqual(response.status_code, 401)
        entry = AuditLog.objects.filter(action="auth.login_failed").first()
        self.assertIsNotNone(entry)
        self.assertIsNone(entry.actor_id)
        self.assertEqual(entry.category, AuditCategory.SECURITY)

    def test_deleted_account_cannot_sign_in(self):
        user = make_user("gone")
        user.deleted_at = user.created_at
        user.is_active = False
        user.save(update_fields=["deleted_at", "is_active"])
        response = self.client.post(
            "/api/auth/login/",
            {"username": "gone", "password": "StrongPass!2026"},
            format="json",
        )
        self.assertEqual(response.status_code, 401)

    def test_temporary_password_must_be_changed_before_other_calls(self):
        user = make_user("temp.user")
        user.must_change_password = True
        user.save(update_fields=["must_change_password"])

        login = self.client.post(
            "/api/auth/login/",
            {"username": "temp.user", "password": "StrongPass!2026"},
            format="json",
        )
        self.assertEqual(login.status_code, 200)
        token = login.data["access"]

        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        blocked = client.get("/api/reports/staff/")
        self.assertEqual(blocked.status_code, 401)
        self.assertEqual(
            getattr(blocked.data.get("detail"), "code", None), "password_change_required"
        )

        changed = client.post(
            "/api/auth/change-password/",
            {
                "current_password": "StrongPass!2026",
                "new_password": "BrandNew!2026",
                "new_password_confirm": "BrandNew!2026",
            },
            format="json",
        )
        self.assertEqual(changed.status_code, 200)

        old = self.client.post(
            "/api/auth/login/",
            {"username": "temp.user", "password": "StrongPass!2026"},
            format="json",
        )
        self.assertEqual(old.status_code, 401)
        new = self.client.post(
            "/api/auth/login/",
            {"username": "temp.user", "password": "BrandNew!2026"},
            format="json",
        )
        self.assertEqual(new.status_code, 200)
        self.assertFalse(new.data["user"]["must_change_password"])


class ProfileTests(APITestCase):
    def setUp(self):
        self.user = make_user("profile.user", full_name="Profile User")
        self.client.force_authenticate(user=self.user)

    def test_contact_details_can_be_updated_but_account_id_cannot(self):
        response = self.client.patch(
            "/api/auth/me/",
            {
                "contact_email": "staff.one@school.edu.ph",
                "contact_number": "+63 917 123 4567",
                "theme_preference": "dark",
                "username": "hacker",
            },
            format="json",
        )
        # Account ID is managed by the school: the whole patch is refused.
        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "profile.user")
        self.assertEqual(self.user.theme_preference, "system")

        ok = self.client.patch(
            "/api/auth/me/",
            {
                "contact_number": "+63 917 123 4567",
                "theme_preference": "dark",
            },
            format="json",
        )
        self.assertEqual(ok.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.contact_number, "+63 917 123 4567")
        self.assertEqual(self.user.theme_preference, "dark")
        self.assertNotIn("email", ok.data)

        # A new address only becomes usable after its owner verifies it.
        direct = self.client.patch(
            "/api/auth/me/",
            {"contact_email": "staff.one@school.edu.ph"},
            format="json",
        )
        self.assertEqual(direct.status_code, 400)
        self.user.refresh_from_db()
        self.assertEqual(self.user.contact_email, "")
        self.assertTrue(
            AuditLog.objects.filter(action="user.profile_updated", actor=self.user).exists()
        )

    def test_official_name_cannot_be_changed_directly(self):
        response = self.client.patch(
            "/api/auth/me/", {"full_name": "Updated Name"}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertEqual(self.user.full_name, "Profile User")

    def test_avatar_is_cropped_square_and_replaces_previous_file(self):
        first = self.client.post("/api/auth/avatar/", {"avatar": image_upload()}, format="multipart")
        self.assertEqual(first.status_code, 200, first.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.avatar.name.endswith(".jpg"))
        with Image.open(self.user.avatar.path) as stored:
            self.assertEqual(stored.size, (512, 512))

        old_path = self.user.avatar.path
        second = self.client.post(
            "/api/auth/avatar/",
            {"avatar": image_upload(size=(400, 900), color=(20, 160, 90))},
            format="multipart",
        )
        self.assertEqual(second.status_code, 200)
        self.user.refresh_from_db()
        self.assertNotEqual(self.user.avatar.path, old_path)
        self.assertFalse(__import__("os").path.exists(old_path))

    def test_non_image_upload_is_rejected(self):
        bad = SimpleUploadedFile("notes.txt", b"not an image", content_type="text/plain")
        response = self.client.post("/api/auth/avatar/", {"avatar": bad}, format="multipart")
        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertFalse(self.user.avatar)

    def test_avatar_can_be_removed(self):
        self.client.post("/api/auth/avatar/", {"avatar": image_upload()}, format="multipart")
        self.user.refresh_from_db()
        path = self.user.avatar.path
        response = self.client.delete("/api/auth/avatar/")
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertFalse(self.user.avatar)
        self.assertFalse(__import__("os").path.exists(path))


# Creating a staff account now emails an invitation. The locmem backend keeps
# that inside the test process instead of reaching a real mail server.
@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    STAFF_INVITATION_TTL_DAYS=7,
)
class AccountLifecycleTests(APITestCase):
    def setUp(self):
        self.admin = make_user("admin.one", role=Role.ADMIN, full_name="Admin One")
        self.staff = make_user("staff.three", full_name="Staff Three")
        self.client.force_authenticate(user=self.admin)

    def test_staff_scope_excludes_students(self):
        make_user("student.one", role=Role.STUDENT)
        response = self.client.get("/api/manage/users/?scope=staff")
        self.assertEqual(response.status_code, 200)
        usernames = {row["username"] for row in response.data["results"]}
        self.assertIn("staff.three", usernames)
        self.assertNotIn("student.one", usernames)

    def test_account_id_is_generated_when_left_blank(self):
        response = self.client.post(
            "/api/manage/users/",
            {
                "full_name": "New Counselor",
                "role": "personnel",
                "department": "GUIDANCE",
                "position": "Counselor",
                "contact_email": "new.counselor@school.edu.ph",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertRegex(response.data["username"], r"^STF-\d{4}-\d{4}$")
        self.assertTrue(User.objects.filter(username=response.data["username"]).exists())
        # Invited, not active: it becomes usable only when the link is accepted.
        self.assertFalse(User.objects.get(username=response.data["username"]).is_active)
        self.assertTrue(response.data["invitation_sent"])

    def test_omitted_role_creates_personnel_not_student(self):
        response = self.client.post(
            "/api/manage/users/",
            {
                "full_name": "No Role Given",
                "department": "GUIDANCE",
                "contact_email": "no.role@school.edu.ph",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        created = User.objects.get(username=response.data["username"])
        self.assertEqual(created.role, Role.PERSONNEL)

    def test_duplicate_account_id_is_rejected(self):
        response = self.client.post(
            "/api/manage/users/",
            {
                "username": "staff.three",
                "full_name": "Duplicate",
                "role": "personnel",
                "password": "StrongPass!2026",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("username", response.data)

    def test_delete_is_soft_and_restore_works(self):
        response = self.client.delete(
            f"/api/manage/users/{self.staff.pk}/",
            {"reason": "Left the school"},
            format="json",
        )
        self.assertEqual(response.status_code, 204)
        self.staff.refresh_from_db()
        self.assertIsNotNone(self.staff.deleted_at)
        self.assertFalse(self.staff.is_active)
        self.assertEqual(self.staff.deletion_reason, "Left the school")

        login = self.client.post(
            "/api/auth/login/",
            {"username": "staff.three", "password": "StrongPass!2026"},
            format="json",
        )
        self.assertEqual(login.status_code, 401)

        restored = self.client.post(f"/api/manage/users/{self.staff.pk}/restore/")
        self.assertEqual(restored.status_code, 200)
        self.staff.refresh_from_db()
        self.assertIsNone(self.staff.deleted_at)
        self.assertTrue(self.staff.is_active)
        self.assertTrue(
            AuditLog.objects.filter(action="user.deleted", target_id=str(self.staff.pk)).exists()
        )
        self.assertTrue(
            AuditLog.objects.filter(action="user.restored", target_id=str(self.staff.pk)).exists()
        )

    def test_admin_cannot_delete_self(self):
        response = self.client.delete(f"/api/manage/users/{self.admin.pk}/")
        self.assertEqual(response.status_code, 400)

    def test_last_admin_cannot_be_demoted(self):
        response = self.client.patch(
            f"/api/manage/users/{self.admin.pk}/",
            {"role": "personnel"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_admin_cannot_edit_own_official_details_directly(self):
        # Official details on your own account need another administrator's
        # approval, even when the self-edit arrives at the management endpoint.
        response = self.client.patch(
            f"/api/manage/users/{self.admin.pk}/",
            {
                "full_name": self.admin.full_name,
                "department": "GUIDANCE",
                "position": "School Head",
                "role": "admin",
                "is_active": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.department, "")
        self.assertEqual(self.admin.position, "")

    def test_admin_can_still_edit_own_ordinary_details(self):
        # Sending fields unchanged, or ordinary contact details, is not a change
        # to official information and must keep working.
        response = self.client.patch(
            f"/api/manage/users/{self.admin.pk}/",
            {
                "full_name": self.admin.full_name,
                "department": self.admin.department,
                "position": self.admin.position,
                "contact_number": "+63 917 000 0000",
                "role": "admin",
                "is_active": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.contact_number, "+63 917 000 0000")

    def test_admin_cannot_change_own_role(self):
        response = self.client.patch(
            f"/api/manage/users/{self.admin.pk}/", {"role": "personnel"}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_personnel_account_id_uses_the_stf_prefix(self):
        response = self.client.post(
            "/api/manage/users/",
            {
                "full_name": "New Personnel",
                "role": "personnel",
                "department": "OSAS",
                "contact_email": "new.personnel@school.edu.ph",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertRegex(response.data["username"], r"^STF-\d{4}-\d{4}$")

    def test_a_removed_role_or_unknown_department_is_refused(self):
        retired = self.client.post(
            "/api/manage/users/",
            {
                "full_name": "Retired Role",
                "role": "coordinator",
                "password": "StrongPass!2026",
            },
            format="json",
        )
        self.assertEqual(retired.status_code, 400)
        unknown_office = self.client.post(
            "/api/manage/users/",
            {
                "full_name": "Unknown Office",
                "role": "personnel",
                "department": "Guidance",
                "password": "StrongPass!2026",
            },
            format="json",
        )
        self.assertEqual(unknown_office.status_code, 400)

    def test_administrator_may_carry_a_non_office_unit(self):
        # The demonstration administrator records BSIT / System Developer, which
        # is a unit rather than one of the routed offices. Only an administrator
        # may hold such a value; personnel are still pinned to a real office.
        response = self.client.post(
            "/api/manage/users/",
            {
                "full_name": "Demo Administrator",
                "role": "admin",
                "department": "BSIT",
                "position": "System Developer",
                "contact_email": "demo.admin@school.edu.ph",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["department"], "BSIT")

    def test_administrator_cannot_reset_or_set_another_password(self):
        self.staff.set_password("Original!2026")
        self.staff.save(update_fields=["password"])
        original_hash = self.staff.password

        # The old temporary-password endpoint is gone.
        reset = self.client.post(f"/api/manage/users/{self.staff.pk}/reset-password/")
        self.assertEqual(reset.status_code, 404)

        # A password sent to the ordinary update endpoint is ignored, not applied.
        update = self.client.patch(
            f"/api/manage/users/{self.staff.pk}/",
            {
                "password": "Hijacked!2026",
                "contact_number": "+63 917 555 0000",
                "role": self.staff.role,
                "department": self.staff.department or "GUIDANCE",
            },
            format="json",
        )
        self.assertEqual(update.status_code, 200, update.data)
        self.staff.refresh_from_db()
        self.assertEqual(self.staff.password, original_hash)
        self.assertFalse(self.staff.check_password("Hijacked!2026"))
        self.assertEqual(self.staff.contact_number, "+63 917 555 0000")


class SessionRuleTests(APITestCase):
    """A JWT is not a snapshot of permissions: every request re-reads the account."""

    def bearer(self, user):
        from rest_framework_simplejwt.tokens import RefreshToken

        client = APIClient()
        client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}"
        )
        return client

    def test_demoted_admin_loses_admin_endpoints_with_the_same_token(self):
        admin = make_user("admin.role", role=Role.ADMIN)
        client = self.bearer(admin)
        self.assertEqual(client.get("/api/manage/users/").status_code, 200)

        admin.role = Role.PERSONNEL
        admin.save(update_fields=["role"])
        self.assertEqual(client.get("/api/manage/users/").status_code, 403)

    def test_suspended_account_is_rejected_mid_session(self):
        staff = make_user("staff.suspend")
        client = self.bearer(staff)
        self.assertEqual(client.get("/api/auth/me/").status_code, 200)

        staff.is_active = False
        staff.save(update_fields=["is_active"])
        self.assertEqual(client.get("/api/auth/me/").status_code, 401)

    def test_student_token_stops_working_when_the_grace_period_ends(self):
        student = make_user("student.grace", role=Role.STUDENT)
        student.access_expires_at = timezone.now() + timedelta(minutes=5)
        student.save(update_fields=["access_expires_at"])
        client = self.bearer(student)
        self.assertEqual(client.get("/api/auth/me/").status_code, 200)

        student.access_expires_at = timezone.now() - timedelta(minutes=1)
        student.save(update_fields=["access_expires_at"])
        response = client.get("/api/auth/me/")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(getattr(response.data.get("detail"), "code", None), "access_expired")


class AccessNotificationTests(TestCase):
    """The daily access job must send one reminder per threshold, never duplicates."""

    def setUp(self):
        self.settings_obj = SystemSettings.load()
        self.settings_obj.notify_days_before = [30, 7]
        self.settings_obj.save(update_fields=["notify_days_before"])

    def make_student(self, username, days_left):
        user = User.objects.create_user(
            username=username,
            password="StrongPass!2026",
            role=Role.STUDENT,
            full_name=username,
        )
        expires_on = timezone.localdate() + timedelta(days=days_left)
        user.access_expires_at = timezone.make_aware(
            datetime.combine(expires_on, time(23, 59, 59)),
            timezone.get_current_timezone(),
        )
        user.save(update_fields=["access_expires_at"])
        return user

    def reminders(self, user):
        return Notification.objects.filter(
            user=user, kind=Notification.Kind.ACCESS_EXPIRING
        )

    def test_short_grace_period_produces_one_reminder_not_one_per_threshold(self):
        # A dropped student has 7 days of grace, so the 30-day reminder can never
        # apply to them; only the 7-day one should be created.
        student = self.make_student("student.short", 5)
        created = create_access_notifications(student, settings_obj=self.settings_obj)
        self.assertEqual(len(created), 1)
        self.assertEqual(self.reminders(student).count(), 1)
        self.assertIn("5 days", self.reminders(student).first().title)

    def test_running_the_job_twice_in_a_day_does_not_duplicate(self):
        student = self.make_student("student.twice", 30)
        create_access_notifications(student, settings_obj=self.settings_obj)
        create_access_notifications(student, settings_obj=self.settings_obj)
        self.assertEqual(self.reminders(student).count(), 1)

    def test_each_threshold_fires_at_most_once(self):
        student = self.make_student("student.thresholds", 30)
        start = timezone.localdate()
        create_access_notifications(student, today=start, settings_obj=self.settings_obj)
        create_access_notifications(
            student, today=start + timedelta(days=23), settings_obj=self.settings_obj
        )
        create_access_notifications(
            student, today=start + timedelta(days=24), settings_obj=self.settings_obj
        )
        self.assertEqual(
            self.reminders(student).count(),
            2,
            list(self.reminders(student).values_list("title", flat=True)),
        )

    def test_expiry_produces_one_notification(self):
        student = self.make_student("student.expired", -2)
        create_access_notifications(student, settings_obj=self.settings_obj)
        create_access_notifications(student, settings_obj=self.settings_obj)
        self.assertEqual(
            Notification.objects.filter(
                user=student, kind=Notification.Kind.ACCESS_EXPIRED
            ).count(),
            1,
        )


class StudentAccountTests(APITestCase):
    """Students sign in with the Student ID the SIS verified."""

    def setUp(self):
        # The auth throttle budget is shared with sign-in; a test that makes
        # several requests must not inherit another test's counter.
        cache.clear()
        self.record = StudentRecord.objects.create(
            student_id="2023-00145",
            full_name="Ana Reyes",
            program="BS Information Technology",
            enrollment_status=EnrollmentStatus.ACTIVE,
        )
        self.record.set_sis_password("SisPass!2026")
        self.record.save(update_fields=["sis_password_hash", "updated_at"])

    def issue(self):
        ticket, nonce, _ = issue_registration_ticket(self.record)
        self.record.registration_nonce = nonce
        self.record.save(update_fields=["registration_nonce", "updated_at"])
        return ticket

    def register(self, password="Careful!2026Pass"):
        return self.client.post(
            "/api/auth/register/",
            {
                "ticket": self.issue(),
                "password": password,
                "password_confirm": password,
            },
            format="json",
        )

    def make_account(self, password="Careful!2026Pass"):
        user = User.objects.create_user(
            username=self.record.student_id,
            password=password,
            role=Role.STUDENT,
            full_name=self.record.full_name,
            student_record=self.record,
        )
        return sync_student_access(user)

    def test_registration_issues_the_student_id_as_the_account_id(self):
        response = self.register()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["user"]["username"], "2023-00145")
        self.assertEqual(
            User.objects.get(username="2023-00145").student_record_id,
            self.record.pk,
        )

    def test_password_reset_verifies_with_the_school_password(self):
        user = self.make_account()
        # An existing session, to prove the reset ends it.
        RefreshToken.for_user(user)

        wrong = self.client.post(
            "/api/auth/password/reset/",
            {"student_id": "2023-00145", "sis_password": "not-it"},
            format="json",
        )
        self.assertEqual(wrong.status_code, 400)

        start = self.client.post(
            "/api/auth/password/reset/",
            {"student_id": "2023-00145", "sis_password": "SisPass!2026"},
            format="json",
        )
        self.assertEqual(start.status_code, 200, start.data)
        # The answer doubles as the forgotten-username path.
        self.assertEqual(start.data["account_id"], "2023-00145")

        done = self.client.post(
            "/api/auth/password/reset/confirm/",
            {
                "ticket": start.data["ticket"],
                "new_password": "BrandNew!2026Pass",
                "new_password_confirm": "BrandNew!2026Pass",
            },
            format="json",
        )
        self.assertEqual(done.status_code, 200, done.data)

        user.refresh_from_db()
        self.assertTrue(user.check_password("BrandNew!2026Pass"))
        self.assertFalse(user.must_change_password)
        self.assertTrue(BlacklistedToken.objects.filter(token__user=user).exists())

        login = self.client.post(
            "/api/auth/login/",
            {"username": "2023-00145", "password": "BrandNew!2026Pass"},
            format="json",
        )
        self.assertEqual(login.status_code, 200)

        # Redeeming the same ticket twice is refused.
        replay = self.client.post(
            "/api/auth/password/reset/confirm/",
            {
                "ticket": start.data["ticket"],
                "new_password": "Another!2026Pass",
                "new_password_confirm": "Another!2026Pass",
            },
            format="json",
        )
        self.assertEqual(replay.status_code, 400)

    def test_reset_is_refused_once_student_access_has_ended(self):
        user = self.make_account()
        user.access_expires_at = timezone.now() - timedelta(days=1)
        user.access_disabled_at = timezone.now()
        user.save(
            update_fields=["access_expires_at", "access_disabled_at", "updated_at"]
        )

        response = self.client.post(
            "/api/auth/password/reset/",
            {"student_id": "2023-00145", "sis_password": "SisPass!2026"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_reset_is_refused_for_a_student_id_without_an_account(self):
        response = self.client.post(
            "/api/auth/password/reset/",
            {"student_id": "2023-00145", "sis_password": "SisPass!2026"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data.get("code"), "no_account")


class NotificationTargetTests(TestCase):
    """The bell must point at the exact object each notice is about.

    These are the routes the web app navigates to, so a wrong value sends a
    reader to an unrelated page instead of the report, thread or inbox entry.
    """

    def setUp(self):
        self.student = make_user(
            "student.target", role=Role.STUDENT, full_name="Student Target"
        )
        from reports.models import Report, ReportType

        self.report = Report.objects.create(
            report_type=ReportType.ANONYMOUS,
            title="A concern for notification routing",
            description="A detailed description of the concern for testing.",
            submitted_by=self.student,
            owning_department="OSAS",
        )

    def target_for(self, **fields):
        from accounts.serializers_manage import NotificationSerializer

        notification = Notification.objects.create(
            user=self.student,
            title=fields.pop("title", "Notice"),
            **fields,
        )
        return NotificationSerializer(notification).data["target"]

    def test_announcement_opens_its_own_page(self):
        self.assertEqual(
            self.target_for(
                kind=Notification.Kind.ANNOUNCEMENT, announcement_id=42
            ),
            "/announcements/42",
        )

    def test_new_message_opens_the_conversation(self):
        self.assertEqual(
            self.target_for(
                kind=Notification.Kind.NEW_MESSAGE, report=self.report
            ),
            f"/messages?report={self.report.pk}",
        )

    def test_coordination_request_opens_the_dashboard_inbox(self):
        self.assertEqual(
            self.target_for(
                kind=Notification.Kind.COORDINATION_REQUESTED, report=self.report
            ),
            f"/dashboard?invite={self.report.pk}",
        )

    def test_report_notice_opens_the_report(self):
        self.assertEqual(
            self.target_for(
                kind=Notification.Kind.COORDINATION_ACCEPTED, report=self.report
            ),
            f"/reports/{self.report.pk}",
        )

    def test_account_notices_open_the_account_page(self):
        self.assertEqual(
            self.target_for(kind=Notification.Kind.SECURITY_ALERT),
            "/account?section=security",
        )
        self.assertEqual(
            self.target_for(kind=Notification.Kind.SYSTEM),
            "/account?section=profile",
        )
        self.assertEqual(
            self.target_for(kind=Notification.Kind.ACCESS_EXPIRING),
            "/account",
        )


class LostNotificationTargetTests(TestCase):
    """A report notice whose report is gone has no destination, not Account."""

    def test_deleted_report_notice_returns_an_empty_target(self):
        from accounts.serializers_manage import NotificationSerializer
        from reports.models import Report, ReportType

        student = make_user("student.lost", role=Role.STUDENT)
        report = Report.objects.create(
            report_type=ReportType.ANONYMOUS,
            title="A concern that will be removed",
            description="A detailed description of the concern for testing.",
            submitted_by=student,
            owning_department="OSAS",
        )
        notification = Notification.objects.create(
            user=student,
            kind=Notification.Kind.NEW_REPORT,
            title="New report",
            report=report,
        )
        report.delete()
        notification.refresh_from_db()
        data = NotificationSerializer(notification).data
        self.assertEqual(data["target"], "")
        self.assertFalse(data["can_open"])
