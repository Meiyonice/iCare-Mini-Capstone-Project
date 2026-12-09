"""Create realistic demonstration reports for every office.

    python manage.py seed_demo_reports

The reports are presentation data only. The command refuses to run when the
backend is not in DEBUG mode (unless ``--force`` is passed explicitly), and it
is idempotent: a sample whose title already exists is left untouched, so running
it again never duplicates a case.

Each sample is routed through the same catalog and involvement helpers the API
uses, so the offices shown on the dashboard are the offices the routing rules
really produce. Some samples carry a clearly labelled development image as
evidence; it is drawn under ``media/demo/`` so it can never be mistaken for a
real upload.
"""

import textwrap
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont

from accounts.departments import label as department_label
from accounts.models import Role, User
from reports.catalog import routing_for
from reports.coordination import setup_involvements
from reports.models import (
    AttachmentKind,
    Category,
    Priority,
    Report,
    ReportAttachment,
    ReportMessage,
    ReportStatus,
    ReportType,
    SenderRole,
)
from reports.serializers import create_status_entry

# One sample per office, plus multi-tag and staff-involved cases. `age` is in
# days so the dashboard trend has something believable to draw.
SAMPLES = [
    {
        "key": "gad-harassment",
        "title": "Repeated inappropriate comments in the laboratory",
        "description": (
            "During our afternoon laboratory sessions, a classmate keeps making "
            "unwanted comments about my appearance and refuses to stop when I ask. "
            "Two other students have noticed. I would like the office to talk to the "
            "class so this does not continue."
        ),
        "categories": ["harassment"],
        "report_type": ReportType.ANONYMOUS,
        "status": ReportStatus.IN_PROGRESS,
        "priority": Priority.HIGH,
        "age": 6,
        "staff_involved": False,
        "evidence": True,
        "student_message": "I can describe the exact dates if that helps. I am not comfortable naming anyone in public.",
        "staff_message": "Thank you for reporting this. We have started gathering details and will speak with the class adviser.",
        "staff_department": "GAD",
    },
    {
        "key": "guidance-bullying",
        "title": "Group chat used to exclude and mock a classmate",
        "description": (
            "A group chat for our section has been used to post edited photos and "
            "jokes about a classmate. The messages are deleted quickly, but several "
            "students have screenshots. The classmate has started missing classes."
        ),
        "categories": ["bullying"],
        "report_type": ReportType.CONFIDENTIAL,
        "status": ReportStatus.UNDER_REVIEW,
        "priority": Priority.NORMAL,
        "age": 4,
        "staff_involved": False,
        "evidence": None,
        "student_message": "I can share the screenshots with the Guidance Office privately.",
        "staff_message": "We received your report and will coordinate with the class adviser and OSAS.",
        "staff_department": "GUIDANCE",
    },
    {
        "key": "registrar-grades",
        "title": "Missing grade for a completed subject",
        "description": (
            "My grade for last semester's major subject still shows as incomplete in "
            "the portal even though I submitted every requirement. I need it corrected "
            "before the enrolment period closes."
        ),
        "categories": ["academic-concerns"],
        "report_type": ReportType.CONFIDENTIAL,
        "status": ReportStatus.AWAITING_INFO,
        "priority": Priority.NORMAL,
        "age": 9,
        "staff_involved": False,
        "evidence": None,
        "student_message": "My student number is on the attached enrolment slip.",
        "staff_message": "Please confirm the subject code and section so we can trace the record.",
        "staff_department": "REGISTRAR",
    },
    {
        "key": "osas-facility",
        "title": "Broken railing along the covered walkway",
        "description": (
            "The railing beside the covered walkway near the gym has been loose for "
            "two weeks. Students lean on it while waiting for the shuttle, and a "
            "section is now completely detached."
        ),
        "categories": ["facility-safety"],
        "report_type": ReportType.ANONYMOUS,
        "status": ReportStatus.SUBMITTED,
        "priority": Priority.HIGH,
        "age": 2,
        "staff_involved": False,
        "evidence": True,
        "student_message": "The loose part is closest to the second lamp post.",
        "staff_message": "",
        "staff_department": "OSAS",
    },
    {
        "key": "deans-personnel",
        "title": "Teacher consistently arrives late to first period",
        "description": (
            "Our first-period teacher has arrived 15 to 20 minutes late almost every "
            "day this month. The class loses instruction time and no substitute is "
            "assigned. We have raised it with the class president but nothing changed."
        ),
        "categories": ["personnel-concerns"],
        "report_type": ReportType.ANONYMOUS,
        "status": ReportStatus.RESOLVED,
        "priority": Priority.NORMAL,
        "age": 21,
        "staff_involved": True,
        "evidence": None,
        "student_message": "Several sections have the same schedule, so other students can confirm this.",
        "staff_message": "The Dean's Office has spoken with the faculty member and the schedule is being adjusted.",
        "staff_department": "DEANS",
    },
    {
        "key": "osas-threats",
        "title": "Threats after a basketball game",
        "description": (
            "After the intramural game, a group from another section waited outside "
            "the gym and threatened a player from our team. The guard intervened, but "
            "the group returned the next day."
        ),
        "categories": ["violence-or-threats", "bullying"],
        "report_type": ReportType.CONFIDENTIAL,
        "status": ReportStatus.IN_PROGRESS,
        "priority": Priority.CRITICAL,
        "age": 3,
        "staff_involved": False,
        "evidence": None,
        "student_message": "The guard on duty that afternoon saw what happened.",
        "staff_message": "Security has been notified and we are reviewing the gym entrance logs.",
        "staff_department": "OSAS",
    },
    {
        "key": "deans-multi-tag",
        "title": "Faculty member makes discriminatory remarks in class",
        "description": (
            "A faculty member repeatedly makes comments about students' provincial "
            "backgrounds and tells jokes about gender. Students who object are told "
            "they are too sensitive. This happens in a required subject, so we cannot "
            "avoid the class."
        ),
        "categories": ["harassment", "personnel-concerns"],
        "report_type": ReportType.ANONYMOUS,
        "status": ReportStatus.UNDER_REVIEW,
        "priority": Priority.HIGH,
        "age": 5,
        "staff_involved": True,
        "evidence": None,
        "student_message": "Two sections have experienced the same remarks.",
        "staff_message": "The Dean's Office is reviewing this with the faculty member concerned.",
        "staff_department": "DEANS",
    },
    {
        "key": "guidance-closed",
        "title": "Student distressed after a family emergency",
        "description": (
            "A classmate has been visibly distressed and has missed several days of "
            "class after a family emergency. Their close friends are worried and do not "
            "know how to help."
        ),
        "categories": ["bullying"],
        "report_type": ReportType.CONFIDENTIAL,
        "status": ReportStatus.CLOSED,
        "priority": Priority.NORMAL,
        "age": 30,
        "staff_involved": False,
        "evidence": None,
        "student_message": "Please check on them discreetly.",
        "staff_message": "The student has been connected with a counsellor. The case is closed with their consent.",
        "staff_department": "GUIDANCE",
    },
]

