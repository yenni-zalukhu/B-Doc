"""Konfigurasi URL utama untuk proyek B-Doc."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("apps.accounts.urls")),
    path("", include("apps.dashboard.urls")),
    path("excel/", include("apps.excel_processing.urls")),
    path("mapping/", include("apps.data_mapping.urls")),
    path("templates-surat/", include("apps.document_templates.urls")),
    path("generate/", include("apps.document_generation.urls")),
    path("archive/", include("apps.document_archive.urls")),
    path("logs/", include("apps.activity_logs.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
