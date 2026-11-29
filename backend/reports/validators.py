from pathlib import Path

from django.core.exceptions import ValidationError

MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_ATTACHMENTS_PER_REPORT = 10

ALLOWED_ATTACHMENT_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".webp", ".gif",          # images
    ".mp4", ".mov", ".webm",                            # video
    ".mp3", ".m4a", ".wav", ".aac", ".ogg",             # audio
    ".pdf",                                             # documents
}


def validate_attachment(file):
    """
    Server-side evidence validation. The frontend picker restrictions are a
    convenience only — anyone can post a file straight to the API.
    """
    if file is None:
        return
    size = getattr(file, "size", 0)
    if size > MAX_ATTACHMENT_BYTES:
        raise ValidationError(
            f"Each file must be 10 MB or smaller (this one is {size / 1048576:.1f} MB)."
        )
    suffix = Path(file.name).suffix.lower()
    if suffix not in ALLOWED_ATTACHMENT_EXTENSIONS:
        raise ValidationError(
            f"Unsupported file type '{suffix or 'unknown'}'. Allowed: images, "
            "video, audio and PDF."
        )


def validate_attachments(files):
    """
    Validate a list of uploads for a report, raising a DRF ValidationError so the
    client gets a 400 with a readable message (Django's ValidationError would
    escape the API and become a 500).
    """
    from rest_framework.exceptions import ValidationError as DRFValidationError

    if len(files) > MAX_ATTACHMENTS_PER_REPORT:
        raise DRFValidationError(
            {
                "attachments": (
                    f"A report can carry at most {MAX_ATTACHMENTS_PER_REPORT} files."
                )
            }
        )

    errors = []
    for upload in files:
        try:
            validate_attachment(upload)
        except ValidationError as exc:
            errors.extend(exc.messages)
    if errors:
        raise DRFValidationError({"attachments": errors})
