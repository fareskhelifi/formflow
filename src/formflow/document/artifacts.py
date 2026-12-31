"""Write rendered images and a machine-readable diagnostics report."""

import re
from dataclasses import replace
from pathlib import Path

from formflow.artifacts import ArtifactPublisher
from formflow.document.models import RenderedDocument


def _is_page_image(name: str) -> bool:
    return re.fullmatch(r"page_\d{4,}\.png", name) is not None


class ImageArtifactWriter:
    """Persist rendered pages, refusing replacement unless explicitly requested."""

    _publisher = ArtifactPublisher("render_diagnostics.json", _is_page_image)

    def write(
        self,
        document: RenderedDocument,
        output_dir: str | Path,
        *,
        overwrite: bool = False,
    ) -> RenderedDocument:
        """Write PNG pages and diagnostics, optionally replacing this writer's prior outputs."""
        destination = Path(output_dir)
        images = {f"page_{page.page_index:04d}.png": page.image for page in document.pages}
        if len(images) != len(document.pages):
            raise ValueError("Duplicate page indices would produce the same diagnostic filename")
        self._publisher.publish(
            destination, images, _report_payload(document, list(images)),
            overwrite=overwrite, source_path=document.source_path,
        )
        rendered_pages = tuple(
            replace(page, artifact_path=destination / name)
            for page, name in zip(document.pages, images, strict=True)
        )
        return replace(document, pages=rendered_pages)


def _report_payload(document: RenderedDocument, image_names: list[str]) -> dict[str, object]:
    return {
        "report_format": "formflow_render_diagnostics",
        "schema_version": 1,
        "source_filename": document.source_path.name,
        "page_count": document.page_count,
        "artifact_files": image_names,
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
