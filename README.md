# B-Doc (BPJS Document Automation System)

Aplikasi web internal berbasis Python dan Django untuk mengotomatisasi proses pengolahan data Excel dan pembuatan dokumen administrasi (Word dan PDF) secara terstruktur, aman, dan terstandarisasi.

> **Status Proyek:** Tahap 1 — Fondasi Proyek & Arsitektur Dasar. Fitur pengolahan Excel dan generasi dokumen disiapkan strukturnya untuk tahap pengembangan berikutnya.

---

## Tujuan Aplikasi

1. Menyediakan fondasi web internal yang modular dan mudah dikembangkan jangka panjang.
2. Membantu pegawai mengelola autentikasi dan hak akses secara terpusat (tanpa registrasi publik).
3. Menjadi wadah terintegrasi untuk pipeline masa depan: pembacaan Excel pintar, pemetaan kolom otomatis, validasi data, manajemen template surat, pembuatan dokumen massal, konversi PDF, pengarsipan, dan pencatatan log aktivitas.

---

## Teknologi yang Digunakan

- **Bahasa Pemrograman:** Python 3.12+
- **Backend Framework:** Django 5.2 (LTS)
- **Frontend:** HTML5, CSS3, JavaScript, Bootstrap 5.3 & Bootstrap Icons
- **Database Utama:** MySQL (`mysqlclient`)
- **ORM:** Django ORM
- **Konfigurasi Environment:** `python-dotenv`
- **Version Control:** Git
- **Python Environment:** Virtual Environment (`venv`)

---

## Struktur Folder

```text
B-Doc/
├── config/
│   ├── settings/
│   │   ├── __init__.py
│   │   ├── base.py          # Pengaturan inti bersama
│   │   ├── development.py   # Pengaturan lingkungan development lokal
│   │   ├── production.py    # Pengaturan keamanan production
│   │   └── testing.py       # Pengaturan pengujian sementara (SQLite in-memory)
│   ├── urls.py
│   ├── asgi.py
│   └── wsgi.py
├── apps/
│   ├── accounts/            # Custom User Model, login/logout, profil, admin user
│   ├── dashboard/           # Dashboard utama & navigasi modul
│   ├── excel_processing/    # Fondasi upload, reader, dan header detection
│   ├── data_mapping/        # Fondasi automatic column mapping & validasi data
│   ├── document_templates/  # Fondasi manajemen template surat
│   ├── document_generation/ # Fondasi pembuatan Word & konversi PDF
│   ├── document_archive/    # Fondasi arsip hasil dokumen
│   └── activity_logs/       # Fondasi pencatatan aktivitas pengguna
├── templates/
│   ├── base/
│   ├── components/
│   ├── accounts/
│   └── dashboard/
├── static/
│   ├── css/
│   ├── js/
│   └── images/
├── media/
│   └── .gitkeep
├── docs/
│   ├── project_overview.md
│   └── development_guide.md
├── requirements/
│   ├── base.txt
│   ├── development.txt
│   └── production.txt
├── .env.example
├── .gitignore
├── manage.py
├── README.md
└── requirements.txt
```

---

## Persyaratan Instalasi

- Python 3.12 (atau 3.10+)
- MySQL Server 8.0+ atau MariaDB 10.5+ (Django 5.2 mewajibkan MariaDB 10.5+ / MySQL 8.0+; XAMPP versi lama yang memakai MariaDB 10.4 perlu upgrade MariaDB atau memakai MySQL 8.0+)
- Git

---

## Panduan Setup & Menjalankan Proyek

### 1. Membuat dan Mengaktifkan Virtual Environment (`venv`)

Di folder root proyek (`B-Doc/`):

**Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**Windows (CMD):**
```cmd
python -m venv venv
venv\Scripts\activate.bat
```

### 2. Menginstal Dependencies

```powershell
pip install -r requirements.txt
```

*(Untuk lingkungan production, gunakan `pip install -r requirements/production.txt`.)*

### 3. Mengonfigurasi Environment Variables (`.env`)

Salin file `.env.example` menjadi `.env`:

```powershell
Copy-Item .env.example .env
```

Lalu buka `.env` dan sesuaikan nilainya, terutama `DJANGO_SECRET_KEY` dan kredensial MySQL (`DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`).

> **Catatan Keamanan:** Jangan pernah meng-commit file `.env` ke Git. File `.env` sudah dikecualikan di `.gitignore`.

### 4. Mengonfigurasi Database MySQL (`bdoc_db`)

