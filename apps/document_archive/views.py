from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render


@login_required
def index(request: HttpRequest) -> HttpResponse:
    """Halaman placeholder modul Arsip Dokumen."""
    context = {
        "page_title": "Arsip Dokumen",
        "module_name": "Document Archive",
        "module_description": (
            "Modul ini disiapkan untuk menyimpan, mencari, memfilter, dan mengunduh "
            "dokumen administrasi hasil generate secara terpusat."
        ),
        "planned_features": [
            "Penyimpanan terstruktur dokumen Word & PDF hasil generate",
            "Pencarian dokumen berdasarkan tanggal, jenis surat, dan pembuat",
            "Pengunduhan ulang dokumen atau paket arsip",
        ],
    }
    return render(request, "components/module_placeholder.html", context)
