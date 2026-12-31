"""Tests for versioned YAML template loading and validation."""

from copy import deepcopy
from pathlib import Path

import pytest
import yaml

from formflow.config import (
    Calibration,
    CalibrationStatus,
    QuestionType,
    SelectionMode,
    TemplateValidationError,
    load_template,
    parse_template,
)


EXAMPLE_PATH = Path(__file__).parents[2] / "configs" / "templates" / "example_feedback.yaml"


@pytest.fixture
def template_data() -> dict[str, object]:
    """Return a fresh copy of the version-controlled valid example."""
    return deepcopy(yaml.safe_load(EXAMPLE_PATH.read_text(encoding="utf-8")))


def test_example_yaml_loads_into_typed_models() -> None:
    template = load_template(EXAMPLE_PATH)

    assert template.schema_version == "1.1"
    assert template.calibration is None
    assert template.page.page_count == 1
    assert template.questions[0].type is QuestionType.SCALE
    assert [option.value for option in template.questions[0].options] == [1, 2, 3, 4, 5, 6]
    assert template.questions[1].options[0].region.width == pytest.approx(0.025)


@pytest.mark.parametrize("selection", ["single", "multiple"])
def test_schema_12_supports_both_choice_modes_and_independent_source_dpi(template_data, selection) -> None:
    template_data["schema_version"] = "1.2"
    raw = template_data["template"]
    raw["calibration"] = {"status": "draft", "source_rendering_dpi": 150}
    raw["questions"][1]["selection"] = selection

    template = parse_template(template_data)

    assert template.calibration == Calibration(CalibrationStatus.DRAFT, 150)
    assert template.page.rendering_dpi == 300
    assert template.questions[1].selection is SelectionMode(selection)


@pytest.mark.parametrize(("version", "metadata", "message"), [
    ("1.1", {}, "unknown field.*calibration"),
    ("1.2", None, "missing required field.*calibration"),
    ("1.2", {"status": "draft"}, "missing required field.*source_rendering_dpi"),
    ("1.2", {"status": "done", "source_rendering_dpi": 150}, "calibration.status"),
    ("1.2", {"status": "draft", "source_rendering_dpi": True}, "calibration.source_rendering_dpi"),
    ("1.2", {"status": "draft", "source_rendering_dpi": 0}, "calibration.source_rendering_dpi"),
    ("1.2", {"status": "confirmed", "source_rendering_dpi": 150}, "missing required field 'layout_fingerprint'"),
    ("1.2", {"status": "confirmed", "source_rendering_dpi": 150, "layout_fingerprint": "bad"}, "SHA-256"),
    ("1.2", {"status": "draft", "source_rendering_dpi": 150, "layout_fingerprint": "a" * 64}, "remove"),
    ("1.2", {"status": "draft", "source_rendering_dpi": 150, "extra": 0}, "unknown field.*extra"),
])
def test_calibration_fields_are_versioned_and_strict(template_data, version, metadata, message) -> None:
    template_data["schema_version"] = version
    if metadata is not None:
        template_data["template"]["calibration"] = metadata
    with pytest.raises(TemplateValidationError, match=message):
        parse_template(template_data)


