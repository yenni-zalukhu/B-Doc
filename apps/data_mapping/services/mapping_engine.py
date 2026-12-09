"""Mesin rekomendasi pemetaan kolom batch untuk daftar header Excel."""

from __future__ import annotations

from typing import Mapping, Sequence

from .column_matcher import (
    ColumnMatchResult,
    ColumnMatcher,
    FieldDefinition,
    MappingConfig,
)

_METHOD_PRIORITY: dict[str, int] = {
    "exact": 3,
    "synonym": 2,
    "fuzzy": 1,
}


class MappingEngine:
    """Mengorkestrasi pemetaan otomatis seluruh header Excel beserta pencegahan duplikasi."""

    def __init__(
        self,
        field_definitions: Sequence[FieldDefinition] | Mapping[str, Sequence[str]] | None = None,
        config: MappingConfig | None = None,
        abbreviations: Mapping[str, str] | None = None,
    ) -> None:
        self.matcher = ColumnMatcher(
            field_definitions=field_definitions,
            config=config,
            abbreviations=abbreviations,
        )

    def map_headers(self, headers: Sequence[object]) -> list[ColumnMatchResult]:
        """Memetakan daftar header Excel dan mencegah dua kolom otomatis ke field yang sama."""
        results = [self.matcher.match_column(header) for header in headers]
        self._resolve_duplicate_assignments(results)
        return results

    def _resolve_duplicate_assignments(self, results: list[ColumnMatchResult]) -> None:
        grouped_indices: dict[str, list[int]] = {}
        for idx, result in enumerate(results):
            if result.recommended_field:
                grouped_indices.setdefault(result.recommended_field, []).append(idx)

        for field_key, indices in grouped_indices.items():
            if len(indices) <= 1:
                continue

            field_def = self.matcher.get_field(field_key)
            if field_def and field_def.allow_multiple:
                continue

            winner_idx = max(
                indices,
                key=lambda i: (
                    results[i].confidence_score,
                    _METHOD_PRIORITY.get(results[i].method, 0),
                    -i,
                ),
            )
            winner_header = results[winner_idx].original_name

            for idx in indices:
                if idx == winner_idx:
                    continue
                loser = results[idx]
                loser.recommended_field = None
                loser.status = "manual_review"
                loser.confidence_level = "low"
                loser.notes = (
                    f"Konflik pemetaan duplikat: field '{field_key}' sudah dipetakan "
                    f"secara otomatis ke kolom '{winner_header}'."
                )

    @staticmethod
    def to_mapping_dict(results: Sequence[ColumnMatchResult]) -> dict[str, str]:
        """Mengembalikan peta ringkas {header_excel: field_bdoc} untuk hasil yang terpetakan."""
        return {
            item.original_name: item.recommended_field
            for item in results
            if item.recommended_field is not None
        }
