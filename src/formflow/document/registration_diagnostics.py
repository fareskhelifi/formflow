"""Build visual evidence for successful and failed fiducial registration."""

from __future__ import annotations

from dataclasses import dataclass

from PIL import Image, ImageDraw

from formflow.config.models import Template
from formflow.document.registration import RegistrationResult
from formflow.regions.geometry import normalized_to_pixel_bounds


@dataclass(frozen=True)
class RegistrationDiagnostics:
    """Overlay and comparison images that explain one registration result."""

    source_overlay: Image.Image
    canonical_overlay: Image.Image | None
    comparison_image: Image.Image | None


class RegistrationDiagnosticsBuilder:
    """Draw observed marker IDs and expected canonical marker locations."""

    def __init__(self, template: Template) -> None:
        self._template = template

    def build(self, source: Image.Image, result: RegistrationResult) -> RegistrationDiagnostics:
        """Create source and canonical overlays without changing either image."""
        source_overlay = source.convert("RGB")
        draw = ImageDraw.Draw(source_overlay)
        for marker in result.detected_markers:
            draw.polygon(marker.corners, outline=(0, 170, 255), width=3)
            center_x = sum(point[0] for point in marker.corners) / 4
            center_y = sum(point[1] for point in marker.corners) / 4
            draw.text((center_x + 4, center_y + 4), str(marker.marker_id), fill=(255, 0, 0))

        if result.registered_page is None:
            return RegistrationDiagnostics(source_overlay, None, None)

        canonical_overlay = result.registered_page.convert("RGB")
        draw = ImageDraw.Draw(canonical_overlay)
        for marker in self._template.registration.markers:
            left, top, right, bottom = normalized_to_pixel_bounds(marker.region, canonical_overlay.size)
            # Pillow draws both endpoints, while crop bounds exclude the far edges.
            draw.rectangle((left, top, right - 1, bottom - 1), outline=(0, 180, 0), width=3)
            draw.text((left + 2, top + 2), str(marker.id), fill=(255, 0, 0))

        target_height = canonical_overlay.height
        source_width = round(source_overlay.width * target_height / source_overlay.height)
        resized_source = source_overlay.resize(
            (source_width, target_height), Image.Resampling.BILINEAR
        )
        comparison = Image.new(
            "RGB", (source_width + canonical_overlay.width, target_height), "white"
        )
        comparison.paste(resized_source, (0, 0))
        comparison.paste(canonical_overlay, (source_width, 0))
        return RegistrationDiagnostics(source_overlay, canonical_overlay, comparison)
