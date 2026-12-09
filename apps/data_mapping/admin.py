from django.contrib import admin

from .models import ColumnMappingItem, MappingConfiguration


class ColumnMappingItemInline(admin.TabularInline):
    """Inline item pemetaan kolom pada halaman konfigurasi."""

    model = ColumnMappingItem
    extra = 0
    readonly_fields = ("excel_header", "normalized_header", "matching_method", "confidence_score")


@admin.register(MappingConfiguration)
class MappingConfigurationAdmin(admin.ModelAdmin):
    """Registrasi admin untuk konfigurasi pemetaan kolom."""

    list_display = ("file_name", "sheet_name", "is_confirmed", "confirmed_by", "updated_at")
    list_filter = ("is_confirmed", "updated_at")
    search_fields = ("file_name", "sheet_name", "source_reference")
    inlines = [ColumnMappingItemInline]
