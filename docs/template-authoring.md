# Template authoring

FormFlow reads YAML schemas `1.1` and `1.2`. Both the [illustrative questionnaire](../configs/templates/example_feedback.yaml)
and [blank registration reference](../configs/templates/reference_form.yaml) use `1.1`.
Use `formflow.config.load_template(path)` to validate either schema. Invalid input
raises `TemplateValidationError` with a field path and reason.

## Calibration and extraction readiness

| Schema and state | Registration and editing | Extraction readiness |
| --- | --- | --- |
| `1.1` | Supported, including marker-only templates | Requires a reviewed `1.2` copy |
| `1.2` draft | Supported | Requires confirmation |
| `1.2` confirmed | Supported | Requires an unchanged fingerprint and usable question and option bounds |

Schema `1.2` requires a `calibration` mapping under `template`. A draft includes
the following fields.

```yaml
schema_version: "1.2"
template:
  calibration:
    status: draft
    source_rendering_dpi: 150
  # Include id, version, page, registration and questions as usual.
```

`source_rendering_dpi` is the positive integer DPI used to render the calibration
PDF. For the gray 8 mm scan, use 150 DPI while retaining the template's
`page.rendering_dpi` of 300 and canonical dimensions of 2480 × 3508.
Both schemas allow `questions: []` for registration. Draft questions still
have to pass all schema checks.

### Save and reopen a draft

Run this example from the repository root with a fresh destination. The
marker-only source stays unchanged.

```python
from formflow.config import create_calibration_draft, load_template, open_template, save_template

source = load_template("configs/templates/gradimenti_pratica_2024_gray_8mm.yaml")
draft = create_calibration_draft(source, source_rendering_dpi=150)
path = "results/working-template.yaml"
save_template(draft, path)
opened = open_template(path)
```

`create_calibration_draft` returns a new immutable model and clears any prior
confirmation. Start a fresh draft when editing an existing confirmed layout.
The files in `results/` are for local testing. Save reviewed reusable templates
separately under `configs/templates/`.

### Confirm a reviewed layout

Once the draft has valid questions, review the canonical page and each
response region against the actual form. For a reviewed one-page draft,
the confirmation step is as follows.

```python
from formflow.config import confirm_calibration, validate_extraction_readiness

opened = open_template(path)
confirmed = confirm_calibration(opened.template, reviewed_pages=[0])
validate_extraction_readiness(confirmed)
updated = save_template(confirmed, path, overwrite=True, original=opened)
```

Confirmation requires at least one question and explicit review of every
zero-based page, including any intentionally empty pages. It checks every
question and option for nonempty pixel bounds at canonical resolution.
It sets `status: confirmed` and adds `layout_fingerprint`, a lowercase SHA-256
digest of the validated configuration excluding status and the fingerprint
itself. The page count is covered. Individual review actions are not logged.

Call `validate_extraction_readiness(template)` before processing. It rechecks
the schema, pixel bounds and fingerprint. A structurally valid manual edit can
still be opened, but an outdated confirmation raises `ExtractionReadinessError`
during readiness validation or saving. Create a draft and review it again.
Formatting and mapping key order do not affect confirmation. Changes to
question order, metadata, DPI, marker placement or regions require fresh review.
The fingerprint detects accidental changes. Human review remains essential
for finding missing questions and checking that the layout matches the PDF.

### File safety

`serialize_template` produces YAML text and preserves numeric precision.
`save_template` stages it beside the destination, reloads it through the real
schema validator, compares the model and checks readiness for confirmed layouts.
The writer regenerates formatting and omits comments and derived marker regions.
New files use exclusive publication, which requires hard-link support on POSIX.

Replacement needs both `overwrite=True` and the matching snapshot from
`open_template` or the previous successful save. External edits, even a comment
change, invalidate the snapshot. On `TemplateConflictError`, reopen the file
and reconcile changes. A revision check runs immediately before replacement.
There is no file lock between that check and replacement, so use one editor per file.

## Coordinate and page rules

- Regions are normalized rectangles with top-left origin: `x`, `y`, `width`, and `height` are in `[0.0, 1.0]`, and the rectangle must fit on the canonical page.
- `page` is a zero-based index and must be less than `page.page_count`.
- `canonical_width_px` and `canonical_height_px` define the canonical raster dimensions. `rendering_dpi` records the calibration rendering DPI; geometry remains normalized.
- Top-level question regions on the same page may not overlap. Each option region must fit inside its parent question region; option regions within one question may not overlap.

## Canonical pixel bounds

`formflow.regions.geometry` takes the actual canonical image size in
`(width, height)` order. Every rectangle uses `(left, top, right, bottom)`.

- `normalized_to_float_bounds` keeps fractional edge coordinates for homography estimation.
- `normalized_to_pixel_bounds` rounds each absolute edge independently to the
  nearest integer using Python's ties-to-even rule. Right and bottom are
  exclusive, so a Pillow crop is `right - left` pixels wide and `bottom - top`
  pixels high. Pillow draws rectangles with inclusive endpoints, so overlays
  end at `(right - 1, bottom - 1)`.
