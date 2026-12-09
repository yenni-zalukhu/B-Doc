from django.urls import path

from . import views

app_name = "excel_processing"

urlpatterns = [
    path("", views.index, name="index"),
    path("riwayat/", views.history, name="history"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/select-sheet/", views.select_sheet, name="select_sheet"),
    path("<int:pk>/update-header/", views.update_header_row, name="update_header_row"),
    path("<int:pk>/delete/", views.delete_upload, name="delete"),
    path("<int:pk>/mapping-payload/", views.mapping_payload, name="mapping_payload"),
]
