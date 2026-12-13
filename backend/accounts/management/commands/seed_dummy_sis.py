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
from accounts import demo as demo_accounts
from accounts.password_policy import stamp
from sis.models import EnrollmentStatus, StudentRecord

# The demonstration accounts live in accounts/demo.py, which also serves the
# sign-in cards on both clients. The passwords there meet the current policy.
DEMO_PASSWORD = "Sis@2026"
ADMIN_USERNAME = demo_accounts.DEMO_ADMIN["username"]
ADMIN_PASSWORD = demo_accounts.DEMO_ADMIN["password"]
STAFF_PASSWORD = demo_accounts.DEMO_STAFF_PASSWORD
STUDENT_USERNAME = demo_accounts.DEMO_STUDENT_ID
STUDENT_PASSWORD = demo_accounts.DEMO_STUDENT_PASSWORD
DEMO_PERSONNEL = demo_accounts.DEMO_PERSONNEL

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
    ("2023-00104", "Noel Pascual", "BS Information Technology", "3rd Year", EnrollmentStatus.ACTIVE, None),
    ("2023-00105", "Liza Fernandez", "BS Computer Science", "2nd Year", EnrollmentStatus.ACTIVE, None),
    ("2024-00312", "Marco Bautista", "BS Accountancy", "1st Year", EnrollmentStatus.ACTIVE, None),
    ("2024-00313", "Jasmine Tan", "BS Nursing", "2nd Year", EnrollmentStatus.ACTIVE, None),
    ("2022-00207", "Paolo Reyes", "BS Education", "4th Year", EnrollmentStatus.ACTIVE, None),
    ("2023-00106", "Rina Dela Cruz", "BS Psychology", "3rd Year", EnrollmentStatus.ACTIVE, None),
    ("2024-00314", "Samuel Garcia", "BS Civil Engineering", "1st Year", EnrollmentStatus.ACTIVE, None),
    ("2024-00316", "Sofia Villanueva", "BS Education", "1st Year", EnrollmentStatus.ACTIVE, None),
    ("2021-00402", "Mika Aquino", "BS Biology", "4th Year", EnrollmentStatus.GRADUATED, 15),
    ("2022-00208", "Angelo Navarro", "BS Accountancy", "4th Year", EnrollmentStatus.GRADUATED, 60),
    ("2024-00315", "Patricia Lim", "BS Tourism", "2nd Year", EnrollmentStatus.DROPPED, 7),
    ("2023-00107", "Kevin Mercado", "BS Information Technology", "3rd Year", EnrollmentStatus.OTHER_TERMINATION, 5),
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
            "--with-department-staff",
            action="store_true",
            help="Also create/update one demo personnel account per office.",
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
        # Filled in if the demo student is created; the summary prints the
        # account's real sign-in name rather than the fallback constant.
        demo_student_username = None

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
            admin.department = demo_accounts.DEMO_ADMIN["department"]
            admin.position = demo_accounts.DEMO_ADMIN["position"]
            admin.set_password(ADMIN_PASSWORD)
            stamp(admin)
            admin.save()
            self.stdout.write(
                self.style.SUCCESS(
                    f"Administrator {'created' if made else 'updated'}: "
                    f"{ADMIN_USERNAME} / {ADMIN_PASSWORD}"
                )
            )

        if options["with_department_staff"]:
            User = get_user_model()
            for username, office, full_name, position in DEMO_PERSONNEL:
                person, made = User.objects.get_or_create(
                    username=username,
                    defaults={"role": "personnel", "full_name": full_name},
                )
                person.role = "personnel"
                person.full_name = full_name
                person.department = office
                person.position = position
                person.is_staff = False
                person.is_superuser = False
                person.is_active = True
                person.deleted_at = None
                person.must_change_password = False
                person.set_password(STAFF_PASSWORD)
                stamp(person)
                person.save()
                self.stdout.write(
                    self.style.SUCCESS(
                        f"Personnel {'created' if made else 'updated'}: "
                        f"{username} / {STAFF_PASSWORD} ({office})"
                    )
                )

        if options["with_student"]:
            User = get_user_model()
            # Students sign in with their Student ID, so resolve the SIS record
            # first and reuse whatever account is already linked to it —
            # including one still carrying the old demo username.
            record = (
                StudentRecord.objects.filter(
                    enrollment_status=EnrollmentStatus.ACTIVE,
                    icare_account__isnull=True,
                )
                .order_by("student_id")
                .first()
            )
            if record is None:
                record = (
                    StudentRecord.objects.filter(icare_account__isnull=False)
                    .order_by("student_id")
                    .first()
                )
            if record is None:
                self.stdout.write(
                    self.style.WARNING(
                        "No SIS student record is available for the demo student account."
                    )
                )
            else:
                student = record.linked_account or User.objects.filter(
                    username=STUDENT_USERNAME, role="student"
                ).first()
                made = student is None
                if student is None:
                    student = User(username=record.student_id)
                student.username = record.student_id
                student.student_record = record
                student.full_name = record.full_name
                student.role = "student"
                student.is_staff = False
                student.is_superuser = False
                student.is_active = True
                student.deleted_at = None
                student.must_change_password = False
                student.set_password(STUDENT_PASSWORD)
                stamp(student)
                student.save()
                sync_student_access(student)
                self.stdout.write(
                    self.style.SUCCESS(
                        f"Student account {'created' if made else 'updated'}: "
                        f"{student.username} / {STUDENT_PASSWORD}"
                    )
                )
                demo_student_username = student.username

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
        for username, office, _name, _position in DEMO_PERSONNEL:
            self.stdout.write(f"  {office:<12} {username} / {STAFF_PASSWORD}")
        # The student signs in with their Student ID, which is not necessarily the
        # constant above (an existing linked account keeps its username).
        self.stdout.write(
            f"  Student        {demo_student_username or STUDENT_USERNAME} / {STUDENT_PASSWORD}"
        )
        self.stdout.write(
            "  (Run with --with-admin --with-department-staff --with-student "
            "to create every demo login.)"
        )
        self.stdout.write(
            "Only Active / Currently Enrolled students can register; use any "
            "Active ID listed above, then verify at POST /api/auth/sis/verify/ "
            "and register at POST /api/auth/register/."
        )
