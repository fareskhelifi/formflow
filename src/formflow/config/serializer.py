"""Convert typed templates to the versioned YAML contract without rounding."""

from dataclasses import asdict
from typing import Any

import yaml

from formflow.config.models import Question, Template
from formflow.config.validator import TemplateValidationError, parse_template


def _question_data(question: Question) -> dict[str, Any]:
    data = {
        "id": question.id,
        "type": question.type.value,
        "page": question.page,
        "region": asdict(question.region),
    }
    if question.selection is not None:
        data["selection"] = question.selection.value
    if question.options:
        data["options"] = [
            {key: value for key, value in asdict(option).items() if value is not None}
            for option in question.options
        ]
    if question.recognition is not None:
        data["recognition"] = {
            key: value for key, value in asdict(question.recognition).items() if value is not None
        }
    return data


def template_to_data(template: Template) -> dict[str, Any]:
    """Return schema fields only. Marker geometry derives from the physical layout."""
    registration = asdict(template.registration)
    registration["markers"] = [
        {"id": marker.id, "corner": marker.corner} for marker in template.registration.markers
    ]
    body = {
        "id": template.id,
        "version": template.version,
        "page": asdict(template.page),
        "registration": registration,
        "questions": [_question_data(question) for question in template.questions],
    }
    if template.calibration is not None:
        calibration = template.calibration
        metadata = {
            "status": calibration.status.value,
            "source_rendering_dpi": calibration.source_rendering_dpi,
        }
        if calibration.layout_fingerprint is not None:
            metadata["layout_fingerprint"] = calibration.layout_fingerprint
        body["calibration"] = metadata
    return {"schema_version": template.schema_version, "template": body}


def validate_template_model(template: Template) -> Template:
    """Reapply schema checks after in-memory edits and reject stale derived regions."""
    validated = parse_template(template_to_data(template))
    if validated != template:
        raise TemplateValidationError("Template differs from its schema representation. Check derived marker regions.")
    return validated


def serialize_template(template: Template) -> str:
    """Produce readable, safe YAML for a structurally valid legacy, draft or confirmed model."""
    validated = validate_template_model(template)
    return yaml.safe_dump(template_to_data(validated), sort_keys=False, allow_unicode=True)
