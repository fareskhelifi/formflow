"""Page ownership, evidence protection and selective diagnostic publication."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from PIL import Image

from formflow.config import (
    confirm_calibration,
    create_calibration_draft,
    load_template,
)
from formflow.document import RegistrationResult, RegistrationStatus
from formflow.regions.artifacts import RegionArtifactWriter
from formflow.regions.extractor import RegionExtractor
from formflow.regions.models import ExtractionFailureReason, PageExtraction
from formflow.regions.preview import RegionPreviewBuilder


SOURCE = load_template(Path(__file__).parents[2] / "configs/templates/example_feedback.yaml")
REPORT = "page_0000_extraction_report.json"


@pytest.fixture
def extraction() -> PageExtraction:
    page = replace(SOURCE.page, canonical_width_px=400, canonical_height_px=600)
    draft = create_calibration_draft(replace(SOURCE, page=page), source_rendering_dpi=150)
    template = confirm_calibration(draft, reviewed_pages=[0])
    registration = RegistrationResult(RegistrationStatus.REGISTERED, (), Image.new("L", (400, 600), 173))
    return RegionExtractor(template).extract_page(registration, 0)


def _report(directory: Path) -> dict:
    return json.loads((directory / REPORT).read_text(encoding="utf-8"))


@pytest.mark.parametrize(("questions", "options", "count"), [
    (True, True, 11), (True, False, 3), (False, True, 8), (False, False, 0),
])
def test_selective_persistence_never_builds_a_preview(
    tmp_path: Path, extraction: PageExtraction, monkeypatch, questions, options, count,
) -> None:
    monkeypatch.setattr(RegionPreviewBuilder, "build", lambda *args: pytest.fail("unexpected preview"))
    paths = RegionArtifactWriter().write(
        extraction, tmp_path, include_questions=questions, include_options=options,
    )
    report = _report(tmp_path)
    assert report["status"] == "extracted"
    assert report["preview"] is None
    assert len(report["artifact_files"]) == count
    assert {path.name for path in paths} == {REPORT, *report["artifact_files"]}
    assert set(paths) == set(tmp_path.iterdir())
    for record, question in zip(report["questions"], extraction.questions, strict=True):
        assert record["question_id"] == question.question_id
        assert record["question_type"] == question.question_type.value
        assert record["pixel_bounds"] == list(question.pixel_bounds)
        assert record["region"]["width"] == question.region.width
        assert bool(record["image"]) is questions
        for item, option in zip(record["options"], question.options, strict=True):
            assert item["option_id"] == option.option_id
            assert item["value"] == option.value
            assert bool(item["image"]) is options
            if options:
                with Image.open(tmp_path / item["image"]) as saved:
                    assert saved.size == option.image.size
                    assert saved.tobytes() == option.image.tobytes()


def test_filename_encoding_is_bounded_stable_and_case_insensitive_safe(tmp_path, extraction) -> None:
    question = extraction.questions[1]
    ids = ["A", "a", "../A", r"..\A", "a_option_B", "∑", "NUL:", "a" * 500]
    options = tuple(replace(question.options[0], option_id=value) for value in ids)
    edited = replace(question, question_id="../../outside:?", options=options)
    result = replace(extraction, questions=(edited,))
    writer = RegionArtifactWriter()
    paths = writer.write(result, tmp_path)
    assert all(path.parent == tmp_path and len(path.name) <= 49 for path in paths)
    assert all(path.name.isascii() and ":" not in path.name for path in paths)
    assert len({path.name.casefold() for path in paths}) == len(ids) + 2
    report = _report(tmp_path)["questions"][0]
    assert report["question_id"] == edited.question_id
    assert [item["option_id"] for item in report["options"]] == ids
    assert writer.write(result, tmp_path, overwrite=True) == paths


def test_duplicate_crop_names_fail_before_writing(tmp_path, extraction) -> None:
    duplicate = replace(extraction, questions=extraction.questions * 2)
    with pytest.raises(ValueError, match="Duplicate crop"):
        RegionArtifactWriter().write(duplicate, tmp_path)
    assert not list(tmp_path.iterdir())


def test_failed_rerun_cleans_only_this_pages_previous_artifacts(tmp_path, extraction) -> None:
    writer = RegionArtifactWriter()
    preview = Image.new("RGB", (400, 600), "blue")
    first = writer.write(extraction, tmp_path, preview=preview)
    assert _report(tmp_path)["preview"] == "page_0000_preview.png"
    second = writer.write(replace(extraction, page_index=1), tmp_path, preview=preview)
    note = tmp_path / "notes.txt"
    note.write_bytes(b"keep")
    protected = {path: path.read_bytes() for path in (*second, note)}
    with pytest.raises(FileExistsError):
        writer.write(extraction, tmp_path)
    failed = PageExtraction.review_required(0, ExtractionFailureReason.REGISTRATION_FAILED, "No markers")
    assert writer.write(failed, tmp_path, overwrite=True) == (tmp_path / REPORT,)
    report = _report(tmp_path)
    assert report["failure_reason"] == "registration_failed"
    assert report["message"] == "No markers"
    assert report["questions"] == report["artifact_files"] == []
    assert all(not path.exists() for path in first if path.suffix == ".png")
    assert {path: path.read_bytes() for path in protected} == protected


def test_debug_overwrite_cannot_replace_manual_review_evidence(tmp_path, extraction) -> None:
    writer = RegionArtifactWriter()
    paths = writer.write(extraction, tmp_path, review=True)
    before = {path: path.read_bytes() for path in paths}
    with pytest.raises(ValueError, match="cannot be overwritten"):
        writer.write(extraction, tmp_path, review=True, overwrite=True)
    with pytest.raises(ValueError, match="unrecognized report"):
        writer.write(extraction, tmp_path, overwrite=True)
    assert {path: path.read_bytes() for path in paths} == before


@pytest.mark.parametrize("unowned", ["page_0001_preview.png", "page_0000_question_notes.png"])
def test_report_cannot_claim_another_page_or_unrelated_file(tmp_path, extraction, unowned) -> None:
    writer = RegionArtifactWriter()
    writer.write(extraction, tmp_path)
    report = _report(tmp_path)
    report["artifact_files"].append(unowned)
    (tmp_path / REPORT).write_text(json.dumps(report), encoding="utf-8")
    (tmp_path / unowned).write_bytes(b"keep")
    with pytest.raises(ValueError, match="Unexpected image"):
        writer.write(extraction, tmp_path, overwrite=True)
    assert (tmp_path / unowned).read_bytes() == b"keep"
