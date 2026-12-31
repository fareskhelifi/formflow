"""Generate high-resolution ArUco PNG assets from a validated YAML template."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2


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
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "configs" / "templates" / "marker_assets",
    )
    parser.add_argument("--pixels", type=int, default=600, help="square asset size in pixels (default: 600)")
    parser.add_argument(
        "--gray-level",
        type=int,
        default=0,
        help="gray value for the marker ink, 0 (black) through 200; default 0",
    )
    args = parser.parse_args()
    if args.pixels < 60:
        parser.error("--pixels must be at least 60 so each marker module remains crisp")
    if not 0 <= args.gray_level <= 200:
        parser.error("--gray-level must be between 0 and 200 to retain strong contrast against white paper")

    template = load_template(args.template)
    registration = template.registration
    if registration.method != "aruco":
        parser.error("marker asset generation currently supports method: aruco")
    dictionary_id = getattr(cv2.aruco, registration.dictionary, None)
    if dictionary_id is None:
        parser.error(f"installed OpenCV does not provide dictionary {registration.dictionary!r}")
    dictionary = cv2.aruco.getPredefinedDictionary(dictionary_id)
    generator = getattr(cv2.aruco, "generateImageMarker", None)
    if generator is None:
        parser.error("installed OpenCV ArUco module must provide generateImageMarker")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    for marker in registration.markers:
        image = generator(dictionary, marker.id, args.pixels, borderBits=1)
        if args.gray_level:
            image[image == 0] = args.gray_level
        output_path = args.output_dir / _asset_name(registration.dictionary, marker.id)
        if not cv2.imwrite(str(output_path), image):
            raise OSError(f"Failed to write marker image {output_path}")
        print(output_path)


def _asset_name(dictionary: str, marker_id: int) -> str:
    """Return a filename that binds an image to its dictionary and marker ID."""
    return f"aruco_{dictionary.lower()}_id_{marker_id:02d}.png"


if __name__ == "__main__":
    main()
