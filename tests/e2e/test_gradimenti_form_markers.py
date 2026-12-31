"""Verify the marked practice form retains its content and configured markers."""

from __future__ import annotations

from pathlib import Path
from zipfile import ZipFile
import xml.etree.ElementTree as ET

import fitz
import pytest

from formflow.config import load_template


PROJECT_ROOT = Path(__file__).parents[2]
TEMPLATE = PROJECT_ROOT / "configs/templates/gradimenti_pratica_2024_markers.yaml"
SOURCE = PROJECT_ROOT / "configs/templates/Gradimenti_pratica_2024_MODIFICATO.docx"
MARKED_DOCX = PROJECT_ROOT / "configs/templates/Gradimenti_pratica_2024_marked.docx"
MARKED_PDF = PROJECT_ROOT / "configs/templates/Gradimenti_pratica_2024_marked.pdf"
pytestmark = pytest.mark.e2e

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
}


def test_gradimenti_marked_files_match_validated_template() -> None:
    template = load_template(TEMPLATE)
    assert template.questions == ()  # Marker and page registration fixture only.
    assert template.registration.dictionary == "DICT_4X4_50"
    assert template.registration.marker_size_mm == 10
    assert template.registration.edge_margin_mm == 8
    assert template.registration.quiet_zone_mm == 2

    with ZipFile(SOURCE) as source, ZipFile(MARKED_DOCX) as marked:
        source_text = _main_document_text(source.read("word/document.xml"))
        marked_text = _main_document_text(marked.read("word/document.xml"))
        assert marked_text == source_text

        found = {}
        for part in ("word/header1.xml", "word/footer1.xml"):
            xml = ET.fromstring(marked.read(part))
            for anchor in xml.findall(".//wp:anchor", NS):
                description = anchor.find("wp:docPr", NS).get("descr")
                marker = next((item for item in template.registration.markers if f"marker {item.id} " in description), None)
                assert marker is not None
                x_position = anchor.find("wp:positionH/wp:posOffset", NS)
                y_position = anchor.find("wp:positionV/wp:posOffset", NS)
                extent = anchor.find("wp:extent", NS)
                assert x_position is not None and y_position is not None and extent is not None
                assert int(x_position.text) == round(marker.region.x * template.page.width_mm * 36_000)
                assert int(y_position.text) == round(marker.region.y * template.page.height_mm * 36_000)
                assert int(extent.get("cx")) == round(template.registration.marker_size_mm * 36_000)
                assert int(extent.get("cy")) == round(template.registration.marker_size_mm * 36_000)
                found[marker.id] = marker.corner
        assert found == {marker.id: marker.corner for marker in template.registration.markers}

    with fitz.open(MARKED_PDF) as pdf:
        assert pdf.page_count == 1
        page = pdf[0]
        assert abs(page.rect.width * 25.4 / 72 - template.page.width_mm) < 0.2
        assert abs(page.rect.height * 25.4 / 72 - template.page.height_mm) < 0.2
        assert "Questionario di gradimento" in page.get_text()
        assert "Quali altri corsi relativi alla salute" in page.get_text()


def _main_document_text(xml_data: bytes) -> str:
    root = ET.fromstring(xml_data)
    body = root.find("w:body", NS)
    assert body is not None
    return "".join(node.text or "" for node in body.findall(".//w:t", NS))
