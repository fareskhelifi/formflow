"""Schema-preserving conversion of immutable templates to plain YAML."""

from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from formflow.config import (
    Calibration,
    CalibrationStatus,
    SelectionMode,
    TemplateValidationError,
    load_template,
    parse_template,
)
from formflow.config.serializer import serialize_template
from formflow.regions.geometry import normalized_to_pixel_bounds, pixel_bounds_to_normalized


TEMPLATES = Path(__file__).parents[2] / "configs/templates"
EXAMPLE = load_template(TEMPLATES / "example_feedback.yaml")


@pytest.mark.parametrize("path", sorted(TEMPLATES.glob("*.yaml")), ids=lambda path: path.name)
def test_existing_templates_round_trip_without_derived_or_new_fields(path: Path) -> None:
    original = load_template(path)
    data = yaml.safe_load(serialize_template(original))

    assert parse_template(data) == original
    if original.schema_version == "1.1":
        assert "calibration" not in data["template"]
    for marker in data["template"]["registration"]["markers"]:
        assert set(marker) == {"id", "corner"}


def test_draft_preserves_enums_false_zero_unicode_and_pixel_precision() -> None:
    scale, choice, handwritten = EXAMPLE.questions
    size = (EXAMPLE.page.canonical_width_px, EXAMPLE.page.canonical_height_px)
    bounds = (313, 1847, 2019, 2583)
    draft = replace(
        EXAMPLE, schema_version="1.2", calibration=Calibration(CalibrationStatus.DRAFT, 150),
        questions=(
            replace(scale, recognition=replace(scale.recognition, review_if_ambiguous=False, max_unselected_score=0)),
            replace(choice, selection=SelectionMode.SINGLE),
            replace(handwritten, id="Attività", region=pixel_bounds_to_normalized(bounds, size)),
        ),
    )
    serialized = serialize_template(draft)
    data = yaml.safe_load(serialized)
    questions = data["template"]["questions"]

    assert "Attività" in serialized
    assert data["template"]["calibration"] == {"status": "draft", "source_rendering_dpi": 150}
    assert questions[0]["recognition"]["review_if_ambiguous"] is False
    assert questions[0]["recognition"]["max_unselected_score"] == 0
    assert questions[1]["selection"] == "single"
    assert "value" not in questions[1]["options"][0]
    assert "options" not in questions[2] and "selection" not in questions[2]
    restored = parse_template(data)
    assert restored == draft
    assert normalized_to_pixel_bounds(restored.questions[2].region, size) == bounds


def test_modified_model_is_revalidated_before_serialization() -> None:
    invalid = replace(EXAMPLE, questions=(replace(EXAMPLE.questions[0], page=1),))
    with pytest.raises(TemplateValidationError, match="outside configured page range"):
        serialize_template(invalid)


def test_inconsistent_derived_marker_geometry_is_rejected() -> None:
    changed = replace(EXAMPLE.registration, edge_margin_mm=19)
    with pytest.raises(TemplateValidationError, match="derived marker regions"):
        serialize_template(replace(EXAMPLE, registration=changed))
