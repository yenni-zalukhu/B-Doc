"""Penyedia data Excel simulasi khusus untuk tahap development.

Modul ini terpisah dari logika bisnis produksi agar mudah diganti dengan
output asli dari aplikasi `excel_processing` pada tahap integrasi berikutnya.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ExcelSheetPreview:
    """Representasi ringkas struktur file dan sheet Excel untuk antarmuka mapping."""

    source_reference: str
    file_name: str
    sheet_name: str
    headers: tuple[str, ...]
    sample_rows: tuple[dict[str, str], ...]
    is_mock: bool = True


def get_simulated_excel_data() -> ExcelSheetPreview:
    """Mengembalikan data Excel simulasi dengan data sintetis non-rahasia."""
    headers = (
        "Nama Badan Usaha",
        "Alamat Kantor",
        "No. KPJ",
        "Tgl Pendaftaran",
        "Email Perusahaan",
    )
    sample_rows = (
        {
            "Nama Badan Usaha": "PT Nusantara Karya Simulasi",
            "Alamat Kantor": "Jl. Merdeka Contoh No. 10, Jakarta Pusat",
            "No. KPJ": "SIM-KPJ-001",
            "Tgl Pendaftaran": "2026-01-15",
            "Email Perusahaan": "hrd@nusantara-simulasi.example",
        },
        {
            "Nama Badan Usaha": "CV Mandiri Sejahtera Contoh",
            "Alamat Kantor": "Jl. Sudirman Demo No. 45, Bandung",
            "No. KPJ": "SIM-KPJ-002",
            "Tgl Pendaftaran": "2026-02-03",
            "Email Perusahaan": "admin@mandiri-contoh.example",
        },
        {
            "Nama Badan Usaha": "Yayasan Harapan Bangsa Demo",
            "Alamat Kantor": "Jl. Diponegoro Uji No. 88, Surabaya",
            "No. KPJ": "SIM-KPJ-003",
            "Tgl Pendaftaran": "2026-03-20",
            "Email Perusahaan": "sekretariat@harapan-demo.example",
        },
    )
    return ExcelSheetPreview(
        source_reference="mock:data_perusahaan_simulasi.xlsx",
        file_name="data_perusahaan_simulasi.xlsx",
        sheet_name="Data Perusahaan",
        headers=headers,
        sample_rows=sample_rows,
        is_mock=True,
    )
