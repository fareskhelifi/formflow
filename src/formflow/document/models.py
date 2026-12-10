"""Data models shared by document rendering and diagnostics."""

from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from PIL import Image


class ColorMode(str, Enum):
    """Supported output color modes for rendered page images."""

    GRAYSCALE = "L"
    RGB = "RGB"


@dataclass(frozen=True)
class RenderOptions:
    """Settings that determine rendered page size and pixel mode."""

    dpi: int = 300
    color_mode: ColorMode = ColorMode.RGB

    def __post_init__(self) -> None:
        if isinstance(self.dpi, bool) or not isinstance(self.dpi, int) or self.dpi <= 0:
            raise ValueError("dpi must be a positive integer")
        if not isinstance(self.color_mode, ColorMode):
            raise ValueError("color_mode must be ColorMode.RGB or ColorMode.GRAYSCALE")


@dataclass(frozen=True)
class PageDiagnostics:
    """Measured raster properties for one zero-based PDF page."""

    page_index: int
    width_px: int
    height_px: int
    color_mode: ColorMode
    dpi: int
    mean_luminance: float
    luminance_stddev: float # how much pixel brightness varies
    dynamic_range: int # the difference between the brightest and darkest pixel values
    dark_pixel_ratio: float # the proportion of pixels that are very dark (luminance < 65)
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class RenderedPage:
    """Rendered page image, diagnostics, and optional saved artifact path."""

    page_index: int
    image: Image.Image
    diagnostics: PageDiagnostics
    artifact_path: Path | None = None


@dataclass(frozen=True)
class RenderedDocument:
    """All rendered pages and page count for a source PDF."""

    source_path: Path
    page_count: int
    pages: tuple[RenderedPage, ...]
