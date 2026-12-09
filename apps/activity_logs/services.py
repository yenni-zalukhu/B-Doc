from django.http import HttpRequest

from .models import ActivityLog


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
) -> ActivityLog:
    """Menyimpan satu entri aktivitas pengguna ke tabel ActivityLog."""
    return ActivityLog.objects.create(
        user=user,
        action=action,
        module=module,
        description=description,
        ip_address=get_client_ip(request),
    )
