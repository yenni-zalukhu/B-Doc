"""Adapter integrasi resmi antara modul `excel_processing` dan `data_mapping`.

Seluruh pembacaan file Excel, multi-sheet, dan baris data diambil langsung dari
model & service `apps.excel_processing` tanpa menduplikasi fitur upload.
"""

from __future__ import annotations

from typing import Any, Mapping

from django.core.exceptions import PermissionDenied

from apps.excel_processing.models import ExcelSheet, ExcelUpload
from apps.excel_processing.services import (
    can_view_upload,
    get_parsed_excel_payload,
    iter_sheet_rows,
)

from .mock_provider import ExcelSheetPreview


class ExcelIntegrationError(ValueError):
    """Kesalahan saat mengambil atau memproses data Excel dari modul Excel Processing."""


def get_authorized_excel_upload(
    user,
    upload_id: int,
    sheet_id: int | None = None,
) -> tuple[ExcelUpload, ExcelSheet]:
    """Mengambil ExcelUpload & ExcelSheet dengan verifikasi hak akses dan status PARSED."""
    try:
        upload = ExcelUpload.objects.select_related("uploaded_by", "selected_sheet").get(pk=upload_id)
    except ExcelUpload.DoesNotExist as exc:
        raise ExcelIntegrationError("File Excel yang dipilih tidak ditemukan.") from exc

    if not can_view_upload(user, upload):
        raise PermissionDenied("Anda tidak memiliki akses untuk memetakan file Excel ini.")

    if upload.status != ExcelUpload.Status.PARSED:
        raise ExcelIntegrationError(
            "File Excel ini belum berhasil dibaca. Silakan periksa kembali di halaman Pengolahan Excel."
        )

    if sheet_id is not None:
        try:
            sheet = upload.sheets.get(pk=sheet_id)
        except ExcelSheet.DoesNotExist as exc:
            raise ExcelIntegrationError("Worksheet yang dipilih tidak ditemukan pada file ini.") from exc
    else:
        sheet = upload.active_sheet
        if sheet is None:
            raise ExcelIntegrationError("File Excel ini tidak memiliki worksheet yang dapat dipetakan.")

    return upload, sheet


def build_excel_preview_from_upload(
    upload: ExcelUpload,
    sheet: ExcelSheet,
    sample_limit: int = 5,
) -> ExcelSheetPreview:
    """Membangun objek ExcelSheetPreview dari data aktual modul `excel_processing`."""
    payload = get_parsed_excel_payload(upload.pk, sheet_id=sheet.pk, limit=sample_limit)
    headers = tuple(str(name) for name in payload.get("column_names", []))
    sample_rows = tuple(
        {
            header: (
                ""
                if row_item["data"].get(header) is None
                else str(row_item["data"].get(header))
            )
            for header in headers
        }
        for row_item in payload.get("rows", [])
    )
    return ExcelSheetPreview(
        source_reference=f"excel_upload:{upload.pk}",
        file_name=upload.original_filename,
        sheet_name=sheet.sheet_name,
        headers=headers,
        sample_rows=sample_rows,
        is_mock=False,
    )


def extract_mapped_rows_from_sheet(
    *,
    sheet: ExcelSheet,
    mapping_dict: Mapping[str, str],
) -> list[dict[str, Any]]:
    """Mengekstrak seluruh baris dari ExcelSheet ke field standar B-Doc."""
    extracted: list[dict[str, Any]] = []
    for row_item in iter_sheet_rows(sheet):
        raw_data = row_item.get("data") or {}
        mapped_record: dict[str, Any] = {
            "row_number": int(row_item["row_number"]),
        }
        for excel_col, target_field in mapping_dict.items():
            if not target_field:
                continue
            val = raw_data.get(excel_col)
            mapped_record[target_field] = "" if val is None else str(val).strip()
        extracted.append(mapped_record)
    return extracted
