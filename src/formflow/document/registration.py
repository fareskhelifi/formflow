"""ArUco fiducial detection and perspective correction for template pages."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from importlib import import_module
from typing import TYPE_CHECKING, Any

from PIL import Image

from formflow.config.models import RegistrationSettings, Template

if TYPE_CHECKING:
    import numpy as np


class RegistrationStatus(str, Enum):
    """Outcome of attempting to register one page."""

    REGISTERED = "registered"
    REVIEW_REQUIRED = "review_required"


class RegistrationFailureReason(str, Enum):
    """Machine-readable reason why a page was not accepted."""

    MISSING_MARKERS = "missing_markers"
    DUPLICATE_MARKERS = "duplicate_markers"
    UNEXPECTED_MARKERS = "unexpected_markers"
    INVALID_MARKER_GEOMETRY = "invalid_marker_geometry"
    INVALID_HOMOGRAPHY = "invalid_homography"
    ALIGNMENT_ERROR = "alignment_error"


@dataclass(frozen=True)
class DetectedMarker:
    """One identified marker and its four observed source-image corners."""

    marker_id: int
    corners: tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class RegistrationResult:
    """Registration status, normalized page, marker evidence, and alignment metrics."""

    status: RegistrationStatus
    detected_markers: tuple[DetectedMarker, ...]
    registered_page: Image.Image | None
    homography: tuple[tuple[float, ...], ...] | None = None
    max_reprojection_error_px: float | None = None
    mean_reprojection_error_px: float | None = None
    failure_reason: RegistrationFailureReason | None = None
    message: str | None = None

    @property
    def succeeded(self) -> bool:
        """Whether the page passed marker and alignment checks."""
        return self.status is RegistrationStatus.REGISTERED

    @property
    def detected_marker_ids(self) -> tuple[int, ...]:
        """Detected IDs in detector order, retaining duplicates for review."""
        return tuple(marker.marker_id for marker in self.detected_markers)


class FiducialRegistrar:
    """Register a page using the four unique ArUco markers in a template.

    OpenCV is loaded only when a registrar is constructed. Install the project
    ``marker-tools`` extra to enable this capability.
    """

    def __init__(self, template: Template) -> None:
        self._template = template
        self._settings = template.registration
        if self._template.page.canonical_width_px <= 0 or self._template.page.canonical_height_px <= 0:
            raise ValueError("Canonical page dimensions must be positive")
        if self._settings.method != "aruco":
            raise ValueError(f"Unsupported registration method: {self._settings.method!r}")
        try:
            self._cv2: Any = import_module("cv2")
            self._np: Any = import_module("numpy")
        except ImportError as error:
            raise RuntimeError(
                "ArUco registration requires OpenCV; install FormFlow with the 'marker-tools' extra"
            ) from error
        self._dictionary = self._load_dictionary(self._settings)

    def register(self, image: Image.Image) -> RegistrationResult:
        """Detect, validate, and warp one image into canonical template pixels.

        Any marker or alignment uncertainty returns ``review_required`` with
        diagnostic evidence; an unverified warp is never returned as valid.
        """
        source = image.convert("RGB")
        gray = self._np.asarray(source.convert("L"))
        detector = self._cv2.aruco.ArucoDetector(
            self._dictionary, self._cv2.aruco.DetectorParameters()
        )
        corners, ids, _ = detector.detectMarkers(gray)
        if ids is None:
            return self._failure(
                (), RegistrationFailureReason.MISSING_MARKERS,
                "No configured ArUco markers were detected.",
            )

        marker_ids = tuple(int(value) for value in ids.flatten())
        detected_markers = _detected_marker_records(marker_ids, corners)
        expected = {marker.id for marker in self._settings.markers}
        detected = set(marker_ids)
        if detected - expected:
            unexpected = sorted(detected - expected)
            return self._failure(
                detected_markers, RegistrationFailureReason.UNEXPECTED_MARKERS,
                f"Detected marker ID(s) not configured for this template: {unexpected}.",
            )
        if len(marker_ids) != len(detected):
            return self._failure(
                detected_markers, RegistrationFailureReason.DUPLICATE_MARKERS,
                "A configured marker ID was detected more than once.",
            )
        missing = expected - detected
        if missing:
            return self._failure(
                detected_markers, RegistrationFailureReason.MISSING_MARKERS,
                f"Missing configured marker ID(s): {sorted(missing)}.",
            )

        by_id = {marker_id: marker_corners.reshape(4, 2) for marker_id, marker_corners in zip(marker_ids, corners, strict=True)}
        geometry_error = self._validate_marker_geometry(by_id, source.width, source.height)
        if geometry_error is not None:
            return self._failure(
                detected_markers, RegistrationFailureReason.INVALID_MARKER_GEOMETRY,
                geometry_error,
            )
        source_points, canonical_points = self._correspondences(by_id)
        homography, _ = self._cv2.findHomography(source_points, canonical_points, method=0)
        if not self._valid_homography(homography):
            return self._failure(
                detected_markers, RegistrationFailureReason.INVALID_HOMOGRAPHY,
                "The marker geometry did not produce a finite, invertible homography.",
            )

        projected = self._cv2.perspectiveTransform(source_points.reshape(1, -1, 2), homography).reshape(-1, 2)
        errors = self._np.linalg.norm(projected - canonical_points, axis=1)
        max_error = float(errors.max())
        mean_error = float(errors.mean())
        if max_error > self._settings.max_reprojection_error_px:
            return self._failure(
                detected_markers, RegistrationFailureReason.ALIGNMENT_ERROR,
                f"Maximum marker reprojection error {max_error:.2f}px exceeds the configured "
                f"limit {self._settings.max_reprojection_error_px:.2f}px.",
                homography=homography,
                max_error=max_error,
                mean_error=mean_error,
            )

        canonical_width = self._template.page.canonical_width_px
        canonical_height = self._template.page.canonical_height_px
        warped = self._cv2.warpPerspective(
            self._np.asarray(source), homography, (canonical_width, canonical_height),
            flags=self._cv2.INTER_CUBIC,
            borderMode=self._cv2.BORDER_CONSTANT,
            borderValue=(255, 255, 255),
        )
        registered_page = Image.fromarray(warped, mode="RGB")
        return RegistrationResult(
            status=RegistrationStatus.REGISTERED,
            detected_markers=detected_markers,
            registered_page=registered_page,
            homography=_matrix_tuple(homography),
            max_reprojection_error_px=max_error,
            mean_reprojection_error_px=mean_error,
        )

    def _load_dictionary(self, settings: RegistrationSettings) -> Any:
        dictionary_id = getattr(self._cv2.aruco, settings.dictionary, None)
        if dictionary_id is None:
            raise ValueError(f"Installed OpenCV does not provide ArUco dictionary {settings.dictionary!r}")
        return self._cv2.aruco.getPredefinedDictionary(dictionary_id)

    def _validate_marker_geometry(
        self, corners_by_id: dict[int, np.ndarray], image_width: int, image_height: int
    ) -> str | None:
        marker_by_id = {marker.id: marker for marker in self._settings.markers}
        centers = []
        for marker_id, points in corners_by_id.items():
            if not self._np.isfinite(points).all():
                return f"Marker {marker_id} has non-finite corner coordinates."
            area = abs(float(self._cv2.contourArea(points.astype(self._np.float32))))
            if area < 64.0:
                return f"Marker {marker_id} is too small or degenerate to register reliably."
            centers.append((marker_by_id[marker_id], points.mean(axis=0)))
        centers.sort(key=lambda item: _corner_order(item[0].corner))
        polygon = self._np.asarray([center for _, center in centers], dtype=self._np.float32)
        if not self._cv2.isContourConvex(self._np.round(polygon).astype(self._np.int32)):
            return "Configured marker centers do not form a convex page quadrilateral."
        image_area = float(image_width * image_height)
        polygon_area = abs(float(self._cv2.contourArea(polygon)))
        if polygon_area < image_area * 0.1:
            return "Configured marker centers are too close or collinear to define a page."
        return None

    def _correspondences(self, corners_by_id: dict[int, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
        source_points: list[np.ndarray] = []
        canonical_points: list[tuple[float, float]] = []
        width = self._template.page.canonical_width_px
        height = self._template.page.canonical_height_px

        for marker in self._settings.markers:
            region = marker.region
            left = region.x * width
            top = region.y * height
            right = (region.x + region.width) * width
            bottom = (region.y + region.height) * height
            source_points.extend(corners_by_id[marker.id])
            canonical_points.extend(((left, top), (right, top), (right, bottom), (left, bottom)))
        return self._np.asarray(source_points, self._np.float32), self._np.asarray(canonical_points, self._np.float32)

    def _valid_homography(self, homography: np.ndarray | None) -> bool:
        if homography is None or homography.shape != (3, 3) or not self._np.isfinite(homography).all():
            return False
        return abs(float(self._np.linalg.det(homography))) > 1e-12 and self._np.linalg.matrix_rank(homography) == 3

    def _failure(
        self,
        detected_markers: tuple[DetectedMarker, ...],
        reason: RegistrationFailureReason,
        message: str,
        *,
        homography: Any | None = None,
        max_error: float | None = None,
        mean_error: float | None = None,
    ) -> RegistrationResult:
        return RegistrationResult(
            status=RegistrationStatus.REVIEW_REQUIRED,
            detected_markers=detected_markers,
            registered_page=None,
            homography=_matrix_tuple(homography) if homography is not None else None,
            max_reprojection_error_px=max_error,
            mean_reprojection_error_px=mean_error,
            failure_reason=reason,
            message=message,
        )


def _corner_order(corner: str) -> int:
    """Order configured page corners clockwise for quadrilateral checks."""
    return {"top_left": 0, "top_right": 1, "bottom_right": 2, "bottom_left": 3}[corner]


def _matrix_tuple(matrix: np.ndarray) -> tuple[tuple[float, ...], ...]:
    return tuple(tuple(float(value) for value in row) for row in matrix)


def _detected_marker_records(marker_ids: tuple[int, ...], corners: tuple) -> tuple[DetectedMarker, ...]:
    return tuple(
        DetectedMarker(
            marker_id=marker_id,
            corners=tuple(tuple(float(value) for value in point) for point in marker_corners.reshape(4, 2)),
        )
        for marker_id, marker_corners in zip(marker_ids, corners, strict=True)
    )
