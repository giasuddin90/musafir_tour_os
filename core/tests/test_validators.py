"""T016: upload validation."""

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile

from core.validators import FileTypeValidator, UUIDUploadTo, validate_document

PDF = b"%PDF-1.4\n%test\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20
JPG = b"\xff\xd8\xff\xe0" + b"0" * 20


@pytest.mark.parametrize("content,name", [(PDF, "a.pdf"), (PNG, "a.png"), (JPG, "a.jpg")])
def test_accepts_pdf_png_jpeg(content, name):
    validate_document(SimpleUploadedFile(name, content))


def test_rejects_renamed_executable():
    with pytest.raises(ValidationError):
        validate_document(SimpleUploadedFile("passport.pdf", b"MZ\x90\x00" + b"0" * 20))


def test_rejects_too_large():
    validator = FileTypeValidator(max_mb=1)
    with pytest.raises(ValidationError):
        validator(SimpleUploadedFile("big.pdf", PDF + b"0" * (1024 * 1024)))


def test_uuid_names_hide_original_name():
    path = UUIDUploadTo("documents")(None, "Rahman passport.PDF")
    assert path.startswith("documents/")
    assert "Rahman" not in path
    assert path.endswith(".pdf")
