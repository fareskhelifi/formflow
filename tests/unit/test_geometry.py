"""Canonical coordinate conversions and discrete crop semantics."""

import pytest
from PIL import Image

from formflow.config import Region
from formflow.regions.geometry import (
    PageSize,
    PixelBounds,
    normalized_to_float_bounds,
    normalized_to_pixel_bounds,
    pixel_bounds_to_normalized,
    validate_pixel_bounds,
)


def test_continuous_edges_are_rounded_independently_only_for_crops() -> None:
    region = Region(0.125, 0.25, 0.25, 0.5)
    assert normalized_to_float_bounds(region, (4, 10)) == (0.5, 2.5, 1.5, 7.5)
    assert normalized_to_pixel_bounds(region, (4, 10)) == (0, 2, 2, 8)


@pytest.mark.parametrize("selection", [(2, 1, 7, 4), (7, 4, 2, 1), (7, 1, 2, 4), (2, 4, 7, 1)])
def test_selection_direction_and_pillow_crop(selection: PixelBounds) -> None:
    page = Image.frombytes("L", (10, 5), bytes(range(50)))
    region = pixel_bounds_to_normalized(selection, page.size)
    assert region == Region(0.2, 0.2, 0.5, 0.6)
    bounds = normalized_to_pixel_bounds(region, page.size)
    assert bounds == (2, 1, 7, 4)
    crop = page.crop(bounds)
    assert crop.size == (5, 3)
    assert crop.getpixel((0, 0)) == 12
    assert crop.getpixel((4, 2)) == 36


@pytest.mark.parametrize("bounds", [(0, 0, 2480, 3508), (2479, 3507, 2480, 3508), (94, 94, 189, 189)])
def test_exact_round_trip_at_canonical_size(bounds: PixelBounds) -> None:
    size = (2480, 3508)
    assert normalized_to_pixel_bounds(pixel_bounds_to_normalized(bounds, size), size) == bounds


@pytest.mark.parametrize("size", [(0, 1), (1, -1), (1.5, 2), (True, 1)])
def test_invalid_page_size(size: PageSize) -> None:
    with pytest.raises(ValueError, match="page size"):
        normalized_to_float_bounds(Region(0, 0, 1, 1), size)
    with pytest.raises(ValueError, match="page size"):
        pixel_bounds_to_normalized((0, 0, 1, 1), size)


@pytest.mark.parametrize("region", [
    Region(-0.1, 0, 1, 1), Region(0, 0.5, 1, 0.6), Region(0.2, 0, 0.9, 1),
    Region(0, 0, 0, 1), Region(0, 0, 1, -1), Region(float("nan"), 0, 1, 1),
    Region(0, 0, float("inf"), 1), Region(True, 0, 1, 1),
])
def test_invalid_normalized_region(region: Region) -> None:
    with pytest.raises(ValueError, match="normalized region"):
        normalized_to_float_bounds(region, (100, 100))


@pytest.mark.parametrize("bounds", [
    (1, 1, 1, 3), (0, 2, 3, 2), (-1, 1, 2, 2), (4, 1, 2, 2),
    (0, 4, 2, 2), (0.5, 0, 2, 2), (False, 0, 2, 2), ("1", 0, 2, 2),
])
def test_invalid_selection_is_never_clipped(bounds: PixelBounds) -> None:
    with pytest.raises(ValueError, match="pixel bounds"):
        pixel_bounds_to_normalized(bounds, (3, 3))


def test_ordered_crops_reject_reversal_and_zero_size_after_rounding() -> None:
    with pytest.raises(ValueError, match="nonempty"):
        validate_pixel_bounds((2, 1, 1, 2), (3, 3))
    with pytest.raises(ValueError, match="nonempty"):
        normalized_to_pixel_bounds(Region(0, 0, 0.001, 1), (100, 100))
