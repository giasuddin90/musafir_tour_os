"""Upload validation shared by documents, chat media, receipts and the company logo (Constitution VI)."""

import uuid
from collections.abc import Iterable
from pathlib import PurePath
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.deconstruct import deconstructible
from django.utils.translation import gettext as _

MB = 1024 * 1024
SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "application/pdf": (b"%PDF-",),
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
}
EXTENSIONS = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png"}


def sniff_content_type(head: bytes) -> str | None:
    """Return the content type matching the file's first bytes, or None."""
    for content_type, signatures in SIGNATURES.items():
        if any(head.startswith(sig) for sig in signatures):
            return content_type
    return None


def read_head(file: Any, size: int = 16) -> bytes:
    """Read the first bytes of an uploaded file without moving its position for later readers."""
    position = file.tell() if hasattr(file, "tell") else 0
    file.seek(0)
    head: bytes = file.read(size)
    file.seek(position)
    return head


@deconstructible
class FileTypeValidator:
    """Accept only the given content types (checked by magic bytes) up to `max_mb` megabytes."""

    def __init__(
        self,
        allowed: Iterable[str] = ("application/pdf", "image/jpeg", "image/png"),
        max_mb: int = 10,
    ) -> None:
        self.allowed = tuple(allowed)
        self.max_mb = max_mb

    def __call__(self, file: Any) -> None:
        """Raise ValidationError when the file is too big or not an allowed type."""
        if file.size > self.max_mb * MB:
            raise ValidationError(
                _("The file is larger than %(mb)s MB.") % {"mb": self.max_mb}, code="file_too_large"
            )
        content_type = sniff_content_type(read_head(file))
        if content_type not in self.allowed:
            names = ", ".join(EXTENSIONS[c].upper() for c in self.allowed)
            raise ValidationError(
                _("Only %(names)s files are allowed.") % {"names": names}, code="file_type"
            )

    def __eq__(self, other: object) -> bool:
        return (
            isinstance(other, FileTypeValidator)
            and self.allowed == other.allowed
            and self.max_mb == other.max_mb
        )


validate_document = FileTypeValidator(max_mb=10)
validate_logo = FileTypeValidator(allowed=("image/jpeg", "image/png"), max_mb=2)


@deconstructible
class UUIDUploadTo:
    """Store uploads as `<folder>/<yyyy>/<mm>/<uuid>.<ext>` so names never reveal content."""

    def __init__(self, folder: str) -> None:
        self.folder = folder

    def __call__(self, instance: Any, filename: str) -> str:
        from django.utils import timezone

        ext = PurePath(filename).suffix.lower().lstrip(".")[:8] or "bin"
        now = timezone.localdate()
        return f"{self.folder}/{now:%Y}/{now:%m}/{uuid.uuid4().hex}.{ext}"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, UUIDUploadTo) and self.folder == other.folder
