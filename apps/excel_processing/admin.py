"""Registrasi admin untuk aplikasi pengolahan Excel."""

from django.contrib import admin

from .models import ExcelRow, ExcelSheet, ExcelUpload


class ExcelSheetInline(admin.TabularInline):
    """Tampilkan daftar sheet pada detail upload di Django Admin."""

    model = ExcelSheet
    extra = 0
    readonly_fields = (
        "sheet_name",
        "sheet_index",
        "total_rows",
        "total_columns",
        "detected_header_row",
        "header_row",
        "data_row_count",
        "is_selected",
    )
    can_delete = False


@admin.register(ExcelUpload)
class ExcelUploadAdmin(admin.ModelAdmin):
    list_display = (
        "original_filename",
        "uploaded_by",
        "file_extension",
        "formatted_size",
        "sheet_count",
        "status",
        "created_at",
    )
    list_filter = ("status", "file_extension", "created_at")
    search_fields = ("original_filename", "uploaded_by__username", "uploaded_by__first_name")
    readonly_fields = ("file_size", "file_extension", "sheet_count", "created_at", "updated_at")
    inlines = [ExcelSheetInline]


@admin.register(ExcelSheet)
class ExcelSheetAdmin(admin.ModelAdmin):
    list_display = (
        "sheet_name",
        "upload",
        "total_rows",
        "total_columns",
        "detected_header_row",
        "header_row",
        "data_row_count",
        "is_selected",
    )
    list_filter = ("is_selected",)
    search_fields = ("sheet_name", "upload__original_filename")


@admin.register(ExcelRow)
class ExcelRowAdmin(admin.ModelAdmin):
    list_display = ("sheet", "row_number", "row_index")
    list_filter = ("sheet__upload",)
    search_fields = ("sheet__sheet_name", "sheet__upload__original_filename")
