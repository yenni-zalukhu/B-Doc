# Panduan Pengembangan B-Doc

## Konvensi Kode

1. Ikuti standar **PEP 8** dan gunakan type hint secukupnya untuk kejelasan parameter/return.
2. Pisahkan logika bisnis yang kompleks dari `views.py` ke modul `services/` di dalam masing-masing aplikasi (contoh pola sudah disiapkan di `apps/excel_processing/services/`).
3. Jangan menyimpan kredensial, password database, atau `SECRET_KEY` di dalam kode sumber. Selalu baca melalui `os.environ` dengan template di `.env.example`.
4. Gunakan Django ORM secara konsisten untuk seluruh operasi database.

## Menambah Fitur pada Modul yang Sudah Disiapkan

Saat mulai mengembangkan modul (misalnya `excel_processing`):

1. Definisikan model yang spesifik dan jelas di `apps/<nama_app>/models.py`.
2. Buat migrasi dengan `python manage.py makemigrations <nama_app>`.
3. Terapkan migrasi ke MySQL dengan `python manage.py migrate`.
4. Daftarkan model ke `admin.py` bila diperlukan pengelolaan dari panel admin.
5. Tambahkan unit test pada `apps/<nama_app>/tests.py`.

## Pemeriksaan Berkala

Sebelum melakukan commit ke Git, biasakan menjalankan:

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test --settings=config.settings.testing
```
