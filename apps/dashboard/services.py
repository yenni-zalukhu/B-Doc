"""Logika bisnis Dashboard: menghitung statistik dari data aktual di database."""

import logging
from datetime import datetime, time, timedelta

from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.exceptions import FieldError
from django.utils import timezone

from apps.accounts.permissions import is_administrator
from apps.activity_logs.models import ActivityLog

from .stats_config import DASHBOARD_STATS

logger = logging.getLogger(__name__)


def _resolve_model(label: str):
    try:
        return apps.get_model(label)
    except (LookupError, ValueError):
        return None


def build_stat(config: dict, user) -> dict:
    """Menghitung satu kartu statistik. Aman bila model/field belum tersedia."""
    stat = {
        "key": config["key"],
        "title": config["title"],
        "icon": config["icon"],
        "accent": config["accent"],
        "url_name": config.get("url_name"),
        "value": 0,
        "mine": None,
        "available": False,
        "subtitle": "Modul belum tersedia",
    }
    model = _resolve_model(config["model"])
    if model is None:
        return stat

    try:
        qs = model._default_manager.filter(**config.get("filter", {}))
        if config.get("exclude"):
            qs = qs.exclude(**config["exclude"])
        stat["value"] = qs.count()
        owner_field = config.get("owner_field")
        if owner_field:
            stat["mine"] = qs.filter(**{owner_field: user}).count()
        stat["available"] = True
        if stat["mine"] is not None and not is_administrator(user):
            stat["subtitle"] = f"{stat['mine']} oleh Anda"
        else:
            stat["subtitle"] = "Total seluruh pengguna"
    except FieldError:
        logger.warning("Konfigurasi statistik dashboard '%s' tidak cocok dengan model.", config["key"])
        stat["subtitle"] = "Konfigurasi statistik perlu disesuaikan"
    return stat


def get_dashboard_stats(user) -> list[dict]:
    return [build_stat(cfg, user) for cfg in DASHBOARD_STATS]


def get_greeting(now=None) -> str:
    """Sapaan berdasarkan jam lokal (Asia/Jakarta)."""
    hour = timezone.localtime(now).hour
    if 4 <= hour < 11:
        return "Selamat pagi"
    if 11 <= hour < 15:
        return "Selamat siang"
    if 15 <= hour < 18:
        return "Selamat sore"
    return "Selamat malam"


def get_recent_activities(user, limit: int = 6):
    qs = ActivityLog.objects.select_related("user")
    if not is_administrator(user):
        qs = qs.filter(user=user)
    return list(qs[:limit])


def _start_of_local_day(day):
    """Datetime aware awal hari lokal (hindari lookup __date yang butuh tabel timezone MySQL)."""
    return timezone.make_aware(datetime.combine(day, time.min))


def get_activity_chart(user, days: int = 7) -> list[dict]:
    """Jumlah aktivitas per hari selama ``days`` hari terakhir (untuk grafik batang sederhana)."""
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    qs = ActivityLog.objects.filter(created_at__gte=_start_of_local_day(start))
    if not is_administrator(user):
        qs = qs.filter(user=user)
    counts: dict = {}
    for created_at in qs.values_list("created_at", flat=True).iterator():
        day = timezone.localtime(created_at).date()
        counts[day] = counts.get(day, 0) + 1
    series = [{"date": start + timedelta(days=i), "total": counts.get(start + timedelta(days=i), 0)}
              for i in range(days)]
    peak = max((d["total"] for d in series), default=0) or 1
    for d in series:
        d["percent"] = round(d["total"] * 100 / peak)
    return series


def get_user_summary() -> dict:
    User = get_user_model()
    return {
        "total": User.objects.count(),
        "active": User.objects.filter(is_active=True).count(),
        "admins": User.objects.filter(is_active=True, role=User.Role.ADMIN).count(),
        "logins_today": ActivityLog.objects.filter(
            action="LOGIN", created_at__gte=_start_of_local_day(timezone.localdate())
        ).values("user").distinct().count(),
    }
