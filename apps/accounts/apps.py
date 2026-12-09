from django.apps import AppConfig


class AccountsConfig(AppConfig):
    """Konfigurasi aplikasi autentikasi dan manajemen pengguna B-Doc."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounts"
    verbose_name = "Manajemen Akun & Pengguna"
