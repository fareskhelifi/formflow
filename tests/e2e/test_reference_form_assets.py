"""Check that reference form documents match validated marker configuration."""

from __future__ import annotations

from pathlib import Path
from zipfile import ZipFile
import xml.etree.ElementTree as ET

import fitz
import pytest

from formflow.config import load_template


PROJECT_ROOT = Path(__file__).parents[2]
TEMPLATE_PATH = PROJECT_ROOT / "configs" / "templates" / "reference_form.yaml"
DOCX_PATH = PROJECT_ROOT / "configs" / "templates" / "reference_form_v1.docx"
PDF_PATH = PROJECT_ROOT / "configs" / "templates" / "reference_form_v1.pdf"
MARKER_DIR = PROJECT_ROOT / "configs" / "templates" / "marker_assets"
pytestmark = pytest.mark.e2e

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}
CELL_FOR_CORNER = {
    "top_left": (2, 2),
    "top_right": (2, 6),
    "bottom_right": (6, 6),
    "bottom_left": (6, 2),
}


def test_reference_docx_and_pdf_match_registration_template() -> None:
    template = load_template(TEMPLATE_PATH)
    assert template.questions == ()
    _check_docx_layout(template)
    _check_pdf_layout(template)


def _check_docx_layout(template) -> None:
    with ZipFile(DOCX_PATH) as package:
        document_xml = ET.fromstring(package.read("word/document.xml"))
        relationships_xml = ET.fromstring(package.read("word/_rels/document.xml.rels"))
        relationships = {
            relationship.get("Id"): relationship.get("Target")
            for relationship in relationships_xml
        }

        page_size = document_xml.find(".//w:sectPr/w:pgSz", NS)
        assert page_size is not None
        assert int(page_size.get(f"{{{NS['w']}}}w")) == round(template.page.width_mm * 1440 / 25.4)
        assert int(page_size.get(f"{{{NS['w']}}}h")) == round(template.page.height_mm * 1440 / 25.4)

        table = document_xml.find(".//w:tbl", NS)
        assert table is not None
        rows = table.findall("w:tr", NS)
        assert len(rows) == 8
        for marker in template.registration.markers:
            row_index, column_index = CELL_FOR_CORNER[marker.corner]
            cells = rows[row_index].findall("w:tc", NS)
            description = cells[column_index].find(".//wp:docPr", NS)
            assert description is not None
            assert description.get("descr") == (
                f"ArUco {template.registration.dictionary} marker {marker.id} at {marker.corner}"
            )

            inline = cells[column_index].find(".//wp:inline", NS)
            assert inline is not None
            extent = inline.find("wp:extent", NS)
            assert extent is not None
            expected_emu = round(template.registration.marker_size_mm * 36_000)
            assert int(extent.get("cx")) == expected_emu
            assert int(extent.get("cy")) == expected_emu

            blip = inline.find(".//a:blip", NS)
            assert blip is not None
            relationship_id = blip.get(f"{{{NS['r']}}}embed")
            target = relationships[relationship_id]
            asset_path = MARKER_DIR / _marker_asset_name(template.registration.dictionary, marker.id)
            assert package.read(f"word/{target}") == asset_path.read_bytes()


def _check_pdf_layout(template) -> None:
    with fitz.open(PDF_PATH) as document:
        assert document.page_count == 1
        page = document[0]
        assert abs(page.rect.width * 25.4 / 72 - template.page.width_mm) < 0.1
        assert abs(page.rect.height * 25.4 / 72 - template.page.height_mm) < 0.1
        images = page.get_image_info(xrefs=True)
        assert len(images) == 4

        expected_positions = []
        for marker in template.registration.markers:
            expected_positions.append(
                (
                    marker.region.x * template.page.width_mm,
                    marker.region.y * template.page.height_mm,
                    template.registration.marker_size_mm,
                    template.registration.marker_size_mm,
                )
            )
        actual_positions = [
            (
                image["bbox"][0] * 25.4 / 72,
                image["bbox"][1] * 25.4 / 72,
                (image["bbox"][2] - image["bbox"][0]) * 25.4 / 72,
                (image["bbox"][3] - image["bbox"][1]) * 25.4 / 72,
            )
            for image in images
        ]
        for expected in expected_positions:
            assert any(all(abs(actual[index] - expected[index]) < 0.5 for index in range(4)) for actual in actual_positions)
            actual_positions = [
                actual for actual in actual_positions
                if not all(abs(actual[index] - expected[index]) < 0.5 for index in range(4))
            ]
        assert actual_positions == []


def _marker_asset_name(dictionary: str, marker_id: int) -> str:
    return f"aruco_{dictionary.lower()}_id_{marker_id:02d}.png"
