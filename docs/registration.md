# Fiducial registration

`FiducialRegistrar` detects the configured ArUco IDs from one rendered page, validates their count and geometry, estimates a perspective transform, checks marker-corner reprojection error, then warps accepted pages to the template's canonical pixel dimensions. It uses marker identities and configured corners to resolve page orientation. It does not guess a transform or fall back to feature matching.

OpenCV is optional; install the `marker-tools` extra to use registration:

```powershell
python -m pip install -e ".[marker-tools]"
```

## Processing a page

```python
from formflow.config import load_template
from formflow.document import ColorMode, FiducialRegistrar, PdfRenderer

template = load_template("configs/templates/gradimenti_pratica_2024_gray_8mm.yaml")
rendered = PdfRenderer().render(
    "configs/templates/reference_form_v1_gray_8mm_scanned_150dpi.pdf",
    dpi=150,
    color_mode=ColorMode.GRAYSCALE,
)
result = FiducialRegistrar(template).register(rendered.pages[0].image)

if result.succeeded:
    canonical_page = result.registered_page
else:
    print(result.failure_reason, result.message)  # route for human review
```

Successful results contain a `registered_page` at the canonical width and height in the template. The immutable homography matrix, detected marker IDs/corners, and mean/maximum reprojection errors are retained as evidence. `max_reprojection_error_px` in YAML is measured in canonical pixels; alignment above this limit returns `review_required` and does not provide a canonical page.

Missing, duplicated, or unexpected IDs; degenerate geometry; non-invertible transforms; and excessive reprojection errors all fail closed with a specific `RegistrationFailureReason`. The current method requires four uniquely identified ArUco markers and a planar page. It does not correct curved pages or local paper warping.

The configured marker centers, ordered by corner, must form a convex quadrilateral.
Collinear centers fail this check. A separate check rejects a convex quadrilateral
covering less than 10% of the source image area. Both return
`invalid_marker_geometry` and leave the canonical page unset.

## Visual diagnostics

`RegistrationDiagnosticsBuilder` is separate from detection and alignment. It creates:

- `source_overlay.png`: Original scanned page with blue detected marker boundaries and red IDs.
- `canonical_overlay.png`: Corrected page with green rectangles indicating expected marker positions from the template.
- `alignment_comparison.png`: source and canonical overlay side by side.
- `canonical_page.png`: Corrected page without diagnostic drawings. This is the image intended for answer extraction.
- `registration_report.json`: status, marker IDs, homography, reprojection metrics, and artifact filenames.

The E2E workflow also saves the original 150 DPI render and its rendering diagnostics. These outputs are written to a dedicated `results/` folder and replaced on rerun by the test. The supplied 150 DPI scan currently registers with all IDs 10–13 and a maximum reprojection error below the configured 4 px limit. Synthetic tests exercise rotation, scale/translation and perspective transforms, and reject missing, duplicated, unexpected, misoriented, and geometrically invalid markers.

For [in-memory region extraction](region-extraction.md), pass the registration
result directly to the extractor. Keep the clean canonical image unchanged
and use the separate overlays for visual inspection.
