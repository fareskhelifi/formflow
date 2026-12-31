"""Deterministic unit coverage for fiducial detection and page alignment."""

from __future__ import annotations

from pathlib import Path
import json

import cv2
import numpy as np
import pytest
from PIL import Image

from formflow.config import load_template
from formflow.document import (
    FiducialRegistrar,
    RegistrationArtifactWriter,
    RegistrationDiagnosticsBuilder,
    RegistrationFailureReason,
    RegistrationResult,
    RegistrationStatus,
)
from formflow.regions.geometry import normalized_to_pixel_bounds


ROOT = Path(__file__).parents[2]
TEMPLATE = load_template(ROOT / "configs/templates/gradimenti_pratica_2024_gray_8mm.yaml")
WIDTH = TEMPLATE.page.canonical_width_px
HEIGHT = TEMPLATE.page.canonical_height_px
ARUCO_DICTIONARY = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)


def test_registration_uses_unrounded_canonical_corners() -> None:
    observed = {marker.id: np.zeros((4, 2)) for marker in TEMPLATE.registration.markers}
    _, targets = FiducialRegistrar(TEMPLATE)._correspondences(observed)

    expected = [(x * WIDTH / 210, y * HEIGHT / 297) for x, y in ((8, 8), (16, 8), (16, 16), (8, 16))]
    np.testing.assert_allclose(targets[:4], expected, rtol=0, atol=1e-5)


def test_canonical_overlay_stays_within_crop_edges_and_preserves_input() -> None:
    page = Image.new("RGB", (WIDTH, HEIGHT), "white")
    result = RegistrationResult(RegistrationStatus.REGISTERED, (), page)
    overlay = RegistrationDiagnosticsBuilder(TEMPLATE).build(page, result).canonical_overlay

    assert overlay is not None
    for inside, outside in [((188, 140), (189, 140)), ((140, 188), (140, 189))]:
        assert overlay.getpixel(inside) == (0, 180, 0)
        assert overlay.getpixel(outside) == (255, 255, 255)
        assert page.getpixel(inside) == (255, 255, 255)


@pytest.mark.parametrize("transform_kind", ["rotation", "scale_translation", "perspective"])
def test_registration_corrects_known_planar_transforms(transform_kind: str) -> None:
    canonical = _synthetic_page()
    source_to_scan = _transformation(transform_kind)
    scanned = cv2.warpPerspective(
        canonical,
        source_to_scan,
        (WIDTH, HEIGHT),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=255,
    )

    result = FiducialRegistrar(TEMPLATE).register(Image.fromarray(scanned, mode="L"))

    assert result.status is RegistrationStatus.REGISTERED
    assert set(result.detected_marker_ids) == {10, 11, 12, 13}
    assert result.failure_reason is None
    assert result.registered_page is not None
    assert result.registered_page.size == (WIDTH, HEIGHT)
    assert result.max_reprojection_error_px is not None
    assert result.max_reprojection_error_px <= TEMPLATE.registration.max_reprojection_error_px

    # Check independent page landmarks against the known synthetic transform.
    landmarks = np.array([[[WIDTH * 0.2, HEIGHT * 0.3], [WIDTH * 0.5, HEIGHT * 0.5], [WIDTH * 0.8, HEIGHT * 0.75]]], dtype=np.float32)
    known_scan_points = cv2.perspectiveTransform(landmarks, source_to_scan)
    recovered_matrix = np.asarray(result.homography, dtype=np.float64)
    recovered_points = cv2.perspectiveTransform(known_scan_points, recovered_matrix)
    errors = np.linalg.norm(recovered_points - landmarks, axis=2)
    assert float(errors.max()) < 2.0


def test_missing_marker_returns_review_status_without_a_warp() -> None:
    image = _synthetic_page()
    _erase_marker(image, marker_id=12)

    result = FiducialRegistrar(TEMPLATE).register(Image.fromarray(image, mode="L"))

    assert result.status is RegistrationStatus.REVIEW_REQUIRED
    assert result.failure_reason is RegistrationFailureReason.MISSING_MARKERS
    assert 12 not in result.detected_marker_ids
    assert result.registered_page is None


