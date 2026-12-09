"""Write a consistent copy of the database into the backup folder.

iCare runs on SQLite by default. Copying ``db.sqlite3`` with a file copy while
the server is writing can produce a torn file, so this command uses SQLite's
online backup API. It reads the live connection and writes a complete snapshot,
then checks the copy before it is reported as a success.

    python manage.py backup_database
    python manage.py backup_database --output-dir /srv/icare/backups

No old backup is deleted. Rotation belongs to the operator or the backup
volume's own policy.
"""

import json
import sqlite3
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils import timezone

STATE_FILE = "backup-state.json"


def _iso(moment):
    return moment.isoformat() if moment else None


class Command(BaseCommand):
    help = (
        "Write a consistent SQLite backup into the backup folder and record "
        "the result for the System metrics page."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--output-dir",
            dest="output_dir",
            metavar="PATH",
            help="Write the copy here instead of the configured backup folder.",
        )

    def handle(self, *args, **options):
        if connection.vendor != "sqlite":
            raise CommandError(
                "This command copies a SQLite database. For "
                f"{connection.vendor}, use the database server's own backup or "
                "snapshot tool; iCare will show its backup status once a copy "
                "is placed in the backup folder."
            )

        directory = Path(
            options.get("output_dir") or getattr(settings, "BACKUP_DIR", "")
            or (Path(settings.BASE_DIR) / "backups")
        )
        started = timezone.now()
        stamp = timezone.localtime(started).strftime("%Y%m%d-%H%M%S")
        target = directory / f"icare-backup-{stamp}.sqlite3"
        counter = 1
        while target.exists():
            target = directory / f"icare-backup-{stamp}-{counter}.sqlite3"
            counter += 1

        try:
            directory.mkdir(parents=True, exist_ok=True)
            self._copy(target)
        except Exception as exc:
            self._write_state(
                directory,
                {
                    "last_attempt_at": _iso(timezone.now()),
                    "last_attempt_status": "failed",
                    "detail": f"The backup could not be written ({exc.__class__.__name__}).",
                },
            )
            raise CommandError(
                "The backup failed. The previous backups were not touched. "
                "Check free disk space and the backup folder permissions."
            ) from exc

        size = target.stat().st_size
        self._write_state(
            directory,
            {
                "last_attempt_at": _iso(timezone.now()),
                "last_attempt_status": "ok",
                "last_success_at": _iso(timezone.now()),
                "last_backup_file": target.name,
                "size_bytes": size,
                "engine": connection.vendor,
                "detail": "",
            },
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Backup written: {target} ({size / (1024 ** 2):.1f} MB). "
                "The copy passed its integrity check."
            )
        )

    def _copy(self, target):
        """Snapshot the live connection, then verify the new file."""
        connection.ensure_connection()
        destination = sqlite3.connect(target)
        try:
            connection.connection.backup(destination)
        finally:
            destination.close()

        check = sqlite3.connect(target)
        try:
            answer = check.execute("PRAGMA quick_check").fetchall()
        finally:
            check.close()
        text = "; ".join(str(row[0]) for row in answer).strip().lower()
        if text != "ok":
            target.unlink(missing_ok=True)
            raise CommandError("The new backup did not pass its integrity check.")

    def _write_state(self, directory, values):
        """Best-effort state file; a failure here never hides the backup."""
        path = directory / STATE_FILE
        try:
            existing = {}
            if path.exists():
                existing = json.loads(path.read_text(encoding="utf-8"))
            existing.update(values)
            path.write_text(json.dumps(existing, indent=2), encoding="utf-8")
        except (OSError, ValueError):
            pass
