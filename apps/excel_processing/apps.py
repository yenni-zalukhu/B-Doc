from django.apps import AppConfig


class ExcelProcessingConfig(AppConfig):
    """Konfigurasi aplikasi pengolahan file Excel B-Doc."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.excel_processing"
    verbose_name = "Pengolahan Excel"