Pastikan layanan MySQL Anda aktif, lalu masuk ke klien MySQL (atau phpMyAdmin) dan buat database `bdoc_db`:

```sql
CREATE DATABASE bdoc_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

Jika ingin menggunakan user khusus (disarankan untuk non-lokal):

```sql
CREATE USER 'bdoc_user'@'localhost' IDENTIFIED BY 'password_yang_kuat';
GRANT ALL PRIVILEGES ON bdoc_db.* TO 'bdoc_user'@'localhost';
FLUSH PRIVILEGES;
```

Kemudian pastikan nilai di `.env` sesuai:

```env
DB_NAME=bdoc_db
DB_USER=root
DB_PASSWORD=password_mysql_anda
DB_HOST=127.0.0.1
DB_PORT=3306
```

### 5. Menjalankan Migrasi Database & Membuat Akun Admin

Setelah MySQL terhubung dan `bdoc_db` dibuat:

```powershell
python manage.py check
python manage.py migrate
python manage.py createsuperuser
```

### 6. Menjalankan Development Server

```powershell
python manage.py runserver
```

Buka browser dan akses:
- Aplikasi utama / Login: `http://127.0.0.1:8000/accounts/login/`
- Dashboard (setelah login): `http://127.0.0.1:8000/`
- Django Admin (kelola akun pegawai): `http://127.0.0.1:8000/admin/`

### 7. Menjalankan Test

**Dengan MySQL (lingkungan standar):**
```powershell
python manage.py test
```
*(Catatan: user MySQL pada `.env` harus memiliki hak `CREATE DATABASE` untuk database sementara `test_bdoc_db`.)*

**Pengujian Sementara dengan SQLite (Terpisah dari Database Utama):**
Jika server MySQL belum aktif atau Anda hanya ingin memverifikasi unit test dengan cepat tanpa database eksternal, tersedia konfigurasi terpisah `config.settings.testing`:

```powershell
python manage.py test --settings=config.settings.testing
```

Konfigurasi SQLite ini **hanya** untuk pengujian sementara di memori (`:memory:`) dan tidak digunakan sebagai database utama aplikasi.


---

## Modul Data Mapping & Data Preparation (Dual Data Input)

Modul `apps/data_mapping` menyediakan alur persiapan data penerima surat melalui dua jalur yang menghasilkan format data akhir seragam (`nama_instansi`, `alamat`):

1. **Siapkan Data Penerima Surat (`/mapping/sumber-data/`):** Memilih **Upload File Excel (`.xlsx`)** untuk pemrosesan massal atau **Input Data Manual** untuk 1–3 atau beberapa surat.
2. **Smart Header Detection & Pemetaan Kolom (`/mapping/`):** Mendeteksi worksheet dan baris header secara otomatis (termasuk tabel dengan baris judul/metadata seperti header pada baris ke-10 di worksheet `GTK`), mencocokkan kolom seperti `Nama BNBA` → `nama_instansi` dan `Alamat` → `alamat` menggunakan normalisasi, kamus sinonim, dan `RapidFuzz`, serta menyediakan dropdown ubah mapping manual.
3. **Preview Data Excel (`/mapping/preview/`):** Menampilkan data hasil mapping dengan *pagination* (25 baris/halaman), pencarian, filter status, dan nomor baris Excel asli.
4. **Input Data Manual (`/mapping/input-manual/`):** Formulir dinamis (*Tambah Data*, *Hapus*, *Reset*, *Simpan Data*, dan *Preview*) yang tersimpan pada sesi pengguna.
5. **Hasil Validasi & Unified Data Preparation (`/mapping/validasi/` & `/mapping/siap-generate/`):** Memeriksa field wajib kosong/spasi, mendeteksi potensi duplikat tanpa menghapus otomatis, dan menyimpan dataset terstandarisasi untuk modul `document_generation` (lihat [Kontrak Integrasi](docs/integration/data_preparation_contract.md)).

### Dependensi Tambahan & Keterbatasan Pengujian
- Library `openpyxl==3.1.5` dan `rapidfuzz==3.14.7` terdaftar di `requirements/base.txt`.
- Pengujian otomatis menggunakan fixture `.xlsx` sintetis yang merepresentasikan struktur `Jakon_BNBA1.xlsx` (worksheet `GTK`, metadata baris 1–9, header baris ke-10 `Nama BNBA` dan `Alamat`, data mulai baris ke-11) karena file asli tidak disimpan di repositori.
