from django.apps import AppConfig


class DataMappingConfig(AppConfig):
    """Konfigurasi aplikasi pemetaan dan validasi data B-Doc."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.data_mapping"
    verbose_name = "Pemetaan & Validasi Data"
