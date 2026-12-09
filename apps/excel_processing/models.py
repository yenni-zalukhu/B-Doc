"""Model database untuk modul Pengolahan Excel (Upload & Smart Excel Reader)."""

from __future__ import annotations

import os
import uuid
from pathlib import Path

from django.conf import settings
from django.db import models
from django.utils import timezone


def excel_upload_path(instance: "ExcelUpload", filename: str) -> str:
    """Menentukan path penyimpanan unik untuk file Excel yang diunggah."""
    clean_name = os.path.basename(filename)
    stem = Path(clean_name).stem[:60]
    ext = Path(clean_name).suffix.lower()
    safe_stem = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "_" for ch in stem).strip("_") or "excel"
    now = timezone.localtime()
    unique_token = uuid.uuid4().hex[:10]
    return f"excel_uploads/{now:%Y/%m}/{unique_token}_{safe_stem}{ext}"


class ExcelUpload(models.Model):
    """Metadata file Excel yang diunggah pegawai beserta status pembacaannya."""

    class Status(models.TextChoices):
        PENDING = "pending", "Menunggu Diproses"
        PARSED = "parsed", "Berhasil Dibaca"
        FAILED = "failed", "Gagal Dibaca"

    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="excel_uploads",
        verbose_name="Diunggah Oleh",
    )
    file = models.FileField(
        "File Excel",
        upload_to=excel_upload_path,
        max_length=255,
    )
    original_filename = models.CharField(
        "Nama File Asli",
        max_length=255,
    )
    file_extension = models.CharField(
        "Format File",
        max_length=10,
    )
    file_size = models.PositiveBigIntegerField(
        "Ukuran File (Byte)",
        default=0,
    )
    status = models.CharField(
        "Status Pembacaan",
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    error_message = models.TextField(
        "Pesan Kesalahan",
        blank=True,
    )
    sheet_count = models.PositiveIntegerField(
        "Jumlah Sheet",
        default=0,
    )
    selected_sheet = models.ForeignKey(
        "ExcelSheet",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="Sheet Terpilih",
    )
    created_at = models.DateTimeField(
        "Tanggal Upload",
        auto_now_add=True,
        db_index=True,
    )
    updated_at = models.DateTimeField(
        "Diperbarui Pada",
        auto_now=True,
    )

    class Meta:
        verbose_name = "Upload Excel"
        verbose_name_plural = "Riwayat Upload Excel"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        status_label = dict(self.Status.choices).get(self.status, self.status)
        return f"{self.original_filename} ({status_label})"

    @property
    def formatted_size(self) -> str:
        """Mengembalikan ukuran file dalam format mudah dibaca (KB / MB)."""
        size = float(self.file_size or 0)
        if size < 1024:
            return f"{int(size)} B"
        if size < 1024 * 1024:
            return f"{size / 1024:.1f} KB"
        return f"{size / (1024 * 1024):.2f} MB"

    @property
    def active_sheet(self) -> "ExcelSheet | None":
        """Mengembalikan sheet terpilih atau sheet pertama jika belum dipilih."""
        if self.selected_sheet_id:
            return self.selected_sheet
        return self.sheets.order_by("sheet_index").first()

    def delete(self, *args, **kwargs):
        """Menghapus record beserta file fisik di storage jika masih ada."""
        file_field = self.file
        result = super().delete(*args, **kwargs)
        if file_field and file_field.name:
            file_field.storage.delete(file_field.name)
        return result


class ExcelSheet(models.Model):
    """Informasi struktur dan metadata hasil pembacaan tiap sheet dalam workbook."""

    upload = models.ForeignKey(
        ExcelUpload,
        on_delete=models.CASCADE,
        related_name="sheets",
        verbose_name="File Upload",
    )
    sheet_name = models.CharField(
        "Nama Sheet",
        max_length=255,
    )
    sheet_index = models.PositiveIntegerField(
        "Indeks Sheet",
        default=0,
    )
    total_rows = models.PositiveIntegerField(
        "Total Baris Sheet",
        default=0,
    )
    total_columns = models.PositiveIntegerField(
        "Total Kolom Sheet",
        default=0,
    )
    detected_header_row = models.PositiveIntegerField(
        "Baris Header Terdeteksi",
        default=1,
        help_text="Nomor baris Excel (1-based) yang terdeteksi otomatis sebagai header.",
    )
    header_row = models.PositiveIntegerField(
        "Baris Header Aktif",
        default=1,
        help_text="Nomor baris Excel (1-based) yang digunakan sebagai nama kolom.",
    )
    data_row_count = models.PositiveIntegerField(
        "Jumlah Baris Data",
        default=0,
    )
    columns_metadata = models.JSONField(
        "Metadata Kolom",
        default=list,
    )
    is_selected = models.BooleanField(
        "Sheet Aktif",
        default=False,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Sheet Excel"
        verbose_name_plural = "Daftar Sheet Excel"
        ordering = ["sheet_index"]
        constraints = [
            models.UniqueConstraint(
                fields=["upload", "sheet_index"],
                name="uniq_excel_sheet_per_upload",
            )
        ]

    def __str__(self) -> str:
        return f"{self.upload.original_filename} — {self.sheet_name}"

    @property
    def column_names(self) -> list[str]:
        """Daftar nama kolom terurut untuk sheet ini."""
        return [col.get("name", "") for col in (self.columns_metadata or [])]


class ExcelRow(models.Model):
    """Satu baris data hasil pembacaan sheet Excel yang siap dipetakan."""

    sheet = models.ForeignKey(
        ExcelSheet,
        on_delete=models.CASCADE,
        related_name="rows",
        verbose_name="Sheet Excel",
    )
    row_number = models.PositiveIntegerField(
        "Nomor Baris Excel",
        help_text="Nomor baris asli pada file Excel (dimulai dari 1).",
    )
    row_index = models.PositiveIntegerField(
        "Urutan Data",
        help_text="Urutan baris data setelah header (dimulai dari 1).",
    )
    data = models.JSONField(
        "Data Terstruktur",
        default=dict,
    )
    raw_cells = models.JSONField(
        "Nilai Sel Berurutan",
        default=list,
    )

    class Meta:
        verbose_name = "Baris Data Excel"
        verbose_name_plural = "Data Baris Excel"
        ordering = ["row_number"]
        indexes = [
            models.Index(fields=["sheet", "row_number"]),
            models.Index(fields=["sheet", "row_index"]),
        ]

    def __str__(self) -> str:
        return f"Baris {self.row_number} ({self.sheet.sheet_name})"
