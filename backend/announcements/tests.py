"""Announcements: multi-group audiences, delivery, read state and revocation."""

from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import Notification, Role, User
from announcements.models import ALL_AUDIENCES, Announcement, Audience, Kind


def make_user(username, role=Role.PERSONNEL, **extra):
    return User.objects.create_user(
        username=username,
        password="StrongPass!2026",
        role=role,
        full_name=extra.pop("full_name", username.title()),
        **extra,
    )


class AnnouncementTests(APITestCase):
    def setUp(self):
        self.admin = make_user("admin.ann", role=Role.ADMIN)
        self.admin2 = make_user("admin.ann2", role=Role.ADMIN)
        self.coordinator = make_user("coord.ann", role=Role.COORDINATOR)
        self.staff = make_user("staff.ann")
        self.staff2 = make_user("staff.ann2")
        self.student = make_user("student.ann", role=Role.STUDENT)

    def create(self, **payload):
        body = {
            "title": "Scheduled maintenance",
            "body": "iCare is unavailable on Saturday from 8pm to 10pm.",
            "audiences": list(ALL_AUDIENCES),
            "kind": Kind.MAINTENANCE,
            "publish": True,
        }
        body.update(payload)
        self.client.force_authenticate(user=self.admin)
        return self.client.post("/api/announcements/", body, format="json")

    def notification_users(self, announcement):
        return set(
            Notification.objects.filter(announcement_id=announcement.pk).values_list(
                "user_id", flat=True
            )
        )

    def test_admin_can_publish_to_all_users(self):
        response = self.create()
        self.assertEqual(response.status_code, 201, response.data)
        announcement = Announcement.objects.get()
        self.assertTrue(announcement.is_published)
        self.assertEqual(announcement.audience_label, "All users")
        self.assertEqual(
            self.notification_users(announcement),
            {self.admin.pk, self.admin2.pk, self.coordinator.pk, self.staff.pk,
             self.staff2.pk, self.student.pk},
        )
        notification = Notification.objects.get(user=self.staff)
        self.assertEqual(notification.kind, Notification.Kind.MAINTENANCE)
        self.assertIn("Saturday", notification.body)

    def test_staff_only_audience_excludes_coordinators_and_admins(self):
        self.create(audiences=[Audience.STAFF])
        announcement = Announcement.objects.get()
        self.assertEqual(self.notification_users(announcement), {self.staff.pk, self.staff2.pk})
        self.assertEqual(announcement.audience_label, "Staff only")

    def test_students_only_audience(self):
        self.create(audiences=[Audience.STUDENTS])
        announcement = Announcement.objects.get()
        self.assertEqual(self.notification_users(announcement), {self.student.pk})

    def test_coordinators_only_audience(self):
        self.create(audiences=[Audience.COORDINATORS])
        announcement = Announcement.objects.get()
        self.assertEqual(self.notification_users(announcement), {self.coordinator.pk})

    def test_multiple_audiences_are_combined(self):
        self.create(audiences=[Audience.STUDENTS, Audience.STAFF])
        announcement = Announcement.objects.get()
        self.assertEqual(
            self.notification_users(announcement),
            {self.student.pk, self.staff.pk, self.staff2.pk},
        )
        self.assertEqual(announcement.audience_label, "Students and staff")
        self.assertEqual(
            announcement.audience_list, [Audience.STUDENTS, Audience.STAFF]
        )

    def test_audience_list_cannot_be_empty(self):
        response = self.create(audiences=[])
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Announcement.objects.exists())

    def test_unknown_audience_is_rejected(self):
        response = self.create(audiences=["parents"])
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Announcement.objects.exists())

    def test_republishing_does_not_duplicate_notifications(self):
        self.create()
        announcement = Announcement.objects.get()
        before = Notification.objects.filter(announcement_id=announcement.pk).count()
        response = self.client.post(f"/api/announcements/{announcement.pk}/publish/")
        self.assertEqual(response.status_code, 200)
        after = Notification.objects.filter(announcement_id=announcement.pk).count()
        self.assertEqual(before, after)

    def test_staff_and_coordinators_cannot_create_announcements(self):
        for user in (self.staff, self.coordinator):
            self.client.force_authenticate(user=user)
            response = self.client.post(
                "/api/announcements/",
                {
                    "title": "Hi",
                    "body": "Everyone",
                    "audiences": list(ALL_AUDIENCES),
                },
                format="json",
            )
            self.assertEqual(response.status_code, 403, user.username)
        self.assertFalse(Announcement.objects.exists())

    def test_non_recipient_cannot_read_the_announcement(self):
        self.create(audiences=[Audience.STAFF])
        announcement = Announcement.objects.get()
        self.client.force_authenticate(user=self.coordinator)
        self.assertEqual(
            self.client.get(f"/api/announcements/{announcement.pk}/").status_code, 404
        )
        listing = self.client.get("/api/announcements/")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data["count"], 0)
        self.client.force_authenticate(user=self.staff)
        self.assertEqual(
            self.client.get(f"/api/announcements/{announcement.pk}/").status_code, 200
        )

    def test_student_can_read_announcements_addressed_to_students(self):
        # Students are a delivery audience, so the notice they were notified
        # about must be readable by them, not only by staff.
        self.create(audiences=[Audience.STUDENTS])
        announcement = Announcement.objects.get()
        self.client.force_authenticate(user=self.student)

        listing = self.client.get("/api/announcements/")
        self.assertEqual(listing.status_code, 200, listing.data)
        self.assertEqual(listing.data["count"], 1)

        detail = self.client.get(f"/api/announcements/{announcement.pk}/")
        self.assertEqual(detail.status_code, 200, detail.data)
        self.assertEqual(detail.data["title"], announcement.title)

        response = self.client.post(
            "/api/announcements/",
            {
                "title": "Student notice",
                "body": "Students cannot publish.",
                "audiences": [Audience.STUDENTS],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_student_cannot_read_an_announcement_outside_their_audience(self):
        self.create(audiences=[Audience.STAFF])
        announcement = Announcement.objects.get()
        self.client.force_authenticate(user=self.student)
        self.assertEqual(self.client.get("/api/announcements/").data["count"], 0)
        self.assertEqual(
            self.client.get(f"/api/announcements/{announcement.pk}/").status_code, 404
        )

    def test_reading_marks_the_notification_read(self):
        self.create()
        announcement = Announcement.objects.get()
        notification = Notification.objects.get(user=self.staff)
        self.client.force_authenticate(user=self.staff)
        unread = self.client.get("/api/notifications/unread-count/")
        self.assertEqual(unread.data["unread"], 1)
        self.client.post(f"/api/notifications/{notification.pk}/read/")
        unread = self.client.get("/api/notifications/unread-count/")
        self.assertEqual(unread.data["unread"], 0)

    def test_archived_announcement_leaves_lists_but_stays_readable(self):
        self.create()
        announcement = Announcement.objects.get()
        self.client.force_authenticate(user=self.admin)
        self.assertEqual(
            self.client.post(f"/api/announcements/{announcement.pk}/archive/").status_code,
            200,
        )
        self.client.force_authenticate(user=self.staff)
        self.assertEqual(self.client.get("/api/announcements/").data["count"], 0)
        self.assertEqual(
            self.client.get(f"/api/announcements/{announcement.pk}/").status_code, 200
        )

    def test_draft_is_hidden_from_recipients_until_published(self):
        response = self.create(publish=False)
        self.assertEqual(response.status_code, 201)
        announcement = Announcement.objects.get()
        self.assertFalse(announcement.is_published)
        self.assertEqual(Notification.objects.count(), 0)
        self.client.force_authenticate(user=self.staff)
        self.assertEqual(
            self.client.get(f"/api/announcements/{announcement.pk}/").status_code, 404
        )

    def test_admin_everything_includes_drafts_and_published(self):
        self.create(publish=False, title="Still a draft")
        self.create(title="Live now")
        self.client.force_authenticate(user=self.admin)
        response = self.client.get("/api/announcements/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 2)
        drafts = self.client.get("/api/announcements/?status=draft")
        self.assertEqual(drafts.data["count"], 1)

    def test_editing_audience_after_publishing_syncs_delivery(self):
        self.create(audiences=[Audience.STAFF])
        announcement = Announcement.objects.get()
        self.client.force_authenticate(user=self.admin)

        response = self.client.patch(
            f"/api/announcements/{announcement.pk}/",
            {"audiences": [Audience.STUDENTS, Audience.STAFF]},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(
            Notification.objects.filter(
                announcement_id=announcement.pk, user=self.student
            ).exists()
        )

        response = self.client.patch(
            f"/api/announcements/{announcement.pk}/",
            {"audiences": [Audience.STUDENTS]},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(
            Notification.objects.filter(
                announcement_id=announcement.pk, user=self.staff
            ).exists()
        )
        self.assertTrue(
            Notification.objects.filter(
                announcement_id=announcement.pk, user=self.student
            ).exists()
        )

    def test_published_announcement_can_be_corrected(self):
        self.create()
        announcement = Announcement.objects.get()
        response = self.client.patch(
            f"/api/announcements/{announcement.pk}/",
            {"body": "Maintenance now starts at 9pm."},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        announcement.refresh_from_db()
        self.assertEqual(announcement.body, "Maintenance now starts at 9pm.")
        self.assertTrue(announcement.updated_after_publish)

    def test_revoke_removes_notifications_and_recipient_access(self):
        self.create(audiences=[Audience.STAFF])
        announcement = Announcement.objects.get()
        self.client.force_authenticate(user=self.admin)
        response = self.client.post(f"/api/announcements/{announcement.pk}/revoke/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["notifications_removed"], 2)
        announcement.refresh_from_db()
        self.assertTrue(announcement.is_revoked)
        self.assertEqual(Notification.objects.filter(announcement_id=announcement.pk).count(), 0)

        self.client.force_authenticate(user=self.staff)
        self.assertEqual(self.client.get("/api/announcements/").data["count"], 0)
        self.assertEqual(
            self.client.get(f"/api/announcements/{announcement.pk}/").status_code, 404
        )

        self.client.force_authenticate(user=self.admin)
        detail = self.client.get(f"/api/announcements/{announcement.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertTrue(detail.data["is_revoked"])
        self.assertFalse(detail.data["can_revoke"])

    def test_only_administrators_can_revoke(self):
        self.create()
        announcement = Announcement.objects.get()
        self.client.force_authenticate(user=self.coordinator)
        response = self.client.post(f"/api/announcements/{announcement.pk}/revoke/")
        self.assertEqual(response.status_code, 403)
        announcement.refresh_from_db()
        self.assertFalse(announcement.is_revoked)

    def test_a_draft_cannot_be_revoked(self):
        self.create(publish=False)
        announcement = Announcement.objects.get()
        response = self.client.post(f"/api/announcements/{announcement.pk}/revoke/")
        self.assertEqual(response.status_code, 400)
        announcement.refresh_from_db()
        self.assertFalse(announcement.is_revoked)

    def test_a_revoked_announcement_cannot_be_republished_or_edited(self):
        self.create()
        announcement = Announcement.objects.get()
        self.client.post(f"/api/announcements/{announcement.pk}/revoke/")
        response = self.client.post(f"/api/announcements/{announcement.pk}/publish/")
        self.assertEqual(response.status_code, 400)
        response = self.client.patch(
            f"/api/announcements/{announcement.pk}/",
            {"body": "Trying to rewrite a withdrawn notice."},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_maintenance_window_is_validated(self):
        now = timezone.now()
        response = self.create(
            maintenance_start=now.isoformat(),
            maintenance_expected_end=(now - timedelta(hours=1)).isoformat(),
        )
        self.assertEqual(response.status_code, 400)

    def test_announcement_is_never_deleted(self):
        self.create()
        announcement = Announcement.objects.get()
        self.assertEqual(
            self.client.delete(f"/api/announcements/{announcement.pk}/").status_code, 405
        )
        self.assertTrue(Announcement.objects.filter(pk=announcement.pk).exists())
