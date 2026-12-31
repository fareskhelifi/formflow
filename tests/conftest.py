"""Shared deterministic fixtures for document processing tests."""

from dataclasses import replace
from pathlib import Path

import fitz
import pytest

from formflow.config import SelectionMode, Template, confirm_calibration, create_calibration_draft, load_template
from formflow.regions.geometry import normalized_to_float_bounds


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


TEMPLATES = Path(__file__).parents[1] / "configs/templates"
PDF_SIZE = (595, 842)


@pytest.fixture
def two_page_template() -> Template:
    reference = load_template(TEMPLATES / "gradimenti_pratica_2024_gray_8mm.yaml")
    scale, choice, notes = load_template(TEMPLATES / "example_feedback.yaml").questions
    draft = create_calibration_draft(reference, source_rendering_dpi=150)
    draft = replace(
        draft, id="synthetic_two_page",
        page=replace(draft.page, page_count=2, canonical_width_px=1240, canonical_height_px=1754),
        questions=(
            replace(notes, id="notes"),
            replace(choice, id="delivery", selection=SelectionMode.SINGLE, page=1),
            replace(scale, id="rating"),
        ),
    )
    return confirm_calibration(draft, reviewed_pages=[0, 1])


@pytest.fixture
def questionnaire_pdf(tmp_path: Path, two_page_template: Template) -> Path:
    """A synthetic form with two registered layouts and known color patches."""
    path = tmp_path / "input.pdf"
    template = two_page_template
    # Draw independently known color patches inside the configured response areas.
    with fitz.open() as pdf:
        for index in range(2):
            page = pdf.new_page(width=PDF_SIZE[0], height=PDF_SIZE[1])
            for marker in template.registration.markers:
                asset = TEMPLATES / "marker_assets_gray_8mm" / f"aruco_dict_4x4_50_id_{marker.id}.png"
                box = normalized_to_float_bounds(marker.region, PDF_SIZE)
                page.insert_image(fitz.Rect(box), filename=str(asset))
            page.insert_text((72, 96), "TRAINING FEEDBACK", fontsize=18, fontname="hebo")
            page.insert_text((72, 114), f"Synthetic test form    /    Page {index + 1} of 2", fontsize=10)
            if index == 0:
                page.insert_text((89, 143), "How useful was the course?", fontsize=12)
                page.insert_text((72, 435), "What would you change?", fontsize=12)
                for i in range(6):
                    x = 119 + 59.5 * i
                    page.draw_rect((x, 181, x + 15, 202), width=0.6)
                for y in range(480, 630, 24):
                    page.draw_line((80, y), (516, y), color=(0.8, 0.8, 0.8), width=0.5)
                page.draw_rect((119, 181, 134, 202), color=None, fill=(1, 0, 0))
                page.draw_rect((285, 530, 310, 565), color=None, fill=(0, 1, 0))
            else:
                page.insert_text((89, 227), "Which format do you prefer?", fontsize=12)
                for y, label in [(269, "In person"), (303, "Online")]:
                    page.draw_rect((101, y, 116, y + 21), width=0.6)
                    page.insert_text((132, y + 14), label, fontsize=11)
                page.draw_rect((101, 269, 116, 290), color=None, fill=(0, 0, 1))
        pdf.save(path)
    return path
