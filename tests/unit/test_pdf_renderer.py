"""Unit tests for PDF input validation and grayscale output."""

from contextlib import closing
from pathlib import Path
from weakref import ref

import fitz
import pytest

from formflow.document import ColorMode, PdfRenderError, PdfRenderer


def test_invalid_pdf_fails_with_actionable_error(tmp_path: Path) -> None:
    invalid_pdf = tmp_path / "invalid.pdf"
    invalid_pdf.write_text("this is not a PDF", encoding="utf-8")

    with pytest.raises(PdfRenderError, match="Cannot open PDF"):
        PdfRenderer().render(invalid_pdf, dpi=72)


def test_missing_pdf_reports_file_error(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        PdfRenderer().render(tmp_path / "missing.pdf")


def test_grayscale_render_returns_single_channel_images(sample_pdf: Path) -> None:
    rendered = PdfRenderer().render(sample_pdf, dpi=72, color_mode=ColorMode.GRAYSCALE)

    assert len(rendered.pages) == 2
    assert all(page.image.mode == "L" for page in rendered.pages)
    assert all(page.diagnostics.color_mode is ColorMode.GRAYSCALE for page in rendered.pages)


@pytest.mark.parametrize("mode", [ColorMode.RGB, ColorMode.GRAYSCALE])
def test_stream_matches_collected_pages_and_diagnostics(sample_pdf: Path, mode: ColorMode) -> None:
    renderer = PdfRenderer()
    collected = renderer.render(sample_pdf, dpi=144, color_mode=mode)
    streamed = renderer.iter_pages(sample_pdf, dpi=144, color_mode=mode)
    for expected, actual in zip(collected.pages, streamed, strict=True):
        assert actual.page_index == expected.page_index
        assert actual.image.size == expected.image.size
        assert actual.image.mode == expected.image.mode
        assert actual.image.tobytes() == expected.image.tobytes()
        assert actual.diagnostics == expected.diagnostics
        assert actual.artifact_path is None


def test_stream_is_lazy_releases_images_and_closes_on_exhaustion(sample_pdf: Path, monkeypatch) -> None:
    renderer = PdfRenderer()
    opened = []
    rendered = []
    open_pdf = fitz.open
    render_page = renderer._render_page

    def track_open(path):
        document = open_pdf(path)
        opened.append(document)
        return document

    def track_render(page, index, options, path):
        rendered.append(index)
        return render_page(page, index, options, path)

    monkeypatch.setattr(fitz, "open", track_open)
    monkeypatch.setattr(renderer, "_render_page", track_render)
    pages = renderer.iter_pages(sample_pdf, dpi=72)
    assert not opened and not rendered
    first = next(pages)
    assert len(opened) == 1 and not opened[0].is_closed
    assert rendered == [0]
    previous = ref(first.image)
    del first
    second = next(pages)
    assert previous() is None
    assert rendered == [0, 1]
    with pytest.raises(StopIteration):
        next(pages)
    assert opened[0].is_closed
    assert second.image.getpixel((0, 0)) == (255, 255, 255)


def test_closing_early_releases_pdf_and_preserves_returned_image(sample_pdf: Path, monkeypatch) -> None:
    document = fitz.open(sample_pdf)
    monkeypatch.setattr(fitz, "open", lambda path: document)
    with closing(PdfRenderer().iter_pages(sample_pdf, dpi=72)) as pages:
        page = next(pages)
        assert page.page_index == 0
    assert document.is_closed
    assert page.image.getpixel((0, 0)) == (255, 255, 255)


def test_error_mid_stream_closes_document(sample_pdf: Path, monkeypatch) -> None:
    document = fitz.open(sample_pdf)
    monkeypatch.setattr(fitz, "open", lambda path: document)
    pages = PdfRenderer().iter_pages(sample_pdf, dpi=72)
    assert next(pages).page_index == 0

    def fail_render(*args, **kwargs):
        raise RuntimeError("unreadable raster")

    monkeypatch.setattr(fitz.Page, "get_pixmap", fail_render)
    with pytest.raises(PdfRenderError, match="page 1.*unreadable raster"):
        next(pages)
    assert document.is_closed


def test_iterator_validates_on_first_request(sample_pdf: Path) -> None:
    renderer = PdfRenderer()
    with pytest.raises(ValueError, match="dpi"):
        next(renderer.iter_pages(sample_pdf, dpi=0))
    with pytest.raises(FileNotFoundError):
        next(renderer.iter_pages(sample_pdf.with_name("absent.pdf")))
