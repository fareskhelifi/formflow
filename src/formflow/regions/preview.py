"""Draw configured regions on a disposable copy of a registered page."""

from collections.abc import Collection, Iterable
from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFont

from formflow.config.models import QuestionType, Region, Template
from formflow.document.registration import RegistrationResult
from formflow.regions.geometry import PixelBounds, normalized_to_pixel_bounds


RegionKey = tuple[str, str | None]
_QUESTION_COLORS = {
    QuestionType.SCALE: "#205DCB",
    QuestionType.MULTIPLE_CHOICE: "#793ABB",
    QuestionType.HANDWRITTEN: "#C45509",
}
_OPTION = "#087746"
_SELECTED = "#00D5EB"
_INVALID = "#CF243D"
_PROTECTED = "#757D89"


@dataclass(frozen=True)
class RegionOutline:
    """A drawable question or option, independent of calibration completeness."""

    key: RegionKey
    question_type: QuestionType
    region: Region


class RegionPreviewBuilder:
    """Preview a validated draft or confirmed template without extracting answers."""

    def __init__(self, template: Template) -> None:
        self._template = template

    def _outlines(self, page_index: int) -> Iterable[RegionOutline]:
        for question in self._template.questions:
            if question.page == page_index:
                yield RegionOutline((question.id, None), question.type, question.region)
                for option in question.options:
                    yield RegionOutline((question.id, option.id), question.type, option.region)

    def build(
        self,
        registration: RegistrationResult,
        page_index: int,
        *,
        selected: RegionKey | None = None,
        invalid: Collection[RegionKey] = (),
        outlines: Iterable[RegionOutline] | None = None,
    ) -> Image.Image:
        """Label one canonical page. Highlight keys are (question ID, optional option ID)."""
        page = self._template.page
        if type(page_index) is not int or not 0 <= page_index < page.page_count:
            raise ValueError(f"page_index must be an integer in 0..{page.page_count - 1}")
        source = registration.registered_page
        if not registration.succeeded or registration.failure_reason is not None or source is None:
            raise ValueError("A preview requires successful registration")
        if source.size != (page.canonical_width_px, page.canonical_height_px):
            raise ValueError("Registered image does not match the canonical dimensions")

        image = source.convert("RGB")
        draw = ImageDraw.Draw(image)
        stroke = max(1, image.width // 620)
        font = _label_font(max(11, image.width // 95))
        markers = self._template.registration
        for marker in markers.markers:
            protected = markers.protected_region(marker, page)
            _dashed_rectangle(draw, normalized_to_pixel_bounds(protected, image.size), stroke)

        def annotate(key: RegionKey, bounds: PixelBounds, color: str) -> None:
            if key in invalid:
                color = _INVALID
            elif key == selected:
                color = _SELECTED
            left, top, right, bottom = bounds
            # Pillow draws both endpoints, while extraction excludes right and bottom.
            width = min(stroke, (right - left + 1) // 2, (bottom - top + 1) // 2)
            draw.rectangle((left, top, right - 1, bottom - 1), outline=color, width=width)
            question_id, option_id = key
            label = option_id if option_id is not None else question_id
            _label(draw, image.size, font, bounds, label, color, option_id is not None)

        for outline in self._outlines(page_index) if outlines is None else outlines:
            color = _OPTION if outline.key[1] is not None else _QUESTION_COLORS[outline.question_type]
            annotate(outline.key, normalized_to_pixel_bounds(outline.region, image.size), color)
        return image


def _label_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in ("DejaVuSans.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _label(
    draw: ImageDraw.ImageDraw,
    size: tuple[int, int],
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    bounds: PixelBounds,
    text: str,
    color: str,
    option: bool,
) -> None:
    left, top, right, bottom = bounds
    text = " ".join(text.splitlines())
    x0, y0, x1, y1 = draw.textbbox((0, 0), text, font=font)
    width, height = x1 - x0 + 8, y1 - y0 + 6
    # Keep option interiors visible and put question IDs above their outlines.
    x = (left + right - width) // 2 if option else left
    y = bottom + 2 if option else top - height - 2
    if y + height > size[1]:
        y = top - height - 2
    x = max(0, min(x, size[0] - width))
    y = max(0, y)
    draw.rectangle((x, y, x + width - 1, y + height - 1), fill=color)
    ink = "black" if color == _SELECTED else "white"
    draw.text((x + 4 - x0, y + 3 - y0), text, font=font, fill=ink)


def _dashed_rectangle(draw: ImageDraw.ImageDraw, bounds: PixelBounds, stroke: int) -> None:
    left, top, right, bottom = bounds
    dash = 5 * stroke
    for x in range(left, right, dash * 2):
        for y in (top, bottom - stroke):
            draw.rectangle((x, y, min(right, x + dash) - 1, y + stroke - 1), fill=_PROTECTED)
    for y in range(top, bottom, dash * 2):
        for x in (left, right - stroke):
            draw.rectangle((x, y, x + stroke - 1, min(bottom, y + dash) - 1), fill=_PROTECTED)
