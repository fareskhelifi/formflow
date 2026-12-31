"""End-to-end rendering test for real questionnaire PDFs in configs/templates."""

import hashlib
import json
import re
from pathlib import Path

import pytest
from PIL import Image

from formflow.document import ImageArtifactWriter, PdfRenderer


PROJECT_ROOT = Path(__file__).parents[2]
TEMPLATE_PDFS = tuple((path, 150) for path in sorted((PROJECT_ROOT / "configs" / "templates").glob("*.pdf")))
SCANNED_PDFS = tuple((path, 300) for path in sorted((PROJECT_ROOT / "tests" / "fixtures" / "scans").glob("*.pdf")))
SAMPLE_PDFS = TEMPLATE_PDFS + SCANNED_PDFS
pytestmark = pytest.mark.e2e


@pytest.mark.parametrize(
    "pdf_path,dpi",
    SAMPLE_PDFS,
    ids=[f"{path.stem}_{dpi}dpi" for path, dpi in SAMPLE_PDFS],
)
def test_real_template_pdf_renders_pages_and_diagnostics(pdf_path: Path, dpi: int) -> None:
    source_digest_before = hashlib.sha256(pdf_path.read_bytes()).digest()
    output_dir = PROJECT_ROOT / "results" / f"e2e_{_safe_name(pdf_path.stem)}_pdf_render_{dpi}dpi"

    rendered = PdfRenderer().render(pdf_path, dpi=dpi)
    saved = ImageArtifactWriter().write(rendered, output_dir, overwrite=True)
    print(f"Saved {saved.page_count} pages to {output_dir}")
    assert saved.page_count > 0
    assert len(saved.pages) == saved.page_count
    assert all(page.diagnostics.width_px > 0 and page.diagnostics.height_px > 0 for page in saved.pages)
    assert all(page.diagnostics.dpi == dpi for page in saved.pages)

    report_path = output_dir / "render_diagnostics.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["source_filename"] == pdf_path.name
    assert report["page_count"] == saved.page_count
    assert len(report["pages"]) == saved.page_count
    assert len(report["artifact_files"]) == saved.page_count

    for page in saved.pages:
        assert page.artifact_path is not None and page.artifact_path.is_file()
        with Image.open(page.artifact_path) as image:
            assert image.size == (page.diagnostics.width_px, page.diagnostics.height_px)
            assert image.mode == page.diagnostics.color_mode.value

    assert hashlib.sha256(pdf_path.read_bytes()).digest() == source_digest_before


def _safe_name(value: str) -> str:
    """Convert a source filename into a descriptive filesystem-safe test name."""
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
