from django.urls import path

from . import views

app_name = "document_archive"

urlpatterns = [
    path("", views.index, name="index"),
]
