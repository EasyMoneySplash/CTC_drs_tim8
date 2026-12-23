"""Validation rules for uploaded profile images."""

MAX_PROFILE_IMAGE_BYTES = 1024 * 1024

ALLOWED_IMAGE_TYPES = frozenset({"image/png", "image/jpeg", "image/webp"})


def detect_image_type(data: bytes) -> str | None:
    """Detect a supported image format from its file signature."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"

    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"

    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"

    return None


def validate_profile_image(content_type: str | None, data: bytes) -> str | None:
    """Return the image type when the declared type matches the file content."""
    if content_type is None:
        return None

    declared = content_type.split(";", 1)[0].strip().lower()

    if (
        declared not in ALLOWED_IMAGE_TYPES
        or not data
        or len(data) > MAX_PROFILE_IMAGE_BYTES
        or detect_image_type(data) != declared
    ):
        return None

    return declared