- `pixel_bounds_to_normalized` accepts integer edge selections in either drag
  direction. Preserve full precision in the returned region. Integer selections
  round-trip exactly at the same canonical size.

For example, selecting from `(7, 4)` back to `(2, 1)` on a 10 × 5 page yields
`(x=0.2, y=0.2, width=0.5, height=0.6)`. Cropping that region gives columns
2 through 6 and rows 1 through 3. Invalid coordinates, out-of-page selections,
and crops that collapse after rounding raise `ValueError`. No edges are clipped.

## Question definitions

- `scale` uses exactly six ordered values, `1` through `6`, each with an explicit option region, and requires `selection: single`.
- `multiple_choice` defines at least two options by unique string `id`, each with an explicit region. Schema `1.1` requires `selection: multiple`. Schema `1.2` accepts `single` or `multiple`.
- `handwritten` defines a region and recognition `language` and `engine` labels. The engine label is configuration only; OCR is not implemented in this phase.
- Optional checkbox recognition scores are bounded from `0` to `1`. `max_unselected_score` must be lower than `min_selected_score`. These settings require calibration on representative scans and are not universal thresholds.

The schema requires four uniquely identified ArUco markers with one marker at each corner, a supported dictionary, IDs within that dictionary's capacity, physical marker size, edge margin, quiet zone, and positive maximum reprojection error. Marker regions are derived in normalized page coordinates from the page size and physical layout. Question regions cannot overlap a marker or its quiet zone. A blank reference template may use an empty `questions` list. Phase 3 adds configured marker detection and canonical perspective alignment; question recognition remains out of scope. See [registration design and diagnostics](registration.md).

## Printable fiducial reference

`edge_margin_mm` measures from each adjacent paper edge to the outer border of the
printed ArUco square. Its side length is `marker_size_mm`. These are the corners
detected by OpenCV and used for alignment. The white `quiet_zone_mm` surrounds
that square on all sides. Changing it only changes the space reserved around
the marker. The margin must cover the quiet zone and the four reserved areas
must fit without overlap.

On the gray 8 mm reference, the top-left marker spans 8–16 mm on both axes.
Its 2 mm quiet zone extends the reserved area to 6–18 mm on both axes.

[`reference_form.yaml`](../configs/templates/reference_form.yaml) is the source of truth for the original marker-only A4 reference. Its editable Word form and print-ready PDF use four 10 mm black markers with their outer edges 8 mm from the page edges, a 2 mm quiet zone, dictionary `DICT_4X4_50`, and IDs 10–13. The smaller gray comparison candidate is configured in [`gradimenti_pratica_2024_gray_8mm.yaml`](../configs/templates/gradimenti_pratica_2024_gray_8mm.yaml): 8 mm markers at the same corner offsets, gray level 96 (`#606060`), same dictionary and IDs. At 150 DPI an 8 mm marker spans about 47 pixels, and all four IDs were decoded from both provided scans after rendering at 150 DPI.

[`Gradimenti_pratica_2024_marked.docx`](../configs/templates/Gradimenti_pratica_2024_marked.docx) and its PDF are derived from the supplied practice questionnaire. The `add_markers_to_form_docx.py` script positions markers at the page corners in header/footer layers, preserving the original body content; it never overwrites the source DOCX. Its separate marker-only configuration is [`gradimenti_pratica_2024_markers.yaml`](../configs/templates/gradimenti_pratica_2024_markers.yaml). Word was used to export the marked DOCX to PDF and its page was visually inspected. A 300 DPI digital render detected all four expected marker IDs. This only checks a clean generated PDF; the actual minimum reliable size still depends on print quality and the company scanner, so scan the PDF at 100% scale before treating 10 mm as validated for production.

To rebuild the assets after changing the reference YAML, install the optional tools and run:

```powershell
python -m pip install -e ".[document-tools,marker-tools]"
python scripts/generate_reference_markers.py
python scripts/export_reference_form_layout.py
python scripts/build_reference_form.py
python scripts/build_reference_form_pdf.py
```

The two supplied samples, [`reference_form_v1_gray_8mm_scanned_150dpi.pdf`](../configs/templates/reference_form_v1_gray_8mm_scanned_150dpi.pdf) and [`reference_form_v1_gray_8mm_scanned_300dpi.pdf`](../configs/templates/reference_form_v1_gray_8mm_scanned_300dpi.pdf), are each rendered by the marker E2E test at 150 DPI. For the 300 DPI source this exercises downsampling to the preferred working resolution. The test saves PNGs and a diagnostics report and verifies that IDs 10–13 are captured in their configured corner quadrants. Run it with `python -m pytest tests/e2e/test_gray_8mm_scanned_marker_workflow.py -v`. The registration E2E test then aligns the 150 DPI scan to the configured canonical page and saves source and canonical overlays, a side-by-side comparison, and a reprojection report under `results/e2e_gray_8mm_fiducial_alignment_150dpi/`; run it with `python -m pytest tests/e2e/test_gray_8mm_registered_scan.py -v`. These examples establish a working happy path, while additional scan conditions are needed to characterize broad reliability.

Unknown fields and unsupported schema versions are rejected to catch misspellings and incompatible templates early.
