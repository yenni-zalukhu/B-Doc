from django.conf import settings
from django.db import models


class MappingConfiguration(models.Model):
    """Konfigurasi pemetaan kolom untuk satu sumber file dan sheet Excel."""

    source_reference = models.CharField(
        "Referensi Sumber",
        max_length=120,
        db_index=True,
        help_text="Penanda sumber file (mis. ID upload Excel Processing atau mock).",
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
