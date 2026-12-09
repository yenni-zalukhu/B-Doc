# Kontrak Integrasi: Data Preparation -> Document Generation (`B-Doc`)

Dokumen ini mendefinisikan kontrak data resmi antara modul **Data Mapping & Data Preparation** (`apps/data_mapping`, dikelola oleh Yenni) dengan modul **Excel Processing** (`apps/excel_processing`, Riski) dan **Document Generation** (`apps/document_generation`, Alfatin).

---

## 1. Prinsip Utama

Baik data yang berasal dari **Upload File Excel** maupun **Input Data Manual** menghasilkan struktur data akhir (*Unified Data Preparation*) yang **identik**, sehingga modul `document_generation` hanya perlu membaca satu format baku.

---

## 2. Struktur Data Final (`PreparedDataset`)

Fungsi helper resmi untuk mengambil data yang sudah siap dari `request.session`:

```python
from apps.data_mapping.services import get_prepared_data_for_generation

payload = get_prepared_data_for_generation(request)
```

Jika tersedia (`payload is not None`), struktur dictionary yang dikembalikan adalah:

```json
{
  "metadata": {
    "source_type": "excel",
    "source_file_name": "Jakon_BNBA1.xlsx",
    "sheet_name": "GTK",
    "total_records": 2,
    "validation_status": "valid",
    "prepared_at": "2026-12-09T14:30:00+07:00"
  },
  "records": [
    {
      "nama_instansi": "SMKS SANTO PAULUS",
      "alamat": "SETIA KAWAN RAYA NO. 39-41"
    },
    {
      "nama_instansi": "SMKS TAMAN SISWA",
      "alamat": "Jl. Ds. Mlaka kec.Jrengik"
    }
  ]
}
```

### Spesifikasi Field `metadata`

| Field | Tipe Data | Keterangan |
| --- | --- | --- |
| `source_type` | `str` | `"excel"` atau `"manual"`. |
| `source_file_name` | `str \| None` | Nama asli file `.xlsx` jika `source_type == "excel"`, atau `None` jika `"manual"`. |
| `sheet_name` | `str \| None` | Nama worksheet yang dipilih jika `source_type == "excel"`, atau `None` jika `"manual"`. |
| `total_records` | `int` | Jumlah item pada `records`. |
| `validation_status` | `str` | `"valid"` atau `"warning"` (jika ada duplikat yang dikonfirmasi pengguna). |
| `prepared_at` | `str` | Timestamp ISO-8601 zona waktu `Asia/Jakarta`. |

### Spesifikasi Field `records`

Setiap item dalam `records` dijamin telah lolos validasi (`nama_instansi` dan `alamat` tidak kosong/spasi saja):

| Field | Tipe Data | Wajib | Keterangan |
| --- | --- | --- | --- |
| `nama_instansi` | `str` | Ya | Nama perusahaan / badan usaha / instansi / sekolah penerima surat. |
| `alamat` | `str` | Ya | Alamat lengkap perusahaan / instansi tanpa pemotongan. |

---

## 3. Cara Modul `document_generation` Menggunakannya

```python
from apps.data_mapping.services import get_prepared_data_for_generation

def generate_documents_view(request):
    prepared = get_prepared_data_for_generation(request)
    if prepared is None:
        # Arahkan pengguna ke halaman Pemilihan Sumber Data
        return redirect("data_mapping:source_select")

    metadata = prepared["metadata"]
    records = prepared["records"]  # list[{"nama_instansi": str, "alamat": str}]
    for item in records:
        nama = item["nama_instansi"]
        alamat = item["alamat"]
        # Isi placeholder template Word/PDF di sini
```

---

## 4. Batasan & Adapter Modul `excel_processing`

Karena modul `apps/excel_processing` belum memiliki model/service pembacaan Excel yang aktif, `apps/data_mapping/services/excel_adapter.py` saat ini menyediakan adapter terisolasi berbasis `openpyxl` (`save_and_inspect_uploaded_excel`, `extract_mapped_rows_from_excel`) yang memvalidasi ekstensi `.xlsx`, membatasi ukuran maksimal 10 MB, dan menyimpan file dengan nama UUID di `MEDIA_ROOT/data_mapping_uploads/`.

Saat modul `excel_processing` milik Riski sudah siap, adapter tersebut dapat diganti atau disambungkan tanpa mengubah `header_detector.py`, `column_matcher.py`, `data_preparation.py`, maupun kontrak `get_prepared_data_for_generation(request)`.
