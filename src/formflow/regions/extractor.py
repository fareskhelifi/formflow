"""Extract configured regions from successful registration results in memory."""

from PIL import Image

from formflow.config.models import Option, Question, Region, Template
from formflow.config.readiness import validate_extraction_readiness
from formflow.document.registration import RegistrationResult
from formflow.regions.geometry import PixelBounds, normalized_to_pixel_bounds
from formflow.regions.models import (
    ExtractedOption,
    ExtractedQuestion,
    ExtractionFailureReason,
    ExtractionStatus,
    PageExtraction,
)


class RegionExtractor:
    """Validate a confirmed template once and reuse it across registered pages."""

    def __init__(self, template: Template) -> None:
        validate_extraction_readiness(template)
        self._page_count = template.page.page_count
        self._canonical_size = template.page.canonical_width_px, template.page.canonical_height_px
        self._by_page: dict[int, list[Question]] = {}
        for question in template.questions:
            self._by_page.setdefault(question.page, []).append(question)

    def extract_page(self, registration: RegistrationResult, page_index: int) -> PageExtraction:
        """Extract a zero-based page. Withhold all crops if registration or cropping fails."""
        if type(page_index) is not int or not 0 <= page_index < self._page_count:
            raise ValueError(f"page_index must be an integer in 0..{self._page_count - 1}")
        if not isinstance(registration, RegistrationResult):
            raise TypeError("Extraction requires a RegistrationResult")
        if not registration.succeeded or registration.failure_reason is not None:
            return PageExtraction.review_required(
                page_index, ExtractionFailureReason.REGISTRATION_FAILED,
                registration.message or "Registration did not accept this page",
            )
        page = registration.registered_page
        if page is None:
            return PageExtraction.review_required(
                page_index, ExtractionFailureReason.MISSING_CANONICAL_PAGE,
                "Registration returned no canonical image",
            )
        if page.size != self._canonical_size:
            return PageExtraction.review_required(
                page_index, ExtractionFailureReason.CANONICAL_SIZE_MISMATCH,
                f"Expected canonical dimensions {self._canonical_size}, received {page.size}",
            )

        questions: list[ExtractedQuestion] = []
        for question in self._by_page.get(page_index, ()):
            try:
                questions.append(_extract_question(page, question))
            except (ValueError, OSError) as error:
                return PageExtraction.review_required(
                    page_index, ExtractionFailureReason.CROP_FAILED,
                    f"Could not crop question {question.id!r}: {error}",
                )
        return PageExtraction(page_index, ExtractionStatus.EXTRACTED, tuple(questions))


def crop_region(page: Image.Image, region: Region) -> tuple[PixelBounds, Image.Image]:
    """Copy one validated region from a clean canonical page for inspection or extraction."""
    bounds = normalized_to_pixel_bounds(region, page.size)
    left, top, right, bottom = bounds
    image = page.crop(bounds)
    expected = right - left, bottom - top
    if image.size != expected:
        raise ValueError(f"Expected crop dimensions {expected} for {bounds}, received {image.size}")
    return bounds, image


def _extract_option(page: Image.Image, option: Option) -> ExtractedOption:
    try:
        bounds, image = crop_region(page, option.region)
    except (ValueError, OSError) as error:
        raise ValueError(f"option {option.id!r}: {error}") from error
    return ExtractedOption(option.id, option.value, option.region, bounds, image)


def _extract_question(page: Image.Image, question: Question) -> ExtractedQuestion:
    bounds, image = crop_region(page, question.region)
    # All normalized coordinates refer to the full page, including each checkbox.
    options = tuple(_extract_option(page, option) for option in question.options)
    return ExtractedQuestion(question.id, question.type, question.region, bounds, image, options)
