"""Avatar processing.

The browser crop editor sends a square JPEG already, but the server never
trusts the client: the file is decoded with Pillow, centre-cropped, resized and
re-encoded. That strips EXIF (including GPS), caps the size and guarantees the
stored file really is an image.
"""

from io import BytesIO
from pathlib import Path
import uuid

from django.core.files.base import ContentFile
from PIL import Image, ImageOps

AVATAR_SIZE = 512
MAX_AVATAR_BYTES = 8 * 1024 * 1024


class AvatarError(Exception):
    pass


def process_avatar(upload, user):
    if upload is None:
        raise AvatarError("Choose an image to upload.")
    if getattr(upload, "size", 0) > MAX_AVATAR_BYTES:
        raise AvatarError("Profile pictures must be 8 MB or smaller.")

    try:
        image = Image.open(upload)
        image = ImageOps.exif_transpose(image)
        image = image.convert("RGB")
    except Exception as exc:  # Pillow raises several types
        raise AvatarError("That file is not a readable image.") from exc

    width, height = image.size
    side = min(width, height)
    left = (width - side) // 2
    top = (height - side) // 2
    image = image.crop((left, top, left + side, top + side))
    image = image.resize((AVATAR_SIZE, AVATAR_SIZE), Image.LANCZOS)

    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=88, optimize=True)
    filename = f"{user.pk}-{uuid.uuid4().hex}.jpg"
    return ContentFile(buffer.getvalue(), name=filename)


def delete_avatar_file(user, save=True):
    if not user.avatar:
        return
    storage = user.avatar.storage
    name = user.avatar.name
    user.avatar = None
    if save:
        user.save(update_fields=["avatar", "updated_at"])
    try:
        storage.delete(name)
    except Exception:
        # A missing file must not block clearing the profile.
        pass
