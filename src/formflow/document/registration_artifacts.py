"""Persist registration overlays, canonical pages, and review reports."""

from __future__ import annotations

from pathlib import Path

from formflow.artifacts import ArtifactPublisher
from formflow.document.registration import RegistrationResult
from formflow.document.registration_diagnostics import RegistrationDiagnostics


class RegistrationArtifactWriter:
    """Write stable review artifacts for one fiducial registration attempt."""

    _IMAGE_ATTRIBUTES = {
        "canonical_page.png": "registered_page",
    }
    _DIAGNOSTIC_IMAGE_ATTRIBUTES = {
        "source_overlay.png": "source_overlay",
        "canonical_overlay.png": "canonical_overlay",
        "alignment_comparison.png": "comparison_image",
    }
    _publisher = ArtifactPublisher(
        "registration_report.json",
        (_IMAGE_ATTRIBUTES.keys() | _DIAGNOSTIC_IMAGE_ATTRIBUTES.keys()).__contains__,
        lists_report=True,
    )

    def write(
        self,
        result: RegistrationResult,
        diagnostics: RegistrationDiagnostics,
        output_dir: str | Path,
        *,
        overwrite: bool = False,
    ) -> tuple[Path, ...]:
        """Save all available result images and a JSON summary.

        Existing files are replaced only when ``overwrite=True``. Files with
        names outside this writer's known artifact set are left untouched.
        """
        images = {
            filename: getattr(result, attribute)
            for filename, attribute in self._IMAGE_ATTRIBUTES.items()
            if getattr(result, attribute) is not None
        }
        images.update({
            filename: getattr(diagnostics, attribute)
            for filename, attribute in self._DIAGNOSTIC_IMAGE_ATTRIBUTES.items()
            if getattr(diagnostics, attribute) is not None
        })
        payload = {
            "report_format": "formflow_registration",
            "schema_version": 1,
            "status": result.status.value,
            "failure_reason": result.failure_reason.value if result.failure_reason else None,
            "message": result.message,
            "detected_marker_ids": list(result.detected_marker_ids),
            "max_reprojection_error_px": result.max_reprojection_error_px,
            "mean_reprojection_error_px": result.mean_reprojection_error_px,
            "homography": result.homography,
            "artifact_files": sorted([*images, self._publisher.report_name]),
        }
        return self._publisher.publish(output_dir, images, payload, overwrite=overwrite)
