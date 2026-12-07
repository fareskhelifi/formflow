"""Template configuration loading and typed domain models."""

from formflow.config.loader import load_template
from formflow.config.models import (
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
from formflow.config.validator import TemplateValidationError, parse_template

__all__ = [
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
    "TemplateValidationError",
    "load_template",
    "parse_template",
]
