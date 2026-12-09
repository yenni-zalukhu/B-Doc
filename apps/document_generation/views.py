from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from apps.data_mapping.services import get_prepared_data_for_generation


@login_required
def index(request: HttpRequest) -> HttpResponse:
    """Halaman placeholder modul Pembuatan Dokumen."""
    context = {
        "page_title": "Generate Dokumen",
        "module_name": "Document Generation",
        "module_description": (
            "Modul ini disiapkan untuk proses pembuatan dokumen Word secara massal (bulk) "
            "berdasarkan data Excel atau Input Manual tervalidasi dan konversi ke format PDF."
        ),
        "planned_features": [
            "Bulk Document Generation dari data penerima tervalidasi ke file Word (.docx)",
            "PDF Conversion otomatis untuk siap cetak/arsip",
            "Penamaan file otomatis dan pengemasan ZIP hasil batch",
        ],
        "prepared_data": get_prepared_data_for_generation(request),
    }
    return render(request, "components/module_placeholder.html", context)
