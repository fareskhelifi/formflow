"""Validate the reference YAML and export its layout for DOCX generation."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path


PROJECT_ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from formflow.config import load_template  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--template",
        type=Path,
        default=PROJECT_ROOT / "configs" / "templates" / "reference_form.yaml",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=PROJECT_ROOT / "results" / "reference_form_build" / "layout.json",
    )
    args = parser.parse_args()
    template = load_template(args.template)
    layout = {
        "schema_version": 1,
        "template_id": template.id,
        "template_version": template.version,
        "page": {
            "width_mm": template.page.width_mm,
            "height_mm": template.page.height_mm,
            "canonical_width_px": template.page.canonical_width_px,
            "canonical_height_px": template.page.canonical_height_px,
            "rendering_dpi": template.page.rendering_dpi,
        },
        "registration": {
            "method": template.registration.method,
            "dictionary": template.registration.dictionary,
            "marker_size_mm": template.registration.marker_size_mm,
            "edge_margin_mm": template.registration.edge_margin_mm,
            "quiet_zone_mm": template.registration.quiet_zone_mm,
            "max_reprojection_error_px": template.registration.max_reprojection_error_px,
            "markers": [asdict(marker) for marker in template.registration.markers],
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(layout, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
