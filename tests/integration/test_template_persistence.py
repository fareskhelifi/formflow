"""Round-trip calibrated models through real YAML and protect opened revisions."""

from dataclasses import replace
from pathlib import Path

import pytest
from PIL import Image

from formflow.config import (
    ExtractionReadinessError,
    SelectionMode,
    TemplateConflictError,
    TemplateValidationError,
    confirm_calibration,
    create_calibration_draft,
    load_template,
    open_template,
    save_template,
    serialize_template,
    validate_extraction_readiness,
)
from formflow.document import RegistrationResult, RegistrationStatus
from formflow.regions.extractor import RegionExtractor
from formflow.regions.geometry import normalized_to_pixel_bounds, pixel_bounds_to_normalized


SOURCE = Path(__file__).parents[2] / "configs/templates/example_feedback.yaml"


def test_confirm_save_reload_and_recover_exact_canonical_selections(tmp_path: Path) -> None:
    source_bytes = SOURCE.read_bytes()
    legacy = load_template(SOURCE)
    draft = create_calibration_draft(legacy, source_rendering_dpi=150)
    size = draft.page.canonical_width_px, draft.page.canonical_height_px
    scale, choice, handwritten = draft.questions
    question_bounds = (401, 1093, 1871, 1429)
    option_bounds = [(431, 1111, 486, 1169), (433, 1287, 489, 1337)]
    choice = replace(
        choice, page=1, selection=SelectionMode.SINGLE,
        region=pixel_bounds_to_normalized(question_bounds, size),
        options=tuple(
            replace(option, region=pixel_bounds_to_normalized(bounds, size))
            for option, bounds in zip(choice.options, option_bounds, strict=True)
        ),
    )
    draft = replace(
        draft, page=replace(draft.page, page_count=2),
        questions=(scale, choice, handwritten),
    )
    confirmed = confirm_calibration(draft, reviewed_pages=[0, 1])
    target = tmp_path / "templates" / "calibrated.yaml"
    saved = save_template(confirmed, target)
    restored = load_template(target)

    validate_extraction_readiness(restored)
    assert restored == confirmed == saved.template
    assert restored.calibration.source_rendering_dpi == 150
    assert restored.page.rendering_dpi == 300
    assert SOURCE.read_bytes() == source_bytes
    question = restored.questions[1]
    assert question.page == 1
    assert normalized_to_pixel_bounds(question.region, size) == question_bounds
    page = Image.new("L", size, 255)
    for option, expected in zip(question.options, option_bounds, strict=True):
        bounds = normalized_to_pixel_bounds(option.region, size)
        assert bounds == expected
        left, top, right, bottom = expected
        page.putpixel((right - 1, bottom - 1), 0)
        crop = page.crop(bounds)
        assert crop.size == (right - left, bottom - top)
        assert crop.getpixel((crop.width - 1, crop.height - 1)) == 0

    registered = RegistrationResult(RegistrationStatus.REGISTERED, (), page)
    result = RegionExtractor(restored).extract_page(registered, page_index=1)
    assert result.succeeded
    extracted, = result.questions
    assert extracted.pixel_bounds == question_bounds
    assert extracted.image.tobytes() == page.crop(question_bounds).tobytes()
    for option, expected in zip(extracted.options, option_bounds, strict=True):
        assert option.pixel_bounds == expected
        assert option.image.tobytes() == page.crop(expected).tobytes()


def test_edit_requires_explicit_overwrite_and_matching_snapshot(tmp_path: Path) -> None:
    path = tmp_path / "draft.yaml"
    draft = create_calibration_draft(load_template(SOURCE), source_rendering_dpi=150)
    saved = save_template(draft, path)
    opened = open_template(path)
    assert opened == saved
    confirmed = confirm_calibration(opened.template, reviewed_pages=[0])
    with pytest.raises(FileExistsError):
        save_template(confirmed, path, original=opened)
    with pytest.raises(ValueError, match="original snapshot"):
        save_template(confirmed, path, overwrite=True)
    assert open_template(path) == opened

    updated = save_template(confirmed, path, overwrite=True, original=opened)
    assert updated == open_template(path)
    assert updated.digest != opened.digest
    validate_extraction_readiness(updated.template)
    with pytest.raises(TemplateConflictError, match="changed"):
        save_template(draft, path, overwrite=True, original=opened)
    assert open_template(path) == updated


def test_external_edit_including_comment_only_blocks_save(tmp_path: Path) -> None:
    path = tmp_path / "edited.yaml"
    opened = save_template(load_template(SOURCE), path)
    external = path.read_bytes() + b"# changed externally\n"
    path.write_bytes(external)

    with pytest.raises(TemplateConflictError, match="changed"):
        save_template(opened.template, path, overwrite=True, original=opened)
    assert path.read_bytes() == external
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("existing", [True, False])
def test_changes_during_staging_are_protected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, existing: bool,
) -> None:
    target = tmp_path / "layout.yaml"
    template = load_template(SOURCE)
    original = save_template(template, target) if existing else None

    def serialize_with_collision(model):
        target.write_bytes(b"written by another process")
        return serialize_template(model)

    monkeypatch.setattr("formflow.config.storage.serialize_template", serialize_with_collision)
    with pytest.raises(TemplateConflictError if existing else FileExistsError):
        save_template(template, target, overwrite=existing, original=original)
    assert target.read_bytes() == b"written by another process"
    assert list(tmp_path.iterdir()) == [target]


def test_snapshot_cannot_authorize_replacement_elsewhere_or_recreate_deleted_file(tmp_path: Path) -> None:
    first = tmp_path / "first.yaml"
    second = tmp_path / "second.yaml"
    opened = save_template(load_template(SOURCE), first)
    second.write_bytes(first.read_bytes())
    with pytest.raises(TemplateConflictError, match="differs"):
        save_template(opened.template, second, overwrite=True, original=opened)
    assert second.read_bytes() == first.read_bytes()
    first.unlink()
    with pytest.raises(TemplateConflictError, match="changed"):
        save_template(opened.template, first, overwrite=True, original=opened)
    assert not first.exists()


def test_stale_confirmation_requires_new_review_before_publication(tmp_path: Path) -> None:
    draft = create_calibration_draft(load_template(SOURCE), source_rendering_dpi=150)
    path = tmp_path / "confirmed.yaml"
    opened = save_template(confirm_calibration(draft, reviewed_pages=[0]), path)
    changed = replace(opened.template, version="2.0")
    with pytest.raises(ExtractionReadinessError, match="fingerprint"):
        save_template(changed, path, overwrite=True, original=opened)
    assert open_template(path) == opened
    assert list(tmp_path.iterdir()) == [path]


def test_staged_yaml_is_reloaded_before_replacement(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "template.yaml"
    opened = save_template(load_template(SOURCE), path)
    monkeypatch.setattr("formflow.config.storage.serialize_template", lambda template: "template: [broken")
    with pytest.raises(TemplateValidationError, match="invalid YAML"):
        save_template(opened.template, path, overwrite=True, original=opened)
    assert open_template(path) == opened
    assert list(tmp_path.iterdir()) == [path]
