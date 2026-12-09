"""Adapter terisolasi untuk membaca dan menyimpan file Excel dengan aman.

Adapter ini disiapkan sebagai jembatan sementara sampai modul `excel_processing`
milik Riski menyediakan output pembacaan Excel terstandarisasi.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence
from uuid import uuid4
from zipfile import BadZipFile

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from .header_detector import HeaderDetectionResult, detect_excel_headers

ALLOWED_EXCEL_EXTENSIONS: frozenset[str] = frozenset({".xlsx"})
MAX_EXCEL_UPLOAD_BYTES: int = 10 * 1024 * 1024  # 10 MB


class ExcelUploadError(ValueError):
    """Kesalahan validasi file upload Excel di sisi server."""


@dataclass(frozen=True)
class UploadedExcelContext:
    """Metadata file Excel yang sudah lolos validasi dan tersimpan aman."""

    source_reference: str
    original_file_name: str
    stored_token: str
    detection: HeaderDetectionResult


def _get_upload_dir() -> Path:
    upload_dir = Path(settings.MEDIA_ROOT) / "data_mapping_uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    return upload_dir


def resolve_stored_excel_path(stored_token: str) -> Path:
    """Mengembalikan path aman dari token UUID tanpa mengizinkan path traversal."""
    clean_token = Path(stored_token).name
    if not clean_token.endswith(".xlsx") or clean_token != stored_token:
        raise ExcelUploadError("Referensi file Excel tidak valid.")
    target = (_get_upload_dir() / clean_token).resolve()
    upload_root = _get_upload_dir().resolve()
    if upload_root not in target.parents:
        raise ExcelUploadError("Akses lokasi file ditolak.")
    if not target.exists():
        raise ExcelUploadError("File Excel sesi tidak ditemukan. Silakan unggah ulang.")
    return target


def save_and_inspect_uploaded_excel(
    uploaded_file: UploadedFile,
    *,
    sheet_name: str | None = None,
) -> UploadedExcelContext:
    """Memvalidasi upload Excel, menyimpannya dengan nama acak UUID, dan mendeteksi header."""
    if uploaded_file is None:
        raise ExcelUploadError("Pilih file Excel (.xlsx) terlebih dahulu.")

    original_name = Path(uploaded_file.name or "").name
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_EXCEL_EXTENSIONS:
        raise ExcelUploadError(
            "Format file tidak didukung. Hanya file Excel (.xlsx) yang diperbolehkan."
        )

    if uploaded_file.size and uploaded_file.size > MAX_EXCEL_UPLOAD_BYTES:
        raise ExcelUploadError("Ukuran file melebihi batas maksimal 10 MB.")

    stored_token = f"{uuid4().hex}.xlsx"
    destination = _get_upload_dir() / stored_token

    with destination.open("wb") as out:
        for chunk in uploaded_file.chunks():
            out.write(chunk)

    try:
        detection = detect_excel_headers(destination, sheet_name=sheet_name)
    except (InvalidFileException, BadZipFile, OSError, KeyError) as exc:
        destination.unlink(missing_ok=True)
        raise ExcelUploadError(
            "File tidak dapat dibaca sebagai workbook Excel (.xlsx) yang valid."
        ) from exc

    return UploadedExcelContext(
        source_reference=f"upload:{stored_token}",
        original_file_name=original_name,
        stored_token=stored_token,
        detection=detection,
    )


def extract_mapped_rows_from_excel(
    *,
    file_path: str | Path,
    sheet_name: str,
    header_row: int,
    headers: Sequence[str],
    mapping_dict: Mapping[str, str],
) -> list[dict[str, Any]]:
    """Mengekstrak seluruh baris data Excel sesuai hasil mapping sambil menjaga nomor baris asli."""
    if not headers or not mapping_dict:
        return []

    header_index_by_target: dict[str, int] = {}
    for col_idx, header_name in enumerate(headers):
        target_field = mapping_dict.get(header_name)
        if target_field and target_field not in header_index_by_target:
            header_index_by_target[target_field] = col_idx

    if not header_index_by_target:
        return []

    workbook = load_workbook(filename=file_path, read_only=True, data_only=True)
    extracted: list[dict[str, Any]] = []
    try:
        worksheet = workbook[sheet_name]
        data_start_row = header_row + 1
        for row_num, row_vals in enumerate(
            worksheet.iter_rows(min_row=data_start_row, values_only=True),
            start=data_start_row,
        ):
            if not any(cell is not None and str(cell).strip() != "" for cell in row_vals):
                continue

            record: dict[str, Any] = {"row_number": row_num}
            for target_field, col_idx in header_index_by_target.items():
                raw_val = row_vals[col_idx] if col_idx < len(row_vals) else None
                record[target_field] = "" if raw_val is None else str(raw_val)
            extracted.append(record)
    finally:
        workbook.close()

    return extracted