def test_schema_12_still_requires_single_selection_for_scales(template_data) -> None:
    template_data["schema_version"] = "1.2"
    raw = template_data["template"]
    raw["calibration"] = {"status": "draft", "source_rendering_dpi": 150}
    raw["questions"][0]["selection"] = "multiple"
    with pytest.raises(TemplateValidationError, match="scale questions require 'single'"):
        parse_template(template_data)


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda data: data["template"]["questions"][0]["region"].update(x=-0.1), "normalized region"),
        pytest.param(lambda data: data["template"]["questions"][1].update(id="Q1"), "question IDs must be unique", id="duplicate-question-id"),
        pytest.param(lambda data: data["template"]["questions"][0].update(type="ranking"), "unknown question type", id="unknown-question-type"),
        (lambda data: data["template"]["questions"][2].pop("page"), "missing required field.*page"),
        (lambda data: data["template"]["questions"][1].update(page=1), "outside configured page range"),
        (lambda data: data["template"]["questions"][1]["options"][1].update(id="A"), "option IDs must be unique"),
        (lambda data: data["template"]["questions"][1].update(selection="sometimes"), "expected 'single' or 'multiple'"),
        (lambda data: data["template"]["questions"][0]["options"][0].update(value=2), "scale values must be ordered"),
        pytest.param(lambda data: data.update(schema_version="2.0"), "unsupported version", id="unsupported-version"),
        (lambda data: data["template"]["questions"][2]["recognition"].pop("engine"), "require language and engine"),
        (lambda data: data["template"]["questions"][1].update(selection="single"), "questions require 'multiple'"),
        (lambda data: data["template"]["questions"][1]["options"][0]["region"].update(x=0.83), "fit inside its question region"),
        pytest.param(
            lambda data: data["template"]["questions"][1]["region"].update(y=0.24, height=0.16),
            "regions for 'Q1' and 'Q2' overlap", 
            id="overlapping-questions"
        ),
        (lambda data: data["template"]["questions"][0]["recognition"].update(min_selected_score=0.1), "must be lower than min_selected_score"),
        (lambda data: data["template"]["questions"][0]["recognition"].update(min_selected_score=1.1), "score between 0 and 1"),
        (lambda data: data["template"]["registration"]["markers"][1].update(id=10), "marker IDs must be unique"),
        (lambda data: data["template"]["registration"]["markers"][1].update(corner="top_left"), "define each corner exactly once"),
        (lambda data: data["template"]["registration"]["markers"].pop(), "exactly four corner markers"),
        (lambda data: data["template"]["registration"].update(dictionary="DICT_4X4_5000"), "unsupported ArUco dictionary"),
        (lambda data: data["template"]["registration"]["markers"][0].update(id=50), "outside dictionary DICT_4X4_50 ID range"),
        (lambda data: data["template"]["registration"].update(edge_margin_mm=4), "at least quiet_zone_mm"),
        (lambda data: data["template"]["registration"].update(marker_size_mm=100), "do not fit at all four page corners"),
        (
            lambda data: (
                data["template"]["questions"][0]["region"].update(y=0.1, height=0.1),
                [option["region"].update(y=0.12) for option in data["template"]["questions"][0]["options"]],
            ),
            "overlaps marker 10 or its 5 mm quiet zone",
        ),
        pytest.param(
            lambda data: data["template"]["questions"][1]["options"][1]["region"].update(y=0.32),
            "regions for 'A' and 'B' overlap",
            id="overlapping-options"
        ),
    ],
)
def test_invalid_templates_raise_actionable_errors(template_data: dict[str, object], mutate, message: str) -> None:
    mutate(template_data)

    with pytest.raises(TemplateValidationError, match=message):
        parse_template(template_data)


def test_unknown_fields_are_rejected(template_data: dict[str, object]) -> None:
    template_data["template"]["questons"] = []

    with pytest.raises(TemplateValidationError, match="unknown field.*questons"):
        parse_template(template_data)


def test_malformed_yaml_has_a_configuration_error(tmp_path: Path) -> None:
    template_file = tmp_path / "broken.yaml"
    template_file.write_text("template: [unclosed", encoding="utf-8")

    with pytest.raises(TemplateValidationError, match="invalid YAML"):
        load_template(template_file)


def test_region_rejects_non_finite_coordinates(template_data: dict[str, object]) -> None:
    template_data["template"]["questions"][0]["region"].update(x=float("nan"))

    with pytest.raises(TemplateValidationError, match="finite number"):
        parse_template(template_data)


def test_marker_positions_are_derived_from_page_size_and_margin(template_data: dict[str, object]) -> None:
    template = parse_template(template_data)
    top_left, top_right, bottom_right, bottom_left = template.registration.markers

    assert top_left.corner == "top_left"
    assert top_left.region.x == pytest.approx(20 / 210)
    assert top_left.region.y == pytest.approx(20 / 297)
    assert top_left.region.width == pytest.approx(18 / 210)
    assert top_left.region.height == pytest.approx(18 / 297)
    assert top_right.region.x + top_right.region.width == pytest.approx(1 - 20 / 210)
    assert bottom_right.region.y + bottom_right.region.height == pytest.approx(1 - 20 / 297)
    assert bottom_left.region.x == pytest.approx(20 / 210)


def test_quiet_zone_can_reach_paper_edges_without_moving_markers(template_data: dict[str, object]) -> None:
    template_data["template"]["questions"] = []
    original = parse_template(template_data)
    registration = template_data["template"]["registration"]
    registration["quiet_zone_mm"] = registration["edge_margin_mm"]

    template = parse_template(template_data)

    assert template.registration.markers == original.registration.markers
    for marker in template.registration.markers:
        region = marker.region
        clearance_x = min(region.x, 1 - region.x - region.width) * template.page.width_mm
        clearance_y = min(region.y, 1 - region.y - region.height) * template.page.height_mm
        assert clearance_x == pytest.approx(template.registration.quiet_zone_mm)
        assert clearance_y == pytest.approx(template.registration.quiet_zone_mm)


def test_blank_reference_template_can_have_no_questions(template_data: dict[str, object]) -> None:
    template_data["template"]["questions"] = []

    template = parse_template(template_data)

    assert template.questions == ()
