"""Exercise opt-in diagnostics on a streamed synthetic questionnaire at 150 DPI."""

import json
from pathlib import Path

import pytest
from PIL import Image

from formflow.config import Template, load_template, save_template
from formflow.document import FiducialRegistrar, PdfRenderer
from formflow.regions.artifacts import RegionArtifactWriter
from formflow.regions.extractor import RegionExtractor
from formflow.regions.preview import RegionPreviewBuilder


OUTPUT = Path(__file__).parents[2] / "results/e2e_synthetic_region_artifacts_150dpi"


@pytest.mark.e2e
def test_streamed_previews_and_clean_crops(
    tmp_path: Path, questionnaire_pdf: Path, two_page_template: Template,
) -> None:
    layout = tmp_path / "layout.yaml"
    save_template(two_page_template, layout)
    original = layout.read_bytes(), questionnaire_pdf.read_bytes()
    template = load_template(layout)
    registrar = FiducialRegistrar(template)
    extractor = RegionExtractor(template)
    builder = RegionPreviewBuilder(template)
    writer = RegionArtifactWriter()

    counts = []
    for page in PdfRenderer().iter_pages(questionnaire_pdf, dpi=150):
        registration = registrar.register(page.image)
        assert registration.succeeded, registration.message
        canonical = registration.registered_page
        assert canonical is not None
        before = canonical.tobytes()
        preview = builder.build(registration, page.page_index)
        extracted = extractor.extract_page(registration, page.page_index)
        assert extracted.succeeded
        paths = writer.write(extracted, OUTPUT, preview=preview, overwrite=True)
        assert canonical.tobytes() == before

        report_path = OUTPUT / f"page_{page.page_index:04d}_extraction_report.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        assert report["page_index"] == page.page_index
        assert report["status"] == "extracted"
        assert set(paths) == {report_path, *(OUTPUT / name for name in report["artifact_files"])}
        with Image.open(OUTPUT / report["preview"]) as saved:
            assert saved.size == canonical.size
            assert saved.tobytes() == preview.tobytes() != before
        for item, question in zip(report["questions"], extracted.questions, strict=True):
            assert item["question_id"] == question.question_id
            for record in (item, *item["options"]):
                bounds = tuple(record["pixel_bounds"])
                with Image.open(OUTPUT / record["image"]) as saved:
                    assert saved.tobytes() == canonical.crop(bounds).tobytes()
                    assert saved.tobytes() != preview.crop(bounds).tobytes()
        counts.append(len(report["artifact_files"]))

    assert counts == [9, 4]
    assert original == (layout.read_bytes(), questionnaire_pdf.read_bytes())
