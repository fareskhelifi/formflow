"""Persist registration overlays, canonical pages, and review reports."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from formflow.document.registration_diagnostics import RegistrationDiagnostics
from formflow.document.registration import RegistrationResult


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
    _REPORT_NAME = "registration_report.json"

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
        destination = Path(output_dir)
        destination.mkdir(parents=True, exist_ok=True)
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
        report_path = destination / self._REPORT_NAME
        targets = {destination / name for name in images} | {report_path}
        existing = [path for path in targets if path.exists()]
        if existing and not overwrite:
            raise FileExistsError(f"Registration artifacts already exist: {', '.join(map(str, existing))}")
        previously_owned = _previous_artifacts(report_path) if overwrite and report_path.exists() else set()
        unowned = [path for path in existing if path != report_path and path.name not in previously_owned]
        if unowned:
            raise FileExistsError(
                "Refusing to overwrite registration images not listed by the prior report: "
                + ", ".join(map(str, unowned))
            )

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
            "artifact_files": sorted([*images, self._REPORT_NAME]),
        }
        with tempfile.TemporaryDirectory(prefix=".formflow-registration-", dir=destination) as staging:
            staging_dir = Path(staging)
            staged: list[tuple[Path, Path]] = []
            for filename, image in images.items():
                staged_image = staging_dir / filename
                image.save(staged_image, format="PNG")
                staged.append((staged_image, destination / filename))
            staged_report = staging_dir / self._REPORT_NAME
            staged_report.write_text(
                json.dumps(payload, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            staged.append((staged_report, report_path))
            for staged_path, final_path in staged:
                if overwrite:
                    os.replace(staged_path, final_path)
                else:
                    os.rename(staged_path, final_path)
        current_names = {*images, self._REPORT_NAME}
        for stale_name in previously_owned - current_names:
            (destination / stale_name).unlink(missing_ok=True)
        return tuple(sorted(targets))


def _previous_artifacts(report_path: Path) -> set[str]:
    try:
        previous = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Cannot safely overwrite registration outputs: invalid report at {report_path}") from error
    if not isinstance(previous, dict) or previous.get("report_format") != "formflow_registration":
        raise ValueError(f"Cannot safely overwrite registration outputs: unrecognized report at {report_path}")
    artifacts = previous.get("artifact_files")
    allowed = {*RegistrationArtifactWriter._IMAGE_ATTRIBUTES, *RegistrationArtifactWriter._DIAGNOSTIC_IMAGE_ATTRIBUTES}
    if (
        not isinstance(artifacts, list)
        or not all(isinstance(name, str) and Path(name).name == name for name in artifacts)
        or any(name not in allowed | {RegistrationArtifactWriter._REPORT_NAME} for name in artifacts)
        or RegistrationArtifactWriter._REPORT_NAME not in artifacts
    ):
        raise ValueError(f"Cannot safely overwrite registration outputs: invalid artifact list in {report_path}")
    return set(artifacts) - {RegistrationArtifactWriter._REPORT_NAME}
