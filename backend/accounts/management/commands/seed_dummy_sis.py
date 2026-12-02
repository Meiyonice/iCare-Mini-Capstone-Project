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

from accounts.services import sync_student_access
from sis.models import EnrollmentStatus, StudentRecord

DEMO_PASSWORD = "Sis@2026"
ADMIN_USERNAME = "ADM-2026-001"
ADMIN_PASSWORD = "iCareAdmin@2026"
STAFF_USERNAME = "STF-2026-0001"
STAFF_PASSWORD = "Staff@2026"
COORDINATOR_USERNAME = "CRD-2026-001"
COORDINATOR_PASSWORD = "Coordinator@2026"
STUDENT_USERNAME = "STU-2026-0001"
STUDENT_PASSWORD = "Student@2026"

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
            help=f"Also create/update the demo staff account ({STAFF_USERNAME}).",
        )
        parser.add_argument(
            "--with-coordinator",
            action="store_true",
            help=f"Also create/update the demo coordinator account ({COORDINATOR_USERNAME}).",
        )
        parser.add_argument(
            "--with-student",
            action="store_true",
            help=f"Also create/update a ready-to-use demo student ({STUDENT_USERNAME}).",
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
            admin.is_active = True
            admin.deleted_at = None
            admin.must_change_password = False
            # Demo bootstrap only: the safeguarding permission is explicit and
            # auditable, never implied by the administrator role.
            admin.safeguarding_approver = True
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
            staff.is_superuser = False
            staff.is_active = True
            staff.deleted_at = None
            staff.must_change_password = False
            staff.set_password(STAFF_PASSWORD)
            staff.save()
            self.stdout.write(
                self.style.SUCCESS(
                    f"Staff account {'created' if made else 'updated'}: "
                    f"{STAFF_USERNAME} / {STAFF_PASSWORD}"
                )
            )

        if options["with_coordinator"]:
            User = get_user_model()
            coordinator, made = User.objects.get_or_create(
                username=COORDINATOR_USERNAME,
                defaults={"role": "coordinator", "full_name": "iCare Coordinator"},
            )
            coordinator.role = "coordinator"
            coordinator.full_name = "iCare Coordinator"
            coordinator.department = "Student Affairs"
            coordinator.position = "Student Affairs Coordinator"
            coordinator.is_staff = False
            coordinator.is_superuser = False
            coordinator.is_active = True
            coordinator.deleted_at = None
            coordinator.must_change_password = False
            # Demo bootstrap only, same explicit grant as the administrator.
            coordinator.safeguarding_approver = True
            coordinator.set_password(COORDINATOR_PASSWORD)
            coordinator.save()
            self.stdout.write(
                self.style.SUCCESS(
                    f"Coordinator account {'created' if made else 'updated'}: "
                    f"{COORDINATOR_USERNAME} / {COORDINATOR_PASSWORD}"
                )
            )

        if options["with_student"]:
            User = get_user_model()
            student, made = User.objects.get_or_create(
                username=STUDENT_USERNAME,
                defaults={"role": "student", "full_name": "Ana Reyes"},
            )
            if student.student_record_id is None:
                record = (
                    StudentRecord.objects.filter(
                        enrollment_status=EnrollmentStatus.ACTIVE,
                        icare_account__isnull=True,
                    )
                    .order_by("student_id")
                    .first()
                )
                if record is not None:
                    student.student_record = record
                    student.full_name = record.full_name
            student.role = "student"
            student.is_staff = False
            student.is_superuser = False
            student.is_active = True
            student.deleted_at = None
            student.must_change_password = False
            student.set_password(STUDENT_PASSWORD)
            student.save()
            sync_student_access(student)
            self.stdout.write(
                self.style.SUCCESS(
                    f"Student account {'created' if made else 'updated'}: "
                    f"{STUDENT_USERNAME} / {STUDENT_PASSWORD}"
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
        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("Ready-to-use iCare logins"))
        self.stdout.write(f"  Administrator  {ADMIN_USERNAME} / {ADMIN_PASSWORD}")
        self.stdout.write(f"  Coordinator    {COORDINATOR_USERNAME} / {COORDINATOR_PASSWORD}")
        self.stdout.write(f"  Staff          {STAFF_USERNAME} / {STAFF_PASSWORD}")
        self.stdout.write(f"  Student        {STUDENT_USERNAME} / {STUDENT_PASSWORD}")
        self.stdout.write(
            "  (Run with --with-admin --with-coordinator --with-staff --with-student "
            "to create every demo login.)"
        )
        self.stdout.write(
            "Only Active / Currently Enrolled students can register (2023-00101, "
            "2023-00102, 2023-00103)."
        )
        self.stdout.write(
            "Verify those against POST /api/auth/sis/verify/, then register at "
            "POST /api/auth/register/."
        )
