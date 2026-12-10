"""Unit tests for deterministic image statistics and render options."""

import pytest
from PIL import Image

from formflow.document import ColorMode, ImageDiagnostics, RenderOptions


def test_uniform_image_is_flagged_and_statistics_are_reported() -> None:
    image = Image.new("RGB", (10, 5), "white")

    diagnostics = ImageDiagnostics().inspect(image, page_index=3, dpi=150)

    assert diagnostics.page_index == 3
    assert diagnostics.width_px == 10
    assert diagnostics.height_px == 5
    assert diagnostics.color_mode is ColorMode.RGB
    assert diagnostics.mean_luminance == 255
    assert diagnostics.luminance_stddev == 0
    assert diagnostics.dynamic_range == 0
    assert diagnostics.dark_pixel_ratio == 0
    assert diagnostics.warnings == ("uniform_image",)


def test_histogram_metrics_measure_dark_pixel_ratio() -> None:
    image = Image.new("L", (10, 1))
    image.putdata([0, 255] * 5)

    diagnostics = ImageDiagnostics().inspect(image, page_index=0, dpi=72)

    assert diagnostics.dynamic_range == 255
    assert diagnostics.dark_pixel_ratio == 0.5
    assert diagnostics.warnings == ()


@pytest.mark.parametrize("dpi", [0, -1, 72.5, True])
def test_render_options_reject_invalid_dpi(dpi: object) -> None:
    with pytest.raises(ValueError, match="positive integer"):
        RenderOptions(dpi=dpi)  # type: ignore[arg-type]


def test_render_options_require_supported_color_mode() -> None:
    with pytest.raises(ValueError, match="color_mode"):
        RenderOptions(color_mode="CMYK")  # type: ignore[arg-type]
