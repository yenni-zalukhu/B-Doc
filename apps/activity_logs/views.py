from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from .models import ActivityLog


@login_required
def index(request: HttpRequest) -> HttpResponse:
    """Menampilkan daftar log aktivitas terbaru."""
    logs_qs = ActivityLog.objects.select_related("user")
    if not request.user.is_staff:
        logs_qs = logs_qs.filter(user=request.user)

    context = {
        "page_title": "Log Aktivitas",
        "logs": logs_qs[:50],
    }
    return render(request, "activity_logs/index.html", context)
