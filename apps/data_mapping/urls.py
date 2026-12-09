from django.urls import path

from . import views

app_name = "data_mapping"

urlpatterns = [
    path("", views.index, name="index"),
    path("excel/<int:upload_id>/", views.excel_mapping, name="excel_mapping"),
    path("excel/<int:upload_id>/preview/", views.excel_preview, name="excel_preview"),
    path("sumber-data/", views.source_select, name="source_select"),
    path("input-manual/", views.manual_entry, name="manual_entry"),
    path("validasi/", views.validation_results, name="validation_results"),
    path("siap-generate/", views.prepared_summary, name="prepared_summary"),
]