MESSAGE_GAP = timedelta(hours=6)

EVIDENCE_DIR = "demo/evidence"


def write_evidence_image(media_root, key, caption):
    """Draw a valid, clearly-marked evidence image for a demonstration report.

    A real upload would be a photo; this one is drawn so the sample data stays
    self-contained and obviously not a real student's file. The path is
    relative to ``MEDIA_ROOT`` so it can be stored on ``ReportAttachment.file``
    exactly like an uploaded file.
    """
    relative = f"{EVIDENCE_DIR}/{key}.png"
    path = Path(media_root) / relative
    if path.exists():
        return relative

    path.parent.mkdir(parents=True, exist_ok=True)
    width, height = 1000, 700
    top, bottom = (243, 238, 252), (219, 229, 246)
    image = Image.new("RGB", (width, height), top)
    draw = ImageDraw.Draw(image)
    for y in range(height):
        blend = y / (height - 1)
        draw.line(
            [(0, y), (width, y)],
            fill=tuple(round(a + (b - a) * blend) for a, b in zip(top, bottom)),
        )

    title_font = ImageFont.load_default(size=52)
    caption_font = ImageFont.load_default(size=30)
    note_font = ImageFont.load_default(size=24)
    muted = (92, 84, 112)

    draw.text((60, 70), "Sample evidence", font=title_font, fill=(73, 52, 118))
    y = 170
    for line in textwrap.wrap(caption, width=38):
        draw.text((60, y), line, font=caption_font, fill=(45, 45, 55))
        y += 42
    draw.text(
        (60, height - 70),
        "Development data - not a real photo",
        font=note_font,
        fill=muted,
    )
    image.save(path, format="PNG", optimize=True)
    return relative


