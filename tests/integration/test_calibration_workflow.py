"""Headless calibration using a real PDF renderer, registrar and YAML storage."""

from dataclasses import replace

import pytest

from formflow.calibration.session import CalibrationSession
from formflow.calibration.viewport import ViewportTransform
from formflow.config import (
    CalibrationStatus,
    QuestionType,
    SelectionMode,
    TemplateConflictError,
    load_template,
    save_template,
    validate_extraction_readiness,
)
from formflow.document import FiducialRegistrar, PdfRenderer
from formflow.regions.extractor import RegionExtractor
from formflow.regions.geometry import normalized_to_pixel_bounds


def test_draw_review_save_reopen_and_extract(tmp_path, two_page_template, questionnaire_pdf) -> None:
    source = tmp_path / "markers.yaml"
    output = tmp_path / "reviewed.yaml"
    markers = replace(two_page_template, schema_version="1.1", calibration=None, questions=())
    save_template(markers, source)
    original = source.read_bytes(), questionnaire_pdf.read_bytes()
    session = CalibrationSession.open(questionnaire_pdf, source, dpi=150)
    assert session.page_count == 2 and session.size == (1240, 1754)
    session.put_question("comments", QuestionType.HANDWRITTEN, 0)
    session.set_bounds(("comments", None), (147, 966, 1091, 1315))
    session.review_page(0)
    session.put_question("format", QuestionType.MULTIPLE_CHOICE, 1, selection=SelectionMode.SINGLE)
    view = ViewportTransform(session.size, (620, 877), offset=(10, 0), scroll=(0, 200))
    session.set_bounds(("format", None), view.selection((530, 168), (105, 65)))
    for option, y in [("A", 81), ("B", 116)]:
        session.put_option("format", option)
        session.set_bounds(("format", option), view.selection((116, y), (131, y + 20)))
    clean = session.crop(("format", "A"))
    assert clean.size == (30, 40)
    assert clean.getpixel((15, 20)) == (0, 0, 255)
    session.preview(1, ("format", "A"))
    session.review_page(1)
    session.confirm()
    with pytest.raises(ValueError, match="preserve"):
        session.save(source, overwrite=True)
    session.save(output)
    assert not session.dirty and session.confirmed
    restored = load_template(output)
    validate_extraction_readiness(restored)
    assert restored.calibration.source_rendering_dpi == 150
    assert normalized_to_pixel_bounds(restored.questions[0].region, session.size) == (147, 966, 1091, 1315)
    assert normalized_to_pixel_bounds(restored.questions[1].region, session.size) == (190, 530, 1040, 736)
    rendered = PdfRenderer().render(questionnaire_pdf, dpi=150)
    registered = FiducialRegistrar(restored).register(rendered.pages[1].image)
    result = RegionExtractor(restored).extract_page(registered, 1)
    option = result.questions[0].options[0]
    assert option.pixel_bounds == (212, 562, 242, 602)
    assert option.image.tobytes() == clean.tobytes()

    reopened = CalibrationSession.open(questionnaire_pdf, output)
    assert not reopened.confirmed and not reopened.reviewed_pages
    assert reopened.questions == session.questions
    reopened.set_bounds(("format", "A"), (211, 562, 242, 602))
    with pytest.raises(FileExistsError):
        reopened.save(output)
    reopened.save(output, overwrite=True)
    assert load_template(output).calibration.status is CalibrationStatus.DRAFT
    assert original == (source.read_bytes(), questionnaire_pdf.read_bytes())


def test_reopen_preserves_scale_settings_and_detects_external_edit(
    tmp_path, two_page_template, questionnaire_pdf,
) -> None:
    path = tmp_path / "existing.yaml"
    save_template(two_page_template, path)
    session = CalibrationSession.open(questionnaire_pdf, path)
    session.put_question("quality", QuestionType.SCALE, 0, previous_id="rating")
    question = session.validate().questions[-1]
    assert question.recognition == two_page_template.questions[-1].recognition
    assert question.options == two_page_template.questions[-1].options
    newer = path.read_bytes() + b"# edited by another user\n"
    path.write_bytes(newer)
    with pytest.raises(TemplateConflictError):
        session.save(path, overwrite=True)
    assert path.read_bytes() == newer
    assert session.dirty
