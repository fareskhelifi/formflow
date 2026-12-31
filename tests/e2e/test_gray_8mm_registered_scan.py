"""End-to-end registration workflow for the supplied 150 DPI scanned reference."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from formflow.config import load_template
from formflow.document import (
    ColorMode,
    FiducialRegistrar,
    ImageArtifactWriter,
    PdfRenderer,
    RegistrationArtifactWriter,
    RegistrationDiagnosticsBuilder,
    RegistrationStatus,
)


ROOT = Path(__file__).parents[2]
TEMPLATE_PATH = ROOT / "configs/templates/gradimenti_pratica_2024_gray_8mm.yaml"
SCAN_PDF = ROOT / "configs/templates/reference_form_v1_gray_8mm_scanned_150dpi.pdf"
OUTPUT_DIR = ROOT / "results/e2e_gray_8mm_fiducial_alignment_150dpi"
pytestmark = pytest.mark.e2e


def test_150dpi_scanned_reference_aligns_and_writes_review_artifacts() -> None:
    template = load_template(TEMPLATE_PATH)
    expected_ids = {marker.id for marker in template.registration.markers}
    source_digest_before = hashlib.sha256(SCAN_PDF.read_bytes()).digest()

    rendered = PdfRenderer().render(SCAN_PDF, dpi=150, color_mode=ColorMode.GRAYSCALE)
    saved_render = ImageArtifactWriter().write(rendered, OUTPUT_DIR, overwrite=True)
    result = FiducialRegistrar(template).register(saved_render.pages[0].image)
    diagnostics = RegistrationDiagnosticsBuilder(template).build(
        saved_render.pages[0].image, result
    )
    registration_files = RegistrationArtifactWriter().write(
        result, diagnostics, OUTPUT_DIR, overwrite=True
    )

    assert result.status is RegistrationStatus.REGISTERED
    assert set(result.detected_marker_ids) == expected_ids
    assert len(result.detected_marker_ids) == len(expected_ids)
    assert result.max_reprojection_error_px is not None
    assert result.max_reprojection_error_px <= template.registration.max_reprojection_error_px
    assert result.registered_page is not None
    assert result.registered_page.size == (
        template.page.canonical_width_px,
        template.page.canonical_height_px,
    )
    assert diagnostics.source_overlay is not None
    assert diagnostics.canonical_overlay is not None
    assert diagnostics.comparison_image is not None

    report_path = OUTPUT_DIR / "registration_report.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["status"] == RegistrationStatus.REGISTERED.value
    assert set(report["detected_marker_ids"]) == expected_ids
    assert report["max_reprojection_error_px"] <= template.registration.max_reprojection_error_px
    assert {path.name for path in registration_files} == {
        "source_overlay.png",
        "canonical_overlay.png",
        "alignment_comparison.png",
        "canonical_page.png",
        "registration_report.json",
    }
    for filename in report["artifact_files"]:
        assert (OUTPUT_DIR / filename).is_file()
    assert (OUTPUT_DIR / "page_0000.png").is_file()
    assert (OUTPUT_DIR / "render_diagnostics.json").is_file()
    assert hashlib.sha256(SCAN_PDF.read_bytes()).digest() == source_digest_before
