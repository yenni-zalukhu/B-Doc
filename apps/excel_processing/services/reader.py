"""Smart Excel Reader untuk membaca .xlsx/.xls, mendeteksi sheet, dan mendeteksi posisi header."""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, BinaryIO

import openpyxl
import xlrd
from openpyxl.utils import get_column_letter

HEADER_KEYWORDS = {
    "no",
    "nomor",
    "nama",
    "alamat",
    "kode",
    "npp",
    "nik",
    "kpj",
    "npwp",
    "perusahaan",
    "badan",
    "usaha",
    "tenaga",
    "kerja",
    "jumlah",
    "total",
    "tanggal",
    "tgl",
    "bulan",
    "tahun",
    "status",
    "email",
    "hp",
    "wa",
    "telp",
    "telepon",
    "petugas",
    "pic",
    "jabatan",
    "unit",
    "bidang",
    "cabang",
    "wilayah",
    "kota",
    "kabupaten",
    "provinsi",
    "perihal",
    "maksud",
    "tujuan",
    "keterangan",
    "ket",
    "program",
    "iuran",
}


class ExcelReadError(Exception):
    """Error yang terjadi saat membaca atau memparsing file Excel."""


@dataclass
class ParsedSheet:
    """Hasil pembacaan satu sheet Excel yang siap disimpan atau dipetakan."""

    sheet_name: str
    sheet_index: int
    total_rows: int
    total_columns: int
    detected_header_row: int
    header_row: int
    columns_metadata: list[dict[str, Any]] = field(default_factory=list)
    rows: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class ParsedWorkbook:
    """Hasil pembacaan seluruh sheet dalam satu file Excel."""

    sheets: list[ParsedSheet] = field(default_factory=list)


def normalize_column_name(name: str) -> str:
    """Mengubah nama kolom menjadi snake_case ASCII agar mudah dicocokkan saat mapping."""
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", name.strip().lower())
    return cleaned.strip("_") or "kolom"


