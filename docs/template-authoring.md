# Template authoring

Templates use YAML schema version `1.0`. The validated example is [`configs/templates/example_feedback.yaml`](../configs/templates/example_feedback.yaml). Load one with `formflow.config.load_template(path)`; invalid input raises `TemplateValidationError` with a field path and reason.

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

The schema also requires four uniquely identified ArUco markers with one marker at each configured corner and a positive maximum reprojection error. This phase validates configuration only; marker detection, image alignment, and question recognition are not implemented.

Unknown fields and unsupported schema versions are rejected to catch misspellings and incompatible templates early.
