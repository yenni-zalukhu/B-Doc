from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render


@login_required
def index(request: HttpRequest) -> HttpResponse:
    """Menampilkan halaman dashboard utama B-Doc."""
    placeholder_stats = [
        {
            "title": "File Excel Diproses",
            "value": "0",
            "subtitle": "Data placeholder — modul belum aktif",
            "icon": "bi-file-earmark-spreadsheet",
            "accent": "success",
        },
        {
            "title": "Template Surat",
            "value": "0",
            "subtitle": "Data placeholder — modul belum aktif",
            "icon": "bi-file-earmark-richtext",
            "accent": "primary",
        },
        {
            "title": "Dokumen Dihasilkan",
            "value": "0",
            "subtitle": "Data placeholder — modul belum aktif",
            "icon": "bi-files",
            "accent": "success",
        },
        {
            "title": "Arsip Dokumen PDF",
            "value": "0",
            "subtitle": "Data placeholder — modul belum aktif",
            "icon": "bi-archive",
            "accent": "primary",
        },
    ]

    module_roadmap = [
        {
            "name": "Pengolahan Excel (Excel Processing)",
            "description": "Smart Excel Reader, upload file Excel, dan deteksi struktur header.",
            "status": "Dalam Pengembangan",
            "badge_class": "bg-warning-subtle text-warning-emphasis border border-warning-subtle",
            "url_name": "excel_processing:index",
        },
        {
            "name": "Pemetaan & Validasi Data (Data Mapping)",
            "description": "Automatic Column Mapping ke field sistem serta validasi kelengkapan data.",
            "status": "Dalam Pengembangan",
            "badge_class": "bg-warning-subtle text-warning-emphasis border border-warning-subtle",
            "url_name": "data_mapping:index",
        },
        {
            "name": "Manajemen Template (Document Templates)",
            "description": "Pengelolaan template surat Word (.docx) beserta variabel placeholder.",
            "status": "Dalam Pengembangan",
            "badge_class": "bg-warning-subtle text-warning-emphasis border border-warning-subtle",
            "url_name": "document_templates:index",
        },
        {
            "name": "Pembuatan Dokumen (Document Generation)",
            "description": "Bulk document generation dari data tervalidasi ke Word dan konversi PDF.",
            "status": "Dalam Pengembangan",
            "badge_class": "bg-warning-subtle text-warning-emphasis border border-warning-subtle",
            "url_name": "document_generation:index",
        },
        {
            "name": "Arsip Dokumen (Document Archive)",
            "description": "Penyimpanan terpusat, pencarian, dan pengunduhan dokumen hasil generate.",
            "status": "Dalam Pengembangan",
            "badge_class": "bg-warning-subtle text-warning-emphasis border border-warning-subtle",
            "url_name": "document_archive:index",
        },
        {
            "name": "Log Aktivitas (Activity Logs)",
            "description": "Pencatatan jejak aktivitas pengguna (login/logout) untuk audit internal.",
            "status": "Aktif (Dasar)",
            "badge_class": "bg-success-subtle text-success border border-success-subtle",
            "url_name": "activity_logs:index",
        },
    ]

    context = {
        "page_title": "Dashboard",
        "placeholder_stats": placeholder_stats,
        "module_roadmap": module_roadmap,
    }
    return render(request, "dashboard/index.html", context)
