"""Page-level extraction results and independent, in-memory Pillow crops."""

from dataclasses import dataclass
from enum import Enum

from PIL import Image

from formflow.config.models import QuestionType, Region
from formflow.regions.geometry import PixelBounds


class ExtractionStatus(str, Enum):
    """Outcome of extracting the configured regions on one page."""

    EXTRACTED = "extracted"
    REVIEW_REQUIRED = "review_required"


class ExtractionFailureReason(str, Enum):
    """Why the entire page was withheld from downstream processing."""

    REGISTRATION_FAILED = "registration_failed"
    MISSING_CANONICAL_PAGE = "missing_canonical_page"
    CANONICAL_SIZE_MISMATCH = "canonical_size_mismatch"
    CROP_FAILED = "crop_failed"


@dataclass(frozen=True)
class ExtractedOption:
    """A checkbox and its configured value, in full-page coordinates."""

    option_id: str
    value: int | str | None
    region: Region
    pixel_bounds: PixelBounds
    image: Image.Image


@dataclass(frozen=True)
class ExtractedQuestion:
    """A question crop with its individual option crops in template order."""

    question_id: str
    question_type: QuestionType
    region: Region
    pixel_bounds: PixelBounds
    image: Image.Image
    options: tuple[ExtractedOption, ...]


@dataclass(frozen=True)
class PageExtraction:
    """All crops from a zero-based page, or a failure without partial results."""

    page_index: int
    status: ExtractionStatus
    questions: tuple[ExtractedQuestion, ...] = ()
    failure_reason: ExtractionFailureReason | None = None
    message: str | None = None

    @classmethod
    def review_required(
        cls, page_index: int, reason: ExtractionFailureReason, message: str
    ) -> "PageExtraction":
        """Report a page failure without exposing partially extracted questions."""
        return cls(page_index, ExtractionStatus.REVIEW_REQUIRED, failure_reason=reason, message=message)

    @property
    def succeeded(self) -> bool:
        """A reviewed empty page can also be successfully extracted."""
        return self.status is ExtractionStatus.EXTRACTED
