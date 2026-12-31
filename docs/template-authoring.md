# Template authoring

Templates use YAML schema version `1.1`. The questionnaire example is [`configs/templates/example_feedback.yaml`](../configs/templates/example_feedback.yaml); the blank registration reference is [`configs/templates/reference_form.yaml`](../configs/templates/reference_form.yaml). Load one with `formflow.config.load_template(path)`; invalid input raises `TemplateValidationError` with a field path and reason.

## Coordinate and page rules

- Regions are normalized rectangles with top-left origin: `x`, `y`, `width`, and `height` are in `[0.0, 1.0]`, and the rectangle must fit on the canonical page.
- `page` is a zero-based index and must be less than `page.page_count`.
- `canonical_width_px` and `canonical_height_px` define the canonical raster dimensions. `rendering_dpi` records the calibration rendering DPI; geometry remains normalized.
- Top-level question regions on the same page may not overlap. Each option region must fit inside its parent question region; option regions within one question may not overlap.

## Question definitions

- `scale` uses exactly six ordered values, `1` through `6`, each with an explicit option region, and requires `selection: single`.
- `multiple_choice` defines at least two options by unique string `id`, each with an explicit region. Set `selection` to `single` or `multiple`.
- `handwritten` defines a region and recognition `language` and `engine` labels. The engine label is configuration only; OCR is not implemented in this phase.
- Optional checkbox recognition scores are bounded from `0` to `1`. `max_unselected_score` must be lower than `min_selected_score`. These settings require calibration on representative scans and are not universal thresholds.

The schema requires four uniquely identified ArUco markers with one marker at each corner, a supported dictionary, IDs within that dictionary's capacity, physical marker size, edge margin, quiet zone, and positive maximum reprojection error. Marker regions are derived in normalized page coordinates from the page size and physical layout. Question regions cannot overlap a marker or its quiet zone. A blank reference template may use an empty `questions` list. Phase 3 adds configured marker detection and canonical perspective alignment; question recognition remains out of scope. See [registration design and diagnostics](registration.md).

## Printable fiducial reference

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
