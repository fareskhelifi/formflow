"""Validate untrusted YAML data and convert it into typed template models."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from typing import Any

from formflow.config.models import (
    Calibration,
    CalibrationStatus,
    Marker,
    Option,
    PageDefinition,
    Question,
    QuestionType,
    RecognitionSettings,
    Region,
    RegistrationSettings,
    SelectionMode,
    Template,
)

SUPPORTED_SCHEMA_VERSIONS = ("1.1", "1.2")
_COORDINATE_SYSTEM = "normalized_top_left"
_CORNERS = ("top_left", "top_right", "bottom_right", "bottom_left")
_TOP_LEVEL_KEYS = {"schema_version", "template"}
_ARUCO_DICTIONARIES = {
    **{f"DICT_{grid}X{grid}_{size}": size for grid in range(4, 8) for size in (50, 100, 250, 1000)},
    "DICT_ARUCO_ORIGINAL": 1024,
}


class TemplateValidationError(ValueError):
    """Raised when template input does not satisfy the supported schema."""


def parse_template(data: object) -> Template:
    """Validate a parsed YAML value and return a typed template model."""
    root = _mapping(data, "root")
    _keys(root, _TOP_LEVEL_KEYS, "root")
    schema_version = _string(_required(root, "schema_version", "root"), "schema_version")
    if schema_version not in SUPPORTED_SCHEMA_VERSIONS:
        raise TemplateValidationError(
            f"schema_version: unsupported version {schema_version!r}; "
            f"supported versions are {', '.join(SUPPORTED_SCHEMA_VERSIONS)}"
        )

    raw_template = _mapping(_required(root, "template", "root"), "template")
    fields = {"id", "version", "page", "registration", "questions"}
    if schema_version == "1.2":
        fields.add("calibration")
    _keys(raw_template, fields, "template")
    calibration = _parse_calibration(raw_template["calibration"]) if schema_version == "1.2" else None
    template_id = _identifier(_required(raw_template, "id", "template"), "template.id")
    template_version = _string(_required(raw_template, "version", "template"), "template.version")
    page = _parse_page(_required(raw_template, "page", "template"))
    registration = _parse_registration(_required(raw_template, "registration", "template"), page)
    raw_questions = _sequence(_required(raw_template, "questions", "template"), "template.questions")
    questions = tuple(
        _parse_question(item, index, page.page_count, schema_version)
        for index, item in enumerate(raw_questions)
    )
    _check_question_ids(questions)
    _check_question_region_overlaps(questions)
    _check_question_regions_avoid_markers(questions, registration, page)
    return Template(schema_version, template_id, template_version, page, registration, questions, calibration)


def _parse_calibration(value: object) -> Calibration:
    path = "template.calibration"
    raw = _mapping(value, path)
    _keys(raw, {"status", "source_rendering_dpi"}, path, {"layout_fingerprint"})
    try:
        status = CalibrationStatus(raw["status"])
    except ValueError as error:
        raise TemplateValidationError(f"{path}.status: expected 'draft' or 'confirmed'") from error
    dpi = _positive_integer(raw["source_rendering_dpi"], f"{path}.source_rendering_dpi")
    fingerprint = None
    if status is CalibrationStatus.CONFIRMED:
        fingerprint = _string(_required(raw, "layout_fingerprint", path), f"{path}.layout_fingerprint")
        if not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
            raise TemplateValidationError(f"{path}.layout_fingerprint: expected a lowercase SHA-256 digest")
    elif "layout_fingerprint" in raw:
        raise TemplateValidationError(f"{path}.layout_fingerprint: remove the fingerprint from a draft")
    return Calibration(status, dpi, fingerprint)


def _parse_page(value: object) -> PageDefinition:
    path = "template.page"
    raw = _mapping(value, path)
    required_keys = {
        "width_mm", "height_mm", "canonical_width_px", "canonical_height_px",
        "page_count", "rendering_dpi", "coordinate_system",
    }
    _keys(raw, required_keys, path)
    width_mm = _positive_number(_required(raw, "width_mm", path), f"{path}.width_mm")
    height_mm = _positive_number(_required(raw, "height_mm", path), f"{path}.height_mm")
    width_px = _positive_integer(_required(raw, "canonical_width_px", path), f"{path}.canonical_width_px")
    height_px = _positive_integer(_required(raw, "canonical_height_px", path), f"{path}.canonical_height_px")
    page_count = _positive_integer(_required(raw, "page_count", path), f"{path}.page_count")
    dpi = _positive_integer(_required(raw, "rendering_dpi", path), f"{path}.rendering_dpi")
    coordinate_system = _string(_required(raw, "coordinate_system", path), f"{path}.coordinate_system")
    if coordinate_system != _COORDINATE_SYSTEM:
        raise TemplateValidationError(
            f"{path}.coordinate_system: expected {_COORDINATE_SYSTEM!r}, got {coordinate_system!r}"
        )
    return PageDefinition(width_mm, height_mm, width_px, height_px, page_count, dpi, coordinate_system)


def _parse_registration(value: object, page: PageDefinition) -> RegistrationSettings:
    path = "template.registration"
    raw = _mapping(value, path)
    _keys(
        raw,
        {
            "method", "dictionary", "marker_size_mm", "edge_margin_mm", "quiet_zone_mm",
            "markers", "max_reprojection_error_px",
        },
        path,
    )
    method = _string(_required(raw, "method", path), f"{path}.method")
    if method != "aruco":
        raise TemplateValidationError(f"{path}.method: unsupported method {method!r}; supported method is 'aruco'")
    dictionary = _string(_required(raw, "dictionary", path), f"{path}.dictionary")
    if dictionary not in _ARUCO_DICTIONARIES:
        supported = ", ".join(_ARUCO_DICTIONARIES)
        raise TemplateValidationError(f"{path}.dictionary: unsupported ArUco dictionary {dictionary!r}; supported: {supported}")
    marker_size_mm = _positive_number(_required(raw, "marker_size_mm", path), f"{path}.marker_size_mm")
    edge_margin_mm = _positive_number(_required(raw, "edge_margin_mm", path), f"{path}.edge_margin_mm")
    quiet_zone_mm = _positive_number(_required(raw, "quiet_zone_mm", path), f"{path}.quiet_zone_mm")
    if edge_margin_mm < quiet_zone_mm:
        raise TemplateValidationError(f"{path}.edge_margin_mm: must be at least quiet_zone_mm")
    if 2 * (edge_margin_mm + marker_size_mm + quiet_zone_mm) > min(page.width_mm, page.height_mm):
        raise TemplateValidationError(f"{path}: markers and quiet zones do not fit at all four page corners")
    markers_raw = _sequence(_required(raw, "markers", path), f"{path}.markers")
    if len(markers_raw) != 4:
        raise TemplateValidationError(f"{path}.markers: exactly four corner markers are required")
    markers: list[Marker] = []
    for index, marker_value in enumerate(markers_raw):
        marker_path = f"{path}.markers[{index}]"
        marker = _mapping(marker_value, marker_path)
        _keys(marker, {"id", "corner"}, marker_path)
        marker_id = _nonnegative_integer(_required(marker, "id", marker_path), f"{marker_path}.id")
        if marker_id >= _ARUCO_DICTIONARIES[dictionary]:
            raise TemplateValidationError(
                f"{marker_path}.id: {marker_id} is outside dictionary {dictionary} ID range "
                f"0..{_ARUCO_DICTIONARIES[dictionary] - 1}"
            )
        corner = _string(_required(marker, "corner", marker_path), f"{marker_path}.corner")
        if corner not in _CORNERS:
            raise TemplateValidationError(f"{marker_path}.corner: expected one of {', '.join(_CORNERS)}")
        markers.append(
            Marker(marker_id, corner, _marker_region(corner, page, marker_size_mm, edge_margin_mm))
        )
    if len({marker.id for marker in markers}) != 4:
        raise TemplateValidationError(f"{path}.markers: marker IDs must be unique")
    if {marker.corner for marker in markers} != set(_CORNERS):
        raise TemplateValidationError(f"{path}.markers: define each corner exactly once")
    error = _positive_number(_required(raw, "max_reprojection_error_px", path), f"{path}.max_reprojection_error_px")
    return RegistrationSettings(
        method, dictionary, marker_size_mm, edge_margin_mm, quiet_zone_mm, tuple(markers), error
    )


def _parse_question(value: object, index: int, page_count: int, schema_version: str) -> Question:
    path = f"template.questions[{index}]"
    raw = _mapping(value, path)
    _keys(raw, {"id", "type", "page", "region"}, path, {"options", "selection", "recognition"})
    question_id = _identifier(_required(raw, "id", path), f"{path}.id")
    type_name = _string(_required(raw, "type", path), f"{path}.type")
    try:
        question_type = QuestionType(type_name)
    except ValueError as error:
        supported = ", ".join(item.value for item in QuestionType)
        raise TemplateValidationError(f"{path}.type: unknown question type {type_name!r}; supported types: {supported}") from error
    page = _nonnegative_integer(_required(raw, "page", path), f"{path}.page")
    if page >= page_count:
        raise TemplateValidationError(f"{path}.page: {page} is outside configured page range 0..{page_count - 1}")
    region = _parse_region(_required(raw, "region", path), f"{path}.region")

    selection_raw = raw.get("selection")
    selection: SelectionMode | None = None
    if selection_raw is not None:
        selection_name = _string(selection_raw, f"{path}.selection")
        try:
            selection = SelectionMode(selection_name)
        except ValueError as error:
            raise TemplateValidationError(f"{path}.selection: expected 'single' or 'multiple'") from error

    options: tuple[Option, ...] = ()
    if question_type in (QuestionType.SCALE, QuestionType.MULTIPLE_CHOICE):
        options_raw = _sequence(_required(raw, "options", path), f"{path}.options")
        options = tuple(_parse_option(item, idx, path, region, question_type) for idx, item in enumerate(options_raw))
        if len(options) < 2:
            raise TemplateValidationError(f"{path}.options: at least two options are required")
        if len({option.id for option in options}) != len(options):
            raise TemplateValidationError(f"{path}.options: option IDs must be unique")
        if question_type is QuestionType.SCALE:
            scale_values = [option.value for option in options]
            if scale_values != [1, 2, 3, 4, 5, 6]:
                raise TemplateValidationError(f"{path}.options: scale values must be ordered as [1, 2, 3, 4, 5, 6]")
        _check_option_overlaps(options, path)
        if selection is None:
            raise TemplateValidationError(f"{path}.selection: required for {question_type.value} questions")
        if question_type is QuestionType.SCALE and selection is not SelectionMode.SINGLE:
            raise TemplateValidationError(f"{path}.selection: scale questions require 'single'")
        if (
            schema_version == "1.1"
            and question_type is QuestionType.MULTIPLE_CHOICE
            and selection is not SelectionMode.MULTIPLE
        ):
            raise TemplateValidationError(f"{path}.selection: multiple-choice questions require 'multiple'")
    elif "options" in raw or "selection" in raw:
        raise TemplateValidationError(f"{path}: handwritten questions cannot define options or selection")

    recognition = _parse_recognition(raw.get("recognition"), f"{path}.recognition")
    if question_type is QuestionType.HANDWRITTEN:
        if recognition is None or not recognition.language or not recognition.engine:
            raise TemplateValidationError(f"{path}.recognition: handwritten questions require language and engine")
    elif recognition is not None and (recognition.language is not None or recognition.engine is not None):
        raise TemplateValidationError(f"{path}.recognition: language and engine are only valid for handwritten questions")
    return Question(question_id, question_type, page, region, options, selection, recognition)


def _parse_option(value: object, index: int, question_path: str, question_region: Region, kind: QuestionType) -> Option:
    path = f"{question_path}.options[{index}]"
    raw = _mapping(value, path)
    _keys(raw, {"id", "region"}, path, {"value"})
    option_id = _identifier(_required(raw, "id", path), f"{path}.id")
    option_region = _parse_region(_required(raw, "region", path), f"{path}.region")
    if not _contains(question_region, option_region):
        raise TemplateValidationError(f"{path}.region: option region must fit inside its question region")
    option_value: int | str | None = None
    if "value" in raw:
        option_value = raw["value"]
        if isinstance(option_value, bool) or not isinstance(option_value, (int, str)):
            raise TemplateValidationError(f"{path}.value: expected an integer or string")
    if kind is QuestionType.SCALE and (not isinstance(option_value, int) or isinstance(option_value, bool)):
        raise TemplateValidationError(f"{path}.value: scale options require integer values")
    if kind is QuestionType.MULTIPLE_CHOICE and option_value is not None:
        raise TemplateValidationError(f"{path}.value: multiple-choice options use their string IDs")
    return Option(option_id, option_region, option_value)


def _parse_region(value: object, path: str) -> Region:
    raw = _mapping(value, path)
    _keys(raw, {"x", "y", "width", "height"}, path)
    x = _number(_required(raw, "x", path), f"{path}.x")
    y = _number(_required(raw, "y", path), f"{path}.y")
    width = _positive_number(_required(raw, "width", path), f"{path}.width")
    height = _positive_number(_required(raw, "height", path), f"{path}.height")
    region = Region(x, y, width, height)
    try:
        region.validate()
    except ValueError as error:
        raise TemplateValidationError(f"{path}: {error}") from error
    return region


def _parse_recognition(value: object, path: str) -> RecognitionSettings | None:
    if value is None:
        return None
    raw = _mapping(value, path)
    _keys(
        raw,
        set(),
        path,
        {"method", "min_selected_score", "max_unselected_score", "review_if_ambiguous", "language", "engine"},
    )
    if not raw:
        raise TemplateValidationError(f"{path}: at least one setting is required")
    method = _optional_string(raw, "method", path)
    language = _optional_string(raw, "language", path)
    engine = _optional_string(raw, "engine", path)
    review = raw.get("review_if_ambiguous")
    if review is not None and not isinstance(review, bool):
        raise TemplateValidationError(f"{path}.review_if_ambiguous: expected a boolean")
    minimum = _optional_score(raw, "min_selected_score", path)
    maximum = _optional_score(raw, "max_unselected_score", path)
    if minimum is not None and maximum is not None and maximum >= minimum:
        raise TemplateValidationError(
            f"{path}: max_unselected_score must be lower than min_selected_score"
        )
    return RecognitionSettings(method, minimum, maximum, review, language, engine)


def _optional_score(raw: Mapping[str, Any], key: str, path: str) -> float | None:
    if key not in raw:
        return None
    value = _number(raw[key], f"{path}.{key}")
    if not 0 <= value <= 1:
        raise TemplateValidationError(f"{path}.{key}: expected a score between 0 and 1 inclusive")
    return value


def _check_question_ids(questions: tuple[Question, ...]) -> None:
    ids = [question.id for question in questions]
    if len(set(ids)) != len(ids):
        raise TemplateValidationError("template.questions: question IDs must be unique")


def _check_question_region_overlaps(questions: tuple[Question, ...]) -> None:
    for index, current in enumerate(questions):
        for previous in questions[:index]:
            if current.page == previous.page and _overlaps(current.region, previous.region):
                raise TemplateValidationError(
                    f"template.questions: regions for {previous.id!r} and {current.id!r} overlap on page {current.page}"
                )


def _check_question_regions_avoid_markers(
    questions: tuple[Question, ...], registration: RegistrationSettings, page: PageDefinition
) -> None:
    quiet_x = registration.quiet_zone_mm / page.width_mm
    quiet_y = registration.quiet_zone_mm / page.height_mm
    for question in questions:
        for marker in registration.markers:
            safe_region = Region(
                marker.region.x - quiet_x,
                marker.region.y - quiet_y,
                marker.region.width + 2 * quiet_x,
                marker.region.height + 2 * quiet_y,
            )
            if _overlaps(question.region, safe_region):
                raise TemplateValidationError(
                    f"template.questions[{question.id!r}].region overlaps marker {marker.id} "
                    f"or its {registration.quiet_zone_mm:g} mm quiet zone"
                )


def _marker_region(corner: str, page: PageDefinition, size_mm: float, margin_mm: float) -> Region:
    """Measure from the page edge to the printed marker, excluding its quiet zone."""
    x_mm = margin_mm if corner.endswith("left") else page.width_mm - margin_mm - size_mm
    y_mm = margin_mm if corner.startswith("top") else page.height_mm - margin_mm - size_mm
    return Region(
        x=x_mm / page.width_mm,
        y=y_mm / page.height_mm,
        width=size_mm / page.width_mm,
        height=size_mm / page.height_mm,
    )


def _check_option_overlaps(options: tuple[Option, ...], question_path: str) -> None:
    for index, current in enumerate(options):
        for previous in options[:index]:
            if _overlaps(current.region, previous.region):
                raise TemplateValidationError(
                    f"{question_path}.options: regions for {previous.id!r} and {current.id!r} overlap"
                )


def _contains(outer: Region, inner: Region) -> bool:
    return (
        inner.x >= outer.x and inner.y >= outer.y
        and inner.x + inner.width <= outer.x + outer.width
        and inner.y + inner.height <= outer.y + outer.height
    )


def _overlaps(first: Region, second: Region) -> bool:
    return (
        first.x < second.x + second.width and second.x < first.x + first.width
        and first.y < second.y + second.height and second.y < first.y + first.height
    )


def _mapping(value: object, path: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise TemplateValidationError(f"{path}: expected a mapping")
    if any(not isinstance(key, str) for key in value):
        raise TemplateValidationError(f"{path}: keys must be strings")
    return value


def _sequence(value: object, path: str) -> list[object]:
    if not isinstance(value, list):
        raise TemplateValidationError(f"{path}: expected a list")
    return value


def _keys(raw: Mapping[str, Any], expected: set[str], path: str, optional: set[str] | None = None) -> None:
    allowed = expected | (optional or set())
    missing = expected - raw.keys()
    unknown = raw.keys() - allowed
    if missing:
        raise TemplateValidationError(f"{path}: missing required field(s): {', '.join(sorted(missing))}")
    if unknown:
        raise TemplateValidationError(f"{path}: unknown field(s): {', '.join(sorted(unknown))}")


def _required(raw: Mapping[str, Any], key: str, path: str) -> Any:
    if key not in raw:
        raise TemplateValidationError(f"{path}: missing required field {key!r}")
    return raw[key]


def _string(value: object, path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise TemplateValidationError(f"{path}: expected a non-empty string")
    return value


def _identifier(value: object, path: str) -> str:
    result = _string(value, path)
    if result != result.strip():
        raise TemplateValidationError(f"{path}: identifiers cannot have leading or trailing whitespace")
    return result


def _number(value: object, path: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TemplateValidationError(f"{path}: expected a finite number")
    result = float(value)
    if not math.isfinite(result):
        raise TemplateValidationError(f"{path}: expected a finite number")
    return result


def _positive_number(value: object, path: str) -> float:
    result = _number(value, path)
    if result <= 0:
        raise TemplateValidationError(f"{path}: expected a number greater than zero")
    return result


def _positive_integer(value: object, path: str) -> int:
    result = _nonnegative_integer(value, path)
    if result == 0:
        raise TemplateValidationError(f"{path}: expected an integer greater than zero")
    return result


def _nonnegative_integer(value: object, path: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise TemplateValidationError(f"{path}: expected a non-negative integer")
    return value


def _optional_string(raw: Mapping[str, Any], key: str, path: str) -> str | None:
    if key not in raw:
        return None
    return _string(raw[key], f"{path}.{key}")
