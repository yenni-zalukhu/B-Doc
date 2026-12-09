from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.dispatch import receiver

from .services import record_activity


@receiver(user_logged_in)
def log_user_login(sender, request, user, **kwargs) -> None:
    """Mencatat aktivitas login pengguna ke ActivityLog."""
    record_activity(
        user=user,
        action="LOGIN",
        module="accounts",
        description=f"Pengguna {user.username} masuk ke sistem.",
        request=request,
    )


@receiver(user_logged_out)
def log_user_logout(sender, request, user, **kwargs) -> None:
    """Mencatat aktivitas logout pengguna ke ActivityLog."""
    if user is None:
        return
    record_activity(
        user=user,
        action="LOGOUT",
        module="accounts",
        description=f"Pengguna {user.username} keluar dari sistem.",
        request=request,
    )
