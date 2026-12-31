"""Write rendered images and a machine-readable diagnostics report."""

import json
import os
import re
import tempfile
from dataclasses import replace
from pathlib import Path

from formflow.document.models import RenderedDocument


class ImageArtifactWriter:
    """Persist rendered pages, refusing replacement unless explicitly requested.

        1. Create the destination and calculate output paths.
        2. Check for collisions and existing files.
        3. Stage PNGs and the diagnostics report.
        4. Publish the staged files to their final locations.
        5. Remove obsolete previously owned artifacts.
        6. Create a new RenderedDocument whose pages have their artifact_path populated.
    """

    def write(
        self,
        document: RenderedDocument,
        output_dir: str | Path,
        *,
        overwrite: bool = False,
    ) -> RenderedDocument:
        """Write PNG pages and diagnostics, optionally replacing this writer's prior outputs."""
        destination = Path(output_dir)
        destination.mkdir(parents=True, exist_ok=True)
        image_paths = tuple(destination / f"page_{page.page_index:04d}.png" for page in document.pages)
        report_path = destination / "render_diagnostics.json"
        output_paths = (*image_paths, report_path)

        source_resolved = document.source_path.resolve()
        if any(path.resolve() == source_resolved for path in output_paths):
            raise ValueError("Diagnostic output path would overwrite the source PDF")
        existing = [path for path in output_paths if path.exists()]
        if existing and not overwrite:
            names = ", ".join(str(path) for path in existing)
            raise FileExistsError(f"Refusing to overwrite existing diagnostic artifact(s): {names}")
        previously_owned = _previous_artifacts(report_path) if overwrite and report_path.exists() else set()
        unowned = [path for path in existing if path != report_path and path.name not in previously_owned]
        if unowned:
            names = ", ".join(str(path) for path in unowned)
            raise FileExistsError(f"Refusing to overwrite files not listed in the previous diagnostics report: {names}")

        with tempfile.TemporaryDirectory(prefix=".formflow-write-", dir=destination) as temporary_dir:
            staging_dir = Path(temporary_dir)
            staged_paths: list[tuple[Path, Path]] = []
            for page, image_path in zip(document.pages, image_paths, strict=True):
                staged_image = staging_dir / image_path.name
                page.image.save(staged_image, format="PNG")
                staged_paths.append((staged_image, image_path))
            staged_report = staging_dir / report_path.name
            staged_report.write_text(
                json.dumps(_report_payload(document), indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            staged_paths.append((staged_report, report_path))
            for staged_path, final_path in staged_paths:
                if overwrite:
                    os.replace(staged_path, final_path)
                else:
                    # The staging directory is inside the destination, so rename is
                    # atomic on the same volume and preserves exclusive creation
                    # semantics without requiring filesystem hard-link support.
                    os.rename(staged_path, final_path)

        current_names = {path.name for path in image_paths}
        for stale_name in previously_owned - current_names:
            (destination / stale_name).unlink(missing_ok=True)

        rendered_pages = tuple(
            replace(page, artifact_path=image_path)
            for page, image_path in zip(document.pages, image_paths, strict=True)
        )
        return replace(document, pages=rendered_pages)


def _report_payload(document: RenderedDocument) -> dict[str, object]:
    return {
        "report_format": "formflow_render_diagnostics",
        "schema_version": 1,
        "source_filename": document.source_path.name,
        "page_count": document.page_count,
        "artifact_files": [f"page_{page.page_index:04d}.png" for page in document.pages],
        "pages": [
            {
                "page_index": item.page_index,
                "width_px": item.diagnostics.width_px,
                "height_px": item.diagnostics.height_px,
                "color_mode": item.diagnostics.color_mode.value,
                "dpi": item.diagnostics.dpi,
                "mean_luminance": item.diagnostics.mean_luminance,
                "luminance_stddev": item.diagnostics.luminance_stddev,
                "dynamic_range": item.diagnostics.dynamic_range,
                "dark_pixel_ratio": item.diagnostics.dark_pixel_ratio,
                "warnings": list(item.diagnostics.warnings),
            }
            for item in document.pages
        ],
    }


def _previous_artifacts(report_path: Path) -> set[str]:
    try:
        previous = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Cannot safely overwrite artifacts: invalid diagnostics report at {report_path}") from error
    if not isinstance(previous, dict) or previous.get("report_format") != "formflow_render_diagnostics":
        raise ValueError(f"Cannot safely overwrite artifacts: unrecognized diagnostics report at {report_path}")
    files = previous.get("artifact_files")
    if not isinstance(files, list) or not all(
        isinstance(name, str)
        and Path(name).name == name
        and re.fullmatch(r"page_\d{4,}\.png", name) is not None
        for name in files
    ):
        raise ValueError(f"Cannot safely overwrite artifacts: invalid artifact list in {report_path}")
    return set(files)
