from django.urls import path

from . import views

app_name = "document_templates"

urlpatterns = [
    path("", views.index, name="index"),
]
