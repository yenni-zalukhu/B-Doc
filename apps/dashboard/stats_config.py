"""Konfigurasi sumber data statistik untuk halaman Dashboard B-Doc.

Statistik dihitung langsung dari database berdasarkan pemetaan model di bawah ini.
Apabila model suatu modul belum tersedia, kartu statistik akan menampilkan nilai 0
secara aman tanpa menimbulkan error.

Pemetaan model lintas modul:
- Pengolahan Excel   : excel_processing.ExcelUpload (status="parsed", owner: uploaded_by)
- Template Surat     : document_templates.DocumentTemplate (is_active=True)
- Dokumen & Arsip    : document_generation.GeneratedDocument (status="success",
                       owner: generated_by, arsip PDF pada field pdf_file)
"""

DASHBOARD_STATS = [
    {
        "key": "excel_processed",
        "title": "File Excel Diproses",
        "icon": "bi-file-earmark-spreadsheet",
        "accent": "success",
        "model": "excel_processing.ExcelUpload",
        "filter": {"status": "parsed"},
        "exclude": {},
        "owner_field": "uploaded_by",
        "url_name": "excel_processing:index",
    },
    {
        "key": "templates",
        "title": "Template Surat Aktif",
        "icon": "bi-file-earmark-richtext",
        "accent": "primary",
        "model": "document_templates.DocumentTemplate",
        "filter": {"is_active": True},
        "exclude": {},
        "owner_field": None,  # template dipakai bersama, tidak dihitung per pengguna
        "url_name": "document_templates:index",
    },
    {
        "key": "documents",
        "title": "Dokumen Berhasil Dibuat",
        "icon": "bi-files",
        "accent": "success",
        "model": "document_generation.GeneratedDocument",
        "filter": {"status": "success"},
        "exclude": {},
        "owner_field": "generated_by",
        "url_name": "document_generation:index",
    },
    {
        "key": "pdf_archive",
        "title": "Arsip Dokumen PDF",
        "icon": "bi-file-earmark-pdf",
        "accent": "primary",
        "model": "document_generation.GeneratedDocument",
        "filter": {"pdf_file__isnull": False},
        "exclude": {"pdf_file": ""},
        "owner_field": "generated_by",
        "url_name": "document_archive:index",
    },
]
