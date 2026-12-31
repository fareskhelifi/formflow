"""Extraction requires human review and a complete, unchanged canonical layout."""

from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from formflow.config import (
    CalibrationStatus,
    ExtractionReadinessError,
    SelectionMode,
    TemplateValidationError,
    confirm_calibration,
    create_calibration_draft,
    load_template,
    parse_template,
    serialize_template,
    validate_extraction_readiness,
)


TEMPLATES = Path(__file__).parents[2] / "configs/templates"
LEGACY = load_template(TEMPLATES / "example_feedback.yaml")
DRAFT = create_calibration_draft(LEGACY, source_rendering_dpi=150)


def test_legacy_and_draft_questions_are_insufficient_for_extraction() -> None:
    for template in (LEGACY, DRAFT):
        assert template.questions
        with pytest.raises(ExtractionReadinessError, match="confirmed"):
            validate_extraction_readiness(template)
    with pytest.raises(ExtractionReadinessError, match="draft"):
        confirm_calibration(LEGACY, reviewed_pages=[0])


def test_registration_only_template_cannot_be_confirmed() -> None:
    blank = load_template(TEMPLATES / "gradimenti_pratica_2024_gray_8mm.yaml")
    draft = create_calibration_draft(blank, source_rendering_dpi=150)
    assert draft.questions == ()
    with pytest.raises(ExtractionReadinessError, match="at least one question"):
        confirm_calibration(draft, reviewed_pages=[0])


def test_confirmation_requires_review_even_of_blank_pages() -> None:
    draft = replace(DRAFT, page=replace(DRAFT.page, page_count=2))
    with pytest.raises(ExtractionReadinessError, match="every page"):
        confirm_calibration(draft, reviewed_pages=[0, 0])
    confirmed = confirm_calibration(draft, reviewed_pages=[1, 0])
    assert confirmed.calibration.status is CalibrationStatus.CONFIRMED
    assert draft.calibration.status is CalibrationStatus.DRAFT
    assert LEGACY.calibration is None
    validate_extraction_readiness(confirmed)
    reopened = create_calibration_draft(confirmed, source_rendering_dpi=150)
    assert reopened == draft


@pytest.mark.parametrize("pages", [[-1], [0, 1], [False], [0.0]])
def test_review_rejects_invalid_page_indices(pages) -> None:
    with pytest.raises(ExtractionReadinessError, match="integer indices"):
        confirm_calibration(DRAFT, reviewed_pages=pages)


def test_collapsed_question_and_option_crops_identify_the_region() -> None:
    _, choice, handwritten = DRAFT.questions
    tiny_question = replace(handwritten, region=replace(handwritten.region, width=0.000001))
    option = choice.options[0]
    tiny_option = replace(option, region=replace(option.region, width=0.000001))
    bad_choice = replace(choice, options=(tiny_option, choice.options[1]))
    for question, match in [(tiny_question, "Q3.*nonempty"), (bad_choice, "Q2.*A.*nonempty")]:
        with pytest.raises(ExtractionReadinessError, match=match):
            confirm_calibration(replace(DRAFT, questions=(question,)), reviewed_pages=[0])


def test_readiness_rechecks_schema_after_in_memory_edits() -> None:
    confirmed = confirm_calibration(DRAFT, reviewed_pages=[0])
    scale, choice, _ = confirmed.questions
    outside = replace(choice.options[0], region=scale.options[0].region)
    for question, error in [
        (replace(scale, page=1), "outside configured page range"),
        (replace(scale, selection=SelectionMode.MULTIPLE), "require 'single'"),
        (replace(choice, options=(outside, choice.options[1])), "fit inside"),
    ]:
        with pytest.raises(TemplateValidationError, match=error):
            validate_extraction_readiness(replace(confirmed, questions=(question,)))


def test_formatting_does_not_invalidate_confirmation() -> None:
    confirmed = confirm_calibration(DRAFT, reviewed_pages=[0])
    data = yaml.safe_load(serialize_template(confirmed))
    reordered = yaml.safe_dump(data, sort_keys=True)
    restored = parse_template(yaml.safe_load(reordered))
    assert restored == confirmed
    validate_extraction_readiness(restored)


@pytest.mark.parametrize("change", [
    lambda body: body.update(version="1.1"),
    lambda body: body["page"].update(canonical_width_px=2400),
    lambda body: body["calibration"].update(source_rendering_dpi=300),
    lambda body: body["registration"]["markers"][0].update(id=14),
    lambda body: body["questions"].reverse(),
    lambda body: body["questions"][1].update(selection="single"),
    lambda body: body["questions"][0]["options"][0]["region"].update(x=0.21),
    lambda body: body["questions"][2]["region"].update(y=0.56),
    lambda body: body["questions"][0]["recognition"].update(min_selected_score=0.6),
])
def test_direct_yaml_changes_require_fresh_confirmation(change) -> None:
    confirmed = confirm_calibration(DRAFT, reviewed_pages=[0])
    data = yaml.safe_load(serialize_template(confirmed))
    change(data["template"])
    edited = parse_template(data)
    with pytest.raises(ExtractionReadinessError, match="fingerprint mismatch"):
        validate_extraction_readiness(edited)
    draft = create_calibration_draft(edited, source_rendering_dpi=edited.calibration.source_rendering_dpi)
    validate_extraction_readiness(confirm_calibration(draft, reviewed_pages=[0]))
