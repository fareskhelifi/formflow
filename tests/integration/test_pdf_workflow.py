"""Integration tests for rendering, diagnostics, and evidence persistence."""

import json
import fitz
from pathlib import Path

from PIL import Image, ImageChops

from formflow.document import ImageArtifactWriter, PdfRenderer


def test_render_save_and_repeat_is_deterministic(sample_pdf: Path, tmp_path: Path) -> None:
    original_bytes = sample_pdf.read_bytes()
    renderer = PdfRenderer()

    first = renderer.render(sample_pdf, dpi=144)
    saved = ImageArtifactWriter().write(first, tmp_path / "rendered")
    repeated = renderer.render(sample_pdf, dpi=144)

    assert saved.page_count == 2
    assert [page.page_index for page in saved.pages] == [0, 1]
    assert all(page.image.size == (288, 144) for page in saved.pages)
    assert all(page.diagnostics.dpi == 144 for page in saved.pages)
    assert all(page.diagnostics.color_mode.value == "RGB" for page in saved.pages)
    assert all(page.diagnostics.dynamic_range > 0 for page in saved.pages)
    assert [page.image.size for page in repeated.pages] == [page.image.size for page in saved.pages]
    assert all(
        ImageChops.difference(left.image, right.image).getbbox() is None
        for left, right in zip(saved.pages, repeated.pages, strict=True)
    )
    assert sample_pdf.read_bytes() == original_bytes

    for page in saved.pages:
        assert page.artifact_path is not None
        assert page.artifact_path.is_file()
        with Image.open(page.artifact_path) as saved_image:
            assert saved_image.size == page.image.size
            assert saved_image.mode == page.image.mode

    report_path = tmp_path / "rendered" / "render_diagnostics.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["source_filename"] == sample_pdf.name
    assert report["page_count"] == 2
    assert [page["page_index"] for page in report["pages"]] == [0, 1]


def test_artifact_writer_refuses_to_overwrite_previous_run(sample_pdf: Path, tmp_path: Path) -> None:
    document = PdfRenderer().render(sample_pdf, dpi=72)
    output_dir = tmp_path / "artifacts"
    writer = ImageArtifactWriter()
    writer.write(document, output_dir)
    original_report = (output_dir / "render_diagnostics.json").read_bytes()

    try:
        writer.write(document, output_dir, overwrite=False)
    except FileExistsError as error:
        assert "Refusing to overwrite" in str(error)
    else:
        raise AssertionError("Existing artifacts should not be overwritten")

    assert (output_dir / "render_diagnostics.json").read_bytes() == original_report


def test_artifact_writer_can_replace_only_its_previous_outputs(sample_pdf: Path, tmp_path: Path) -> None:

    renderer = PdfRenderer()
    writer = ImageArtifactWriter()
    output_dir = tmp_path / "artifacts"
    writer.write(renderer.render(sample_pdf, dpi=72), output_dir)

    one_page_pdf = tmp_path / "one_page.pdf"
    one_page_document = fitz.open()
    one_page = one_page_document.new_page(width=144, height=72)
    one_page.insert_text((20, 30), "Replacement")
    one_page_document.save(one_page_pdf)
    one_page_document.close()

    replacement = renderer.render(one_page_pdf, dpi=144)
    saved = writer.write(replacement, output_dir, overwrite=True)

    assert saved.page_count == 1
    assert saved.pages[0].image.size == (288, 144)
    assert (output_dir / "page_0000.png").is_file()
    assert not (output_dir / "page_0001.png").exists()
    report = json.loads((output_dir / "render_diagnostics.json").read_text(encoding="utf-8"))
    assert report["source_filename"] == "one_page.pdf"
    assert report["pages"][0]["dpi"] == 144
