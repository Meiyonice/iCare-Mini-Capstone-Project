"""
Seed the simulated SIS with demo students and print their credentials.

    python manage.py seed_dummy_sis
    python manage.py seed_dummy_sis --with-admin
    python manage.py seed_dummy_sis --reset-passwords

Demo-only convenience for presentations. The records are idempotent: running the
command again refreshes the enrollment dates so the demo stays meaningful as
days pass. Passwords are hashed before saving; this command is the only place
they are shown in clear text.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from sis.models import EnrollmentStatus, StudentRecord

DEMO_PASSWORD = "Sis@2026"
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "iCareAdmin@2026"
STAFF_USERNAME = "personnel"
STAFF_PASSWORD = "Staff@2026"

# student_id, full name, program, year, status, days since the status took effect
DEMO_STUDENTS = [
    ("2023-00101", "Ana Reyes", "BS Information Technology", "3rd Year", EnrollmentStatus.ACTIVE, None),
    ("2023-00102", "Mark Villanueva", "BS Computer Science", "2nd Year", EnrollmentStatus.ACTIVE, None),
    ("2023-00103", "Grace Lim", "BS Education", "4th Year", EnrollmentStatus.ACTIVE, None),
    ("2022-00205", "Bea Santos", "BS Nursing", "4th Year", EnrollmentStatus.GRADUATED, 10),
    ("2022-00206", "Carlo Dizon", "BS Accountancy", "4th Year", EnrollmentStatus.GRADUATED, 45),
    ("2024-00310", "Diego Cruz", "BS Civil Engineering", "1st Year", EnrollmentStatus.DROPPED, 3),
    ("2024-00311", "Elena Ramos", "BS Psychology", "2nd Year", EnrollmentStatus.EXPELLED, 20),
    ("2021-00401", "Faith Mendoza", "BS Biology", "4th Year", EnrollmentStatus.OTHER_TERMINATION, 0),
]


class Command(BaseCommand):
    help = "Create/refresh demo students in the simulated SIS and show their credentials."

    def add_arguments(self, parser):
        parser.add_argument(
            "--with-admin",
            action="store_true",
            help=f"Also create/update the demo administrator ({ADMIN_USERNAME}).",
        )
        parser.add_argument(
            "--with-staff",
            action="store_true",
            help=f"Also create/update the demo personnel account ({STAFF_USERNAME}).",
        )
        parser.add_argument(
            "--reset-passwords",
            action="store_true",
            help="Reset every demo student's SIS password to the shared demo password.",
        )

    def handle(self, *args, **options):
        today = timezone.localdate()
        created = updated = 0

        for student_id, full_name, program, year, status, days_ago in DEMO_STUDENTS:
            effective = today - timedelta(days=days_ago) if days_ago is not None else None
            record, was_created = StudentRecord.objects.get_or_create(
                student_id=student_id,
                defaults={"full_name": full_name},
            )
            record.full_name = full_name
            record.program = program
            record.year_level = year
            record.enrollment_status = status
            record.status_effective_date = effective
            if was_created or options["reset_passwords"] or not record.sis_password_hash:
                record.set_sis_password(DEMO_PASSWORD)
            record.save()

            if was_created:
                created += 1
            else:
                updated += 1

        if options["with_admin"]:
            User = get_user_model()
            admin, made = User.objects.get_or_create(
                username=ADMIN_USERNAME,
                defaults={"role": "admin", "full_name": "iCare Administrator"},
            )
            admin.is_staff = True
            admin.is_superuser = True
            admin.role = "admin"
            admin.set_password(ADMIN_PASSWORD)
            admin.save()
            self.stdout.write(
                self.style.SUCCESS(
                    f"Administrator {'created' if made else 'updated'}: "
                    f"{ADMIN_USERNAME} / {ADMIN_PASSWORD}"
                )
            )

        if options["with_staff"]:
            User = get_user_model()
            staff, made = User.objects.get_or_create(
                username=STAFF_USERNAME,
                defaults={"role": "personnel", "full_name": "Guidance Staff"},
            )
            staff.role = "personnel"
            staff.full_name = "Guidance Staff"
            staff.department = "Guidance Office"
            staff.position = "Guidance Counselor"
            staff.is_staff = False
            staff.set_password(STAFF_PASSWORD)
            staff.save()
            self.stdout.write(
                self.style.SUCCESS(
                    f"Personnel account {'created' if made else 'updated'}: "
                    f"{STAFF_USERNAME} / {STAFF_PASSWORD}"
                )
            )

        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("Simulated SIS - demo student accounts"))
        self.stdout.write(
            f"{'Student ID':<12} {'Name':<18} {'Status':<32} {'Effective':<12} "
            f"{'iCare access':<16} Password"
        )
        self.stdout.write("-" * 110)

        for student_id, *_ in DEMO_STUDENTS:
            record = StudentRecord.objects.get(student_id=student_id)
            account = record.linked_account
            effective = (
                record.status_effective_date.isoformat()
                if record.status_effective_date
                else "-"
            )
            if account is None:
                access = "not registered"
            elif account.access_expires_at is None:
                access = "no expiry"
            else:
                access = "until " + timezone.localtime(
                    account.access_expires_at
                ).strftime("%Y-%m-%d")
            self.stdout.write(
                f"{record.student_id:<12} {record.full_name:<18} "
                f"{record.get_enrollment_status_display():<32} "
                f"{effective:<12} {access:<16} {DEMO_PASSWORD}"
            )

        self.stdout.write("-" * 110)
        self.stdout.write(self.style.SUCCESS(f"{created} created, {updated} refreshed."))
        self.stdout.write(
            "Only Active / Currently Enrolled students can register (2023-00101, "
            "2023-00102, 2023-00103)."
        )
        self.stdout.write(
            "Verify those against POST /api/auth/sis/verify/, then register at "
            "POST /api/auth/register/."
        )
