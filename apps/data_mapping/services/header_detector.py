"""Deteksi posisi baris header Excel secara otomatis untuk berbagai struktur sheet.

Algoritma menggabungkan:
- Normalisasi nama kolom, kamus sinonim, dan fuzzy matching (RapidFuzz).
- Kepadatan sel teks dan penyaringan baris judul/metadata/rekap/angka.
- Pemeriksaan pola isi sel pada baris-baris data tepat di bawah kandidat header.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from openpyxl import load_workbook

from .column_matcher import (
    RECIPIENT_FIELD_DEFINITIONS,
    ColumnMatcher,
    FieldDefinition,
    normalize_column_name,
)

# Kata kunci header tabel administrasi yang umum muncul bersama nama/alamat instansi
_SUPPORTING_HEADER_TERMS: frozenset[str] = frozenset(
    {
        "no",
        "nomor",
        "pic",
        "telepon",
        "telp",
        "hp",
        "email",
        "keterangan",
        "status",
        "tanggal",
        "tgl",
        "potensi",
        "jumlah",
        "npp",
        "kpj",
        "wilayah",
        "kecamatan",
        "kota",
    }
)


@dataclass(frozen=True)
class HeaderCandidate:
    """Satu kandidat baris header beserta skor keyakinan dan kolom terdeteksi."""

    row_number: int
    score: float
    headers: tuple[str, ...]
    matched_target_fields: tuple[str, ...]
    potential_name_columns: tuple[str, ...]
    potential_address_columns: tuple[str, ...]
    data_rows_below: int


@dataclass(frozen=True)
class HeaderDetectionResult:
    """Hasil lengkap deteksi worksheet dan baris header dari sebuah workbook Excel."""

    sheet_names: tuple[str, ...]
    selected_sheet: str
    detected_header_row: int | None
    data_start_row: int | None
    headers: tuple[str, ...]
    total_columns: int
    total_data_rows: int
    candidates: tuple[HeaderCandidate, ...]
    has_ambiguous_candidates: bool
    potential_name_columns: tuple[str, ...]
    potential_address_columns: tuple[str, ...]


def _clean_cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return ""
    text = str(value).strip()
    if text.startswith("="):
        return ""
    return text


def _is_numeric_like(value: Any) -> bool:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return True
    if isinstance(value, str):
        stripped = value.strip().replace(",", "").replace(".", "").replace("*", "")
        return bool(stripped) and stripped.isdigit()
    return False


def _score_candidate_row(
    *,
    row_number: int,
    row_values: Sequence[Any],
    following_rows: Sequence[Sequence[Any]],
    matcher: ColumnMatcher,
) -> HeaderCandidate | None:
    """Menghitung skor kelayakan sebuah baris sebagai header tabel Excel."""
    cleaned_cells = [_clean_cell_text(cell) for cell in row_values]
    non_empty_indices = [idx for idx, text in enumerate(cleaned_cells) if text]

    # Minimal harus memiliki 2 kolom tidak kosong
    if len(non_empty_indices) < 2:
        return None

    # Abaikan baris jika mayoritas sel non-kosong berupa angka murni (mis. baris nomor kolom 1,2,3...)
    text_header_indices = [
        idx for idx in non_empty_indices if not _is_numeric_like(row_values[idx])
    ]
    if len(text_header_indices) < 2:
        return None

    # Abaikan baris narasi/kalimat panjang (biasanya instruksi/metadata di atas tabel)
    long_narrative_count = sum(1 for idx in text_header_indices if len(cleaned_cells[idx]) > 65)
    if long_narrative_count > 0 and len(text_header_indices) <= 4:
        return None

    # Bangun daftar header (pertahankan indeks kolom agar data di bawahnya sejajar)
    last_non_empty_col = max(non_empty_indices)
    headers = tuple(
        cleaned_cells[col_idx] if cleaned_cells[col_idx] else f"Kolom_{col_idx + 1}"
        for col_idx in range(last_non_empty_col + 1)
    )

    matched_targets: set[str] = set()
    name_cols: list[str] = []
    address_cols: list[str] = []
    supporting_hits = 0
    target_score_sum = 0.0

    for idx in text_header_indices:
        col_text = cleaned_cells[idx]
        norm = normalize_column_name(col_text)
        if not norm:
            continue

        tokens = set(norm.split())
        if tokens & _SUPPORTING_HEADER_TERMS:
            supporting_hits += 1

        match = matcher.match_column(col_text)
        if match.recommended_field and match.confidence_score >= 75.0:
            matched_targets.add(match.recommended_field)
            target_score_sum += match.confidence_score
            if match.recommended_field == "nama_instansi":
                name_cols.append(col_text)
            elif match.recommended_field == "alamat":
                address_cols.append(col_text)

    # Jangan menentukan header hanya dari satu kata kebetulan tanpa dukungan kolom lain
    if not matched_targets and supporting_hits < 2:
        return None

    # Periksa pola isi sel pada baris-baris tepat di bawah kandidat header
    non_empty_data_rows = 0
    populated_target_cells = 0
    for next_row in following_rows:
        non_empty_in_row = sum(1 for cell in next_row[: len(headers)] if _clean_cell_text(cell))
        if non_empty_in_row >= 2:
            non_empty_data_rows += 1
        for col_idx in text_header_indices:
            if col_idx < len(next_row):
                val = _clean_cell_text(next_row[col_idx])
                if val and not _is_numeric_like(val):
                    populated_target_cells += 1

    # Hitung skor gabungan 0..100
    target_coverage_score = (len(matched_targets) / max(len(matcher.field_definitions), 1)) * 45.0
    avg_target_quality = (
        (target_score_sum / max(len(matched_targets), 1)) * 0.25 if matched_targets else 0.0
    )
    density_score = min(len(text_header_indices) / 8.0, 1.0) * 15.0
    supporting_score = min(supporting_hits / 4.0, 1.0) * 10.0
    data_below_score = 5.0 if non_empty_data_rows >= 1 and populated_target_cells >= 2 else 0.0

    total_score = round(
        min(
            target_coverage_score
            + avg_target_quality
            + density_score
            + supporting_score
            + data_below_score,
            100.0,
        ),
        2,
    )

    if total_score < 40.0:
        return None

    return HeaderCandidate(
        row_number=row_number,
        score=total_score,
        headers=headers,
        matched_target_fields=tuple(sorted(matched_targets)),
        potential_name_columns=tuple(name_cols),
        potential_address_columns=tuple(address_cols),
        data_rows_below=non_empty_data_rows,
    )


def detect_excel_headers(
    file_path: str | Path,
    *,
    sheet_name: str | None = None,
    override_header_row: int | None = None,
    field_definitions: Sequence[FieldDefinition] = RECIPIENT_FIELD_DEFINITIONS,
    max_scan_rows: int = 30,
    ambiguity_delta: float = 5.0,
) -> HeaderDetectionResult:
    """Membaca workbook Excel (.xlsx) dan mendeteksi baris header secara otomatis."""
    matcher = ColumnMatcher(field_definitions=field_definitions)
    workbook = load_workbook(filename=file_path, read_only=True, data_only=True)

    try:
        sheet_names = tuple(workbook.sheetnames)
        if not sheet_names:
            return HeaderDetectionResult(
                sheet_names=(),
                selected_sheet="",
                detected_header_row=None,
                data_start_row=None,
                headers=(),
                total_columns=0,
                total_data_rows=0,
                candidates=(),
                has_ambiguous_candidates=False,
                potential_name_columns=(),
                potential_address_columns=(),
            )

        active_sheet_name = sheet_name if sheet_name in sheet_names else sheet_names[0]
        worksheet = workbook[active_sheet_name]

        scanned_rows: list[tuple[int, tuple[Any, ...]]] = []
        total_non_empty_rows_after_scan = 0
        for row_idx, row in enumerate(worksheet.iter_rows(values_only=True), start=1):
            if row_idx <= max_scan_rows + 5:
                scanned_rows.append((row_idx, tuple(row)))
            elif any(_clean_cell_text(cell) for cell in row):
                total_non_empty_rows_after_scan += 1

        candidates: list[HeaderCandidate] = []
        scan_limit = min(len(scanned_rows), max_scan_rows)

        for idx in range(scan_limit):
            row_num, row_vals = scanned_rows[idx]
            following = [scanned_rows[j][1] for j in range(idx + 1, min(idx + 6, len(scanned_rows)))]
            candidate = _score_candidate_row(
                row_number=row_num,
                row_values=row_vals,
                following_rows=following,
                matcher=matcher,
            )
            if candidate is not None:
                candidates.append(candidate)

        candidates.sort(key=lambda c: (-c.score, c.row_number))

        if override_header_row is not None:
            chosen = next((c for c in candidates if c.row_number == override_header_row), None)
            if chosen is None:
                raw_override = next(
                    (vals for r_num, vals in scanned_rows if r_num == override_header_row),
                    None,
                )
                if raw_override is not None:
                    cleaned = [_clean_cell_text(c) for c in raw_override]
                    non_empty = [i for i, v in enumerate(cleaned) if v]
                    last_col = max(non_empty) if non_empty else -1
                    headers = tuple(
                        cleaned[i] if cleaned[i] else f"Kolom_{i + 1}"
                        for i in range(last_col + 1)
                    )
                    chosen = HeaderCandidate(
                        row_number=override_header_row,
                        score=100.0,
                        headers=headers,
                        matched_target_fields=(),
                        potential_name_columns=(),
                        potential_address_columns=(),
                        data_rows_below=0,
                    )
        else:
            chosen = candidates[0] if candidates else None

        if chosen is None:
            return HeaderDetectionResult(
                sheet_names=sheet_names,
                selected_sheet=active_sheet_name,
                detected_header_row=None,
                data_start_row=None,
                headers=(),
                total_columns=0,
                total_data_rows=0,
                candidates=tuple(candidates[:5]),
                has_ambiguous_candidates=False,
                potential_name_columns=(),
                potential_address_columns=(),
            )

        has_ambiguous = (
            override_header_row is None
            and len(candidates) >= 2
            and (candidates[0].score - candidates[1].score) <= ambiguity_delta
        )

        # Hitung jumlah baris data riil setelah baris header
        data_start_row = chosen.row_number + 1
        data_rows_in_scan = sum(
            1
            for r_num, vals in scanned_rows
            if r_num >= data_start_row and any(_clean_cell_text(c) for c in vals)
        )
        total_data_rows = data_rows_in_scan + total_non_empty_rows_after_scan

        return HeaderDetectionResult(
            sheet_names=sheet_names,
            selected_sheet=active_sheet_name,
            detected_header_row=chosen.row_number,
            data_start_row=data_start_row,
            headers=chosen.headers,
            total_columns=len(chosen.headers),
            total_data_rows=total_data_rows,
            candidates=tuple(candidates[:5]),
            has_ambiguous_candidates=has_ambiguous,
            potential_name_columns=chosen.potential_name_columns,
            potential_address_columns=chosen.potential_address_columns,
        )
    finally:
        workbook.close()
