"""Headless editing, review and clean evidence tests."""

from dataclasses import replace
from pathlib import Path

import pytest
from PIL import Image

from formflow.calibration.session import CalibrationSession
from formflow.config import (
    ExtractionReadinessError,
    QuestionType,
    SelectionMode,
    TemplateValidationError,
    load_template,
    validate_extraction_readiness,
)
from formflow.document import RegistrationResult, RegistrationStatus


REFERENCE = load_template(Path(__file__).parents[2] / "configs/templates/gradimenti_pratica_2024_gray_8mm.yaml")
SIZE = (400, 600)
TEMPLATE = replace(
    REFERENCE, page=replace(REFERENCE.page, page_count=2, canonical_width_px=400, canonical_height_px=600),
)


def _page(color: int = 255) -> RegistrationResult:
    return RegistrationResult(RegistrationStatus.REGISTERED, (), Image.new("L", SIZE, color))


@pytest.fixture
def session() -> CalibrationSession:
    return CalibrationSession(TEMPLATE, [_page(), _page(173)], source_rendering_dpi=150)


def test_scale_slots_partial_preview_and_redraw(session, tmp_path) -> None:
    session.put_question("rating", QuestionType.SCALE, 0)
    assert [o.value for o in session.question("rating").options] == list(range(1, 7))
    session.set_bounds(("rating", None), (350, 200, 50, 100))
    assert session.crop(("rating", "1")) is None
    with pytest.raises(TemplateValidationError, match="Draw option '1'"):
        session.save(tmp_path / "incomplete.yaml")
    assert not list(tmp_path.iterdir())
    assert session.preview(0).getpixel((50, 100)) == (207, 36, 61)

    for i in range(6):
        x = 70 + 40 * i
        session.set_bounds(("rating", str(i + 1)), (x, 120, x + 20, 140))
    session.put_option("rating", "low", previous_id="1")
    assert session.validate().questions[0].options[0].value == 1
    assert session.preview(0, ("rating", "low")).getpixel((70, 120)) == (0, 213, 235)
    assert session.crop(("rating", "low")).getextrema() == (255, 255)
    session.remove(("rating", "low"))
    assert session.crop(("rating", "low")) is None
    assert len(session.question("rating").options) == 6
    with pytest.raises(ValueError, match="additional options"):
        session.put_option("rating", "7")


def test_edit_choice_invalidate_only_affected_page_and_reconfirm(session) -> None:
    session.put_question("format", QuestionType.MULTIPLE_CHOICE, 1, selection=SelectionMode.SINGLE)
    session.set_bounds(("format", None), (50, 100, 350, 200))
    for name, x in [("A", 60), ("B", 160)]:
        session.put_option("format", name)
        session.set_bounds(("format", name), (x, 120, x + 20, 140))
    session.review_page(1)
    with pytest.raises(ExtractionReadinessError, match="every page"):
        session.confirm()
    session.review_page(0)
    confirmed = session.confirm()
    validate_extraction_readiness(confirmed)
    assert confirmed.questions[0].selection is SelectionMode.SINGLE
    assert session.crop(("format", "A")).getextrema() == (173, 173)
    session.set_bounds(("format", "A"), (71, 121, 97, 150))
    assert not session.confirmed and session.reviewed_pages == {0}
    assert session.crop(("format", "A")).size == (26, 29)
    session.put_question("new", QuestionType.MULTIPLE_CHOICE, 1,
                         previous_id="format", selection=SelectionMode.MULTIPLE)
    session.put_option("new", "online", previous_id="A")
    session.review_page(1)
    assert session.confirm().questions[0].selection is SelectionMode.MULTIPLE
    session.remove(("new", "online"))
    with pytest.raises(TemplateValidationError, match="at least two"):
        session.review_page(1)
    session.put_question("notes", QuestionType.HANDWRITTEN, 0, previous_id="new", language="eng")
    assert session.reviewed_pages == set()
    notes, = session.validate().questions
    assert notes.options == () and notes.recognition.language == "eng"
    session.remove(("notes", None))
    assert not session.questions


def test_invalid_edits_and_duplicate_ids_preserve_other_entries(session) -> None:
    session.put_question("Q", QuestionType.MULTIPLE_CHOICE, 0)
    session.put_option("Q", "yes")
    session.put_option("Q", "no")
    original = session.questions
    with pytest.raises(ValueError, match="Duplicate question"):
        session.put_question("Q", QuestionType.SCALE, 1)
    with pytest.raises(ValueError, match="Duplicate option"):
        session.put_option("Q", "yes", previous_id="no")
    with pytest.raises(ValueError, match="Page index"):
        session.review_page(-1)
    with pytest.raises(ValueError, match="pixel bounds"):
        session.set_bounds(("Q", None), (0, 1, 401, 200))
    assert session.questions == original
    session.set_bounds(("Q", None), (50, 100, 350, 200))
    session.set_bounds(("Q", "yes"), (70, 120, 90, 150))
    session.set_bounds(("Q", "no"), (70, 220, 90, 250))
    with pytest.raises(TemplateValidationError, match="fit inside"):
        session.review_page(0)
    assert not session.reviewed_pages


def test_invalid_layout_cannot_be_reviewed(session) -> None:
    session.put_question("notes", QuestionType.HANDWRITTEN, 0)
    session.set_bounds(("notes", None), (0, 0, 90, 200))
    with pytest.raises(TemplateValidationError, match="quiet zone"):
        session.review_page(0)
    session.set_bounds(("notes", None), (50, 100, 350, 200))
    session.put_question("more", QuestionType.HANDWRITTEN, 0)
    session.set_bounds(("more", None), (50, 150, 350, 300))
    with pytest.raises(TemplateValidationError, match="overlap"):
        session.validate()
    overlay = session.preview(0)
    assert overlay.getpixel((60, 100)) == overlay.getpixel((60, 150)) == (207, 36, 61)


def test_clean_reference_copy_cannot_mutate_the_session(session) -> None:
    clean = session.clean_page(1)
    clean.putpixel((50, 50), 0)
    assert session.clean_page(1).getpixel((50, 50)) == 173


@pytest.mark.parametrize(("pages", "error"), [
    ([_page()], "fewer pages"),
    ([_page(), _page(), _page()], "more pages"),
    ([_page(), replace(_page(), status=RegistrationStatus.REVIEW_REQUIRED)], "Page 1 failed"),
    ([_page(), replace(_page(), registered_page=None)], "Page 1 failed"),
    ([_page(), replace(_page(), registered_page=Image.new("L", (1, 1)))], "dimensions"),
])
def test_never_accepts_incomplete_or_unregistered_page_sets(pages, error) -> None:
    with pytest.raises(ValueError, match=error):
        CalibrationSession(TEMPLATE, pages, source_rendering_dpi=150)
