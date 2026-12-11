from pathlib import Path

from django.core.exceptions import ValidationError

# A five-minute phone video can easily pass 10 MB, so the ceiling now matches
# what a student can actually record instead of rejecting the file after the
# upload. The limit still keeps one report from filling the disk.
MAX_ATTACHMENT_BYTES = 100 * 1024 * 1024  # 100 MB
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
            f"Each file must be {MAX_ATTACHMENT_BYTES // 1048576} MB or smaller "
            f"(this one is {size / 1048576:.1f} MB)."
        )
    suffix = Path(file.name).suffix.lower()
    if suffix not in ALLOWED_ATTACHMENT_EXTENSIONS:
        raise ValidationError(
            f"Unsupported file type '{suffix or 'unknown'}'. Allowed: images, "
            "video, audio and PDF."
        )


# Image formats that Pillow must be able to decode. A file that claims to be
# an image but cannot be opened is rejected instead of stored (no renamed
# executables, no broken evidence).
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
# Re-encoded here: these formats can carry EXIF/GPS, which can identify an
# anonymous reporter. GIF is verified but passed through so animation survives.
REENCODED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


def sanitise_attachment(upload):
    """
    Strip metadata from an uploaded image and return the safe replacement.

    Returns a new ContentFile, or None when the upload should be stored as-is
    (video, audio, PDF, GIF). Raises Django's ValidationError when a file
    declaring an image extension cannot actually be decoded.
    """
    from io import BytesIO

    from django.core.files.base import ContentFile
    from PIL import Image, ImageOps, UnidentifiedImageError

    suffix = Path(upload.name).suffix.lower()
    if suffix not in IMAGE_EXTENSIONS:
        return None

    try:
        upload.seek(0)
        image = Image.open(upload)
        image.load()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise ValidationError(
            f"'{getattr(upload, 'name', 'That file')}' could not be read as an "
            "image. Choose a valid image file."
        )

    if suffix not in REENCODED_IMAGE_EXTENSIONS:
        upload.seek(0)
        return None

    image = ImageOps.exif_transpose(image)
    if suffix in {".jpg", ".jpeg"}:
        image = image.convert("RGB")
        save_kwargs = {"quality": 90, "optimize": True}
        image_format = "JPEG"
    else:
        if image.mode not in {"RGB", "RGBA", "L"}:
            image = image.convert("RGBA" if suffix == ".png" else "RGB")
        save_kwargs = {}
        image_format = "PNG" if suffix == ".png" else "WEBP"

    # Pillow copies some markers (a JPEG comment, for example) from ``image.info``
    # into the encoded file even when no metadata argument is passed. Dropping
    # the mapping first is what actually makes the re-encode a clean image.
    image.info = {}
    if image_format == "JPEG":
        save_kwargs["comment"] = b""

    buffer = BytesIO()
    # No exif=/icc_profile=/pnginfo= argument, so no metadata is carried over.
    image.save(buffer, format=image_format, **save_kwargs)
    return ContentFile(buffer.getvalue(), name=upload.name)


def sanitise_attachments(files):
    """Apply sanitise_attachment to every upload, reporting failures as a 400."""
    from rest_framework.exceptions import ValidationError as DRFValidationError

    results = []
    errors = []
    for upload in files:
        try:
            results.append(sanitise_attachment(upload))
        except ValidationError as exc:
            errors.extend(exc.messages)
    if errors:
        raise DRFValidationError({"attachments": errors})
    return results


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
