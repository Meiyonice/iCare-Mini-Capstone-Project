"""
Daily job: recompute student access and queue the expiry notifications.

Run it from cron / Windows Task Scheduler once a day, or manually:

    python manage.py sync_student_access

Idempotent — running it twice in a day does not duplicate notifications, and it
never deletes accounts or reports. Student access is also re-checked at login and
on every authenticated request, so a late run can never leave someone with
access they should not have.
"""

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import Role, SystemSettings, User
from accounts.services import (
    compute_access_expires_at,
    create_access_notifications,
    sync_student_access,
)


class Command(BaseCommand):
    help = "Recompute student access expiry and create due access notifications."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would happen without writing anything.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        today = timezone.localdate()
        # Loaded once and threaded through, so the job stays at a couple of
        # queries per student instead of re-reading settings each time.
        settings_obj = SystemSettings.load()

        students = (
            User.objects.filter(role=Role.STUDENT, student_record__isnull=False)
            .select_related("student_record")
        )

        checked = 0
        newly_expired = 0
        notified = 0

        for user in students.iterator():
            checked += 1
            was_disabled = user.access_disabled_at is not None

            if dry_run:
                expiry = compute_access_expires_at(user.student_record, settings_obj)
                if expiry is not None and expiry <= timezone.now() and not was_disabled:
                    newly_expired += 1
                continue

            with transaction.atomic():
                sync_student_access(user, settings_obj=settings_obj)
                created = create_access_notifications(
                    user, today=today, settings_obj=settings_obj
                )
            notified += len(created)
            if user.access_disabled_at is not None and not was_disabled:
                newly_expired += 1

        mode = "DRY RUN — " if dry_run else ""
        self.stdout.write(
            self.style.SUCCESS(
                f"{mode}checked {checked} student account(s), "
                f"{newly_expired} newly expired, {notified} notification(s) created."
            )
        )
