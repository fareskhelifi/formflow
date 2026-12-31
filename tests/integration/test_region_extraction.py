"""Exercise YAML, rendering, registration and in-memory extraction together."""

from dataclasses import replace
from pathlib import Path

import fitz
import pytest
from PIL import Image

from formflow.config import (
    SelectionMode,
    Template,
    confirm_calibration,
    create_calibration_draft,
    load_template,
    save_template,
)
from formflow.document import FiducialRegistrar, PdfRenderer, RegistrationDiagnosticsBuilder
from formflow.regions.extractor import RegionExtractor
from formflow.regions.geometry import normalized_to_float_bounds
from formflow.regions.models import ExtractionFailureReason


TEMPLATES = Path(__file__).parents[2] / "configs/templates"
PDF_SIZE = (595, 842)


def _two_page_template() -> Template:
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


def _write_pdf(path: Path, template: Template) -> None:
    # Draw independently known color patches inside the configured response areas.
    with fitz.open() as pdf:
        for index in range(2):
            page = pdf.new_page(width=PDF_SIZE[0], height=PDF_SIZE[1])
            for marker in template.registration.markers:
                asset = TEMPLATES / "marker_assets_gray_8mm" / f"aruco_dict_4x4_50_id_{marker.id}.png"
                box = normalized_to_float_bounds(marker.region, PDF_SIZE)
                page.insert_image(fitz.Rect(box), filename=str(asset))
            if index == 0:
                page.draw_rect((119, 181, 134, 202), color=None, fill=(1, 0, 0))
                page.draw_rect((285, 530, 310, 565), color=None, fill=(0, 1, 0))
            else:
                page.draw_rect((101, 269, 116, 290), color=None, fill=(0, 0, 1))
        pdf.save(path)


def _center(image: Image.Image) -> tuple[int, int, int]:
    return image.getpixel((image.width // 2, image.height // 2))


def test_two_page_render_register_and_extract_without_output_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    pdf_path, yaml_path = tmp_path / "input.pdf", tmp_path / "layout.yaml"
    template = _two_page_template()
    _write_pdf(pdf_path, template)
    save_template(template, yaml_path)
    before = {path.name: path.read_bytes() for path in tmp_path.iterdir()}

    template = load_template(yaml_path)
    registrar = FiducialRegistrar(template)
    extractor = RegionExtractor(template)
    results = []
    for rendered in PdfRenderer().render(pdf_path, dpi=150).pages:
        registered = registrar.register(rendered.image)
        assert registered.succeeded, registered.message
        clean = registered.registered_page
        assert clean is not None
        original = clean.tobytes()
        diagnostics = RegistrationDiagnosticsBuilder(template).build(rendered.image, registered)
        with pytest.raises(TypeError, match="RegistrationResult"):
            extractor.extract_page(diagnostics, rendered.page_index)
        result = extractor.extract_page(registered, page_index=rendered.page_index)
        assert result.succeeded, result.message
        assert result.page_index == rendered.page_index
        assert clean.tobytes() == original
        for question in result.questions:
            for crop in (question, *question.options):
                left, top, right, bottom = crop.pixel_bounds
                assert 0 <= left < right <= clean.width
                assert 0 <= top < bottom <= clean.height
                assert crop.image.size == (right - left, bottom - top)
                assert crop.image.tobytes() == clean.crop(crop.pixel_bounds).tobytes()
        results.append(result)

    first, second = results
    assert [q.question_id for q in first.questions] == ["notes", "rating"]
    assert [q.question_id for q in second.questions] == ["delivery"]
    assert _center(first.questions[0].image) == (0, 255, 0)
    assert _center(first.questions[1].options[0].image) == (255, 0, 0)
    assert _center(second.questions[0].options[0].image) == (0, 0, 255)
    assert _center(second.questions[0].options[1].image) == (255, 255, 255)
    assert {path.name: path.read_bytes() for path in tmp_path.iterdir()} == before


def test_missing_fiducials_block_extraction_before_cropping() -> None:
    template = _two_page_template()
    failed = FiducialRegistrar(template).register(Image.new("L", (1240, 1754), 255))
    result = RegionExtractor(template).extract_page(failed, page_index=1)
    assert not result.succeeded
    assert result.failure_reason is ExtractionFailureReason.REGISTRATION_FAILED
    assert result.questions == ()
    assert result.message == failed.message
