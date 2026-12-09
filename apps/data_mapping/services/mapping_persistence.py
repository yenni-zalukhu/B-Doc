"""Layanan persistensi, validasi submit, dan ringkasan status pemetaan kolom."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence

from django.db import transaction

from apps.activity_logs.services import record_activity
from apps.data_mapping.models import ColumnMappingItem, MappingConfiguration

from .column_matcher import ColumnMatchResult, FieldDefinition, get_confidence_category
from .mapping_engine import MappingEngine
from .mock_provider import ExcelSheetPreview


@dataclass
class MappingRowState:
    """Representasi satu baris tabel pemetaan pada antarmuka web."""

    index: int
    original_name: str
    normalized_name: str
    recommended_field: str | None
    selected_field: str | None
    method: str
    confidence_score: float
    confidence_level: str
    confidence_label: str
    status: str
    is_manual_override: bool
    candidates: list[dict[str, object]]
    notes: str = ""


class MappingValidationError(ValueError):
    """Kesalahan validasi saat pengguna menyimpan konfigurasi pemetaan."""


def build_mapping_context(
    preview: ExcelSheetPreview,
    engine: MappingEngine | None = None,
) -> dict[str, object]:
    """Menyiapkan seluruh data tampilan untuk halaman Pemetaan Kolom Excel."""
    active_engine = engine or MappingEngine()
    engine_results: list[ColumnMatchResult] = active_engine.map_headers(preview.headers)
    field_defs: tuple[FieldDefinition, ...] = active_engine.matcher.field_definitions
    fields_by_key = {f.key: f for f in field_defs}

    saved_config = (
        MappingConfiguration.objects.filter(
            source_reference=preview.source_reference,
            sheet_name=preview.sheet_name,
        )
        .prefetch_related("items")
        .first()
    )
    saved_items_by_header: dict[str, ColumnMappingItem] = {}
    if saved_config:
        saved_items_by_header = {item.excel_header: item for item in saved_config.items.all()}

    rows: list[MappingRowState] = []
    for idx, res in enumerate(engine_results):
        saved_item = saved_items_by_header.get(res.original_name)
        if saved_item is not None:
            selected_field = saved_item.target_field or None
            is_override = saved_item.is_manual_override
            if is_override:
                status = "manual" if selected_field else "unmatched"
                method = "manual" if selected_field else "unmatched"
            else:
                status = res.status
                method = res.method
        else:
            selected_field = res.recommended_field
            is_override = False
            status = res.status
            method = res.method

        conf_level, conf_label = get_confidence_category(res.confidence_score)

        rows.append(
            MappingRowState(
                index=idx,
                original_name=res.original_name,
                normalized_name=res.normalized_name,
                recommended_field=res.recommended_field,
                selected_field=selected_field,
                method=method,
                confidence_score=res.confidence_score,
                confidence_level=conf_level,
                confidence_label=conf_label,
                status=status,
                is_manual_override=is_override,
                candidates=[
                    {
                        "field_key": c.field_key,
                        "score": c.score,
                        "matched_term": c.matched_term,
                    }
                    for c in res.candidates
                ],
                notes=res.notes,
            )
        )

    assigned_fields = {row.selected_field for row in rows if row.selected_field}
    required_fields = [f for f in field_defs if f.required]
    unmapped_required = [f for f in required_fields if f.key not in assigned_fields]
    review_count = sum(1 for row in rows if row.status == "manual_review")
    is_saved = bool(saved_config and saved_config.is_confirmed)
    can_proceed = is_saved and len(unmapped_required) == 0

    preview_rows = [
        [record.get(header, "") for header in preview.headers]
        for record in preview.sample_rows
    ]

    return {
        "preview": preview,
        "preview_rows": preview_rows,
        "rows": rows,
        "field_definitions": field_defs,
        "fields_by_key": fields_by_key,
        "required_fields": required_fields,
        "unmapped_required_fields": unmapped_required,
        "mapped_count": len(assigned_fields),
        "total_columns": len(preview.headers),
        "review_count": review_count,
        "saved_config": saved_config,
        "is_saved": is_saved,
        "can_proceed_to_validation": can_proceed,
    }


@transaction.atomic
def save_mapping_configuration(
    *,
    preview: ExcelSheetPreview,
    submitted_mappings: Mapping[int, str],
    user,
    request=None,
    engine: MappingEngine | None = None,
) -> tuple[MappingConfiguration, list[FieldDefinition]]:
    """Memvalidasi dan menyimpan konfigurasi pemetaan kolom ke database."""
    active_engine = engine or MappingEngine()
    engine_results = active_engine.map_headers(preview.headers)
    field_defs = active_engine.matcher.field_definitions
    fields_by_key = {f.key: f for f in field_defs}

    seen_targets: dict[str, str] = {}
    cleaned_targets: list[str] = []

    for idx, res in enumerate(engine_results):
        raw_target = submitted_mappings.get(idx, "").strip()
        if raw_target and raw_target not in fields_by_key:
            raise MappingValidationError(
                f"Field standar '{raw_target}' untuk kolom '{res.original_name}' tidak valid."
            )
        if raw_target:
            field_def = fields_by_key[raw_target]
            if not field_def.allow_multiple and raw_target in seen_targets:
                raise MappingValidationError(
                    f"Field '{field_def.label}' tidak boleh dipetakan ke lebih dari satu kolom "
                    f"('{seen_targets[raw_target]}' dan '{res.original_name}')."
                )
            seen_targets[raw_target] = res.original_name
        cleaned_targets.append(raw_target)

    required_fields = [f for f in field_defs if f.required]
    unmapped_required = [f for f in required_fields if f.key not in seen_targets]
    is_confirmed = len(unmapped_required) == 0

    config, _ = MappingConfiguration.objects.update_or_create(
        source_reference=preview.source_reference,
        sheet_name=preview.sheet_name,
        defaults={
            "file_name": preview.file_name,
            "is_confirmed": is_confirmed,
            "confirmed_by": user,
        },
    )

    config.items.all().delete()
    items_to_create: list[ColumnMappingItem] = []
    for idx, res in enumerate(engine_results):
        chosen_target = cleaned_targets[idx]
        recommended_target = res.recommended_field or ""
        is_override = chosen_target != recommended_target
        method = (
            ColumnMappingItem.MatchingMethod.MANUAL
            if is_override
            else res.method
        )
        items_to_create.append(
            ColumnMappingItem(
                configuration=config,
                column_order=idx + 1,
                excel_header=res.original_name,
                normalized_header=res.normalized_name,
                target_field=chosen_target,
                matching_method=method,
                confidence_score=res.confidence_score,
                is_manual_override=is_override,
            )
        )
    ColumnMappingItem.objects.bulk_create(items_to_create)

    record_activity(
        user=user,
        action="SAVE_MAPPING",
        module="data_mapping",
        description=(
            f"Menyimpan pemetaan kolom untuk {preview.file_name} [{preview.sheet_name}] "
            f"(terpetakan: {len(seen_targets)}/{len(engine_results)}, terkonfirmasi: {is_confirmed})."
        ),
        request=request,
    )

    return config, unmapped_required


@transaction.atomic
def reset_mapping_configuration(*, preview: ExcelSheetPreview, user, request=None) -> None:
    """Menghapus override tersimpan agar tampilan kembali ke rekomendasi awal engine."""
    MappingConfiguration.objects.filter(
        source_reference=preview.source_reference,
        sheet_name=preview.sheet_name,
    ).delete()
    record_activity(
        user=user,
        action="RESET_MAPPING",
        module="data_mapping",
        description=f"Mereset pemetaan kolom untuk {preview.file_name} [{preview.sheet_name}].",
        request=request,
    )
