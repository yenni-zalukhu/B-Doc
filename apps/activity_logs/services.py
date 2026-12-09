import logging

from django.http import HttpRequest

from .models import ActivityLog

logger = logging.getLogger(__name__)


def get_client_ip(request: HttpRequest | None) -> str | None:
    """Mengambil alamat IP klien secara aman dari request HTTP."""
    if request is None:
        return None
    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def record_activity(
    *,
    user=None,
    action: str,
    module: str = "",
    description: str = "",
    request: HttpRequest | None = None,
) -> ActivityLog | None:
    """Menyimpan satu entri aktivitas pengguna ke tabel ActivityLog.

    Gunakan konstanta dari ``apps.activity_logs.constants`` untuk ``action`` dan ``module``.
    Kegagalan pencatatan log dicatat ke logger tanpa menghentikan proses utama.
    """
    if user is not None and not getattr(user, "is_authenticated", False):
        user = None
    try:
        return ActivityLog.objects.create(
            user=user,
            action=action[:50],
            module=module[:50],
            description=description,
            ip_address=get_client_ip(request),
        )
    except Exception:  # pragma: no cover - defensif, log tidak boleh mematahkan fitur
        logger.exception("Gagal mencatat activity log action=%s", action)
        return None
