"""Stage PNG diagnostics and a JSON ownership report in a dedicated directory."""

import json
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory

from PIL import Image


@dataclass(frozen=True)
class ArtifactPublisher:
    """Publish one writer's files, using its filename and report-list rules."""

    report_name: str
    is_image_name: Callable[[str], bool]
    lists_report: bool = False

    def publish(
        self,
        output_dir: str | Path,
        images: Mapping[str, Image.Image],
        report: Mapping[str, object],
        *,
        overwrite: bool = False,
        source_path: Path | None = None,
    ) -> tuple[Path, ...]:
        """Stage everything before replacing owned files and publish the report last."""
        if not _is_filename(self.report_name) or self._image_names(report) != set(images):
            raise ValueError("Artifact filenames do not match the report")
        destination = Path(output_dir)
        destination.mkdir(parents=True, exist_ok=True)
        names = (*images, self.report_name)
        owned = self._existing_targets(destination, names, report, overwrite, source_path)

        with TemporaryDirectory(prefix=".formflow-write-", dir=destination) as temporary:
            stage = Path(temporary)
            for name, image in images.items():
                image.save(stage / name, format="PNG")
            (stage / self.report_name).write_text(
                json.dumps(dict(report), indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
            )
            for name in names:
                if name in owned:
                    os.replace(stage / name, destination / name)
                else:
                    _publish_new(stage / name, destination / name)

        for name in owned.difference(names):
            (destination / name).unlink(missing_ok=True)
        return tuple(sorted(destination / name for name in names))

    def _existing_targets(
        self,
        destination: Path,
        names: tuple[str, ...],
        report: Mapping[str, object],
        overwrite: bool,
        source_path: Path | None,
    ) -> set[str]:
        """Check both current and obsolete paths before staging any changes."""
        report_path = destination / self.report_name
        if report_path.is_symlink() or (report_path.exists() and not report_path.is_file()):
            raise FileExistsError(f"Refusing to overwrite nonregular report: {report_path}")
        owned: set[str] = set()
        if overwrite and report_path.exists():
            owned = self._previous_images(report_path, report) | {self.report_name}

        source = source_path.resolve() if source_path is not None else None
        existing: set[str] = set()
        for name in owned.union(names):
            path = destination / name
            if source is not None and path.resolve() == source:
                raise ValueError("Diagnostic output path would overwrite the source PDF")
            if not path.exists() and not path.is_symlink():
                continue
            if name not in owned or path.is_symlink() or not path.is_file():
                raise FileExistsError(f"Refusing to overwrite existing artifact: {path}")
            existing.add(name)
        return existing

    def _previous_images(self, path: Path, report: Mapping[str, object]) -> set[str]:
        try:
            previous = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise ValueError(f"Cannot safely overwrite artifacts: invalid report at {path}") from error
        if (
            not isinstance(previous, dict)
            or previous.get("report_format") != report["report_format"]
            or previous.get("schema_version") != report["schema_version"]
        ):
            raise ValueError(f"Cannot safely overwrite artifacts: unrecognized report at {path}")
        return self._image_names(previous)

    def _image_names(self, report: Mapping[str, object]) -> set[str]:
        if not isinstance(report.get("report_format"), str) or type(report.get("schema_version")) is not int:
            raise ValueError(f"Invalid report format or schema version in {self.report_name}")
        files = report.get("artifact_files")
        if (
            not isinstance(files, list)
            or not all(isinstance(name, str) and _is_filename(name) for name in files)
            or len(files) != len(set(files))
            or (self.report_name in files) != self.lists_report
        ):
            raise ValueError(f"Invalid artifact list in {self.report_name}")
        images = set(files) - {self.report_name}
        if not all(self.is_image_name(name) for name in images):
            raise ValueError(f"Unexpected image name in {self.report_name}")
        return images


def _is_filename(name: str) -> bool:
    return bool(name) and name != ".." and PureWindowsPath(name).name == name and ":" not in name


def _publish_new(staged: Path, target: Path) -> None:
    # Windows rename refuses an existing target. POSIX rename would replace it.
    if os.name == "nt":
        os.rename(staged, target)
    else:
        os.link(staged, target)
