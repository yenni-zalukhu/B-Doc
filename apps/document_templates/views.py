from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render


@login_required
def index(request: HttpRequest) -> HttpResponse:
    """Halaman placeholder modul Manajemen Template Surat."""
    context = {
        "page_title": "Template Surat",
        "module_name": "Document Templates",
        "module_description": (
            "Modul ini disiapkan untuk mengelola template dokumen surat (.docx), "
            "versi template, dan daftar placeholder field yang tersedia."
        ),
        "planned_features": [
            "Unggah dan kelola master template surat Word (.docx)",
            "Inspeksi variabel/placeholder template otomatis",
            "Status aktif/nonaktif dan kategori surat",
        ],
    }
    return render(request, "components/module_placeholder.html", context)
