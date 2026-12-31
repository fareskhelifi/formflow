"""Explicit page review and extraction checks for calibrated layouts."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Collection
from dataclasses import replace

from formflow.config.models import Calibration, CalibrationStatus, Region, Template
from formflow.config.serializer import template_to_data, validate_template_model
from formflow.config.validator import TemplateValidationError
from formflow.regions import geometry


class ExtractionReadinessError(TemplateValidationError):
    """A structurally valid template still needs calibration or review."""


def create_calibration_draft(template: Template, *, source_rendering_dpi: int) -> Template:
    """Start an editable 1.2 copy, discarding any previous confirmation."""
    draft = replace(
        template,
        schema_version="1.2",
        calibration=Calibration(CalibrationStatus.DRAFT, source_rendering_dpi),
    )
    return validate_template_model(draft)


def _layout_fingerprint(template: Template) -> str:
    # Hash validated values so YAML formatting and key order cannot change approval.
    data = template_to_data(template)
    calibration = data["template"]["calibration"]
    del calibration["status"]
    calibration.pop("layout_fingerprint", None)
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _check_region(region: Region, size: geometry.PageSize, path: str) -> None:
    try:
        geometry.normalized_to_pixel_bounds(region, size)
    except ValueError as error:
        raise ExtractionReadinessError(f"{path} at canonical size {size}: {error}") from error


def validate_response_regions(template: Template) -> None:
    """Require at least one question and usable canonical bounds for every crop."""
    if not template.questions:
        raise ExtractionReadinessError("template.questions: at least one question is required for extraction")
    size = template.page.canonical_width_px, template.page.canonical_height_px
    for question in template.questions:
        path = f"template.questions[{question.id!r}]"
        _check_region(question.region, size, f"{path}.region")
        for option in question.options:
            _check_region(option.region, size, f"{path}.options[{option.id!r}].region")


def confirm_calibration(draft: Template, *, reviewed_pages: Collection[int]) -> Template:
    """Confirm a draft after review of every zero-based page, including empty pages."""
    draft = validate_template_model(draft)
    if draft.calibration is None or draft.calibration.status is not CalibrationStatus.DRAFT:
        raise ExtractionReadinessError("Start a calibration draft before confirming the layout")
    count = draft.page.page_count
    if any(type(page) is not int or not 0 <= page < count for page in reviewed_pages):
        raise ExtractionReadinessError(f"Reviewed pages must be integer indices in 0..{count - 1}")
    if len(set(reviewed_pages)) != count:
        raise ExtractionReadinessError("Review every page, including empty pages, before confirmation")
    validate_response_regions(draft)
    confirmed = replace(
        draft.calibration,
        status=CalibrationStatus.CONFIRMED,
        layout_fingerprint=_layout_fingerprint(draft),
    )
    return replace(draft, calibration=confirmed)


def validate_extraction_readiness(template: Template) -> None:
    """Require a complete, explicitly confirmed layout with usable canonical regions."""
    template = validate_template_model(template)
    calibration = template.calibration
    if calibration is None or calibration.status is not CalibrationStatus.CONFIRMED:
        raise ExtractionReadinessError("Extraction requires a confirmed schema 1.2 calibration")
    validate_response_regions(template)
    if calibration.layout_fingerprint != _layout_fingerprint(template):
        raise ExtractionReadinessError("Layout fingerprint mismatch. Review and reconfirm the edited template.")
