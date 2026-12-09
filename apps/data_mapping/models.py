from django.conf import settings
from django.db import models


class MappingConfiguration(models.Model):
    """Konfigurasi pemetaan kolom untuk satu sumber file dan sheet Excel."""

    source_reference = models.CharField(
        "Referensi Sumber",
        max_length=120,
        db_index=True,
        help_text="Penanda sumber file (mis. excel_upload:<id>).",
    )
    file_name = models.CharField("Nama File Excel", max_length=255)
    sheet_name = models.CharField("Nama Sheet", max_length=255)
    is_confirmed = models.BooleanField("Terkonfirmasi", default=False)
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="mapping_configurations",
        verbose_name="Dikonfirmasi Oleh",
    )
    created_at = models.DateTimeField("Dibuat Pada", auto_now_add=True)
    updated_at = models.DateTimeField("Diperbarui Pada", auto_now=True)

    class Meta:
        verbose_name = "Konfigurasi Pemetaan Kolom"
        verbose_name_plural = "Daftar Konfigurasi Pemetaan Kolom"
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["source_reference", "sheet_name"],
                name="uniq_mapping_source_sheet",
            )
        ]

    def __str__(self) -> str:
        return f"{self.file_name} [{self.sheet_name}]"


class ColumnMappingItem(models.Model):
    """Detail pemetaan satu kolom Excel ke field standar B-Doc."""

    class MatchingMethod(models.TextChoices):
        EXACT = "exact", "Exact"
        SYNONYM = "synonym", "Synonym"
        FUZZY = "fuzzy", "Fuzzy"
        AMBIGUOUS = "ambiguous", "Ambiguous"
        UNMATCHED = "unmatched", "Unmatched"
        MANUAL = "manual", "Manual"

    configuration = models.ForeignKey(
        MappingConfiguration,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="Konfigurasi",
    )
    column_order = models.PositiveIntegerField("Urutan Kolom", default=1)
    excel_header = models.CharField("Header Kolom Excel", max_length=255)
    normalized_header = models.CharField("Header Ternormalisasi", max_length=255, blank=True)
    target_field = models.CharField("Field Standar B-Doc", max_length=100, blank=True)
    matching_method = models.CharField(
        "Metode Pencocokan",
        max_length=20,
        choices=MatchingMethod.choices,
        default=MatchingMethod.UNMATCHED,
    )
    confidence_score = models.DecimalField(
        "Confidence Score",
        max_digits=5,
        decimal_places=2,
        default=0,
    )
    is_manual_override = models.BooleanField("Diubah Manual", default=False)
    created_at = models.DateTimeField("Dibuat Pada", auto_now_add=True)
    updated_at = models.DateTimeField("Diperbarui Pada", auto_now=True)

    class Meta:
        verbose_name = "Item Pemetaan Kolom"
        verbose_name_plural = "Daftar Item Pemetaan Kolom"
        ordering = ["column_order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["configuration", "excel_header"],
                name="uniq_config_excel_header",
            )
        ]

    def __str__(self) -> str:
        target = self.target_field or "(Belum Dipetakan)"
        return f"{self.excel_header} -> {target}"


class PreparedBatch(models.Model):
    """Batch hasil persiapan data terstandarisasi dari Excel maupun Input Manual."""

    class SourceType(models.TextChoices):
        EXCEL = "excel", "Upload Excel"
        MANUAL = "manual", "Input Manual"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        VALIDATED = "validated", "Sudah Divalidasi"
        READY = "ready", "Siap Generate Dokumen"

    source_type = models.CharField(
        "Sumber Data",
        max_length=20,
        choices=SourceType.choices,
        db_index=True,
    )
    excel_upload = models.ForeignKey(
        "excel_processing.ExcelUpload",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="prepared_batches",
        verbose_name="File Upload Excel",
    )
    excel_sheet = models.ForeignKey(
        "excel_processing.ExcelSheet",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="prepared_batches",
        verbose_name="Worksheet Excel",
    )
    mapping_configuration = models.ForeignKey(
        MappingConfiguration,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="prepared_batches",
        verbose_name="Konfigurasi Mapping",
    )
    source_name = models.CharField("Nama Sumber", max_length=255, blank=True)
    sheet_name = models.CharField("Nama Sheet", max_length=255, blank=True)
    status = models.CharField(
        "Status Batch",
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )
    total_records = models.PositiveIntegerField("Total Data", default=0)
    valid_records = models.PositiveIntegerField("Data Valid", default=0)
    invalid_records = models.PositiveIntegerField("Data Tidak Valid", default=0)
    duplicate_warning_count = models.PositiveIntegerField("Peringatan Duplikat", default=0)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="prepared_batches",
        verbose_name="Disiapkan Oleh",
    )
    created_at = models.DateTimeField("Dibuat Pada", auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField("Diperbarui Pada", auto_now=True)

    class Meta:
        verbose_name = "Batch Data Siap Generate"
        verbose_name_plural = "Daftar Batch Data Siap Generate"
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        label = self.source_name or "Input Manual"
        return f"[{self.get_source_type_display()}] {label} ({self.total_records} data)"


class PreparedRecipientItem(models.Model):
    """Satu record perusahaan/instansi terstandarisasi dalam PreparedBatch."""

    batch = models.ForeignKey(
        PreparedBatch,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="Batch Persiapan",
    )
    row_number = models.PositiveIntegerField(
        "Nomor Baris Sumber",
        help_text="Nomor baris asli pada Excel atau nomor urut pada input manual.",
    )
    nama_instansi = models.CharField("Nama Perusahaan / Instansi", max_length=255, blank=True)
    alamat = models.TextField("Alamat Lengkap", blank=True)
    extra_data = models.JSONField("Field Tambahan Terpetakan", default=dict, blank=True)
    is_valid = models.BooleanField("Valid", default=True, db_index=True)
    has_duplicate_warning = models.BooleanField("Peringatan Duplikat", default=False)
    validation_errors = models.JSONField("Detail Kesalahan/Peringatan", default=list, blank=True)
    is_selected = models.BooleanField("Dipilih untuk Generate", default=True)
    updated_at = models.DateTimeField("Diperbarui Pada", auto_now=True)

    class Meta:
        verbose_name = "Item Penerima Surat"
        verbose_name_plural = "Daftar Item Penerima Surat"
        ordering = ["row_number", "id"]
        indexes = [
            models.Index(fields=["batch", "row_number"]),
            models.Index(fields=["batch", "is_valid"]),
        ]

    def __str__(self) -> str:
        return f"#{self.row_number} {self.nama_instansi or '(Kosong)'}"
