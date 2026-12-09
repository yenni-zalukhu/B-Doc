from django.apps import AppConfig


class DashboardConfig(AppConfig):
    """Konfigurasi aplikasi dashboard utama B-Doc."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.dashboard"
    verbose_name = "Dashboard Utama"
