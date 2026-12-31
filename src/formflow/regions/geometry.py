"""Convert top-left normalized regions to continuous or half-open raster bounds."""

from formflow.config.models import Region

PageSize = tuple[int, int]
FloatBounds = tuple[float, float, float, float]
PixelBounds = tuple[int, int, int, int]


def _validate_page_size(page_size: PageSize) -> None:
    if len(page_size) != 2 or any(type(side) is not int or side <= 0 for side in page_size):
        raise ValueError("page size must contain positive integer width and height")


def normalized_to_float_bounds(region: Region, page_size: PageSize) -> FloatBounds:
    """Return left, top, right, bottom without quantizing homography targets."""
    _validate_page_size(page_size)
    region.validate()
    width, height = page_size
    return (
        region.x * width,
        region.y * height,
        (region.x + region.width) * width,
        (region.y + region.height) * height,
    )


def _validate_edges(bounds: PixelBounds) -> None:
    if len(bounds) != 4 or any(type(edge) is not int for edge in bounds):
        raise ValueError("pixel bounds must contain four integers")


def validate_pixel_bounds(bounds: PixelBounds, page_size: PageSize) -> None:
    """Require a nonempty, ordered, integer crop wholly inside the page."""
    _validate_page_size(page_size)
    _validate_edges(bounds)
    left, top, right, bottom = bounds
    width, height = page_size
    if not (0 <= left < right <= width and 0 <= top < bottom <= height):
        raise ValueError("pixel bounds must define a nonempty rectangle inside the page")


def normalized_to_pixel_bounds(region: Region, page_size: PageSize) -> PixelBounds:
    """Round each edge to nearest (ties to even) for Pillow crops and array slices."""
    left, top, right, bottom = normalized_to_float_bounds(region, page_size)
    bounds = round(left), round(top), round(right), round(bottom)
    validate_pixel_bounds(bounds, page_size)
    return bounds


def pixel_bounds_to_normalized(bounds: PixelBounds, page_size: PageSize) -> Region:
    """Normalize integer edge selections dragged in either direction, without clipping."""
    _validate_edges(bounds)
    x1, y1, x2, y2 = bounds
    left, right = sorted((x1, x2))
    top, bottom = sorted((y1, y2))
    validate_pixel_bounds((left, top, right, bottom), page_size)
    width, height = page_size
    return Region(left / width, top / height, (right - left) / width, (bottom - top) / height)
