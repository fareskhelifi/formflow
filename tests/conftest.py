"""Shared deterministic fixtures for document processing tests."""

from pathlib import Path

import fitz
import pytest


@pytest.fixture
def sample_pdf(tmp_path: Path) -> Path:
    """Create a tiny, two-page PDF with visible page-specific content."""
    pdf_path = tmp_path / "sample.pdf"
    document = fitz.open()
    for page_number in range(2):
        page = document.new_page(width=144, height=72)
        page.draw_rect(fitz.Rect(8, 8, 40, 40), color=(0, 0, 0), width=1)
        page.insert_text((52, 28), f"PAGE {page_number + 1}", fontsize=12)
    document.save(pdf_path)
    document.close()
    
    return pdf_path
