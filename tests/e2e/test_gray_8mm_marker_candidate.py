"""Check the smaller gray marker comparison fixture at print resolution."""

from __future__ import annotations

from pathlib import Path
from zipfile import ZipFile
import xml.etree.ElementTree as ET

import cv2
import fitz
import numpy as np
import pytest

from formflow.config import load_template


ROOT = Path(__file__).parents[2]
TEMPLATE = ROOT / "configs/templates/gradimenti_pratica_2024_gray_8mm.yaml"
REFERENCE_PDF = ROOT / "configs/templates/reference_form_v1_gray_8mm.pdf"
MARKER_DIR = ROOT / "configs/templates/marker_assets_gray_8mm"
PRACTICE_SOURCE = ROOT / "configs/templates/Gradimenti_pratica_2024_MODIFICATO.docx"
PRACTICE_DOCX = ROOT / "configs/templates/Gradimenti_pratica_2024_marked_gray_8mm.docx"
pytestmark = pytest.mark.e2e
NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
}


def test_printed_marker_bounds_match_configured_regions_in_millimeters() -> None:
    template = load_template(TEMPLATE)
    expected = {
        "top_left": (8, 8, 16, 16),
        "top_right": (194, 8, 202, 16),
        "bottom_right": (194, 281, 202, 289),
        "bottom_left": (8, 281, 16, 289),
    }
    with fitz.open(REFERENCE_PDF) as pdf:
        boxes = [
            tuple(point * 25.4 / 72 for point in info["bbox"])
            for info in pdf[0].get_image_info()
        ]
    assert len(boxes) == 4
    width, height = template.page.width_mm, template.page.height_mm
    for marker in template.registration.markers:
        region = marker.region
        bounds = (
            region.x * width, region.y * height,
            (region.x + region.width) * width, (region.y + region.height) * height,
        )
        assert bounds == pytest.approx(expected[marker.corner])
        assert any(box == pytest.approx(bounds, abs=0.01) for box in boxes)


def test_gray_8mm_candidate_decodes_all_configured_ids_at_300_dpi() -> None:
    template = load_template(TEMPLATE)
    registration = template.registration
    assert registration.dictionary == "DICT_4X4_50"
    assert registration.marker_size_mm == 8
    assert registration.edge_margin_mm == 8
    assert registration.quiet_zone_mm == 2
    assert {marker.id for marker in registration.markers} == {10, 11, 12, 13}

    for marker in registration.markers:
        asset = MARKER_DIR / f"aruco_{registration.dictionary.lower()}_id_{marker.id:02d}.png"
        image = cv2.imread(str(asset), cv2.IMREAD_GRAYSCALE)
        assert image is not None
        assert 96 in np.unique(image)
        assert 0 not in np.unique(image)

    with fitz.open(REFERENCE_PDF) as pdf:
        assert pdf.page_count == 1
        pixmap = pdf[0].get_pixmap(dpi=300, alpha=False)
        image = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
            pixmap.height, pixmap.width, pixmap.n
        )
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    detector = cv2.aruco.ArucoDetector(dictionary, cv2.aruco.DetectorParameters())
    _, ids, _ = detector.detectMarkers(gray)

    assert ids is not None
    assert set(ids.flatten().tolist()) == {10, 11, 12, 13}


def test_gray_8mm_practice_docx_preserves_content_and_corner_geometry() -> None:
    template = load_template(TEMPLATE)
    with ZipFile(PRACTICE_SOURCE) as source, ZipFile(PRACTICE_DOCX) as marked:
        source_text = _main_document_text(source.read("word/document.xml"))
        assert _main_document_text(marked.read("word/document.xml")) == source_text

        anchors = []
        for part in ("word/header1.xml", "word/footer1.xml"):
            xml = ET.fromstring(marked.read(part))
            anchors.extend(xml.findall(".//wp:anchor", NS))
        assert len(anchors) == 4
        for marker in template.registration.markers:
            anchor = next(
                item for item in anchors
                if f"marker {marker.id} at {marker.corner}" in item.find("wp:docPr", NS).get("descr")
            )
            assert int(anchor.find("wp:positionH/wp:posOffset", NS).text) == round(
                marker.region.x * template.page.width_mm * 36_000
            )
            assert int(anchor.find("wp:positionV/wp:posOffset", NS).text) == round(
                marker.region.y * template.page.height_mm * 36_000
            )
            expected_size = round(template.registration.marker_size_mm * 36_000)
            extent = anchor.find("wp:extent", NS)
            assert int(extent.get("cx")) == expected_size
            assert int(extent.get("cy")) == expected_size


def _main_document_text(xml_data: bytes) -> str:
    root = ET.fromstring(xml_data)
    body = root.find("w:body", NS)
    assert body is not None
    return "".join(node.text or "" for node in body.findall(".//w:t", NS))
