"""Verify exact page-relative crops, input isolation and fail-closed extraction."""

from dataclasses import replace
from pathlib import Path

import pytest
from PIL import Image

from formflow.config import (
    ExtractionReadinessError,
    QuestionType,
    TemplateValidationError,
    confirm_calibration,
    create_calibration_draft,
    load_template,
)
from formflow.document import RegistrationFailureReason, RegistrationResult, RegistrationStatus
from formflow.regions.extractor import RegionExtractor
from formflow.regions.models import ExtractionFailureReason, ExtractionStatus


SIZE = (400, 600)
LEGACY = load_template(Path(__file__).parents[2] / "configs/templates/example_feedback.yaml")
DRAFT = create_calibration_draft(
    replace(LEGACY, page=replace(LEGACY.page, canonical_width_px=400, canonical_height_px=600)),
    source_rendering_dpi=150,
)
TEMPLATE = confirm_calibration(DRAFT, reviewed_pages=[0])


def _registered(page: Image.Image | None) -> RegistrationResult:
    return RegistrationResult(RegistrationStatus.REGISTERED, (), page)


def test_extracts_all_types_and_independent_option_pixels_in_configured_order() -> None:
    page = Image.new("L", SIZE, 255)
    page.putpixel((80, 129), 10)
    page.putpixel((89, 143), 20)
    page.putpixel((68, 216), 30)
    page.putpixel((351, 449), 40)
    original = page.tobytes()

    result = RegionExtractor(TEMPLATE).extract_page(_registered(page), page_index=0)

    assert result.succeeded and result.status is ExtractionStatus.EXTRACTED
    assert result.failure_reason is None and result.page_index == 0
    assert [item.question_id for item in result.questions] == ["Q1", "Q2", "Q3"]
    scale, choice, handwritten = result.questions
    assert scale.question_type is QuestionType.SCALE
    assert scale.pixel_bounds == (60, 120, 340, 156)
    assert scale.image.size == (280, 36)
    assert [option.value for option in scale.options] == [1, 2, 3, 4, 5, 6]
    first = scale.options[0]
    assert first.pixel_bounds == (80, 129, 90, 144)
    assert first.image.size == (10, 15)
    assert first.image.getpixel((0, 0)) == 10
    assert first.image.getpixel((9, 14)) == 20
    assert choice.question_type is QuestionType.MULTIPLE_CHOICE
    assert [(option.option_id, option.value) for option in choice.options] == [("A", None), ("B", None)]
    assert choice.options[1].image.getpixel((0, 0)) == 30
    assert handwritten.question_type is QuestionType.HANDWRITTEN
    assert handwritten.options == ()
    assert handwritten.pixel_bounds == (48, 330, 352, 450)
    assert handwritten.image.size == (304, 120)
    assert handwritten.image.getpixel((303, 119)) == 40

    for extracted, configured in zip(result.questions, TEMPLATE.questions, strict=True):
        assert extracted.region == configured.region
        assert extracted.image.mode == page.mode
        for option, source in zip(extracted.options, configured.options, strict=True):
            assert option.option_id == source.id
            assert option.region == source.region
            assert option.image.tobytes() == page.crop(option.pixel_bounds).tobytes()

    first.image.putpixel((0, 0), 0)
    assert scale.image.getpixel((20, 9)) == 10
    scale.image.putpixel((29, 23), 0)
    assert first.image.getpixel((9, 14)) == 20
    assert page.tobytes() == original


@pytest.mark.parametrize("template", [LEGACY, DRAFT, replace(TEMPLATE, version="edited")])
def test_rejects_unconfirmed_or_changed_layout_at_construction(template) -> None:
    with pytest.raises(ExtractionReadinessError):
        RegionExtractor(template)


