"""Typed configuration models for questionnaire templates."""

from dataclasses import dataclass
from enum import Enum
from math import isfinite


class QuestionType(str, Enum):
    """Supported kinds of questionnaire questions."""

    SCALE = "scale"
    MULTIPLE_CHOICE = "multiple_choice"
    HANDWRITTEN = "handwritten"


class SelectionMode(str, Enum):
    """Selection cardinality permitted for an OMR question."""

    SINGLE = "single"
    MULTIPLE = "multiple"


class CalibrationStatus(str, Enum):
    """Review state of a schema 1.2 layout."""

    DRAFT = "draft"
    CONFIRMED = "confirmed"


@dataclass(frozen=True)
class Calibration:
    """Source render resolution and evidence of explicit layout confirmation."""

    status: CalibrationStatus
    source_rendering_dpi: int
    layout_fingerprint: str | None = None


@dataclass(frozen=True)
class Region:
    """Normalized top-left-origin rectangle on a canonical page."""

    x: float
    y: float
    width: float
    height: float

    def overlaps(self, other: "Region") -> bool:
        """Return whether two page regions share area, allowing touching edges."""
        return (
            self.x < other.x + other.width and other.x < self.x + self.width
            and self.y < other.y + other.height and other.y < self.y + self.height
        )

    def validate(self) -> None:
        """Check normalized geometry independently of YAML and raster size."""
        for value in (self.x, self.y, self.width, self.height):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
                raise ValueError("normalized region coordinates must be finite numbers")
        if self.width <= 0 or self.height <= 0:
            raise ValueError("normalized region dimensions must be positive")
        if not (0 <= self.x < self.x + self.width <= 1 and 0 <= self.y < self.y + self.height <= 1):
            raise ValueError("normalized region must fit within page bounds [0, 1]")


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

    def protected_region(self, marker: Marker, page: PageDefinition) -> Region:
        """Return the printed marker and its surrounding quiet zone."""
        quiet_x = self.quiet_zone_mm / page.width_mm
        quiet_y = self.quiet_zone_mm / page.height_mm
        return Region(
            marker.region.x - quiet_x,
            marker.region.y - quiet_y,
            marker.region.width + 2 * quiet_x,
            marker.region.height + 2 * quiet_y,
        )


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
    calibration: Calibration | None = None
