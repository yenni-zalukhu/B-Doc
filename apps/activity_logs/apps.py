from django.apps import AppConfig


class ActivityLogsConfig(AppConfig):
    """Konfigurasi aplikasi pencatatan aktivitas pengguna B-Doc."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.activity_logs"
    verbose_name = "Log Aktivitas"

    def ready(self) -> None:
        import apps.activity_logs.signals  # noqa: F401
