"""Optional, page-scoped persistence of extraction diagnostics."""

import hashlib
import re
from dataclasses import asdict
from pathlib import Path

from PIL import Image

from formflow.artifacts import ArtifactPublisher
from formflow.regions.models import ExtractedOption, ExtractedQuestion, PageExtraction


_TOKEN = r"[a-z0-9-]{1,4}~[0-9a-f]{10}"
_CROP_NAME = re.compile(rf"q_{_TOKEN}(?:_o_{_TOKEN})?\.png")


def _token(identifier: str) -> str:
    """Keep a readable prefix and distinguish unsafe, long and case-only variants."""
    # Keep even option filenames short enough for deeply nested Windows staging paths.
    prefix = re.sub(r"[^A-Za-z0-9-]+", "-", identifier).strip("-")[:4] or "id"
    digest = hashlib.sha256(identifier.encode("utf-8")).hexdigest()[:10]
    return f"{prefix.lower()}~{digest}"


def _crop_record(
    crop: ExtractedQuestion | ExtractedOption,
    filename: str | None,
    images: dict[str, Image.Image],
) -> dict[str, object]:
    if filename is not None:
        if filename in images:
            raise ValueError(f"Duplicate crop filename: {filename}")
        images[filename] = crop.image
    return {
        "region": asdict(crop.region),
        "pixel_bounds": list(crop.pixel_bounds),
        "image": filename,
    }


class RegionArtifactWriter:
    """Write a report and selected PNGs for one page, without building any overlays."""

    def write(
        self,
        extraction: PageExtraction,
        output_dir: str | Path,
        *,
        preview: Image.Image | None = None,
        include_questions: bool = True,
        include_options: bool = True,
        overwrite: bool = False,
        review: bool = False,
    ) -> tuple[Path, ...]:
        """Publish requested diagnostics. Use a separate directory for each review run."""
        if review and overwrite:
            raise ValueError("Review evidence cannot be overwritten")
        if type(extraction.page_index) is not int or extraction.page_index < 0:
            raise ValueError("page_index must be a nonnegative integer")
        if not extraction.succeeded and extraction.questions:
            raise ValueError("A failed extraction cannot contain partial crops")

        prefix = f"page_{extraction.page_index:04d}_"
        images: dict[str, Image.Image] = {}
        preview_name = None
        if preview is not None:
            preview_name = prefix + "preview.png"
            images[preview_name] = preview

        questions = []
        for question in extraction.questions:
            stem = prefix + "q_" + _token(question.question_id)
            question_file = stem + ".png" if include_questions else None
            options = []
            for option in question.options:
                option_file = f"{stem}_o_{_token(option.option_id)}.png" if include_options else None
                options.append({
                    "option_id": option.option_id,
                    "value": option.value,
                    **_crop_record(option, option_file, images),
                })
            questions.append({
                "question_id": question.question_id,
                "question_type": question.question_type.value,
                **_crop_record(question, question_file, images),
                "options": options,
            })

        report = {
            "report_format": "formflow_region_review" if review else "formflow_region_extraction",
            "schema_version": 1,
            "page_index": extraction.page_index,
            "status": extraction.status.value,
            "failure_reason": extraction.failure_reason.value if extraction.failure_reason else None,
            "message": extraction.message,
            "preview": preview_name,
            "questions": questions,
            "artifact_files": sorted(images),
        }

        def owns_image(name: str) -> bool:
            return name == prefix + "preview.png" or (
                name.startswith(prefix) and _CROP_NAME.fullmatch(name[len(prefix):]) is not None
            )

        publisher = ArtifactPublisher(prefix + "extraction_report.json", owns_image)
        return publisher.publish(output_dir, images, report, overwrite=overwrite)
