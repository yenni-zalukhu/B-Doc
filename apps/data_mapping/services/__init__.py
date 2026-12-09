"""Paket layanan (business logic) untuk modul Data Mapping."""

from .column_matcher import (
    DEFAULT_ABBREVIATIONS,
    DEFAULT_FIELD_DEFINITIONS,
    RECIPIENT_FIELD_DEFINITIONS,
    CandidateMatch,
    ColumnMatchResult,
    ColumnMatcher,
    FieldDefinition,
    MappingConfig,
    expand_abbreviations,
    get_confidence_category,
    normalize_column_name,
)
from .data_preparation import (
    PREPARED_DATA_SESSION_KEY,
    RECIPIENT_VALIDATION_CONFIG,
    DataPreparationError,
    PreparedDataset,
    count_validation_breakdown,
    get_prepared_data_for_generation,
    prepare_unified_dataset,
    save_prepared_dataset_to_session,
    validate_recipient_records,
)
from .header_detector import (
    HeaderCandidate,
    HeaderDetectionResult,
    detect_excel_headers,
)
from .mapping_engine import MappingEngine
from .mock_provider import ExcelSheetPreview, get_simulated_excel_data
from .validation_engine import (
    CrossFieldRule,
    DataValidationEngine,
    DateRule,
    DuplicateRule,
    FormatRule,
    ValidationConfig,
    ValidationErrorItem,
    ValidationRecordResult,
    ValidationReport,
    ValidationSummary,
    is_empty_value,
    parse_date_value,
)

__all__ = [
    "CandidateMatch",
    "ColumnMatchResult",
    "ColumnMatcher",
    "CrossFieldRule",
    "DEFAULT_ABBREVIATIONS",
    "DEFAULT_FIELD_DEFINITIONS",
    "DataValidationEngine",
    "DateRule",
    "DuplicateRule",
    "ExcelSheetPreview",
    "FieldDefinition",
    "FormatRule",
    "MappingConfig",
    "MappingEngine",
    "ValidationConfig",
    "ValidationErrorItem",
    "ValidationRecordResult",
    "ValidationReport",
    "ValidationSummary",
    "expand_abbreviations",
    "get_simulated_excel_data",
    "is_empty_value",
    "normalize_column_name",
    "parse_date_value",
]
