"""Orkestrasi upload file Excel, pembacaan sheet, penyimpanan DB, dan pembaruan header."""

from __future__ import annotations

import os
from pathlib import Path

from django.db import transaction
from django.http import HttpRequest

from apps.activity_logs.services import record_activity
from apps.excel_processing.models import ExcelRow, ExcelSheet, ExcelUpload

from .reader import ExcelReadError, ParsedSheet, read_excel_workbook, read_single_sheet_from_path
from .validators import validate_excel_file


def _store_sheet_rows(sheet: ExcelSheet, parsed_sheet: ParsedSheet) -> None:
    """Menyimpan seluruh baris data ParsedSheet ke tabel ExcelRow secara batch."""
    row_objects = [
        ExcelRow(
            sheet=sheet,
            row_number=row_item["row_number"],
            row_index=row_item["row_index"],
            data=row_item["data"],
            raw_cells=row_item["raw_cells"],
        )
        for row_item in parsed_sheet.rows
    ]
    if row_objects:
        ExcelRow.objects.bulk_create(row_objects, batch_size=500)


def process_uploaded_excel(
    uploaded_file,
    user,
    request: HttpRequest | None = None,
) -> ExcelUpload:
    """Memvalidasi, menyimpan, dan membaca seluruh sheet file Excel yang diunggah."""
    ext = validate_excel_file(uploaded_file)
    original_name = os.path.basename(getattr(uploaded_file, "name", "file.xlsx"))
    file_size = int(getattr(uploaded_file, "size", 0) or 0)

    upload = ExcelUpload.objects.create(
        uploaded_by=user,
        file=uploaded_file,
        original_filename=original_name,
        file_extension=ext,
        file_size=file_size,
        status=ExcelUpload.Status.PENDING,
    )

    try:
        with upload.file.open("rb") as handle:
            workbook = read_excel_workbook(handle, ext)

        with transaction.atomic():
            created_sheets: list[ExcelSheet] = []
            first_non_empty_sheet: ExcelSheet | None = None

            for parsed_sheet in workbook.sheets:
                sheet_obj = ExcelSheet.objects.create(
                    upload=upload,
                    sheet_name=parsed_sheet.sheet_name[:255],
                    sheet_index=parsed_sheet.sheet_index,
                    total_rows=parsed_sheet.total_rows,
                    total_columns=parsed_sheet.total_columns,
                    detected_header_row=parsed_sheet.detected_header_row,
                    header_row=parsed_sheet.header_row,
                    data_row_count=len(parsed_sheet.rows),
                    columns_metadata=parsed_sheet.columns_metadata,
                    is_selected=False,
                )
                _store_sheet_rows(sheet_obj, parsed_sheet)
                created_sheets.append(sheet_obj)
                if first_non_empty_sheet is None and len(parsed_sheet.rows) > 0:
                    first_non_empty_sheet = sheet_obj

            active_sheet = first_non_empty_sheet or (created_sheets[0] if created_sheets else None)
            if active_sheet is not None:
                active_sheet.is_selected = True
                active_sheet.save(update_fields=["is_selected", "updated_at"])

            upload.sheet_count = len(created_sheets)
            upload.selected_sheet = active_sheet
            upload.status = ExcelUpload.Status.PARSED
            upload.error_message = ""
            upload.save(update_fields=["sheet_count", "selected_sheet", "status", "error_message", "updated_at"])

        record_activity(
            user=user,
            action="EXCEL_UPLOAD",
            module="excel_processing",
            description=(
                f"Mengunggah dan membaca file '{upload.original_filename}' "
                f"({upload.sheet_count} sheet)."
            ),
            request=request,
        )
    except ExcelReadError as exc:
        upload.status = ExcelUpload.Status.FAILED
        upload.error_message = str(exc)
        upload.save(update_fields=["status", "error_message", "updated_at"])
        record_activity(
            user=user,
            action="EXCEL_UPLOAD_FAILED",
            module="excel_processing",
            description=f"Gagal membaca file '{upload.original_filename}': {exc}",
            request=request,
        )
    except Exception as exc:
        upload.status = ExcelUpload.Status.FAILED
        upload.error_message = f"Terjadi kesalahan saat memproses file Excel: {exc}"
        upload.save(update_fields=["status", "error_message", "updated_at"])
        record_activity(
            user=user,
            action="EXCEL_UPLOAD_FAILED",
            module="excel_processing",
            description=f"Gagal memproses file '{upload.original_filename}': {exc}",
            request=request,
        )

    return upload


def select_sheet_for_upload(upload: ExcelUpload, sheet_id: int) -> ExcelSheet:
    """Mengubah sheet aktif yang dipilih untuk diproses pada sebuah upload Excel."""
    sheet = upload.sheets.get(pk=sheet_id)
    with transaction.atomic():
        upload.sheets.exclude(pk=sheet.pk).filter(is_selected=True).update(is_selected=False)
        if not sheet.is_selected:
            sheet.is_selected = True
            sheet.save(update_fields=["is_selected", "updated_at"])
        if upload.selected_sheet_id != sheet.pk:
            upload.selected_sheet = sheet
            upload.save(update_fields=["selected_sheet", "updated_at"])
    return sheet


def reparse_sheet_with_header_row(
    sheet: ExcelSheet,
    header_row: int,
    user=None,
    request: HttpRequest | None = None,
) -> ExcelSheet:
    """Membaca ulang sebuah sheet menggunakan baris header yang dipilih manual oleh pengguna."""
    upload = sheet.upload
    if not upload.file or not upload.file.name:
        raise ExcelReadError("File sumber tidak tersedia untuk pembacaan ulang.")

    file_path = Path(upload.file.path)
    parsed_sheet = read_single_sheet_from_path(
        file_path=file_path,
        file_extension=upload.file_extension,
        sheet_index=sheet.sheet_index,
        header_row_override=header_row,
    )

    with transaction.atomic():
        sheet.rows.all().delete()
        sheet.total_rows = parsed_sheet.total_rows
        sheet.total_columns = parsed_sheet.total_columns
        sheet.header_row = parsed_sheet.header_row
        sheet.data_row_count = len(parsed_sheet.rows)
        sheet.columns_metadata = parsed_sheet.columns_metadata
        sheet.save(
            update_fields=[
                "total_rows",
                "total_columns",
                "header_row",
                "data_row_count",
                "columns_metadata",
                "updated_at",
            ]
        )
        _store_sheet_rows(sheet, parsed_sheet)

    if user is not None:
        record_activity(
            user=user,
            action="EXCEL_HEADER_UPDATE",
            module="excel_processing",
            description=(
                f"Mengubah baris header sheet '{sheet.sheet_name}' pada "
                f"'{upload.original_filename}' ke baris {header_row}."
            ),
            request=request,
        )

    return sheet


def delete_excel_upload(
    upload: ExcelUpload,
    user=None,
    request: HttpRequest | None = None,
) -> str:
    """Menghapus riwayat upload Excel beserta file fisiknya dan mencatat aktivitas."""
    filename = upload.original_filename
    upload.delete()
    if user is not None:
        record_activity(
            user=user,
            action="EXCEL_DELETE",
            module="excel_processing",
            description=f"Menghapus file Excel '{filename}' dari riwayat upload.",
            request=request,
        )
    return filename
