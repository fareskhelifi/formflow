"""Verify that the preview uses canonical geometry without touching the input."""

from dataclasses import replace
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from formflow.config import create_calibration_draft, load_template
from formflow.document import RegistrationResult, RegistrationStatus
from formflow.regions.preview import RegionPreviewBuilder


SOURCE = load_template(Path(__file__).parents[2] / "configs/templates/example_feedback.yaml")
SIZE = (800, 1200)
DRAFT = create_calibration_draft(
    replace(SOURCE, page=replace(SOURCE.page, canonical_width_px=800, canonical_height_px=1200)),
    source_rendering_dpi=150,
)


def _registration(mode: str = "RGB") -> RegistrationResult:
    return RegistrationResult(RegistrationStatus.REGISTERED, (), Image.new(mode, SIZE, "white"))


@pytest.mark.parametrize("mode", ["L", "RGB"])
def test_preview_colors_and_half_open_edges_on_a_clean_copy(mode: str) -> None:
    registration = _registration(mode)
    source = registration.registered_page
    before = source.tobytes()
    image = RegionPreviewBuilder(DRAFT).build(registration, 0)

    assert image.mode == "RGB" and image.size == SIZE
    assert image.getpixel((120, 240)) == (32, 93, 203)  # scale
    assert image.getpixel((679, 311)) == (32, 93, 203)
    assert image.getpixel((680, 311)) == (255, 255, 255)
    assert image.getpixel((679, 312)) == (255, 255, 255)
    assert image.getpixel((120, 360)) == (121, 58, 187)  # multiple choice
    assert image.getpixel((96, 660)) == (196, 85, 9)  # handwriting
    assert image.getpixel((160, 258)) == (8, 119, 70)  # first option
    assert image.getpixel((179, 287)) == (8, 119, 70)
    assert image.getpixel((170, 270)) == (255, 255, 255)
    # 20 mm margin minus 5 mm of protected white space on A4.
    assert image.getpixel((57, 61)) == (117, 125, 137)
    assert image.getpixel((64, 61)) == (255, 255, 255)
    assert source.tobytes() == before


def test_labels_are_scoped_to_the_requested_page_and_use_yaml_ids(monkeypatch) -> None:
    scale, choice, notes = DRAFT.questions
    template = replace(
        DRAFT, page=replace(DRAFT.page, page_count=2),
        questions=(scale, replace(choice, page=1, id="Attività"), notes),
    )
    labels = []
    original = ImageDraw.ImageDraw.text

    def record(draw, xy, text, **kwargs):
        labels.append(text)
        original(draw, xy, text, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", record)
    builder = RegionPreviewBuilder(template)
    builder.build(_registration(), 0)
    assert labels == ["Q1", "1", "2", "3", "4", "5", "6", "Q3"]
    labels.clear()
    second = builder.build(_registration(), 1)
    assert labels == ["Attività", "A", "B"]
    assert second.getpixel((120, 240)) == (255, 255, 255)


def test_selection_and_invalid_highlights_are_explicit_and_local() -> None:
    builder = RegionPreviewBuilder(DRAFT)
    result = _registration()
    preview = builder.build(result, 0, selected=("Q1", "1"), invalid={("Q2", None)})
    assert preview.getpixel((160, 258)) == (0, 213, 235)
    assert preview.getpixel((120, 360)) == (207, 36, 61)
    assert preview.getpixel((120, 240)) == (32, 93, 203)
    assert builder.build(result, 0).getpixel((160, 258)) == (8, 119, 70)


def test_preview_requires_valid_page_and_registration() -> None:
    builder = RegionPreviewBuilder(DRAFT)
    with pytest.raises(ValueError, match="page_index"):
        builder.build(_registration(), 1)
    with pytest.raises(ValueError, match="successful registration"):
        builder.build(replace(_registration(), status=RegistrationStatus.REVIEW_REQUIRED), 0)
    with pytest.raises(ValueError, match="canonical dimensions"):
        builder.build(replace(_registration(), registered_page=Image.new("L", (10, 10))), 0)
