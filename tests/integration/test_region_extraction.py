"""Exercise YAML, rendering, registration and in-memory extraction together."""

from pathlib import Path

import pytest
from PIL import Image

from formflow.config import Template, load_template, save_template
from formflow.document import FiducialRegistrar, PdfRenderer, RegistrationDiagnosticsBuilder
from formflow.regions.extractor import RegionExtractor
from formflow.regions.models import ExtractionFailureReason


def _center(image: Image.Image) -> tuple[int, int, int]:
    return image.getpixel((image.width // 2, image.height // 2))


def test_two_page_render_register_and_extract_without_output_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, two_page_template: Template, questionnaire_pdf: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    pdf_path, yaml_path = questionnaire_pdf, tmp_path / "layout.yaml"
    save_template(two_page_template, yaml_path)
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


def test_missing_fiducials_block_extraction_before_cropping(two_page_template: Template) -> None:
    template = two_page_template
    failed = FiducialRegistrar(template).register(Image.new("L", (1240, 1754), 255))
    result = RegionExtractor(template).extract_page(failed, page_index=1)
    assert not result.succeeded
    assert result.failure_reason is ExtractionFailureReason.REGISTRATION_FAILED
    assert result.questions == ()
    assert result.message == failed.message
