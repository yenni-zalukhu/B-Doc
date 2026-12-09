from django.apps import AppConfig


class DocumentArchiveConfig(AppConfig):
    """Konfigurasi aplikasi arsip dokumen hasil generate B-Doc."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.document_archive"
    verbose_name = "Arsip Dokumen"
