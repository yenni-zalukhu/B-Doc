from django.apps import AppConfig


class DocumentTemplatesConfig(AppConfig):
    """Konfigurasi aplikasi manajemen template surat B-Doc."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.document_templates"
    verbose_name = "Manajemen Template Surat"
