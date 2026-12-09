from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from .constants import Action, Module
from .services import record_activity


@receiver(user_logged_in)
def log_user_login(sender, request, user, **kwargs) -> None:
    """Mencatat aktivitas login pengguna ke ActivityLog."""
    record_activity(
        user=user,
        action=Action.LOGIN,
        module=Module.ACCOUNTS,
        description=f"Pengguna {user.username} masuk ke sistem.",
        request=request,
    )


@receiver(user_login_failed)
def log_user_login_failed(sender, credentials, request=None, **kwargs) -> None:
    """Mencatat percobaan login yang gagal (tanpa menyimpan kata sandi)."""
    identifier = str(credentials.get("username", ""))[:150]
    record_activity(
        user=None,
        action=Action.LOGIN_FAILED,
        module=Module.ACCOUNTS,
        description=f"Percobaan login gagal untuk '{identifier}'.",
        request=request,
    )


@receiver(user_logged_out)
def log_user_logout(sender, request, user, **kwargs) -> None:
    """Mencatat aktivitas logout pengguna ke ActivityLog."""
    if user is None:
        return
    record_activity(
        user=user,
        action=Action.LOGOUT,
        module=Module.ACCOUNTS,
        description=f"Pengguna {user.username} keluar dari sistem.",
        request=request,
    )
