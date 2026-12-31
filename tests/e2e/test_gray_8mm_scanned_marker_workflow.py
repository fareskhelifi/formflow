"""Exercise scanned gray 8 mm marker PDFs through render, artifact, and decode."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image

from formflow.config import load_template
from formflow.document import ColorMode, ImageArtifactWriter, PdfRenderer


ROOT = Path(__file__).parents[2]
TEMPLATE_PATH = ROOT / "configs/templates/gradimenti_pratica_2024_gray_8mm.yaml"
SCANS_DIR = ROOT / "configs/templates"
SCAN_PDFS = tuple(
    sorted(SCANS_DIR.glob("reference_form_v1_gray_8mm_scanned_*dpi.pdf"))
)
PREFERRED_DPI = 150
pytestmark = pytest.mark.e2e


@pytest.mark.parametrize("pdf_path", SCAN_PDFS, ids=lambda path: path.stem)
def test_scanned_gray_markers_render_and_decode_at_preferred_150_dpi(
    pdf_path: Path,
) -> None:
    """Both scan inputs should preserve all configured fiducials at 150 DPI."""
    template = load_template(TEMPLATE_PATH)
    registration = template.registration
    expected_ids = {marker.id for marker in registration.markers}
    assert registration.method == "aruco"

    source_digest_before = hashlib.sha256(pdf_path.read_bytes()).digest()
    output_dir = ROOT / "results" / f"e2e_{_safe_name(pdf_path.stem)}_markers_150dpi"

    rendered = PdfRenderer().render(
        pdf_path, dpi=PREFERRED_DPI, color_mode=ColorMode.GRAYSCALE
    )
    saved = ImageArtifactWriter().write(rendered, output_dir, overwrite=True)

    assert saved.page_count == 1
    page = saved.pages[0]
    assert page.diagnostics.dpi == PREFERRED_DPI
    assert page.diagnostics.color_mode is ColorMode.GRAYSCALE
    assert page.artifact_path is not None and page.artifact_path.is_file()
    expected_width_px = template.page.width_mm / 25.4 * PREFERRED_DPI
    expected_height_px = template.page.height_mm / 25.4 * PREFERRED_DPI
    assert abs(page.diagnostics.width_px - expected_width_px) / expected_width_px < 0.02
    assert abs(page.diagnostics.height_px - expected_height_px) / expected_height_px < 0.02

    report_path = output_dir / "render_diagnostics.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["source_filename"] == pdf_path.name
    assert report["page_count"] == 1
    assert report["pages"][0]["dpi"] == PREFERRED_DPI
    assert report["pages"][0]["color_mode"] == ColorMode.GRAYSCALE.value

    with Image.open(page.artifact_path) as artifact:
        assert artifact.mode == ColorMode.GRAYSCALE.value
        image = np.asarray(artifact)
    detected_corners, detected_ids, _ = _detector(registration.dictionary).detectMarkers(image)

    assert detected_ids is not None, f"No ArUco markers detected in {pdf_path.name}"
    found_ids = detected_ids.flatten().tolist()
    assert set(found_ids) == expected_ids
    assert len(found_ids) == len(expected_ids)

    # Check that configured IDs still identify their expected page corners.
    expected_corners = {marker.id: marker.corner for marker in registration.markers}
    image_height, image_width = image.shape
    for marker_corners, marker_id in zip(detected_corners, found_ids, strict=True):
        center_x, center_y = marker_corners[0].mean(axis=0)
        expected_corner = expected_corners[marker_id]
        if expected_corner.endswith("left"):
            assert center_x < image_width / 2
        else:
            assert center_x > image_width / 2
        if expected_corner.startswith("top"):
            assert center_y < image_height / 2
        else:
            assert center_y > image_height / 2

    assert hashlib.sha256(pdf_path.read_bytes()).digest() == source_digest_before


def _detector(dictionary_name: str) -> cv2.aruco.ArucoDetector:
    dictionary_id = getattr(cv2.aruco, dictionary_name)
    dictionary = cv2.aruco.getPredefinedDictionary(dictionary_id)
    return cv2.aruco.ArucoDetector(dictionary, cv2.aruco.DetectorParameters())


def _safe_name(value: str) -> str:
    """Return a filesystem-safe name for each deterministic test output folder."""
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
