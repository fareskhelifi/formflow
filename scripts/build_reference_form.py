"""Build the editable one-page Word marker reference from its validated YAML."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_ROW_HEIGHT_RULE, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor


PROJECT_ROOT = Path(__file__).parents[1]


@dataclass(frozen=True)
class ReferenceLayout:
    """Validated template details exported from the project's YAML loader."""

    template_id: str
    template_version: str
    page_width_mm: float
    page_height_mm: float
    registration_method: str
    dictionary: str
    marker_size_mm: float
    edge_margin_mm: float
    quiet_zone_mm: float
    markers: tuple[dict[str, object], ...]


MARKER_CELLS = {
    "top_left": (2, 2),
    "top_right": (2, 6),
    "bottom_right": (6, 6),
    "bottom_left": (6, 2),
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--layout",
        type=Path,
        default=PROJECT_ROOT / "results" / "reference_form_build" / "layout.json",
    )
    parser.add_argument(
        "--marker-dir",
        type=Path,
        default=PROJECT_ROOT / "configs" / "templates" / "marker_assets",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=PROJECT_ROOT / "configs" / "templates" / "reference_form_v1.docx",
    )
    args = parser.parse_args()
    layout = _load_layout(args.layout)
    if layout.registration_method != "aruco":
        parser.error("the marker reference form generator supports registration.method: aruco only")
    missing_assets = [
        args.marker_dir / _asset_name(layout.dictionary, int(marker["id"]))
        for marker in layout.markers
        if not (args.marker_dir / _asset_name(layout.dictionary, int(marker["id"]))).is_file()
    ]
    if missing_assets:
        parser.error(
            "marker assets are missing; run scripts/generate_reference_markers.py first: "
            + ", ".join(str(path) for path in missing_assets)
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    document = _build_document(layout, args.marker_dir)
    document.save(args.output)
    print(args.output)


def _build_document(layout: ReferenceLayout, marker_dir: Path) -> Document:
    document = Document()
    section = document.sections[0]
    section.page_width = Mm(layout.page_width_mm)
    section.page_height = Mm(layout.page_height_mm)
    section.top_margin = Mm(0)
    section.bottom_margin = Mm(0)
    section.left_margin = Mm(0)
    section.right_margin = Mm(0)
    section.header_distance = Mm(0)
    section.footer_distance = Mm(0)

    normal_style = document.styles["Normal"]
    normal_style.font.name = "Times New Roman"
    normal_style.font.size = Pt(10)
    normal_style.font.color.rgb = RGBColor(35, 44, 54)
    normal_style.paragraph_format.space_before = Pt(0)
    normal_style.paragraph_format.space_after = Pt(0)
    normal_style.paragraph_format.line_spacing = 1.0

    quiet = layout.quiet_zone_mm
    outer = layout.edge_margin_mm - quiet
    marker_size = layout.marker_size_mm
    content_width = layout.page_width_mm - 2 * (layout.edge_margin_mm + marker_size + quiet)
    content_height = layout.page_height_mm - 2 * (layout.edge_margin_mm + marker_size + quiet)
    widths = [outer, quiet, marker_size, quiet, content_width, quiet, marker_size, quiet, outer]
    heights = [outer, quiet, marker_size, quiet, content_height, quiet, marker_size, quiet]

    table = document.add_table(rows=len(heights), cols=len(widths))
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    table.autofit = False
    _set_fixed_table_width(table, Mm(layout.page_width_mm))
    _remove_table_borders(table)
    _set_table_grid(table, widths)
    for row, height in zip(table.rows, heights, strict=True):
        row.height = Mm(height)
        row.height_rule = WD_ROW_HEIGHT_RULE.EXACTLY
        for cell, width in zip(row.cells, widths, strict=True):
            cell.width = Mm(width)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            _set_cell_margins(cell, 0)

    for marker in layout.markers:
        corner = str(marker["corner"])
        _validate_marker_position(marker, layout)
        _add_marker(
            table.cell(*MARKER_CELLS[corner]),
            marker,
            layout.dictionary,
            marker_size,
            marker_dir,
        )

    _add_reference_copy(table.cell(4, 4), layout.template_version)
    document.core_properties.title = f"{layout.template_id}, Fiducial Reference Form"
    document.core_properties.subject = "A4 reference page for print and 300 DPI scan registration tests"
    document.core_properties.author = "FormFlow"
    return document


def _add_marker(cell, marker: dict[str, object], dictionary: str, marker_size_mm: float, marker_dir: Path) -> None:
    paragraph = cell.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run()
    marker_id = int(marker["id"])
    corner = str(marker["corner"])
    inline_shape = run.add_picture(
        str(marker_dir / _asset_name(dictionary, marker_id)),
        width=Mm(marker_size_mm),
        height=Mm(marker_size_mm),
    )
    inline_shape._inline.docPr.set("descr", f"ArUco {dictionary} marker {marker_id} at {corner}")


def _add_reference_copy(cell, template_version: str) -> None:
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
    title = cell.paragraphs[0]
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_before = Mm(10)
    title.paragraph_format.space_after = Mm(3)
    _style_run(title.add_run("Course feedback"), size_pt=18, bold=True, color=(27, 49, 69))

    subtitle = cell.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_after = Mm(14)
    _style_run(subtitle.add_run(f"Reusable reference form, version {template_version}"), size_pt=10, color=(90, 101, 111))

    heading = cell.add_paragraph()
    heading.paragraph_format.space_after = Mm(2)
    _style_run(heading.add_run("QUESTION AREA"), size_pt=10, bold=True, color=(27, 49, 69))

    instruction = cell.add_paragraph()
    instruction.paragraph_format.space_after = Mm(0)
    _style_run(
        instruction.add_run("Add the course questions and response options in this clear area."),
        size_pt=10,
        color=(70, 78, 86),
    )

    print_note = cell.add_paragraph()
    print_note.paragraph_format.space_before = Mm(145)
    print_note.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _style_run(
        print_note.add_run("Print on A4 at 100% scale, then scan as PDF at 300 DPI without auto-cropping or resizing."),
        size_pt=8,
        color=(90, 101, 111),
    )


def _style_run(run, *, size_pt: int, bold: bool = False, color: tuple[int, int, int]) -> None:
    run.font.name = "Times New Roman"
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.color.rgb = RGBColor(*color)


def _set_fixed_table_width(table, width) -> None:
    table_properties = table._tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    table_properties.append(layout)
    table_width = table_properties.find(qn("w:tblW"))
    table_width.set(qn("w:w"), str(width.twips))
    table_width.set(qn("w:type"), "dxa")
    indentation = OxmlElement("w:tblInd")
    indentation.set(qn("w:w"), "0")
    indentation.set(qn("w:type"), "dxa")
    table_properties.append(indentation)


def _set_table_grid(table, widths_mm: list[float]) -> None:
    grid_columns = table._tbl.tblGrid.gridCol_lst
    for grid_column, width in zip(grid_columns, widths_mm, strict=True):
        grid_column.set(qn("w:w"), str(Mm(width).twips))


def _set_cell_margins(cell, value_twips: int) -> None:
    cell_properties = cell._tc.get_or_add_tcPr()
    margins = OxmlElement("w:tcMar")
    for edge in ("top", "left", "bottom", "right"):
        margin = OxmlElement(f"w:{edge}")
        margin.set(qn("w:w"), str(value_twips))
        margin.set(qn("w:type"), "dxa")
        margins.append(margin)
    cell_properties.append(margins)


def _remove_table_borders(table) -> None:
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        border = OxmlElement(f"w:{edge}")
        border.set(qn("w:val"), "nil")
        borders.append(border)
    table._tbl.tblPr.append(borders)


def _asset_name(dictionary: str, marker_id: int) -> str:
    return f"aruco_{dictionary.lower()}_id_{marker_id:02d}.png"


def _validate_marker_position(marker: dict[str, object], layout: ReferenceLayout) -> None:
    corner = str(marker["corner"])
    left = corner.endswith("left")
    top = corner.startswith("top")
    expected_x = layout.edge_margin_mm if left else layout.page_width_mm - layout.edge_margin_mm - layout.marker_size_mm
    expected_y = layout.edge_margin_mm if top else layout.page_height_mm - layout.edge_margin_mm - layout.marker_size_mm
    region = marker["region"]
    actual_x = float(region["x"]) * layout.page_width_mm
    actual_y = float(region["y"]) * layout.page_height_mm
    if abs(actual_x - expected_x) > 0.02 or abs(actual_y - expected_y) > 0.02:
        raise ValueError(f"Marker {marker['id']} region disagrees with its configured corner and physical margins")


def _load_layout(path: Path) -> ReferenceLayout:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if raw.get("schema_version") != 1:
        raise ValueError(f"Unsupported exported layout schema in {path}")
    page = raw["page"]
    registration = raw["registration"]
    markers = tuple(registration["markers"])
    if len(markers) != 4:
        raise ValueError("An exported reference layout must contain four markers")
    return ReferenceLayout(
        template_id=str(raw["template_id"]),
        template_version=str(raw["template_version"]),
        page_width_mm=float(page["width_mm"]),
        page_height_mm=float(page["height_mm"]),
        registration_method=str(registration["method"]),
        dictionary=str(registration["dictionary"]),
        marker_size_mm=float(registration["marker_size_mm"]),
        edge_margin_mm=float(registration["edge_margin_mm"]),
        quiet_zone_mm=float(registration["quiet_zone_mm"]),
        markers=markers,
    )


if __name__ == "__main__":
    main()
