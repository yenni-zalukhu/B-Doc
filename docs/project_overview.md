# Gambaran Umum Proyek B-Doc

## Latar Belakang

**B-Doc (BPJS Document Automation System)** dibangun untuk menyederhanakan proses administrasi surat-menyurat yang berasal dari data spreadsheet Excel.

## Arsitektur Modular

Setiap domain tanggung jawab dipisahkan menjadi aplikasi Django terpisah di dalam folder `apps/`:

| Aplikasi | Tanggung Jawab | Status Saat Ini |
| :--- | :--- | :--- |
| `apps.accounts` | Custom User Model, autentikasi internal, profil, admin akun | Fondasi Aktif |
| `apps.dashboard` | Halaman utama, ringkasan status, navigasi modul | Fondasi Aktif |
| `apps.excel_processing` | Upload, reader, deteksi header | Kerangka Siap |
| `apps.data_mapping` | Automatic column mapping & validasi data | Kerangka Siap |
| `apps.document_templates` | Pengelolaan master template surat (.docx) | Kerangka Siap |
| `apps.document_generation` | Pembuatan dokumen Word massal & konversi PDF | Kerangka Siap |
| `apps.document_archive` | Penyimpanan & pencarian arsip dokumen | Kerangka Siap |
| `apps.activity_logs` | Audit trail aktivitas pengguna | Fondasi Aktif |

## Prinsip Desain Tahap Awal

1. **Custom User Model dari Awal:** `accounts.User` mewarisi `AbstractUser` dan ditetapkan di `AUTH_USER_MODEL` sebelum migrasi pertama agar skema database konsisten untuk pengembangan jangka panjang.
2. **Keamanan Internal:** Tidak ada halaman registrasi publik; akun pegawai dibuat dan diatur hak aksesnya oleh administrator melalui Django Admin (atau modul manajemen pengguna di fase berikutnya).
3. **Pemisahan Settings:** `base.py`, `development.py`, dan `production.py` memisahkan konfigurasi lokal dengan standar keamanan production.
