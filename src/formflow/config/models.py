"""Typed configuration models for questionnaire templates."""

from dataclasses import dataclass
from enum import Enum


class QuestionType(str, Enum):
    """Supported kinds of questionnaire questions."""

    SCALE = "scale"
    MULTIPLE_CHOICE = "multiple_choice"
    HANDWRITTEN = "handwritten"


class SelectionMode(str, Enum):
    """Selection cardinality permitted for an OMR question."""

    SINGLE = "single"
    MULTIPLE = "multiple"


@dataclass(frozen=True)
class Region:
    """Normalized top-left-origin rectangle on a canonical page."""

    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True)
class PageDefinition:
    """Physical and canonical raster dimensions for a template's pages."""

    width_mm: float
    height_mm: float
    canonical_width_px: int
    canonical_height_px: int
    page_count: int
    rendering_dpi: int
    coordinate_system: str


@dataclass(frozen=True)
class Marker:
    """Configured fiducial identity and expected normalized page region."""

    id: int
    corner: str
    region: Region


@dataclass(frozen=True)
class RegistrationSettings:
    """Fiducial registration configuration stored with a template."""

    method: str
    dictionary: str
    marker_size_mm: float
    edge_margin_mm: float
    quiet_zone_mm: float
    markers: tuple[Marker, ...]
    max_reprojection_error_px: float


@dataclass(frozen=True)
class Option:
    """An answer option and its explicit checkbox region."""

    id: str
    region: Region
    value: int | str | None = None


@dataclass(frozen=True)
class RecognitionSettings:
    """Optional, typed recognition parameters; no engine is implemented here."""

    method: str | None = None
    min_selected_score: float | None = None
    max_unselected_score: float | None = None
    review_if_ambiguous: bool | None = None
    language: str | None = None
    engine: str | None = None


@dataclass(frozen=True)
class Question:
    """Question geometry and metadata on a zero-based page index."""

    id: str
    type: QuestionType
    page: int
    region: Region
    options: tuple[Option, ...] = ()
    selection: SelectionMode | None = None
    recognition: RecognitionSettings | None = None


@dataclass(frozen=True)
class Template:
    """A validated, versioned questionnaire template."""

    schema_version: str
    id: str
    version: str
    page: PageDefinition
    registration: RegistrationSettings
    questions: tuple[Question, ...]
