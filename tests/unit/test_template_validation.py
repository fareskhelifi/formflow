"""Tests for versioned YAML template loading and validation."""

from copy import deepcopy
from pathlib import Path

import pytest
import yaml

from formflow.config import (
    QuestionType,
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

    assert template.schema_version == "1.0"
    assert template.page.page_count == 1
    assert template.questions[0].type is QuestionType.SCALE
    assert [option.value for option in template.questions[0].options] == [1, 2, 3, 4, 5, 6]
    assert template.questions[1].options[0].region.width == pytest.approx(0.025)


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
