from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render


@login_required
def index(request: HttpRequest) -> HttpResponse:
    """Halaman placeholder modul Pembuatan Dokumen."""
    context = {
        "page_title": "Generate Dokumen",
        "module_name": "Document Generation",
        "module_description": (
            "Modul ini disiapkan untuk proses pembuatan dokumen Word secara massal (bulk) "
            "berdasarkan data Excel tervalidasi dan konversi ke format PDF."
        ),
        "planned_features": [
            "Bulk Document Generation dari baris Excel ke file Word (.docx)",
            "PDF Conversion otomatis untuk siap cetak/arsip",
            "Penamaan file otomatis dan pengemasan ZIP hasil batch",
        ],
    }
    return render(request, "components/module_placeholder.html", context)
