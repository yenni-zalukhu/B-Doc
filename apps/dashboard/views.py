from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import timezone

from apps.accounts.permissions import is_administrator

from . import services

QUICK_ACTIONS = [
    {"label": "Upload Excel", "icon": "bi-cloud-arrow-up", "url_name": "excel_processing:index"},
    {"label": "Template Surat", "icon": "bi-file-earmark-richtext", "url_name": "document_templates:index"},
    {"label": "Generate Dokumen", "icon": "bi-lightning-charge", "url_name": "document_generation:index"},
    {"label": "Arsip Dokumen", "icon": "bi-archive", "url_name": "document_archive:index"},
]

WORKFLOW_STEPS = [
    "Upload file Excel",
    "Sistem membaca sheet & header",
    "Pencocokan kolom otomatis",
    "Periksa & perbaiki mapping",
    "Validasi data",
    "Pilih jenis surat & template",
    "Generate Word/PDF",
    "Dokumen tersimpan di arsip",
]


@login_required
def index(request: HttpRequest) -> HttpResponse:
    """Dashboard utama B-Doc dengan statistik aktual dari database."""
    user = request.user
    context = {
        "page_title": "Dashboard",
        "greeting": services.get_greeting(),
        "today": timezone.localtime(),
        "stats": services.get_dashboard_stats(user),
        "recent_activities": services.get_recent_activities(user),
        "activity_chart": services.get_activity_chart(user),
        "quick_actions": QUICK_ACTIONS,
        "workflow_steps": WORKFLOW_STEPS,
        "is_admin": is_administrator(user),
    }
    if context["is_admin"]:
        context["user_summary"] = services.get_user_summary()
    return render(request, "dashboard/index.html", context)
