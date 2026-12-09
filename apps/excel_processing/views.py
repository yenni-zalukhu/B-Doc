from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render


@login_required
def index(request: HttpRequest) -> HttpResponse:
    """Halaman placeholder modul Pengolahan Excel."""
    context = {
        "page_title": "Pengolahan Excel",
        "module_name": "Excel Processing",
        "module_description": (
            "Modul ini disiapkan untuk mengunggah file Excel, mendeteksi struktur header, "
            "memetakan kolom secara otomatis, dan memvalidasi data sebelum pembuatan dokumen."
        ),
        "planned_features": [
            "Upload file Excel (.xlsx / .xls)",
            "Smart Excel Reader untuk berbagai struktur sheet",
            "Header Detection otomatis",
            "Automatic Column Mapping ke field sistem",
            "Data Validation kelengkapan dan konsistensi baris",
        ],
    }
    return render(request, "components/module_placeholder.html", context)