def serialize_cell_value(value: Any) -> Any:
    """Menormalisasi nilai sel Excel menjadi tipe primitif Python yang aman untuk JSON."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, dt.datetime):
        if value.hour == 0 and value.minute == 0 and value.second == 0 and value.microsecond == 0:
            return value.date().isoformat()
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, dt.time):
        return value.strftime("%H:%M:%S")
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, float):
        if value != value:  # NaN
            return None
        return int(value) if value.is_integer() else round(value, 6)
    if isinstance(value, int):
        return value
    text = str(value).strip()
    return text if text != "" else None


def _is_empty_cell(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and value.strip() == "":
        return True
    return False


def _looks_like_text_header(value: Any) -> bool:
    """Menentukan apakah nilai sel tampak seperti label header tabel."""
    if not isinstance(value, str):
        return False
    text = value.strip()
    if not text or len(text) > 65:
        return False
    # Hindari angka murni atau format tanggal sederhana dianggap sebagai label header
    if re.fullmatch(r"[\d.,/:\-+%\s]+", text):
        return False
    return True


def _header_keyword_hits(values: list[str]) -> int:
    hits = 0
    for val in values:
        tokens = set(re.findall(r"[a-z0-9]+", val.lower()))
        if tokens & HEADER_KEYWORDS:
            hits += 1
    return hits


def detect_header_row(grid: list[list[Any]], scan_limit: int = 30) -> int:
    """Mendeteksi nomor baris header (1-based) secara otomatis dari grid sel sheet.

    Algoritma menilai tiap baris kandidat berdasarkan:
    - Kelengkapan jumlah kolom terisi dibanding lebar tabel
    - Proporsi label teks (bukan angka/tanggal/kalimat terlalu panjang)
    - Keunikan nama kolom dalam baris tersebut
    - Kecocokan dengan kosakata umum header dokumen/tabel
    - Keberadaan baris data yang wajar di bawah baris kandidat
    """
    if not grid:
        return 1

    non_empty_row_indices = [
        idx for idx, row in enumerate(grid) if any(not _is_empty_cell(cell) for cell in row)
    ]
    if not non_empty_row_indices:
        return 1

    # Hitung lebar tabel tipikal dari baris-baris yang memiliki >= 2 sel terisi
    widths = [sum(1 for cell in grid[idx] if not _is_empty_cell(cell)) for idx in non_empty_row_indices]
    multi_col_widths = [w for w in widths if w >= 2]
    reference_width = max(multi_col_widths) if multi_col_widths else max(widths)

    best_idx = non_empty_row_indices[0]
    best_score = float("-inf")

    candidate_indices = non_empty_row_indices[:scan_limit]
    for row_idx in candidate_indices:
        row = grid[row_idx]
        non_empty_vals = [cell for cell in row if not _is_empty_cell(cell)]
        filled_count = len(non_empty_vals)
        if filled_count == 0:
            continue

        # Baris tunggal di atas tabel multi-kolom hampir selalu judul/kop laporan
        if filled_count == 1 and reference_width >= 2:
            single_penalty = -15.0
        else:
            single_penalty = 0.0

        text_headers = [str(v).strip() for v in non_empty_vals if _looks_like_text_header(v)]
        text_ratio = len(text_headers) / filled_count

        normalized_vals = [str(v).strip().lower() for v in non_empty_vals]
        uniqueness_ratio = len(set(normalized_vals)) / filled_count
        coverage_ratio = filled_count / max(1, reference_width)

        keyword_hits = _header_keyword_hits(text_headers)
        keyword_bonus = min(keyword_hits * 1.5, 6.0)

        # Cek baris-baris data setelah kandidat
        below_indices = [idx for idx in non_empty_row_indices if idx > row_idx][:5]
        below_score = 0.0
        if below_indices:
            below_widths = [
                sum(1 for cell in grid[idx] if not _is_empty_cell(cell)) for idx in below_indices
            ]
            avg_below_width = sum(below_widths) / len(below_widths)
            if avg_below_width >= max(1, filled_count * 0.5):
                below_score += 2.0
            # Jika baris tepat di atas kandidat kosong atau lebih sempit (judul/kop), beri bonus
            if row_idx > 0:
                prev_filled = sum(1 for cell in grid[row_idx - 1] if not _is_empty_cell(cell))
                if prev_filled == 0 or prev_filled < filled_count:
                    below_score += 1.5
        else:
            # Tidak ada data di bawah baris ini
            below_score -= 3.0

        score = (
            single_penalty
            + (coverage_ratio * 5.0)
            + (text_ratio * 4.5)
            + (uniqueness_ratio * 2.5)
            + keyword_bonus
            + below_score
        )

        # Sedikit preferensi untuk baris lebih awal jika skor seimbang
        score -= row_idx * 0.05

        if score > best_score:
            best_score = score
            best_idx = row_idx

    return best_idx + 1


def _infer_column_type(values: list[Any]) -> str:
    """Menyimpulkan tipe data dominan pada sebuah kolom dari sampel nilainya."""
    non_empty = [v for v in values if not _is_empty_cell(v)]
    if not non_empty:
        return "empty"

    type_counts = {"integer": 0, "decimal": 0, "date": 0, "boolean": 0, "text": 0}
    date_pattern = re.compile(r"^\d{4}-\d{2}-\d{2}(?:\s\d{2}:\d{2}:\d{2})?$")

    for val in non_empty[:100]:
        if isinstance(val, bool):
            type_counts["boolean"] += 1
        elif isinstance(val, int):
            type_counts["integer"] += 1
        elif isinstance(val, float):
            type_counts["decimal"] += 1
        elif isinstance(val, str) and date_pattern.match(val.strip()):
            type_counts["date"] += 1
        else:
            type_counts["text"] += 1

    # Jika campur int & decimal, pilih decimal
    if type_counts["text"] == 0 and type_counts["integer"] > 0 and type_counts["decimal"] > 0:
        return "decimal"
    return max(type_counts, key=lambda key: type_counts[key])


def _trim_grid(grid: list[list[Any]]) -> list[list[Any]]:
    """Memangkas baris kosong di akhir dan kolom kosong di ujung kanan grid."""
    if not grid:
        return []

    last_non_empty_row = -1
    max_col_idx = -1
    for r_idx, row in enumerate(grid):
        row_last_col = -1
        for c_idx, cell in enumerate(row):
            if not _is_empty_cell(cell):
                row_last_col = c_idx
        if row_last_col >= 0:
            last_non_empty_row = r_idx
            if row_last_col > max_col_idx:
                max_col_idx = row_last_col

    if last_non_empty_row < 0 or max_col_idx < 0:
        return []

    trimmed: list[list[Any]] = []
    width = max_col_idx + 1
    for row in grid[: last_non_empty_row + 1]:
        padded = list(row[:width])
        if len(padded) < width:
            padded.extend([None] * (width - len(padded)))
        trimmed.append(padded)
    return trimmed


def _build_unique_headers(raw_header_row: list[Any], total_columns: int) -> list[str]:
    """Membuat daftar nama kolom yang bersih dan unik dari baris header."""
    used_names: dict[str, int] = {}
    headers: list[str] = []

    for col_idx in range(total_columns):
        raw_val = raw_header_row[col_idx] if col_idx < len(raw_header_row) else None
        col_letter = get_column_letter(col_idx + 1)
        base_name = str(raw_val).strip() if not _is_empty_cell(raw_val) else f"Kolom {col_letter}"
        # Ganti newline di dalam header sel agar rapi di tabel/mapping
        base_name = re.sub(r"\s+", " ", base_name)

        key = base_name.lower()
        count = used_names.get(key, 0) + 1
        used_names[key] = count
        final_name = base_name if count == 1 else f"{base_name} ({count})"
        headers.append(final_name)

    return headers


def parse_sheet_grid(
    *,
    sheet_name: str,
    sheet_index: int,
    raw_grid: list[list[Any]],
    header_row_override: int | None = None,
) -> ParsedSheet:
    """Mengubah grid mentah menjadi ParsedSheet beserta metadata kolom dan baris data."""
    grid = _trim_grid(raw_grid)
    total_rows = len(grid)
    total_columns = len(grid[0]) if grid else 0

    if total_rows == 0 or total_columns == 0:
        return ParsedSheet(
            sheet_name=sheet_name,
            sheet_index=sheet_index,
            total_rows=0,
            total_columns=0,
            detected_header_row=1,
            header_row=1,
            columns_metadata=[],
            rows=[],
        )

    detected_header_row = detect_header_row(grid)
    if header_row_override is not None:
        if header_row_override < 1 or header_row_override > total_rows:
            raise ExcelReadError(
                f"Nomor baris header ({header_row_override}) harus antara 1 dan {total_rows}."
            )
        active_header_row = header_row_override
    else:
        active_header_row = detected_header_row

    header_cells = grid[active_header_row - 1]

    # Tentukan kolom mana saja yang benar-benar terpakai (punya header atau nilai data di bawah)
    active_col_indices: list[int] = []
    data_grid = grid[active_header_row:]
    for col_idx in range(total_columns):
        has_header = not _is_empty_cell(header_cells[col_idx])
        has_data = any(not _is_empty_cell(r[col_idx]) for r in data_grid)
        if has_header or has_data:
            active_col_indices.append(col_idx)

    if not active_col_indices:
        active_col_indices = list(range(total_columns))

    filtered_header_cells = [header_cells[idx] for idx in active_col_indices]
    column_names = _build_unique_headers(filtered_header_cells, len(active_col_indices))

    parsed_rows: list[dict[str, Any]] = []
    column_values_map: list[list[Any]] = [[] for _ in active_col_indices]

    data_seq = 0
    for offset, row in enumerate(data_grid):
        excel_row_num = active_header_row + 1 + offset
        raw_cells = [row[idx] for idx in active_col_indices]
        if all(_is_empty_cell(val) for val in raw_cells):
            continue

        data_seq += 1
        row_dict: dict[str, Any] = {}
        for col_pos, col_name in enumerate(column_names):
            val = raw_cells[col_pos]
            row_dict[col_name] = val
            if not _is_empty_cell(val):
                column_values_map[col_pos].append(val)

        parsed_rows.append(
            {
                "row_number": excel_row_num,
                "row_index": data_seq,
                "data": row_dict,
                "raw_cells": raw_cells,
            }
        )

    columns_metadata: list[dict[str, Any]] = []
    for col_pos, orig_col_idx in enumerate(active_col_indices):
        col_vals = column_values_map[col_pos]
        samples = [col_vals[i] for i in range(min(3, len(col_vals)))]
        columns_metadata.append(
            {
                "index": col_pos,
                "excel_col_index": orig_col_idx + 1,
                "column_letter": get_column_letter(orig_col_idx + 1),
                "name": column_names[col_pos],
                "normalized_name": normalize_column_name(column_names[col_pos]),
                "inferred_type": _infer_column_type(col_vals),
                "non_empty_count": len(col_vals),
                "sample_values": samples,
            }
        )

    return ParsedSheet(
        sheet_name=sheet_name,
        sheet_index=sheet_index,
        total_rows=total_rows,
        total_columns=len(active_col_indices),
        detected_header_row=detected_header_row,
        header_row=active_header_row,
        columns_metadata=columns_metadata,
        rows=parsed_rows,
    )


def _read_xlsx_grids(file_obj: BinaryIO) -> list[tuple[str, list[list[Any]]]]:
    """Membaca seluruh sheet file .xlsx menggunakan openpyxl (termasuk propagasi merged cells)."""
    try:
        workbook = openpyxl.load_workbook(file_obj, data_only=True, read_only=False)
    except Exception as exc:
        raise ExcelReadError(f"Gagal membaca file .xlsx: {exc}") from exc

    sheets_data: list[tuple[str, list[list[Any]]]] = []
    try:
        for ws in workbook.worksheets:
            max_row = ws.max_row or 0
            max_col = ws.max_column or 0
            if max_row == 0 or max_col == 0:
                sheets_data.append((ws.title, []))
                continue

            grid: list[list[Any]] = []
            for row in ws.iter_rows(min_row=1, max_row=max_row, max_col=max_col, values_only=True):
                grid.append([serialize_cell_value(cell) for cell in row])

            # Propagasi sel merge vertikal kecil (mis. header gabungan 2 baris),
            # tanpa menyebar merge horizontal agar judul/kop tabel tidak terbaca sebagai banyak kolom.
            for merged_range in ws.merged_cells.ranges:
                if merged_range.min_col != merged_range.max_col:
                    continue
                if merged_range.max_row - merged_range.min_row > 2:
                    continue
                top_val = grid[merged_range.min_row - 1][merged_range.min_col - 1]
                if _is_empty_cell(top_val):
                    continue
                for r in range(merged_range.min_row - 1, merged_range.max_row):
                    if _is_empty_cell(grid[r][merged_range.min_col - 1]):
                        grid[r][merged_range.min_col - 1] = top_val

            sheets_data.append((ws.title, grid))
    finally:
        workbook.close()

    return sheets_data


def _read_xls_grids(file_obj: BinaryIO) -> list[tuple[str, list[list[Any]]]]:
    """Membaca seluruh sheet file .xls lama menggunakan xlrd."""
    try:
        raw_bytes = file_obj.read()
        workbook = xlrd.open_workbook(file_contents=raw_bytes)
    except Exception as exc:
        raise ExcelReadError(f"Gagal membaca file .xls: {exc}") from exc

    sheets_data: list[tuple[str, list[list[Any]]]] = []
    for sheet in workbook.sheets():
        grid: list[list[Any]] = []
        for r_idx in range(sheet.nrows):
            row_vals: list[Any] = []
            for c_idx in range(sheet.ncols):
                cell = sheet.cell(r_idx, c_idx)
                val: Any = cell.value
                if cell.ctype == xlrd.XL_CELL_DATE:
                    try:
                        val = xlrd.xldate_as_datetime(cell.value, workbook.datemode)
                    except Exception:
                        val = cell.value
                elif cell.ctype == xlrd.XL_CELL_BOOLEAN:
                    val = bool(cell.value)
                elif cell.ctype == xlrd.XL_CELL_EMPTY:
                    val = None
                elif cell.ctype == xlrd.XL_CELL_ERROR:
                    val = None
                row_vals.append(serialize_cell_value(val))
            grid.append(row_vals)
        sheets_data.append((sheet.name, grid))

    return sheets_data


def read_excel_grids(file_obj: BinaryIO, file_extension: str) -> list[tuple[str, list[list[Any]]]]:
    """Membaca workbook Excel dan mengembalikan list (sheet_name, grid)."""
    ext = file_extension.lower()
    if hasattr(file_obj, "seek"):
        file_obj.seek(0)

    if ext == ".xlsx":
        return _read_xlsx_grids(file_obj)
    if ext == ".xls":
        return _read_xls_grids(file_obj)
    raise ExcelReadError(f"Ekstensi file tidak didukung: {ext}")


def read_excel_workbook(
    file_obj: BinaryIO,
    file_extension: str,
    header_overrides: dict[int, int] | None = None,
) -> ParsedWorkbook:
    """Membaca seluruh sheet dalam workbook Excel dan mendeteksi header tiap sheet."""
    grids = read_excel_grids(file_obj, file_extension)
    if not grids:
        raise ExcelReadError("File Excel tidak memiliki sheet yang dapat dibaca.")

    overrides = header_overrides or {}
    parsed_sheets: list[ParsedSheet] = []
    for idx, (sheet_name, grid) in enumerate(grids):
        parsed = parse_sheet_grid(
            sheet_name=sheet_name,
            sheet_index=idx,
            raw_grid=grid,
            header_row_override=overrides.get(idx),
        )
        parsed_sheets.append(parsed)

    return ParsedWorkbook(sheets=parsed_sheets)


def read_single_sheet_from_path(
    file_path: str | Path,
    file_extension: str,
    sheet_index: int,
    header_row_override: int | None = None,
) -> ParsedSheet:
    """Membaca ulang satu sheet tertentu dari file yang sudah tersimpan di disk."""
    path = Path(file_path)
    if not path.exists():
        raise ExcelReadError("File Excel fisik tidak ditemukan di penyimpanan.")

    with path.open("rb") as handle:
        grids = read_excel_grids(handle, file_extension)

    if sheet_index < 0 or sheet_index >= len(grids):
        raise ExcelReadError("Sheet yang diminta tidak ditemukan dalam workbook.")

    sheet_name, grid = grids[sheet_index]
    return parse_sheet_grid(
        sheet_name=sheet_name,
        sheet_index=sheet_index,
        raw_grid=grid,
        header_row_override=header_row_override,
    )
