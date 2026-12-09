from datetime import datetime, time, timedelta

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import timezone

from apps.accounts.permissions import is_administrator

from .constants import ACTION_LABELS, MODULE_LABELS
from .models import ActivityLog


@login_required
def index(request: HttpRequest) -> HttpResponse:
    """Menampilkan daftar log aktivitas dengan filter, pencarian, dan pagination."""
    is_admin = is_administrator(request.user)
    logs_qs = ActivityLog.objects.select_related("user")
    if not is_admin:
        logs_qs = logs_qs.filter(user=request.user)

    q = (request.GET.get("q") or "").strip()
    action = (request.GET.get("action") or "").strip()
    module = (request.GET.get("module") or "").strip()
    date_str = (request.GET.get("date") or "").strip()

    if q:
        logs_qs = logs_qs.filter(
            Q(description__icontains=q)
            | Q(user__username__icontains=q)
            | Q(user__first_name__icontains=q)
            | Q(user__last_name__icontains=q)
        )
    if action:
        logs_qs = logs_qs.filter(action=action)
    if module:
        logs_qs = logs_qs.filter(module=module)
    if date_str:
        try:
            target_date = datetime.strptime(date_str, "%Y-%m-%d").date()
            start = timezone.make_aware(datetime.combine(target_date, time.min))
            end = start + timedelta(days=1)
            logs_qs = logs_qs.filter(created_at__gte=start, created_at__lt=end)
        except ValueError:
            date_str = ""

    paginator = Paginator(logs_qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    context = {
        "page_title": "Log Aktivitas",
        "page_obj": page_obj,
        "logs": page_obj.object_list,
        "is_admin": is_admin,
        "action_choices": ACTION_LABELS.items(),
        "module_choices": MODULE_LABELS.items(),
        "filters": {"q": q, "action": action, "module": module, "date": date_str},
    }
    return render(request, "activity_logs/index.html", context)
