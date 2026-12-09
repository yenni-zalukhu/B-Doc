"""Normalisasi header Excel, kamus sinonim standar, dan pencocokan kolom tunggal."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

from rapidfuzz import fuzz

DEFAULT_ABBREVIATIONS: dict[str, str] = {
    "no": "nomor",
    "nmr": "nomor",
    "tgl": "tanggal",
    "almt": "alamat",
    "perush": "perusahaan",
    "inst": "instansi",
    "pendaftaran": "pendaftaran",
}


@dataclass(frozen=True)
class FieldDefinition:
    """Definisi satu field standar B-Doc beserta daftar sinonimnya."""

    key: str
    label: str
    synonyms: tuple[str, ...] = ()
    allow_multiple: bool = False
    required: bool = False


DEFAULT_FIELD_DEFINITIONS: tuple[FieldDefinition, ...] = (
    FieldDefinition(
        key="nama_perusahaan",
        label="Nama Perusahaan",
        synonyms=(
            "Nama Perusahaan",
            "Nama Badan Usaha",
            "Nama Instansi",
            "Nama Pemberi Kerja",
            "Perusahaan",
            "Nama BNBA",
            "Nama Sekolah",
            "Nama Usaha",
            "Nama Potensi",
        ),
        required=True,
    ),
    FieldDefinition(
        key="alamat_perusahaan",
        label="Alamat Perusahaan",
        synonyms=(
            "Alamat",
            "Alamat Kantor",
            "Alamat Perusahaan",
            "Alamat Badan Usaha",
            "Alamat BNBA",
            "Alamat Potensi",
        ),
        required=True,
    ),
    FieldDefinition(
        key="nomor_pendaftaran",
        label="Nomor Pendaftaran",
        synonyms=(
            "Nomor Pendaftaran",
            "Nomor KPJ",
            "No KPJ",
            "Nomor Kepesertaan",
            "No. Pendaftaran",
        ),
        required=True,
    ),
    FieldDefinition(
        key="tanggal_pendaftaran",
        label="Tanggal Pendaftaran",
        synonyms=(
            "Tanggal Pendaftaran",
            "Tgl Pendaftaran",
            "Tanggal Daftar",
        ),
        required=False,
    ),
)


# Definisi field standar untuk jalur Pengolahan Excel & Input Manual
RECIPIENT_FIELD_DEFINITIONS: tuple[FieldDefinition, ...] = (
    FieldDefinition(
        key="nama_instansi",
        label="Nama Perusahaan / Instansi",
        synonyms=(
            "Nama Perusahaan",
            "Nama Perusahaan/Instansi",
            "Nama Instansi",
            "Nama Badan Usaha",
            "Nama Badan",
            "Nama BNBA",
            "Nama Sekolah",
            "Nama Lembaga",
            "Nama Pemberi Kerja",
            "Company Name",
            "Institution Name",
            "Nama Usaha",
            "Nama Potensi",
            "Perusahaan",
        ),
        required=True,
    ),
    FieldDefinition(
        key="alamat",
        label="Alamat",
        synonyms=(
            "Alamat",
            "Alamat Perusahaan",
            "Alamat Instansi",
            "Alamat Lengkap",
            "Alamat Kantor",
            "Alamat Badan Usaha",
            "Alamat BNBA",
            "Alamat Potensi",
            "Lokasi Perusahaan",
            "Address",
            "Company Address",
        ),
        required=True,
    ),
    FieldDefinition(
        key="nomor_pendaftaran",
        label="Nomor Pendaftaran",
        synonyms=(
            "Nomor Pendaftaran",
            "No. Pendaftaran",
            "No Pendaftaran",
            "No. Daftar",
            "No Daftar",
            "Nomor KPJ",
            "No KPJ",
            "NPP",
            "Nomor Kepesertaan",
        ),
        required=False,
    ),
    FieldDefinition(
        key="nomor_potensi",
        label="Nomor Potensi",
        synonyms=(
            "Nomor Potensi",
            "No. Potensi",
            "No Potensi",
            "Kode Potensi",
        ),
        required=False,
    ),
    FieldDefinition(
        key="telepon",
        label="Nomor Telepon",
        synonyms=(
            "Nomor Telepon",
            "No. Telepon",
            "No Telepon",
            "No Telp",
            "Telepon",
            "No. HP",
            "No HP",
            "HP",
            "WA",
        ),
        required=False,
    ),
    FieldDefinition(
        key="email",
        label="Email",
        synonyms=(
            "Email",
            "Email Perusahaan",
            "Alamat Email",
            "E-mail",
        ),
        required=False,
    ),
)


def get_confidence_category(score: float) -> tuple[str, str]:
    """Mengembalikan (kode_level, label_indonesia) sesuai rentang confidence 0-100."""
    if score >= 90.0:
        return "high", "Sangat yakin"
    if score >= 75.0:
        return "medium", "Cukup yakin"
    if score >= 50.0:
        return "low", "Perlu pemeriksaan"
    return "very_low", "Tidak direkomendasikan"


@dataclass(frozen=True)
class MappingConfig:
    """Konfigurasi ambang batas (threshold) untuk mesin pencocokan kolom."""

    high_confidence_threshold: float = 90.0
    medium_confidence_threshold: float = 75.0
    min_fuzzy_score: float = 60.0
    ambiguity_delta: float = 5.0

    def __post_init__(self) -> None:
        if not (0.0 <= self.min_fuzzy_score <= self.medium_confidence_threshold <= self.high_confidence_threshold <= 100.0):
            raise ValueError(
                "Urutan threshold tidak valid: wajib memenuhi "
                "0 <= min_fuzzy_score <= medium_confidence_threshold <= high_confidence_threshold <= 100."
            )
        if self.ambiguity_delta < 0.0:
            raise ValueError("ambiguity_delta tidak boleh bernilai negatif.")


@dataclass(frozen=True)
class CandidateMatch:
    """Kandidat field B-Doc beserta skor kemiripannya."""

    field_key: str
    score: float
    matched_term: str


@dataclass
class ColumnMatchResult:
    """Hasil rekomendasi pemetaan untuk satu header kolom Excel."""

    original_name: str
    normalized_name: str
    recommended_field: str | None
    method: str  # exact | synonym | fuzzy | unmatched | ambiguous
    confidence_score: float
    confidence_level: str  # high | medium | low
    status: str  # matched | manual_review | unmatched | invalid
    candidates: list[CandidateMatch]
    notes: str = ""

    def to_dict(self) -> dict[str, object]:
        """Konversi hasil ke dictionary agar mudah diserialisasi ke JSON/UI."""
        return {
            "original_name": self.original_name,
            "normalized_name": self.normalized_name,
            "recommended_field": self.recommended_field,
            "method": self.method,
            "confidence_score": self.confidence_score,
            "confidence_level": self.confidence_level,
            "status": self.status,
            "candidates": [
                {
                    "field_key": c.field_key,
                    "score": c.score,
                    "matched_term": c.matched_term,
                }
                for c in self.candidates
            ],
            "notes": self.notes,
        }


def normalize_column_name(raw_name: object) -> str:
    """Menormalkan nama kolom Excel tanpa merusak kata bermakna.

    - Mengubah ke huruf kecil.
    - Mengubah underscore, tanda hubung, dan tanda baca menjadi spasi.
    - Menghapus spasi berlebih di awal, tengah, dan akhir.
    """
    if not isinstance(raw_name, str):
        return ""
    cleaned = re.sub(r"[_\W]+", " ", raw_name.lower(), flags=re.UNICODE)
    return re.sub(r"\s+", " ", cleaned).strip()


def expand_abbreviations(
    normalized_name: str,
    abbreviations: Mapping[str, str] | None = None,
) -> str:
    """Memperluas singkatan umum per token kata (mis. 'tgl' -> 'tanggal')."""
    if not normalized_name:
        return ""
    abbr_map = abbreviations or DEFAULT_ABBREVIATIONS
    tokens = normalized_name.split()
    expanded = [abbr_map.get(token, token) for token in tokens]
    return " ".join(expanded)


def coerce_field_definitions(
    field_definitions: Sequence[FieldDefinition] | Mapping[str, Sequence[str]] | None,
) -> tuple[FieldDefinition, ...]:
    """Mengubah konfigurasi kamus field (list FieldDefinition atau dict) ke tuple standar."""
    if field_definitions is None:
        return DEFAULT_FIELD_DEFINITIONS
    if isinstance(field_definitions, Mapping):
        result: list[FieldDefinition] = []
        for key, synonyms in field_definitions.items():
            label = key.replace("_", " ").title()
            result.append(
                FieldDefinition(
                    key=key,
                    label=label,
                    synonyms=tuple(synonyms),
                )
            )
        return tuple(result)
    return tuple(field_definitions)


class ColumnMatcher:
    """Mesin pencocokan satu header kolom Excel terhadap kamus field standar B-Doc."""

    def __init__(
        self,
        field_definitions: Sequence[FieldDefinition] | Mapping[str, Sequence[str]] | None = None,
        config: MappingConfig | None = None,
        abbreviations: Mapping[str, str] | None = None,
    ) -> None:
        self.field_definitions = coerce_field_definitions(field_definitions)
        self.config = config or MappingConfig()
        self.abbreviations = abbreviations or DEFAULT_ABBREVIATIONS
        self._fields_by_key = {field.key: field for field in self.field_definitions}

        self._exact_index: dict[str, set[str]] = {}
        self._synonym_index: dict[str, set[str]] = {}
        self._search_terms: dict[str, list[tuple[str, str]]] = {}

        self._build_indexes()

    def _build_indexes(self) -> None:
        for field in self.field_definitions:
            exact_terms = {
                normalize_column_name(field.key),
                normalize_column_name(field.label),
            }
            for term in exact_terms:
                if term:
                    self._exact_index.setdefault(term, set()).add(field.key)

            terms_for_fuzzy: list[tuple[str, str]] = []
            for raw_term in (field.key, field.label, *field.synonyms):
                norm = normalize_column_name(raw_term)
                if not norm:
                    continue
                terms_for_fuzzy.append((norm, raw_term))
                self._synonym_index.setdefault(norm, set()).add(field.key)

                expanded = expand_abbreviations(norm, self.abbreviations)
                if expanded and expanded != norm:
                    terms_for_fuzzy.append((expanded, raw_term))
                    self._synonym_index.setdefault(expanded, set()).add(field.key)

            self._search_terms[field.key] = terms_for_fuzzy

    def get_field(self, field_key: str) -> FieldDefinition | None:
        """Mengambil definisi field berdasarkan key."""
        return self._fields_by_key.get(field_key)

    def _classify_confidence(self, score: float) -> str:
        if score >= self.config.high_confidence_threshold:
            return "high"
        if score >= self.config.medium_confidence_threshold:
            return "medium"
        return "low"

    def _find_fuzzy_candidates(self, normalized: str, expanded: str) -> list[CandidateMatch]:
        candidates: list[CandidateMatch] = []
        queries = [normalized]
        if expanded and expanded != normalized:
            queries.append(expanded)

        for field in self.field_definitions:
            best_score = 0.0
            best_term = field.label
            for norm_term, raw_term in self._search_terms.get(field.key, ()):
                for query in queries:
                    score = float(fuzz.WRatio(query, norm_term))
                    if score > best_score:
                        best_score = score
                        best_term = raw_term

            if best_score >= self.config.min_fuzzy_score:
                candidates.append(
                    CandidateMatch(
                        field_key=field.key,
                        score=round(best_score, 2),
                        matched_term=best_term,
                    )
                )

        candidates.sort(key=lambda item: item.score, reverse=True)
        return candidates

    def match_column(self, raw_header: object) -> ColumnMatchResult:
        """Mencocokkan satu nama header Excel dengan prioritas Exact -> Synonym -> Fuzzy."""
        original = raw_header if isinstance(raw_header, str) else ("" if raw_header is None else str(raw_header))
        normalized = normalize_column_name(raw_header)

        if not normalized:
            return ColumnMatchResult(
                original_name=original,
                normalized_name="",
                recommended_field=None,
                method="unmatched",
                confidence_score=0.0,
                confidence_level="low",
                status="invalid",
                candidates=[],
                notes="Header kolom kosong atau tidak valid.",
            )

        expanded = expand_abbreviations(normalized, self.abbreviations)

        # A. Exact Matching
        exact_matches = self._exact_index.get(normalized, set())
        if len(exact_matches) == 1:
            field_key = next(iter(exact_matches))
            return ColumnMatchResult(
                original_name=original,
                normalized_name=normalized,
                recommended_field=field_key,
                method="exact",
                confidence_score=100.0,
                confidence_level="high",
                status="matched",
                candidates=[CandidateMatch(field_key=field_key, score=100.0, matched_term=field_key)],
            )
        if len(exact_matches) > 1:
            candidates = [
                CandidateMatch(field_key=k, score=100.0, matched_term=k)
                for k in sorted(exact_matches)
            ]
            return ColumnMatchResult(
                original_name=original,
                normalized_name=normalized,
                recommended_field=None,
                method="ambiguous",
                confidence_score=100.0,
                confidence_level="low",
                status="manual_review",
                candidates=candidates,
                notes="Ditemukan lebih dari satu field standar dengan kecocokan persis.",
            )

        # B. Synonym Matching
        synonym_matches: set[str] = set(self._synonym_index.get(normalized, set()))
        if not synonym_matches and expanded != normalized:
            synonym_matches = set(self._synonym_index.get(expanded, set()))

        if len(synonym_matches) == 1:
            field_key = next(iter(synonym_matches))
            return ColumnMatchResult(
                original_name=original,
                normalized_name=normalized,
                recommended_field=field_key,
                method="synonym",
                confidence_score=100.0,
                confidence_level="high",
                status="matched",
                candidates=[CandidateMatch(field_key=field_key, score=100.0, matched_term=original)],
            )
        if len(synonym_matches) > 1:
            candidates = [
                CandidateMatch(field_key=k, score=100.0, matched_term=original)
                for k in sorted(synonym_matches)
            ]
            return ColumnMatchResult(
                original_name=original,
                normalized_name=normalized,
                recommended_field=None,
                method="ambiguous",
                confidence_score=100.0,
                confidence_level="low",
                status="manual_review",
                candidates=candidates,
                notes="Header cocok dengan lebih dari satu sinonim field standar.",
            )

        # C. Fuzzy Matching (RapidFuzz)
        fuzzy_candidates = self._find_fuzzy_candidates(normalized, expanded)
        if not fuzzy_candidates:
            return ColumnMatchResult(
                original_name=original,
                normalized_name=normalized,
                recommended_field=None,
                method="unmatched",
                confidence_score=0.0,
                confidence_level="low",
                status="unmatched",
                candidates=[],
                notes="Tidak ada field standar yang cukup mirip.",
            )

        if (
            len(fuzzy_candidates) >= 2
            and (fuzzy_candidates[0].score - fuzzy_candidates[1].score) <= self.config.ambiguity_delta
        ):
            return ColumnMatchResult(
                original_name=original,
                normalized_name=normalized,
                recommended_field=None,
                method="ambiguous",
                confidence_score=fuzzy_candidates[0].score,
                confidence_level="low",
                status="manual_review",
                candidates=fuzzy_candidates[:3],
                notes="Skor kemiripan antar kandidat terlalu dekat; perlu konfirmasi manual.",
            )

        best = fuzzy_candidates[0]
        confidence_level = self._classify_confidence(best.score)
        status = "matched" if confidence_level in {"high", "medium"} else "manual_review"
        notes = (
            "Skor kemiripan rendah; perlu peninjauan manual sebelum digunakan."
            if status == "manual_review"
            else ""
        )

        return ColumnMatchResult(
            original_name=original,
            normalized_name=normalized,
            recommended_field=best.field_key,
            method="fuzzy",
            confidence_score=best.score,
            confidence_level=confidence_level,
            status=status,
            candidates=fuzzy_candidates[:3],
            notes=notes,
        )
