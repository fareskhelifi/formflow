"""Template configuration loading and typed domain models."""

from formflow.config.loader import TemplateSnapshot, load_template, open_template
from formflow.config.models import (
    Calibration,
    CalibrationStatus,
    Marker,
    Option,
    PageDefinition,
    Question,
    QuestionType,
    RecognitionSettings,
    Region,
    RegistrationSettings,
    SelectionMode,
    Template,
)
from formflow.config.readiness import (
    ExtractionReadinessError,
    confirm_calibration,
    create_calibration_draft,
    validate_extraction_readiness,
)
from formflow.config.serializer import serialize_template
from formflow.config.storage import TemplateConflictError, save_template
from formflow.config.validator import TemplateValidationError, parse_template

__all__ = [
    "Calibration",
    "CalibrationStatus",
    "ExtractionReadinessError",
    "Marker",
    "Option",
    "PageDefinition",
    "Question",
    "QuestionType",
    "RecognitionSettings",
    "Region",
    "RegistrationSettings",
    "SelectionMode",
    "Template",
    "TemplateConflictError",
    "TemplateSnapshot",
    "TemplateValidationError",
    "confirm_calibration",
    "create_calibration_draft",
    "load_template",
    "open_template",
    "parse_template",
    "save_template",
    "serialize_template",
    "validate_extraction_readiness",
]
