"""Validasi file Excel yang diunggah sebelum disimpan dan diproses."""

from __future__ import annotations

from pathlib import Path
from typing import BinaryIO

from django.conf import settings
from django.core.exceptions import ValidationError

ALLOWED_EXCEL_EXTENSIONS = {".xlsx", ".xls"}
DEFAULT_MAX_UPLOAD_MB = 10

# Signature biner dasar untuk mencegah file format lain yang sekadar di-rename
XLSX_SIGNATURES = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")
XLS_OLE_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def get_max_upload_size_bytes() -> int:
    """Mengembalikan batas maksimal ukuran upload Excel dalam byte."""
    max_mb = getattr(settings, "BDOC_EXCEL_MAX_UPLOAD_MB", DEFAULT_MAX_UPLOAD_MB)
    return int(max_mb) * 1024 * 1024


def validate_excel_file(uploaded_file) -> str:
    """Memvalidasi ekstensi, ukuran, dan signature dasar file Excel.

    Mengembalikan ekstensi lowercase ('.xlsx' atau '.xls') jika valid,
    atau melempar django.core.exceptions.ValidationError jika tidak valid.
    """
    if uploaded_file is None:
        raise ValidationError("Silakan pilih file Excel yang akan diunggah.")

    filename = getattr(uploaded_file, "name", "") or ""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXCEL_EXTENSIONS:
        raise ValidationError(
            "Format file tidak didukung. Hanya file Excel berformat .xlsx atau .xls yang diperbolehkan."
        )

    file_size = getattr(uploaded_file, "size", None)
    if file_size is None:
        raise ValidationError("Ukuran file tidak dapat dibaca.")
    if file_size <= 0:
        raise ValidationError("File Excel kosong (0 byte). Pastikan file berisi data yang valid.")

    max_bytes = get_max_upload_size_bytes()
    max_mb = max_bytes // (1024 * 1024)
    if file_size > max_bytes:
        raise ValidationError(
            f"Ukuran file melebihi batas maksimal {max_mb} MB."
        )

    _validate_binary_signature(uploaded_file, ext)
    return ext


def _validate_binary_signature(file_obj: BinaryIO, ext: str) -> None:
    """Memeriksa header byte awal file agar sesuai dengan ekstensi Excel."""
    current_pos = file_obj.tell() if hasattr(file_obj, "tell") else None
    try:
        if hasattr(file_obj, "seek"):
            file_obj.seek(0)
        header = file_obj.read(16)
    finally:
        if current_pos is not None and hasattr(file_obj, "seek"):
            file_obj.seek(current_pos)

    if not header:
        raise ValidationError("Isi file tidak dapat dibaca.")

    if ext == ".xlsx" and not header.startswith(XLSX_SIGNATURES):
        raise ValidationError(
            "File .xlsx tidak valid atau rusak. Pastikan file merupakan workbook Excel (.xlsx) asli."
        )

    if ext == ".xls" and not header.startswith(XLS_OLE_SIGNATURE):
        # Beberapa file .xls lama atau XML-Spreadsheet mungkin berbeda, namun
        # file teks/HTML palsu tetap dicek agar tidak lolos sembarangan.
        stripped = header.lstrip()
        if not (stripped.startswith(b"<?xml") or header[:2] == b"\x09\x08"):
            raise ValidationError(
                "File .xls tidak valid atau bukan format Microsoft Excel (.xls) yang didukung."
            )