def test_unexpected_marker_id_fails_safely() -> None:
    image = _synthetic_page(replace_id={10: 14})

    result = FiducialRegistrar(TEMPLATE).register(Image.fromarray(image, mode="L"))

    assert result.status is RegistrationStatus.REVIEW_REQUIRED
    assert result.failure_reason is RegistrationFailureReason.UNEXPECTED_MARKERS
    assert 14 in result.detected_marker_ids
    assert result.registered_page is None


def test_swapped_configured_marker_identities_fail_corner_geometry_check() -> None:
    image = _synthetic_page(replace_id={10: 11, 11: 10})

    result = FiducialRegistrar(TEMPLATE).register(Image.fromarray(image, mode="L"))

    assert result.status is RegistrationStatus.REVIEW_REQUIRED
    assert result.failure_reason is RegistrationFailureReason.INVALID_MARKER_GEOMETRY
    assert set(result.detected_marker_ids) == {10, 11, 12, 13}
    assert result.registered_page is None


def test_duplicate_marker_id_fails_safely() -> None:
    image = _synthetic_page()
    duplicate = _marker_image(10, 94)
    x, y = WIDTH // 2, HEIGHT // 2
    image[y : y + 94, x : x + 94] = duplicate

    result = FiducialRegistrar(TEMPLATE).register(Image.fromarray(image, mode="L"))

    assert result.status is RegistrationStatus.REVIEW_REQUIRED
    assert result.failure_reason is RegistrationFailureReason.DUPLICATE_MARKERS
    assert result.detected_marker_ids.count(10) == 2
    assert result.registered_page is None


def test_collinear_marker_geometry_fails_safely() -> None:
    image = np.full((HEIGHT, WIDTH), 255, dtype=np.uint8)
    positions = ((600, 1200), (850, 1200), (1100, 1200), (1350, 1200))
    for marker, (x, y) in zip(TEMPLATE.registration.markers, positions, strict=True):
        image[y : y + 94, x : x + 94] = _marker_image(marker.id, 94)

    result = FiducialRegistrar(TEMPLATE).register(Image.fromarray(image, mode="L"))

    assert result.status is RegistrationStatus.REVIEW_REQUIRED
    assert result.failure_reason is RegistrationFailureReason.INVALID_MARKER_GEOMETRY
    assert result.message == "Configured marker centers do not form a convex page quadrilateral."
    assert result.registered_page is None


def test_small_convex_marker_quadrilateral_fails_minimum_area_check() -> None:
    image = np.full((HEIGHT, WIDTH), 255, dtype=np.uint8)
    positions = ((900, 1200), (1200, 1200), (1200, 1500), (900, 1500))
    for marker, (x, y) in zip(TEMPLATE.registration.markers, positions, strict=True):
        image[y : y + 94, x : x + 94] = _marker_image(marker.id, 94)

    result = FiducialRegistrar(TEMPLATE).register(Image.fromarray(image, mode="L"))

    assert set(result.detected_marker_ids) == {10, 11, 12, 13}
    assert result.status is RegistrationStatus.REVIEW_REQUIRED
    assert result.failure_reason is RegistrationFailureReason.INVALID_MARKER_GEOMETRY
    assert result.message == "Configured marker centers enclose less than 10% of the source image area."
    assert result.registered_page is None


def test_unusable_homography_fails_without_returning_a_warp(monkeypatch: pytest.MonkeyPatch) -> None:
    registrar = FiducialRegistrar(TEMPLATE)
    monkeypatch.setattr(registrar, "_valid_homography", lambda homography: False)

    result = registrar.register(Image.fromarray(_synthetic_page(), mode="L"))

    assert result.status is RegistrationStatus.REVIEW_REQUIRED
    assert result.failure_reason is RegistrationFailureReason.INVALID_HOMOGRAPHY
    assert result.registered_page is None


