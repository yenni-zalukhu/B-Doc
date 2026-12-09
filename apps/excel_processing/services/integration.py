"""Antarmuka integrasi data hasil pembacaan Excel untuk modul Automatic Column Mapping (Yenni)."""

from __future__ import annotations

from typing import Any, Iterator

from django.db.models import QuerySet

from apps.excel_processing.models import ExcelRow, ExcelSheet, ExcelUpload

from .permissions import get_accessible_uploads_queryset


def get_ready_uploads_for_mapping(user=None) -> QuerySet[ExcelUpload]:
    """Mengembalikan daftar file Excel berstatus PARSED yang siap dipetakan kolomnya."""
    qs = (
        get_accessible_uploads_queryset(user)
        if user is not None
        else ExcelUpload.objects.select_related("uploaded_by", "selected_sheet")
    )
    return qs.filter(status=ExcelUpload.Status.PARSED, sheet_count__gt=0)


def get_parsed_excel_payload(
    upload_id: int,
    sheet_id: int | None = None,
    limit: int | None = None,
) -> dict[str, Any]:
    """Menyediakan struktur data Excel terstandarisasi untuk Automatic Column Mapping.

    Struktur return:
    {
        "upload_id": int,
        "original_filename": str,
        "status": str,
        "sheet_id": int,
        "sheet_name": str,
        "header_row": int,
        "detected_header_row": int,
        "total_rows": int,
        "total_columns": int,
        "data_row_count": int,
        "columns": [
            {
                "index": 0,
                "excel_col_index": 1,
                "column_letter": "A",
                "name": "Nama Perusahaan",
                "normalized_name": "nama_perusahaan",
                "inferred_type": "text",
                "non_empty_count": 10,
                "sample_values": [...],
            },
            ...
        ],
        "column_names": ["Nama Perusahaan", ...],
        "rows": [
            {"row_number": 5, "row_index": 1, "data": {"Nama Perusahaan": "..."}},
            ...
        ],
    }
    """
    upload = ExcelUpload.objects.select_related("selected_sheet").get(pk=upload_id)
    if sheet_id is not None:
        sheet = upload.sheets.get(pk=sheet_id)
    else:
        sheet = upload.active_sheet
        if sheet is None:
            raise ExcelSheet.DoesNotExist("Upload Excel ini belum memiliki sheet.")

    rows_qs = sheet.rows.order_by("row_number")
    if limit is not None:
        rows_qs = rows_qs[:limit]

    rows_payload = [
        {
            "row_number": row.row_number,
            "row_index": row.row_index,
            "data": row.data,
        }
        for row in rows_qs
    ]

    return {
        "upload_id": upload.pk,
        "original_filename": upload.original_filename,
        "status": upload.status,
        "sheet_id": sheet.pk,
        "sheet_name": sheet.sheet_name,
        "header_row": sheet.header_row,
        "detected_header_row": sheet.detected_header_row,
        "total_rows": sheet.total_rows,
        "total_columns": sheet.total_columns,
        "data_row_count": sheet.data_row_count,
        "columns": sheet.columns_metadata or [],
        "column_names": sheet.column_names,
        "rows": rows_payload,
    }


def iter_sheet_rows(sheet: ExcelSheet, chunk_size: int = 500) -> Iterator[dict[str, Any]]:
    """Generator hemat memori untuk membaca seluruh baris data sheet bagi proses validasi/mapping."""
    qs = ExcelRow.objects.filter(sheet=sheet).order_by("row_number").iterator(chunk_size=chunk_size)
    for row in qs:
        yield {
            "row_number": row.row_number,
            "row_index": row.row_index,
            "data": row.data,
        }
