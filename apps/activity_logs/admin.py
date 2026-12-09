from django.contrib import admin

from .models import ActivityLog


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    """Konfigurasi tampilan read-only log aktivitas di Django Admin."""

    list_display = ("created_at", "user", "action", "module", "ip_address")
    list_filter = ("action", "module", "created_at")
    search_fields = ("user__username", "description", "ip_address")
    readonly_fields = ("user", "action", "module", "description", "ip_address", "created_at")

    def has_add_permission(self, request) -> bool:
        return False
