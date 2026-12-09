from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    """Konfigurasi panel admin untuk pengelolaan akun pegawai B-Doc."""

    list_display = (
        "username",
        "email",
        "first_name",
        "last_name",
        "employee_id",
        "department",
        "role",
        "is_staff",
        "is_active",
    )
    list_filter = ("role", "is_staff", "is_superuser", "is_active", "groups")
    search_fields = ("username", "first_name", "last_name", "email", "employee_id", "department")

    fieldsets = UserAdmin.fieldsets + (
        (
            "Informasi Pegawai B-Doc",
            {
                "fields": ("employee_id", "department", "role"),
            },
        ),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        (
            "Informasi Pegawai B-Doc",
            {
                "fields": ("first_name", "last_name", "email", "employee_id", "department", "role"),
            },
        ),
    )
