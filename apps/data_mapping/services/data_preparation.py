"""Layanan Unified Data Preparation untuk menyatukan output jalur Excel dan Input Manual.

Kedua sumber data menghasilkan struktur record yang identik dan tersimpan di database
(`PreparedBatch` & `PreparedRecipientItem`) serta session agar modul `document_generation`
dapat memprosesnya secara seragam.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from django.db import transaction
from django.utils import timezone

from apps.activity_logs.services import record_activity
from apps.data_mapping.models import PreparedBatch, PreparedRecipientItem

from .validation_engine import (
    DataValidationEngine,
    DuplicateRule,
    FormatRule,
    ValidationConfig,
    ValidationReport,
)

PREPARED_DATA_SESSION_KEY = "bdoc_prepared_recipient_dataset"
ACTIVE_BATCH_SESSION_KEY = "bdoc_active_prepared_batch_id"
DUPLICATE_ERROR_CODE = "POSSIBLE_DUPLICATE_RECIPIENT"

RECIPIENT_FIELD_LABELS: dict[str, str] = {
    "nama_instansi": "Nama Perusahaan / Instansi",
    "alamat": "Alamat",
    "nomor_pendaftaran": "Nomor Pendaftaran",
    "nomor_potensi": "Nomor Potensi",
    "telepon": "Nomor Telepon",
    "email": "Email",
}

RECIPIENT_VALIDATION_CONFIG = ValidationConfig(
    required_fields=("nama_instansi", "alamat"),
    field_labels=RECIPIENT_FIELD_LABELS,
    date_rules={},
    format_rules={
        "nomor_pendaftaran": FormatRule(
            pattern=r"^[A-Za-z0-9./-]{3,40}$",
            description="3-40 karakter huruf, angka, titik, garis miring, atau strip",
            error_code="INVALID_REGISTRATION_FORMAT",
            preserve_leading_zeros=True,
        ),
    },
    duplicate_rules=(
        DuplicateRule(
            fields=("nama_instansi", "alamat"),
            error_code=DUPLICATE_ERROR_CODE,
        ),
    ),
)

_EXTRA_KEYS: tuple[str, ...] = (
    "nomor_pendaftaran",
    "nomor_potensi",
    "telepon",
    "email",
)


class DataPreparationError(ValueError):
    """Kesalahan saat menyiapkan data final sebelum diteruskan ke Generate Dokumen."""


@dataclass(frozen=True)
class PreparedDataset:
    """Struktur data final yang siap dikonsumsi oleh modul Document Generation."""

    source_type: str  # "excel" | "manual"
    source_file_name: str | None
    sheet_name: str | None
    total_records: int
    validation_status: str  # "valid" | "warning"
    prepared_at: str
    records: tuple[dict[str, str], ...]
    batch_id: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "metadata": {
                "batch_id": self.batch_id,
                "source_type": self.source_type,
                "source_file_name": self.source_file_name,
                "sheet_name": self.sheet_name,
                "total_records": self.total_records,
                "validation_status": self.validation_status,
                "prepared_at": self.prepared_at,
            },
            "records": [dict(rec) for rec in self.records],
        }


def validate_recipient_records(records: Sequence[Mapping[str, Any]]) -> ValidationReport:
    """Memvalidasi daftar record penerima surat dari Excel maupun Input Manual."""
    engine = DataValidationEngine(config=RECIPIENT_VALIDATION_CONFIG)
    return engine.validate_records(records)


def count_validation_breakdown(report: ValidationReport) -> dict[str, int]:
    """Menghitung metrik valid, tidak valid (error wajib/format), dan peringatan duplikat."""
    hard_invalid = 0
    warning_only = 0
    for rec in report.records:
        if rec.status == "valid":
            continue
        codes = {err.error_code for err in rec.errors}
        if codes == {DUPLICATE_ERROR_CODE}:
            warning_only += 1
        else:
            hard_invalid += 1

    return {
        "total_records": report.summary.total_records,
        "valid_records": report.summary.valid_records,
        "invalid_records": hard_invalid,
        "warning_records": warning_only,
    }


def _extract_extra_data(record: Mapping[str, Any]) -> dict[str, str]:
    extra: dict[str, str] = {}
    for key in _EXTRA_KEYS:
        val = record.get(key)
        if val is not None and str(val).strip() != "":
            extra[key] = str(val).strip()
    return extra


@transaction.atomic
def save_prepared_batch_to_db(
    *,
    user,
    source_type: str,
    records: Sequence[Mapping[str, Any]],
    excel_upload=None,
    excel_sheet=None,
    mapping_configuration=None,
    source_name: str = "",
    sheet_name: str = "",
    existing_batch: PreparedBatch | None = None,
) -> tuple[PreparedBatch, ValidationReport, dict[str, int]]:
    """Menyimpan atau memperbarui PreparedBatch beserta hasil validasi tiap baris ke database."""
    report = validate_recipient_records(records)
    breakdown = count_validation_breakdown(report)

    if existing_batch is not None and existing_batch.created_by_id == user.id:
        batch = existing_batch
        batch.source_type = source_type
        batch.excel_upload = excel_upload
        batch.excel_sheet = excel_sheet
        batch.mapping_configuration = mapping_configuration
        batch.source_name = source_name[:255]
        batch.sheet_name = sheet_name[:255]
        batch.status = PreparedBatch.Status.VALIDATED
        batch.total_records = breakdown["total_records"]
        batch.valid_records = breakdown["valid_records"]
        batch.invalid_records = breakdown["invalid_records"]
        batch.duplicate_warning_count = breakdown["warning_records"]
        batch.save()
        batch.items.all().delete()
    else:
        batch = PreparedBatch.objects.create(
            source_type=source_type,
            excel_upload=excel_upload,
            excel_sheet=excel_sheet,
            mapping_configuration=mapping_configuration,
            source_name=source_name[:255],
            sheet_name=sheet_name[:255],
            status=PreparedBatch.Status.VALIDATED,
            total_records=breakdown["total_records"],
            valid_records=breakdown["valid_records"],
            invalid_records=breakdown["invalid_records"],
            duplicate_warning_count=breakdown["warning_records"],
            created_by=user,
        )

    record_by_row = {int(rec.get("row_number", idx + 1)): rec for idx, rec in enumerate(records)}
    items_to_create: list[PreparedRecipientItem] = []
    for res in report.records:
        raw_rec = record_by_row.get(res.row_number, {})
        hard_errors = [err for err in res.errors if err.error_code != DUPLICATE_ERROR_CODE]
        dup_warnings = [err for err in res.errors if err.error_code == DUPLICATE_ERROR_CODE]
        is_valid = len(hard_errors) == 0
        items_to_create.append(
            PreparedRecipientItem(
                batch=batch,
                row_number=res.row_number,
                nama_instansi=str(raw_rec.get("nama_instansi") or "").strip()[:255],
                alamat=str(raw_rec.get("alamat") or "").strip(),
                extra_data=_extract_extra_data(raw_rec),
                is_valid=is_valid,
                has_duplicate_warning=len(dup_warnings) > 0,
                validation_errors=[err.to_dict() for err in res.errors],
                is_selected=is_valid,
            )
        )

    if items_to_create:
        PreparedRecipientItem.objects.bulk_create(items_to_create, batch_size=500)

    return batch, report, breakdown


@transaction.atomic
def revalidate_prepared_batch(batch: PreparedBatch) -> tuple[ValidationReport, dict[str, int]]:
    """Menjalankan ulang validasi atas seluruh item pada PreparedBatch setelah ada perbaikan baris."""
    items = list(batch.items.order_by("row_number", "id"))
    records = [
        {
            "row_number": item.row_number,
            "nama_instansi": item.nama_instansi,
            "alamat": item.alamat,
            **(item.extra_data or {}),
        }
        for item in items
    ]
    report = validate_recipient_records(records)
    breakdown = count_validation_breakdown(report)

    res_by_row = {res.row_number: res for res in report.records}
    for item in items:
        res = res_by_row.get(item.row_number)
        if res is None:
            continue
        hard_errors = [err for err in res.errors if err.error_code != DUPLICATE_ERROR_CODE]
        dup_warnings = [err for err in res.errors if err.error_code == DUPLICATE_ERROR_CODE]
        item.is_valid = len(hard_errors) == 0
        item.has_duplicate_warning = len(dup_warnings) > 0
        item.validation_errors = [err.to_dict() for err in res.errors]
        item.is_selected = item.is_valid
        item.save(
            update_fields=[
                "is_valid",
                "has_duplicate_warning",
                "validation_errors",
                "is_selected",
                "updated_at",
            ]
        )

    batch.total_records = breakdown["total_records"]
    batch.valid_records = breakdown["valid_records"]
    batch.invalid_records = breakdown["invalid_records"]
    batch.duplicate_warning_count = breakdown["warning_records"]
    batch.save(
        update_fields=[
            "total_records",
            "valid_records",
            "invalid_records",
            "duplicate_warning_count",
            "updated_at",
        ]
    )
    return report, breakdown


def prepare_unified_dataset(
    *,
    report: ValidationReport,
    source_type: str,
    source_file_name: str | None = None,
    sheet_name: str | None = None,
    selected_row_numbers: Sequence[int] | None = None,
    allow_confirmed_duplicates: bool = False,
    batch_id: int | None = None,
) -> PreparedDataset:
    """Menyusun struktur data final yang seragam untuk modul Document Generation."""
    if source_type not in {"excel", "manual"}:
        raise DataPreparationError("source_type harus 'excel' atau 'manual'.")

    selected_set = set(selected_row_numbers) if selected_row_numbers is not None else None
    prepared_records: list[dict[str, str]] = []
    has_warnings = False

    for rec in report.records:
        if selected_set is not None and rec.row_number not in selected_set:
            continue

        codes = {err.error_code for err in rec.errors}
        if rec.status == "invalid":
            if allow_confirmed_duplicates and codes == {DUPLICATE_ERROR_CODE}:
                has_warnings = True
            else:
                raise DataPreparationError(
                    f"Baris {rec.row_number} masih memiliki kesalahan validasi dan tidak dapat diteruskan."
                )

        nama = str(rec.normalized_data.get("nama_instansi", "")).strip()
        alamat = str(rec.normalized_data.get("alamat", "")).strip()
        if not nama or not alamat:
            raise DataPreparationError(
                f"Baris {rec.row_number} tidak memiliki nama_instansi dan alamat yang lengkap."
            )

        prepared_records.append(
            {
                "nama_instansi": nama,
                "alamat": alamat,
            }
        )

    if not prepared_records:
        raise DataPreparationError("Minimal satu data valid harus dipilih sebelum melanjutkan.")

    return PreparedDataset(
        source_type=source_type,
        source_file_name=source_file_name if source_type == "excel" else None,
        sheet_name=sheet_name if source_type == "excel" else None,
        total_records=len(prepared_records),
        validation_status="warning" if has_warnings else "valid",
        prepared_at=timezone.localtime(timezone.now()).isoformat(),
        records=tuple(prepared_records),
        batch_id=batch_id,
    )


@transaction.atomic
def confirm_prepared_batch_for_generation(
    *,
    batch: PreparedBatch,
    selected_row_numbers: Sequence[int] | None = None,
    allow_confirmed_duplicates: bool = False,
    user=None,
    request=None,
) -> PreparedDataset:
    """Memvalidasi pilihan baris pada PreparedBatch, menandai READY, dan mengembalikan PreparedDataset."""
    report, _ = revalidate_prepared_batch(batch)
    dataset = prepare_unified_dataset(
        report=report,
        source_type=batch.source_type,
        source_file_name=batch.source_name or None,
        sheet_name=batch.sheet_name or None,
        selected_row_numbers=selected_row_numbers,
        allow_confirmed_duplicates=allow_confirmed_duplicates,
        batch_id=batch.pk,
    )
    selected_set = set(selected_row_numbers) if selected_row_numbers is not None else None
    if selected_set is not None:
        batch.items.exclude(row_number__in=selected_set).update(is_selected=False)
        batch.items.filter(row_number__in=selected_set).update(is_selected=True)

    batch.status = PreparedBatch.Status.READY
    batch.save(update_fields=["status", "updated_at"])

    if user is not None:
        record_activity(
            user=user,
            action="DATA_PREPARATION_CONFIRMED",
            module="data_mapping",
            description=(
                f"Menyiapkan {dataset.total_records} data penerima surat "
                f"(sumber: {batch.get_source_type_display()}, batch #{batch.pk})."
            ),
            request=request,
        )

    return dataset


def set_active_prepared_batch(request, batch: PreparedBatch) -> None:
    """Menyimpan ID PreparedBatch aktif di session pengguna."""
    request.session[ACTIVE_BATCH_SESSION_KEY] = batch.pk
    request.session.modified = True


def get_active_prepared_batch(request, *, source_type: str | None = None) -> PreparedBatch | None:
    """Mengambil PreparedBatch aktif milik pengguna yang sedang login."""
    if not getattr(request, "user", None) or not request.user.is_authenticated:
        return None

    batch_id = request.session.get(ACTIVE_BATCH_SESSION_KEY)
    if batch_id:
        qs = PreparedBatch.objects.select_related(
            "excel_upload", "excel_sheet", "mapping_configuration"
        ).filter(pk=batch_id, created_by=request.user)
        if source_type:
            qs = qs.filter(source_type=source_type)
        batch = qs.first()
        if batch is not None:
            return batch

    qs = PreparedBatch.objects.select_related(
        "excel_upload", "excel_sheet", "mapping_configuration"
    ).filter(created_by=request.user)
    if source_type:
        qs = qs.filter(source_type=source_type)
    return qs.order_by("-updated_at").first()


def save_prepared_dataset_to_session(request, dataset: PreparedDataset) -> None:
    """Menyimpan dataset terstandarisasi ke session pengguna untuk modul Generate Dokumen."""
    request.session[PREPARED_DATA_SESSION_KEY] = dataset.to_dict()
    if dataset.batch_id:
        request.session[ACTIVE_BATCH_SESSION_KEY] = dataset.batch_id
    request.session.modified = True


def get_prepared_data_for_generation(request) -> dict[str, Any] | None:
    """Kontrak baca resmi bagi modul Document Generation untuk mengambil data siap cetak."""
    return request.session.get(PREPARED_DATA_SESSION_KEY)