def test_inconsistent_marker_orientation_exceeds_alignment_error_limit() -> None:
    image = _synthetic_page()
    marker = next(item for item in TEMPLATE.registration.markers if item.id == 10)
    left, top, right, bottom = normalized_to_pixel_bounds(marker.region, (WIDTH, HEIGHT))
    patch = image[top:bottom, left:right]
    patch[:] = cv2.rotate(patch, cv2.ROTATE_90_CLOCKWISE)

    result = FiducialRegistrar(TEMPLATE).register(Image.fromarray(image, mode="L"))

    assert result.status is RegistrationStatus.REVIEW_REQUIRED
    assert result.failure_reason is RegistrationFailureReason.ALIGNMENT_ERROR
    assert result.max_reprojection_error_px is not None
    assert result.max_reprojection_error_px > TEMPLATE.registration.max_reprojection_error_px
    assert result.registered_page is None


def test_registration_artifacts_remove_stale_success_images_after_failed_rerun(
    tmp_path: Path,
) -> None:
    source = Image.fromarray(_synthetic_page(), mode="L")
    registrar = FiducialRegistrar(TEMPLATE)
    writer = RegistrationArtifactWriter()
    diagnostics_builder = RegistrationDiagnosticsBuilder(TEMPLATE)

    successful = registrar.register(source)
    writer.write(successful, diagnostics_builder.build(source, successful), tmp_path)
    assert (tmp_path / "canonical_page.png").is_file()
    assert (tmp_path / "alignment_comparison.png").is_file()

    missing_markers = Image.new("L", source.size, color=255)
    failed = registrar.register(missing_markers)
    writer.write(failed, diagnostics_builder.build(missing_markers, failed), tmp_path, overwrite=True)

    assert not (tmp_path / "canonical_page.png").exists()
    assert not (tmp_path / "canonical_overlay.png").exists()
    assert not (tmp_path / "alignment_comparison.png").exists()
    assert (tmp_path / "source_overlay.png").is_file()
    report = json.loads((tmp_path / "registration_report.json").read_text(encoding="utf-8"))
    assert report["status"] == "review_required"
    assert report["artifact_files"] == ["registration_report.json", "source_overlay.png"]


def _synthetic_page(*, replace_id: dict[int, int] | None = None) -> np.ndarray:
    image = np.full((HEIGHT, WIDTH), 255, dtype=np.uint8)
    for marker in TEMPLATE.registration.markers:
        left, top, right, bottom = normalized_to_pixel_bounds(marker.region, (WIDTH, HEIGHT))
        marker_id = (replace_id or {}).get(marker.id, marker.id)
        image[top:bottom, left:right] = _marker_image(marker_id, right - left, bottom - top)
    return image


def _marker_image(marker_id: int, width: int, height: int | None = None) -> np.ndarray:
    image = cv2.aruco.generateImageMarker(ARUCO_DICTIONARY, marker_id, 384, borderBits=1)
    image[image == 0] = 96
    return cv2.resize(image, (width, height or width), interpolation=cv2.INTER_NEAREST)


def _erase_marker(image: np.ndarray, marker_id: int) -> None:
    marker = next(item for item in TEMPLATE.registration.markers if item.id == marker_id)
    left, top, right, bottom = normalized_to_pixel_bounds(marker.region, (WIDTH, HEIGHT))
    image[top:bottom, left:right] = 255


def _transformation(kind: str) -> np.ndarray:
    page_corners = np.float32([[0, 0], [WIDTH, 0], [WIDTH, HEIGHT], [0, HEIGHT]])
    destinations = {
        "rotation": np.float32([[135, 80], [2390, 210], [2300, 3410], [30, 3270]]),
        "scale_translation": np.float32([[70, 90], [2360, 90], [2360, 3330], [70, 3330]]),
        "perspective": np.float32([[100, 65], [2370, 20], [2450, 3425], [30, 3460]]),
    }
    return cv2.getPerspectiveTransform(page_corners, destinations[kind])
