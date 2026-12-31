"""Safety checks for the filesystem operations shared by diagnostic writers."""

import json
import os
from pathlib import Path

import pytest
from PIL import Image

from formflow.artifacts import ArtifactPublisher


PUBLISHER = ArtifactPublisher("report.json", lambda name: name in {"first.png", "second.png"})


def _report(*names: str) -> dict[str, object]:
    return {"report_format": "sample", "schema_version": 1, "artifact_files": list(names)}


def _snapshot(directory: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in directory.iterdir()}


def test_staging_failure_leaves_previous_files_and_cleans_temporary_directory(tmp_path: Path) -> None:
    original = Image.new("L", (2, 2), 255)
    images = {"first.png": original, "second.png": original}
    PUBLISHER.publish(tmp_path, images, _report(*images))
    before = _snapshot(tmp_path)
    replacement = {"first.png": Image.new("L", (2, 2), 0)}
    invalid_report = dict(_report(*replacement), invalid=object())

    with pytest.raises(TypeError, match="JSON serializable"):
        PUBLISHER.publish(tmp_path, replacement, invalid_report, overwrite=True)

    assert _snapshot(tmp_path) == before


def test_cleanup_removes_only_previously_owned_images(tmp_path: Path) -> None:
    images = {"first.png": Image.new("L", (2, 2))}
    PUBLISHER.publish(tmp_path, images, _report(*images))
    (tmp_path / "second.png").write_bytes(b"unlisted")
    (tmp_path / "notes.txt").write_bytes(b"unrelated")

    paths = PUBLISHER.publish(tmp_path, {}, _report(), overwrite=True)

    assert paths == (tmp_path / "report.json",)
    assert not (tmp_path / "first.png").exists()
    assert (tmp_path / "second.png").read_bytes() == b"unlisted"
    assert (tmp_path / "notes.txt").read_bytes() == b"unrelated"


def test_report_publication_failure_preserves_previous_report_and_stale_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    images = {"first.png": Image.new("L", (2, 2)), "second.png": Image.new("L", (2, 2))}
    PUBLISHER.publish(tmp_path, images, _report(*images))
    before = _snapshot(tmp_path)
    replace = os.replace

    def fail_report(source: Path, target: Path) -> None:
        if target.name == "report.json":
            raise OSError("report locked")
        replace(source, target)

    monkeypatch.setattr(os, "replace", fail_report)
    replacement = {"first.png": Image.new("L", (2, 2), 255)}
    with pytest.raises(OSError, match="report locked"):
        PUBLISHER.publish(tmp_path, replacement, _report(*replacement), overwrite=True)

    after = _snapshot(tmp_path)
    assert after["first.png"] != before["first.png"]
    assert after["report.json"] == before["report.json"]
    assert after["second.png"] == before["second.png"]


@pytest.mark.parametrize("with_report", [True, False])
def test_overwrite_requires_previous_ownership(tmp_path: Path, with_report: bool) -> None:
    if with_report:
        PUBLISHER.publish(tmp_path, {}, _report())
    (tmp_path / "first.png").write_bytes(b"other document")
    before = _snapshot(tmp_path)
    images = {"first.png": Image.new("L", (2, 2))}

    with pytest.raises(FileExistsError, match="Refusing to overwrite"):
        PUBLISHER.publish(tmp_path, images, _report(*images), overwrite=True)
    assert _snapshot(tmp_path) == before


@pytest.mark.parametrize("contents", [
    "{", "[]",
    json.dumps(dict(_report(), report_format="other")),
    json.dumps(dict(_report(), schema_version=2)),
    json.dumps(dict(_report(), schema_version=True)),
    json.dumps(_report("notes.txt")),
    json.dumps(_report("report.json")),
    json.dumps(_report("first.png", "first.png")),
    json.dumps(dict(_report(), artifact_files=[None])),
])
def test_invalid_previous_report_cannot_authorize_changes(tmp_path: Path, contents: str) -> None:
    (tmp_path / "report.json").write_text(contents, encoding="utf-8")
    (tmp_path / "notes.txt").write_bytes(b"unrelated")
    before = _snapshot(tmp_path)

    with pytest.raises(ValueError):
        PUBLISHER.publish(tmp_path, {}, _report(), overwrite=True)
    assert _snapshot(tmp_path) == before


@pytest.mark.parametrize("name", ["../outside.png", r"..\outside.png", "/outside.png", "C:outside.png"])
def test_even_permissive_writer_cannot_publish_or_delete_paths(tmp_path: Path, name: str) -> None:
    publisher = ArtifactPublisher("report.json", lambda filename: filename.endswith(".png"))
    with pytest.raises(ValueError, match="artifact list"):
        publisher.publish(tmp_path, {name: Image.new("L", (2, 2))}, _report(name))

    (tmp_path / "report.json").write_text(json.dumps(_report(name)), encoding="utf-8")
    with pytest.raises(ValueError, match="artifact list"):
        publisher.publish(tmp_path, {}, _report(), overwrite=True)


@pytest.mark.parametrize("stale", [False, True])
def test_protected_source_cannot_be_replaced_or_removed(tmp_path: Path, stale: bool) -> None:
    images = {"first.png": Image.new("L", (2, 2))}
    PUBLISHER.publish(tmp_path, images, _report(*images))
    before = _snapshot(tmp_path)
    if stale:
        images.clear()

    with pytest.raises(ValueError, match="source PDF"):
        PUBLISHER.publish(
            tmp_path, images, _report(*images), overwrite=True, source_path=tmp_path / "first.png"
        )
    assert _snapshot(tmp_path) == before


def test_new_destination_created_during_staging_is_protected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    image = Image.new("L", (2, 2))
    save = image.save

    def save_with_collision(path: Path, *, format: str) -> None:
        save(path, format=format)
        (tmp_path / "first.png").write_bytes(b"late arrival")

    monkeypatch.setattr(image, "save", save_with_collision)
    with pytest.raises(FileExistsError):
        PUBLISHER.publish(tmp_path, {"first.png": image}, _report("first.png"), overwrite=True)
    assert _snapshot(tmp_path) == {"first.png": b"late arrival"}
