"""Mesin validasi data terkonfigurasi untuk memeriksa record hasil pemetaan kolom.

Modul ini berdiri sendiri (independen dari Django views, template, database, dan
pembacaan file Excel) agar mudah diuji dan digunakan ulang pada pipeline B-Doc.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Callable, Mapping, Sequence


DEFAULT_EMPTY_MARKERS: frozenset[str] = frozenset({"-", "n/a", "na", "null", "none"})

DEFAULT_FIELD_LABELS: dict[str, str] = {
    "nama_perusahaan": "Nama perusahaan",
    "alamat_perusahaan": "Alamat perusahaan",
    "nomor_pendaftaran": "Nomor pendaftaran",
    "tanggal_pendaftaran": "Tanggal pendaftaran",
}


@dataclass(frozen=True)
class DateRule:
    """Aturan parsing dan validasi tanggal untuk satu field."""

    accepted_formats: tuple[str, ...] = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y")
    explicit_format: str | None = None
    strict_ambiguous_numeric: bool = True


@dataclass(frozen=True)
class FormatRule:
    """Aturan format string/regex untuk field identifikasi atau angka terformat."""

    pattern: str
    description: str
    error_code: str = "INVALID_FORMAT"
    preserve_leading_zeros: bool = True


@dataclass(frozen=True)
class DuplicateRule:
    """Aturan deteksi duplikasi berdasarkan satu field atau kombinasi beberapa field."""

    fields: tuple[str, ...]
    error_code: str = "DUPLICATE_RECORD"
    case_sensitive: bool = False


@dataclass(frozen=True)
class CrossFieldRule:
    """Aturan konsistensi lintas-field yang dapat dikonfigurasi."""

    field: str
    error_code: str
    message: str
    validator: Callable[[Mapping[str, Any]], bool]


@dataclass(frozen=True)
class ValidationConfig:
    """Konfigurasi lengkap aturan validasi untuk suatu jenis dokumen/template."""

    required_fields: tuple[str, ...] = (
        "nama_perusahaan",
        "alamat_perusahaan",
        "nomor_pendaftaran",
        "tanggal_pendaftaran",
    )
    field_labels: Mapping[str, str] = field(default_factory=lambda: dict(DEFAULT_FIELD_LABELS))
    empty_markers: frozenset[str] = DEFAULT_EMPTY_MARKERS
    date_rules: Mapping[str, DateRule] = field(
        default_factory=lambda: {"tanggal_pendaftaran": DateRule()}
    )
    format_rules: Mapping[str, FormatRule] = field(
        default_factory=lambda: {
            "nomor_pendaftaran": FormatRule(
                pattern=r"^[A-Za-z0-9][A-Za-z0-9\-/]{2,29}$",
                description="3-30 karakter alfanumerik, '-' atau '/'",
                error_code="INVALID_REGISTRATION_FORMAT",
                preserve_leading_zeros=True,
            )
        }
    )
    duplicate_rules: tuple[DuplicateRule, ...] = (
        DuplicateRule(fields=("nomor_pendaftaran",), error_code="DUPLICATE_REGISTRATION_NUMBER"),
    )
    cross_field_rules: tuple[CrossFieldRule, ...] = ()


@dataclass(frozen=True)
class ValidationErrorItem:
    """Detail satu kesalahan validasi pada sebuah record."""

    field: str
    error_code: str
    message: str
    original_value: Any = None

    def to_dict(self, row_number: int | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "field": self.field,
            "error_code": self.error_code,
            "message": self.message,
        }
        if row_number is not None:
            payload = {"row_number": row_number, **payload}
        return payload


@dataclass
class ValidationRecordResult:
    """Hasil validasi lengkap untuk satu baris record Excel."""

    row_number: int
    status: str  # "valid" | "invalid"
    ready_for_generation: bool
    errors: list[ValidationErrorItem]
    normalized_data: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "row_number": self.row_number,
            "status": self.status,
            "ready_for_generation": self.ready_for_generation,
            "errors": [err.to_dict() for err in self.errors],
            "normalized_data": dict(self.normalized_data),
        }


@dataclass(frozen=True)
class ValidationSummary:
    """Ringkasan hasil validasi seluruh dataset."""

    total_records: int
    valid_records: int
    invalid_records: int

    def to_dict(self) -> dict[str, int]:
        return {
            "total_records": self.total_records,
            "valid_records": self.valid_records,
            "invalid_records": self.invalid_records,
        }


@dataclass
class ValidationReport:
    """Laporan akhir validasi yang berisi ringkasan dan hasil per baris."""

    summary: ValidationSummary
    records: list[ValidationRecordResult]

    def to_dict(self) -> dict[str, Any]:
        return {
            "summary": self.summary.to_dict(),
            "records": [record.to_dict() for record in self.records],
        }


def is_empty_value(value: Any, empty_markers: frozenset[str] = DEFAULT_EMPTY_MARKERS) -> bool:
    """Memeriksa apakah nilai dianggap kosong tanpa mengubah data asli."""
    if value is None:
        return True
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return True
        if stripped.lower() in empty_markers:
            return True
    return False


def _is_ambiguous_numeric_day_month(raw_value: str, fmt: str) -> bool:
    """Mendeteksi tanggal DD/MM/YYYY atau DD-MM-YYYY dengan angka hari dan bulan <= 12."""
    if fmt not in {"%d/%m/%Y", "%d-%m-%Y", "%m/%d/%Y", "%m-%d-%Y"}:
        return False
    parts = re.split(r"[/-]", raw_value.strip())
    if len(parts) != 3:
        return False
    try:
        first, second = int(parts[0]), int(parts[1])
    except ValueError:
        return False
    return 1 <= first <= 12 and 1 <= second <= 12 and first != second


def parse_date_value(
    value: Any,
    rule: DateRule,
) -> tuple[str | None, str | None, str | None]:
    """Memvalidasi dan menormalkan nilai tanggal ke ISO YYYY-MM-DD.

    Mengembalikan tuple (normalized_iso_date, error_code, error_message).
    """
    if isinstance(value, datetime):
        return value.date().isoformat(), None, None
    if isinstance(value, date):
        return value.isoformat(), None, None

    if not isinstance(value, str):
        return None, "INVALID_DATE_VALUE", f"Nilai tanggal '{value}' tidak valid."

    raw = value.strip()

    if rule.explicit_format:
        try:
            parsed = datetime.strptime(raw, rule.explicit_format).date()
            return parsed.isoformat(), None, None
        except ValueError:
            return (
                None,
                "INVALID_DATE_VALUE",
                f"Tanggal '{raw}' tidak sesuai format yang dikonfigurasi ({rule.explicit_format}).",
            )

    matched_dates: list[tuple[str, date]] = []
    for fmt in rule.accepted_formats:
        try:
            parsed = datetime.strptime(raw, fmt).date()
            matched_dates.append((fmt, parsed))
        except ValueError:
            continue

    if not matched_dates:
        return (
            None,
            "INVALID_DATE_VALUE",
            f"Tanggal '{raw}' tidak valid atau mustahil.",
        )

    distinct_dates = {parsed for _, parsed in matched_dates}
    if len(distinct_dates) > 1:
        return (
            None,
            "AMBIGUOUS_DATE_FORMAT",
            f"Format tanggal '{raw}' ambigu karena cocok dengan lebih dari satu pola.",
        )

    matched_fmt, parsed_date = matched_dates[0]
    if rule.strict_ambiguous_numeric and _is_ambiguous_numeric_day_month(raw, matched_fmt):
        return (
            None,
            "AMBIGUOUS_DATE_FORMAT",
            f"Tanggal '{raw}' ambigu (hari/bulan <= 12) tanpa aturan format eksplisit.",
        )

    return parsed_date.isoformat(), None, None


class DataValidationEngine:
    """Mesin validasi record terpetakan sebelum tahap pembuatan dokumen."""

    def __init__(self, config: ValidationConfig | None = None) -> None:
        self.config = config or ValidationConfig()

    def _label_for(self, field_name: str) -> str:
        return self.config.field_labels.get(field_name, field_name.replace("_", " ").capitalize())

    def validate_records(
        self,
        records: Sequence[Mapping[str, Any]],
        *,
        start_row: int = 1,
    ) -> ValidationReport:
        """Memvalidasi seluruh record tanpa mengubah struktur data sumber."""
        results: list[ValidationRecordResult] = []

        for idx, source_record in enumerate(records):
            row_number = source_record.get("row_number")
            if not isinstance(row_number, int) or row_number < 1:
                row_number = start_row + idx

            errors: list[ValidationErrorItem] = []
            normalized: dict[str, Any] = {}

            # 1. Salin nilai secara non-destruktif untuk kebutuhan normalisasi terpisah
            for key, value in source_record.items():
                if key == "row_number":
                    continue
                normalized[key] = value.strip() if isinstance(value, str) else value

            # 2. Validasi field wajib & nilai kosong
            for req_field in self.config.required_fields:
                has_key = req_field in source_record
                raw_val = source_record.get(req_field)
                if not has_key or is_empty_value(raw_val, self.config.empty_markers):
                    errors.append(
                        ValidationErrorItem(
                            field=req_field,
                            error_code="REQUIRED_FIELD_EMPTY",
                            message=f"{self._label_for(req_field)} belum diisi.",
                            original_value=raw_val,
                        )
                    )

            # 3. Validasi format tanggal
            for date_field, date_rule in self.config.date_rules.items():
                raw_val = source_record.get(date_field)
                if is_empty_value(raw_val, self.config.empty_markers):
                    continue
                norm_date, err_code, err_msg = parse_date_value(raw_val, date_rule)
                if err_code:
                    errors.append(
                        ValidationErrorItem(
                            field=date_field,
                            error_code=err_code,
                            message=err_msg or f"{self._label_for(date_field)} tidak valid.",
                            original_value=raw_val,
                        )
                    )
                elif norm_date is not None:
                    normalized[date_field] = norm_date

            # 4. Validasi format nomor/registrasi (tetap jaga leading zero pada string)
            for fmt_field, fmt_rule in self.config.format_rules.items():
                raw_val = source_record.get(fmt_field)
                if is_empty_value(raw_val, self.config.empty_markers):
                    continue
                if isinstance(raw_val, bool):
                    errors.append(
                        ValidationErrorItem(
                            field=fmt_field,
                            error_code=fmt_rule.error_code,
                            message=f"{self._label_for(fmt_field)} tidak valid ({fmt_rule.description}).",
                            original_value=raw_val,
                        )
                    )
                    continue

                str_val = raw_val.strip() if isinstance(raw_val, str) else str(raw_val)
                if not re.fullmatch(fmt_rule.pattern, str_val):
                    errors.append(
                        ValidationErrorItem(
                            field=fmt_field,
                            error_code=fmt_rule.error_code,
                            message=(
                                f"Format {self._label_for(fmt_field).lower()} '{str_val}' tidak sesuai "
                                f"({fmt_rule.description})."
                            ),
                            original_value=raw_val,
                        )
                    )
                elif fmt_rule.preserve_leading_zeros:
                    normalized[fmt_field] = str_val

            # 5. Validasi konsistensi lintas-field
            for cf_rule in self.config.cross_field_rules:
                if not cf_rule.validator(normalized):
                    errors.append(
                        ValidationErrorItem(
                            field=cf_rule.field,
                            error_code=cf_rule.error_code,
                            message=cf_rule.message,
                        )
                    )

            results.append(
                ValidationRecordResult(
                    row_number=row_number,
                    status="invalid" if errors else "valid",
                    ready_for_generation=not bool(errors),
                    errors=errors,
                    normalized_data=normalized,
                )
            )

        # 6. Deteksi duplikasi lintas baris
        self._apply_duplicate_checks(results)

        valid_count = sum(1 for r in results if r.status == "valid")
        invalid_count = len(results) - valid_count
        summary = ValidationSummary(
            total_records=len(results),
            valid_records=valid_count,
            invalid_records=invalid_count,
        )
        return ValidationReport(summary=summary, records=results)

    def _apply_duplicate_checks(self, results: list[ValidationRecordResult]) -> None:
        for rule in self.config.duplicate_rules:
            buckets: dict[tuple[str, ...], list[ValidationRecordResult]] = {}

            for record_res in results:
                key_parts: list[str] = []
                has_empty = False
                for field_name in rule.fields:
                    val = record_res.normalized_data.get(field_name)
                    if is_empty_value(val, self.config.empty_markers):
                        has_empty = True
                        break
                    text = str(val).strip()
                    key_parts.append(text if rule.case_sensitive else text.lower())

                if has_empty:
                    continue

                buckets.setdefault(tuple(key_parts), []).append(record_res)

            for key_tuple, grouped in buckets.items():
                if len(grouped) <= 1:
                    continue

                affected_rows = [str(item.row_number) for item in grouped]
                rows_display = ", ".join(affected_rows)
                field_label = ", ".join(self._label_for(f) for f in rule.fields)
                value_display = " | ".join(
                    str(grouped[0].normalized_data.get(f, "")) for f in rule.fields
                )
                primary_field = rule.fields[0]

                for item in grouped:
                    item.errors.append(
                        ValidationErrorItem(
                            field=primary_field,
                            error_code=rule.error_code,
                            message=(
                                f"Duplikasi pada {field_label} ('{value_display}') "
                                f"ditemukan di baris: {rows_display}."
                            ),
                            original_value=value_display,
                        )
                    )
                    item.status = "invalid"
                    item.ready_for_generation = False
