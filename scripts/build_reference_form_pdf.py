"""Build the printable marker reference PDF from validated template geometry."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import fitz


PROJECT_ROOT = Path(__file__).parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layout", type=Path, default=PROJECT_ROOT / "results/reference_form_build/layout.json")
    parser.add_argument("--marker-dir", type=Path, default=PROJECT_ROOT / "configs/templates/marker_assets")
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "configs/templates/reference_form_v1.pdf")
    args = parser.parse_args()
    raw = json.loads(args.layout.read_text(encoding="utf-8"))
    page = raw["page"]
    registration = raw["registration"]
    width_mm, height_mm = float(page["width_mm"]), float(page["height_mm"])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    document = fitz.open()
    page_obj = document.new_page(width=width_mm * 72 / 25.4, height=height_mm * 72 / 25.4)
    document.set_metadata({"title": f"{raw['template_id']} fiducial reference form", "author": "FormFlow"})

    for marker in registration["markers"]:
        corner = marker["corner"]
        left, top = corner.endswith("left"), corner.startswith("top")
        x = float(registration["edge_margin_mm"]) if left else width_mm - float(registration["edge_margin_mm"]) - float(registration["marker_size_mm"])
        y_from_top = float(registration["edge_margin_mm"]) if top else height_mm - float(registration["edge_margin_mm"]) - float(registration["marker_size_mm"])
        asset = args.marker_dir / f"aruco_{registration['dictionary'].lower()}_id_{int(marker['id']):02d}.png"
        if not asset.is_file():
            parser.error(f"marker image is missing: {asset}; run scripts/generate_reference_markers.py first")
        size = float(registration["marker_size_mm"])
        rect = fitz.Rect(
            x * 72 / 25.4,
            y_from_top * 72 / 25.4,
            (x + size) * 72 / 25.4,
            (y_from_top + size) * 72 / 25.4,
        )
        page_obj.insert_image(rect, filename=str(asset), keep_proportion=False)

    page_obj.insert_textbox(fitz.Rect(34 * 72 / 25.4, 76 * 72 / 25.4, 176 * 72 / 25.4, 88 * 72 / 25.4),
                            "Course feedback", fontsize=18, fontname="tibo", align=fitz.TEXT_ALIGN_CENTER,
                            color=(27 / 255, 49 / 255, 69 / 255))
    page_obj.insert_textbox(fitz.Rect(34 * 72 / 25.4, 89 * 72 / 25.4, 176 * 72 / 25.4, 97 * 72 / 25.4),
                            f"Reusable reference form, version {raw['template_version']}", fontsize=10,
                            fontname="tiro", align=fitz.TEXT_ALIGN_CENTER, color=(90 / 255, 101 / 255, 111 / 255))
    page_obj.insert_text((34 * 72 / 25.4, 108 * 72 / 25.4), "QUESTION AREA", fontsize=10, fontname="tibo",
                         color=(27 / 255, 49 / 255, 69 / 255))
    page_obj.insert_text((34 * 72 / 25.4, 115 * 72 / 25.4),
                         "Add the course questions and response options in this clear area.", fontsize=10,
                         fontname="tiro", color=(70 / 255, 78 / 255, 86 / 255))
    page_obj.insert_textbox(fitz.Rect(15 * 72 / 25.4, 266 * 72 / 25.4, 195 * 72 / 25.4, 276 * 72 / 25.4),
                            "Print on A4 at 100% scale, then scan as PDF at 300 DPI without auto-cropping or resizing.",
                            fontsize=8, fontname="tiro", align=fitz.TEXT_ALIGN_CENTER,
                            color=(90 / 255, 101 / 255, 111 / 255))
    document.save(args.output, garbage=4, deflate=True)
    document.close()
    print(args.output)


if __name__ == "__main__":
    main()
