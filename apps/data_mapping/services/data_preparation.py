"""Layanan Unified Data Preparation untuk menyatukan output jalur Excel dan Input Manual.

Kedua sumber data menghasilkan struktur record yang identik agar modul
`document_generation` dapat memprosesnya secara seragam.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from django.utils import timezone

from .validation_engine import (
    DataValidationEngine,
    DuplicateRule,
    ValidationConfig,
    ValidationReport,
)

PREPARED_DATA_SESSION_KEY = "bdoc_prepared_recipient_dataset"

RECIPIENT_FIELD_LABELS: dict[str, str] = {
    "nama_instansi": "Nama Perusahaan / Instansi",
    "alamat": "Alamat",
}

RECIPIENT_VALIDATION_CONFIG = ValidationConfig(
    required_fields=("nama_instansi", "alamat"),
    field_labels=RECIPIENT_FIELD_LABELS,
    date_rules={},
    format_rules={},
    duplicate_rules=(
        DuplicateRule(
            fields=("nama_instansi", "alamat"),
            error_code="POSSIBLE_DUPLICATE_RECIPIENT",
        ),
    ),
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

    def to_dict(self) -> dict[str, Any]:
        return {
            "metadata": {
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
    """Menghitung metrik valid, tidak valid (error wajib/tipe), dan peringatan duplikat."""
    hard_invalid = 0
    warning_only = 0
    for rec in report.records:
        if rec.status == "valid":
            continue
        codes = {err.error_code for err in rec.errors}
        if codes == {"POSSIBLE_DUPLICATE_RECIPIENT"}:
            warning_only += 1
        else:
            hard_invalid += 1

    return {
        "total_records": report.summary.total_records,
        "valid_records": report.summary.valid_records,
        "invalid_records": hard_invalid,
        "warning_records": warning_only,
    }


def prepare_unified_dataset(
    *,
    report: ValidationReport,
    source_type: str,
    source_file_name: str | None = None,
    sheet_name: str | None = None,
    selected_row_numbers: Sequence[int] | None = None,
    allow_confirmed_duplicates: bool = False,
) -> PreparedDataset:
    """Menyusun struktur data final yang seragam untuk modul Document Generation.

    Data yang memiliki kesalahan wajib/format ditolak agar tidak masuk ke generate.
    Data dengan peringatan duplikat hanya boleh diteruskan bila dikonfirmasi pengguna.
    """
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
            if allow_confirmed_duplicates and codes == {"POSSIBLE_DUPLICATE_RECIPIENT"}:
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
    )


def save_prepared_dataset_to_session(request, dataset: PreparedDataset) -> None:
    """Menyimpan dataset terstandarisasi ke session pengguna untuk modul Generate Dokumen."""
    request.session[PREPARED_DATA_SESSION_KEY] = dataset.to_dict()
    request.session.modified = True


def get_prepared_data_for_generation(request) -> dict[str, Any] | None:
    """Kontrak baca resmi bagi modul Document Generation untuk mengambil data siap cetak."""
    return request.session.get(PREPARED_DATA_SESSION_KEY)
