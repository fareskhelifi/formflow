"""Map viewport edge coordinates using the actual resized image dimensions."""

from dataclasses import dataclass
from math import isfinite

from formflow.regions.geometry import PageSize, PixelBounds, validate_pixel_bounds


Point = tuple[float, float]


def fit_zoom(canonical_size: PageSize, canvas_size: PageSize, padding: int = 16) -> float | None:
    """Wait for a usable canvas before computing the initial page fit."""
    width, height = (side - 2 * padding for side in canvas_size)
    if width <= 0 or height <= 0:
        return None
    return min(width / canonical_size[0], height / canonical_size[1])


def _check_point(point: Point) -> None:
    if len(point) != 2 or any(type(v) not in (int, float) or not isfinite(v) for v in point):
        raise ValueError("Expected two finite viewport coordinates")


@dataclass(frozen=True)
class ViewportTransform:
    """Image origin in canvas coordinates and scroll position of the viewport."""

    canonical_size: PageSize
    display_size: PageSize
    offset: Point = (0, 0)
    scroll: Point = (0, 0)

    def __post_init__(self) -> None:
        for size in (self.canonical_size, self.display_size):
            if len(size) != 2 or any(type(side) is not int or side <= 0 for side in size):
                raise ValueError("Image size must contain two positive integers")
        _check_point(self.offset)
        _check_point(self.scroll)

    def to_canonical(self, point: Point) -> tuple[int, int]:
        """Map one widget position to the nearest canonical edge without clipping."""
        _check_point(point)
        x = point[0] + self.scroll[0] - self.offset[0]
        y = point[1] + self.scroll[1] - self.offset[1]
        width, height = self.display_size
        if not (0 <= x <= width and 0 <= y <= height):
            raise ValueError("Draw both corners inside the displayed page")
        return round(x * self.canonical_size[0] / width), round(y * self.canonical_size[1] / height)

    def to_display(self, point: Point) -> Point:
        """Map a canonical edge to the viewport without rounding for display."""
        _check_point(point)
        x, y = point
        width, height = self.canonical_size
        if not (0 <= x <= width and 0 <= y <= height):
            raise ValueError("Point outside the canonical page")
        return (
            self.offset[0] + x * self.display_size[0] / width - self.scroll[0],
            self.offset[1] + y * self.display_size[1] / height - self.scroll[1],
        )

    def selection(self, start: Point, end: Point) -> PixelBounds:
        """Convert either drag direction to nonempty, half-open canonical bounds."""
        x1, y1 = self.to_canonical(start)
        x2, y2 = self.to_canonical(end)
        bounds = min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)
        validate_pixel_bounds(bounds, self.canonical_size)
        return bounds
