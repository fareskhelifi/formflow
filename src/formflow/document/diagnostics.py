"""Image statistics and conservative quality warnings for rendered pages."""

from PIL import Image, ImageStat

from formflow.document.models import ColorMode, PageDiagnostics


class ImageDiagnostics:
    """Measure basic, deterministic quality indicators for a raster page."""

    def inspect(self, image: Image.Image, page_index: int, dpi: int) -> PageDiagnostics:
        """Return dimensions, color mode, luminance statistics, and warnings."""
        grayscale = image.convert("L")
        statistics = ImageStat.Stat(grayscale)
        minimum, maximum = grayscale.getextrema()
        histogram = grayscale.histogram()
        dark_pixel_ratio = sum(histogram[:65]) / (image.width * image.height)
        warnings: list[str] = []
        if minimum == maximum:
            warnings.append("uniform_image")

        return PageDiagnostics(
            page_index=page_index,
            width_px=image.width,
            height_px=image.height,
            color_mode=ColorMode(image.mode),
            dpi=dpi,
            mean_luminance=statistics.mean[0],
            luminance_stddev=statistics.stddev[0],
            dynamic_range=maximum - minimum,
            dark_pixel_ratio=dark_pixel_ratio,
            warnings=tuple(warnings),
        )
