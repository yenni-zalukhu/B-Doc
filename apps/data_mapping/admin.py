from django.contrib import admin

from .models import (
    ColumnMappingItem,
    MappingConfiguration,
    PreparedBatch,
    PreparedRecipientItem,
)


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


class PreparedRecipientItemInline(admin.TabularInline):
    """Inline item data penerima dalam satu batch persiapan."""

    model = PreparedRecipientItem
    extra = 0
    readonly_fields = ("row_number", "nama_instansi", "is_valid", "has_duplicate_warning")


@admin.register(PreparedBatch)
class PreparedBatchAdmin(admin.ModelAdmin):
    """Registrasi admin untuk batch data siap generate."""

    list_display = (
        "id",
        "source_type",
        "source_name",
        "sheet_name",
        "total_records",
        "valid_records",
        "invalid_records",
        "status",
        "created_by",
        "updated_at",
    )
    list_filter = ("source_type", "status", "updated_at")
    search_fields = ("source_name", "sheet_name")
    inlines = [PreparedRecipientItemInline]
