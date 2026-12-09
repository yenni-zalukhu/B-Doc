from django.urls import path

from . import views

app_name = "excel_processing"

urlpatterns = [
    path("", views.index, name="index"),
]