@pytest.mark.parametrize(("changes", "message"), [
    ({"width": 0}, "greater than zero"),
    ({"height": 0.000001}, "nonempty"),
    ({"x": 0.99}, "page bounds"),
])
def test_rejects_invalid_or_collapsed_regions_before_cropping(changes, message) -> None:
    question = TEMPLATE.questions[-1]
    invalid = replace(question, region=replace(question.region, **changes))
    with pytest.raises(TemplateValidationError, match=message):
        RegionExtractor(replace(TEMPLATE, questions=(invalid,)))


@pytest.mark.parametrize("index", [-1, 1, True, 0.0, "0"])
def test_rejects_invalid_page_index(index) -> None:
    with pytest.raises(ValueError, match="page_index"):
        RegionExtractor(TEMPLATE).extract_page(_registered(Image.new("L", SIZE)), index)


def test_raw_images_cannot_be_submitted_in_place_of_registration() -> None:
    with pytest.raises(TypeError, match="RegistrationResult"):
        RegionExtractor(TEMPLATE).extract_page(Image.new("RGB", SIZE), 0)


def test_reviewed_page_without_questions_succeeds_only_after_registration() -> None:
    draft = replace(DRAFT, page=replace(DRAFT.page, page_count=2))
    extractor = RegionExtractor(confirm_calibration(draft, reviewed_pages=[0, 1]))
    result = extractor.extract_page(_registered(Image.new("L", SIZE)), page_index=1)
    assert result.succeeded
    assert result.page_index == 1
    assert result.questions == ()
    assert result.failure_reason is None

    failed = RegistrationResult(RegistrationStatus.REVIEW_REQUIRED, (), None)
    assert not extractor.extract_page(failed, page_index=1).succeeded


@pytest.mark.parametrize("with_image", [False, True])
def test_registration_failure_prevents_all_crops_even_if_an_image_is_present(with_image) -> None:
    failed = RegistrationResult(
        RegistrationStatus.REVIEW_REQUIRED, (), Image.new("L", SIZE) if with_image else None,
        failure_reason=RegistrationFailureReason.MISSING_MARKERS, message="Missing marker 10",
    )
    result = RegionExtractor(TEMPLATE).extract_page(failed, 0)
    assert result.status is ExtractionStatus.REVIEW_REQUIRED
    assert result.failure_reason is ExtractionFailureReason.REGISTRATION_FAILED
    assert result.message == failed.message
    assert result.questions == ()


@pytest.mark.parametrize(("page", "reason"), [
    (None, ExtractionFailureReason.MISSING_CANONICAL_PAGE),
    (Image.new("L", (600, 400)), ExtractionFailureReason.CANONICAL_SIZE_MISMATCH),
])
def test_missing_or_mismatched_page_requires_review(page, reason) -> None:
    result = RegionExtractor(TEMPLATE).extract_page(_registered(page), 0)
    assert not result.succeeded
    assert result.failure_reason is reason
    assert result.questions == ()


def test_bad_option_crop_discards_preceding_questions(monkeypatch: pytest.MonkeyPatch) -> None:
    page = Image.new("L", SIZE)
    crop = page.crop

    def wrong_size_on_second_question(box):
        if box == (68, 192, 78, 207):
            return Image.new("L", (1, 1))
        return crop(box)

    monkeypatch.setattr(page, "crop", wrong_size_on_second_question)
    result = RegionExtractor(TEMPLATE).extract_page(_registered(page), 0)
    assert result.failure_reason is ExtractionFailureReason.CROP_FAILED
    assert "Q2" in result.message and "dimensions" in result.message
    assert "option 'A'" in result.message
    assert result.questions == ()


def test_unavailable_page_returns_review_and_does_not_affect_the_next_call() -> None:
    extractor = RegionExtractor(TEMPLATE)
    page = Image.new("L", SIZE)
    page.close()
    result = extractor.extract_page(_registered(page), 0)
    assert result.failure_reason is ExtractionFailureReason.CROP_FAILED
    assert result.questions == ()
    assert "Q1" in result.message

    recovered = extractor.extract_page(_registered(Image.new("L", SIZE)), 0)
    assert recovered.succeeded
    assert len(recovered.questions) == 3
