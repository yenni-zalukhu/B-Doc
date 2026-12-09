from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render


@login_required
def index(request: HttpRequest) -> HttpResponse:
    """Halaman placeholder modul Pemetaan & Validasi Data."""
    context = {
        "page_title": "Pemetaan Data",
        "module_name": "Data Mapping",
        "module_description": (
            "Modul ini disiapkan untuk mencocokkan kolom hasil pembacaan Excel dengan "
            "field yang dibutuhkan sistem secara otomatis maupun manual, serta memvalidasi data."
        ),
        "planned_features": [
            "Automatic Column Mapping dari header Excel ke field standar B-Doc",
            "Penyesuaian pemetaan kolom secara manual oleh operator",
            "Aturan validasi kelengkapan dan format data per field",
            "Pratinjau baris bermasalah sebelum proses generate dokumen",
        ],
    }
    return render(request, "components/module_placeholder.html", context)
