"""Render PDF pages to images at a controlled resolution."""

from collections.abc import Generator
from pathlib import Path

import fitz
from PIL import Image

from formflow.document.diagnostics import ImageDiagnostics
from formflow.document.models import (
    ColorMode,
    RenderOptions,
    RenderedDocument,
    RenderedPage,
)


class PdfRenderError(RuntimeError):
    """Raised when a source cannot be rendered as a PDF document."""


class PdfRenderer:
    """Render a PDF one page at a time or collect all pages with diagnostics."""

    def __init__(self, diagnostics: ImageDiagnostics | None = None) -> None:
        self._diagnostics = diagnostics or ImageDiagnostics()

    def render(
        self,
        pdf_path: str | Path,
        *,
        dpi: int = 300,
        color_mode: ColorMode = ColorMode.RGB,
    ) -> RenderedDocument:
        """Render a PDF without modifying the source file.

        Args:
            pdf_path: Path to the input PDF.
            dpi: Positive rendering resolution in dots per inch.
            color_mode: RGB or single-channel grayscale output.

        Raises:
            ValueError: If rendering options are invalid.
            OSError: If the input file cannot be opened.
            PdfRenderError: If the file is invalid, encrypted, or has no pages.
        """
        pages = tuple(self.iter_pages(pdf_path, dpi=dpi, color_mode=color_mode))
        return RenderedDocument(source_path=Path(pdf_path), page_count=len(pages), pages=pages)

    def iter_pages(
        self,
        pdf_path: str | Path,
        *,
        dpi: int = 300,
        color_mode: ColorMode = ColorMode.RGB,
    ) -> Generator[RenderedPage, None, None]:
        """Yield independent pages on demand. Close the generator if stopping early.

        Validation and opening happen on first iteration. The PDF closes when
        iteration completes, rendering raises, or the generator is closed.
        """
        options = RenderOptions(dpi=dpi, color_mode=color_mode)
        source_path = Path(pdf_path)
        if not source_path.exists():
            raise FileNotFoundError(source_path)
        if not source_path.is_file():
            raise IsADirectoryError(source_path)
        try:
            pdf_document = fitz.open(source_path)
        except RuntimeError as error:
            raise PdfRenderError(f"Cannot open PDF {source_path}: {error}") from error

        with pdf_document:
            if not pdf_document.is_pdf:
                raise PdfRenderError(f"Input is not a PDF document: {source_path}")
            if pdf_document.is_encrypted:
                raise PdfRenderError(f"Encrypted PDFs are not supported: {source_path}")
            page_count = pdf_document.page_count
            if page_count == 0:
                raise PdfRenderError(f"PDF contains no pages: {source_path}")

            for page_index in range(page_count):
                yield self._render_page(pdf_document.load_page(page_index), page_index, options, source_path)

    def _render_page(
        self,
        pdf_page: fitz.Page,
        page_index: int,
        options: RenderOptions,
        source_path: Path,
    ) -> RenderedPage:
        colorspace = fitz.csGRAY if options.color_mode is ColorMode.GRAYSCALE else fitz.csRGB
        try:
            pixmap = pdf_page.get_pixmap(dpi=options.dpi, colorspace=colorspace, alpha=False)
        except RuntimeError as error:
            raise PdfRenderError(f"Failed to render page {page_index} from {source_path}: {error}") from error

        image = Image.frombytes(
            options.color_mode.value,
            (pixmap.width, pixmap.height),
            pixmap.samples,
            "raw",
            options.color_mode.value,
            pixmap.stride,
        )
        diagnostics = self._diagnostics.inspect(image, page_index, options.dpi)
        return RenderedPage(page_index=page_index, image=image, diagnostics=diagnostics)