class Command(BaseCommand):
    help = "Create idempotent demonstration reports for every office (development only)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="Allow seeding even when DEBUG is off. Never use this on a real deployment.",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG and not options["force"]:
            raise CommandError(
                "Demo reports are development data. Run the backend with DEBUG=True "
                "or pass --force if you are certain this is a disposable environment."
            )

        students = list(
            User.objects.filter(
                role=Role.STUDENT, is_active=True, deleted_at__isnull=True
            ).order_by("id")
        )
        if not students:
            raise CommandError(
                "No active student account exists. Run "
                "`python manage.py seed_dummy_sis --with-student` first."
            )

        personnel = {
            person.department: person
            for person in User.objects.filter(
                role__in=[Role.PERSONNEL, Role.ADMIN],
                is_active=True,
                deleted_at__isnull=True,
            )
            if person.department
        }

        created = skipped = 0

        for index, sample in enumerate(SAMPLES):
            if Report.objects.filter(title=sample["title"]).exists():
                skipped += 1
                continue

            categories = list(Category.objects.filter(slug__in=sample["categories"]))
            if len(categories) != len(sample["categories"]):
                missing = set(sample["categories"]) - {item.slug for item in categories}
                self.stdout.write(
                    self.style.WARNING(
                        f"Skipped {sample['key']}: missing tags {sorted(missing)}. "
                        "Run `manage.py migrate` to sync the tag catalog."
                    )
                )
                skipped += 1
                continue

            by_slug = {category.slug: category for category in categories}
            ordered_categories = [by_slug[slug] for slug in sample["categories"]]
            owning, involved = routing_for(sample["categories"], sample["staff_involved"])
            student = students[index % len(students)]
            submitted_at = timezone.now() - timedelta(days=sample["age"])

            report = Report.objects.create(
                report_type=sample["report_type"],
                title=sample["title"],
                description=sample["description"],
                status=sample["status"],
                priority=sample["priority"],
                submitted_by=student,
                owning_department=owning,
                staff_involved=sample["staff_involved"],
            )
            report.categories.set(ordered_categories)
            setup_involvements(report, owning, involved)

            if sample["status"] == ReportStatus.RESOLVED:
                report.resolved_at = submitted_at + timedelta(days=2)
            elif sample["status"] == ReportStatus.CLOSED:
                report.resolved_at = submitted_at + timedelta(days=3)
                report.closed_at = submitted_at + timedelta(days=4)
            report.save(
                update_fields=["resolved_at", "closed_at", "updated_at"]
            )
            # auto_now_add ignores the value at create time, so backdate the row
            # afterwards to give the trend chart a realistic spread.
            Report.objects.filter(pk=report.pk).update(
                created_at=submitted_at,
                last_activity_at=submitted_at + MESSAGE_GAP,
            )

            handler = personnel.get(sample["staff_department"])
            if handler:
                create_status_entry(
                    report, "", sample["status"], handler, "Sample handling update"
                )

            if sample["student_message"]:
                message = ReportMessage.objects.create(
                    report=report,
                    sender=student,
                    sender_role=SenderRole.STUDENT,
                    body=sample["student_message"],
                )
                ReportMessage.objects.filter(pk=message.pk).update(
                    created_at=submitted_at + timedelta(hours=1)
                )

            if sample["staff_message"] and handler:
                message = ReportMessage.objects.create(
                    report=report,
                    sender=handler,
                    sender_role=SenderRole.STAFF,
                    sender_department=sample["staff_department"],
                    sender_name_snapshot=handler.display_name,
                    body=sample["staff_message"],
                )
                ReportMessage.objects.filter(pk=message.pk).update(
                    created_at=submitted_at + MESSAGE_GAP
                )

            if sample.get("evidence"):
                evidence = write_evidence_image(
                    settings.MEDIA_ROOT, sample["key"], sample["title"]
                )
                ReportAttachment.objects.create(
                    report=report,
                    kind=AttachmentKind.IMAGE,
                    file=evidence,
                    original_name=f"{sample['key']}.png",
                    mime_type="image/png",
                    size_bytes=(Path(settings.MEDIA_ROOT) / evidence).stat().st_size,
                    uploaded_by=student,
                )

            created += 1
            offices = ", ".join(department_label(code) for code in involved)
            self.stdout.write(
                self.style.SUCCESS(
                    f"Created #{report.report_number} {sample['title']} -> {offices}"
                )
            )

        self.stdout.write(
            self.style.MIGRATE_HEADING(
                f"{created} report(s) created, {skipped} already present."
            )
        )
