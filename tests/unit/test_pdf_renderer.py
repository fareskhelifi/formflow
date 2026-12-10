"""Unit tests for PDF input validation and grayscale output."""

from pathlib import Path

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
