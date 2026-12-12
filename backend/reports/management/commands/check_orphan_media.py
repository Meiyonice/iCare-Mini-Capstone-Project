"""Read-only report of files under MEDIA_ROOT that no database row references.

    python manage.py check_orphan_media

A file counts as referenced when a ReportAttachment or a user profile points
at it. Everything else under MEDIA_ROOT is reported as an orphan. The
command only reports; it never deletes anything.
"""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from accounts.models import User
from reports.models import ReportAttachment


class Command(BaseCommand):
    help = "List files under MEDIA_ROOT that no database row points at."

    def handle(self, *args, **options):
        media_root = Path(settings.MEDIA_ROOT)

        referenced = set()
        for name in ReportAttachment.objects.exclude(file="").values_list("file", flat=True):
            referenced.add((media_root / name).resolve())
        for user in User.objects.exclude(avatar="").only("avatar"):
            avatar_name = user.avatar.name if user.avatar else ""
            if avatar_name:
                referenced.add((media_root / avatar_name).resolve())

        missing = [
            f"{row.pk} {row.file.name}"
            for row in ReportAttachment.objects.exclude(file="")
            if not (media_root / row.file.name).exists()
        ]
        for user in User.objects.exclude(avatar="").only("avatar"):
            avatar_name = user.avatar.name if user.avatar else ""
            if avatar_name and not (media_root / avatar_name).exists():
                missing.append(f"{user.pk} {avatar_name}")

        orphans = []
        for path in sorted(media_root.rglob("*")):
            if not path.is_file():
                continue
            if path.resolve() not in referenced:
                orphans.append(path)

        self.stdout.write(f"Media root: {media_root}")
        self.stdout.write(f"Referenced files: {len(referenced)}")
        if missing:
            self.stdout.write(self.style.WARNING("Referenced but missing on disk:"))
            for item in missing:
                self.stdout.write(f"  {item}")
        self.stdout.write(f"Orphan files: {len(orphans)}")
        for path in orphans:
            self.stdout.write(
                f"  {path.relative_to(media_root)} ({path.stat().st_size} bytes)"
            )
        self.stdout.write(
            "Files are considered orphaned because no ReportAttachment or "
            "profile row points at them. They are most likely leftovers from "
            "rolled-back test transactions or from rows deleted through the "
            "admin."
        )
