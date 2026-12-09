from django.apps import AppConfig


class DocumentGenerationConfig(AppConfig):
    """Konfigurasi aplikasi pembuatan dokumen otomatis B-Doc."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.document_generation"
    verbose_name = "Pembuatan Dokumen"
