"""Create a marked copy of a one-page DOCX using a validated marker template.

The source DOCX is only read. Marker images are anchored relative to the page
so the questionnaire body and header/footer content retain their layout.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm


PROJECT_ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from formflow.config import load_template  # noqa: E402

EMU_PER_MM = 36_000


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        default=PROJECT_ROOT / "configs/templates/Gradimenti_pratica_2024_MODIFICATO.docx",
    )
    parser.add_argument(
        "--template",
        type=Path,
        default=PROJECT_ROOT / "configs/templates/gradimenti_pratica_2024_markers.yaml",
    )
    parser.add_argument(
        "--marker-dir",
        type=Path,
        default=PROJECT_ROOT / "configs/templates/marker_assets",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=PROJECT_ROOT / "configs/templates/Gradimenti_pratica_2024_marked.docx",
    )
    args = parser.parse_args()

    template = load_template(args.template)
    if template.page.page_count != 1:
        parser.error("marked DOCX generation currently requires a one-page template")
    if template.registration.method != "aruco":
        parser.error("marked DOCX generation currently supports registration.method: aruco")
    if not args.source.is_file():
        parser.error(f"source DOCX does not exist: {args.source}")
    if args.source.resolve() == args.output.resolve():
        parser.error("output must be a separate file; source documents are never overwritten")

    document = Document(args.source)
    section = document.sections[0]
    width_mm = section.page_width / EMU_PER_MM
    height_mm = section.page_height / EMU_PER_MM
    if abs(width_mm - template.page.width_mm) > 0.2 or abs(height_mm - template.page.height_mm) > 0.2:
        parser.error(
            f"source page is {width_mm:.2f} x {height_mm:.2f} mm, but template declares "
            f"{template.page.width_mm:.2f} x {template.page.height_mm:.2f} mm"
        )

    marker_size = template.registration.marker_size_mm
    for marker in template.registration.markers:
        image_path = args.marker_dir / _asset_name(template.registration.dictionary, marker.id)
        if not image_path.is_file():
            parser.error(f"marker image is missing: {image_path}; run scripts/generate_reference_markers.py")
        x_mm = marker.region.x * template.page.width_mm
        y_mm = marker.region.y * template.page.height_mm
        is_top = marker.corner.startswith("top")
        container = section.header if is_top else section.footer
        paragraph = container.paragraphs[0]
        inline = paragraph.add_run().add_picture(str(image_path), width=Mm(marker_size), height=Mm(marker_size))._inline
        anchor = _anchor_from_inline(
            inline,
            x_mm=x_mm,
            y_mm=y_mm,
            marker_size_mm=marker_size,
            description=f"ArUco {template.registration.dictionary} marker {marker.id} at {marker.corner}",
            doc_pr_id=100 + marker.id,
        )
        inline.getparent().replace(inline, anchor)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    document.save(args.output)
    print(args.output)


def _anchor_from_inline(inline, *, x_mm: float, y_mm: float, marker_size_mm: float, description: str, doc_pr_id: int):
    """Convert python-docx's valid inline picture element into a page-anchored picture."""
    graphic = inline.find(qn("a:graphic"))
    doc_pr = inline.find(qn("wp:docPr"))
    frame = inline.find(qn("wp:cNvGraphicFramePr"))
    extent = inline.find(qn("wp:extent"))
    if graphic is None or doc_pr is None or extent is None:
        raise ValueError("python-docx produced an unexpected inline picture structure")

    anchor = OxmlElement("wp:anchor")
    for name, value in {
        "distT": "0", "distB": "0", "distL": "0", "distR": "0",
        "simplePos": "0", "relativeHeight": str(doc_pr_id), "behindDoc": "0",
        "locked": "0", "layoutInCell": "0", "allowOverlap": "1",
    }.items():
        anchor.set(name, value)

    simple_pos = OxmlElement("wp:simplePos")
    simple_pos.set("x", "0")
    simple_pos.set("y", "0")
    anchor.append(simple_pos)
    anchor.append(_page_position("wp:positionH", x_mm))
    anchor.append(_page_position("wp:positionV", y_mm))
    size = round(marker_size_mm * EMU_PER_MM)
    anchor_extent = OxmlElement("wp:extent")
    anchor_extent.set("cx", str(size))
    anchor_extent.set("cy", str(size))
    anchor.append(anchor_extent)
    effects = OxmlElement("wp:effectExtent")
    for side in ("l", "t", "r", "b"):
        effects.set(side, "0")
    anchor.append(effects)
    anchor.append(OxmlElement("wp:wrapNone"))
    doc_pr.set("id", str(doc_pr_id))
    doc_pr.set("name", f"Marker {doc_pr_id - 100}")
    doc_pr.set("descr", description)
    anchor.append(doc_pr)
    if frame is not None:
        anchor.append(frame)
    anchor.append(graphic)
    return anchor


def _page_position(tag: str, position_mm: float):
    element = OxmlElement(tag)
    element.set("relativeFrom", "page")
    offset = OxmlElement("wp:posOffset")
    offset.text = str(round(position_mm * EMU_PER_MM))
    element.append(offset)
    return element


def _asset_name(dictionary: str, marker_id: int) -> str:
    return f"aruco_{dictionary.lower()}_id_{marker_id:02d}.png"


if __name__ == "__main__":
    main()
