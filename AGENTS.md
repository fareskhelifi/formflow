# AGENTS.md — Configurable Feedback Form Extraction

## Project mission

Build a reliable, testable, configurable document-processing pipeline for extracting structured answers from scanned feedback questionnaires.

The system must support these question types initially:

1. `scale`: one selected answer from a fixed ordered set (initially 1–6).
2. `multiple_choice`: one or more selected options.
3. `handwritten`: free-form handwritten feedback inside a defined region.

The company must be able to introduce or remove questions, change question order, and adjust regions by editing a validated template configuration (YAML), without changing extraction-engine code for ordinary layout changes.

The project must not silently accept uncertain recognition. It must preserve evidence and flag ambiguous results for human review.

## Working agreement for the coding agent

- Work in small, reviewable increments. Do not implement the whole system in one pass.
- Read this file and the current project structure before making changes.
- At the start of each task, state the current phase, intended changes, and acceptance criteria.
- Do not move to a later phase until the current phase's required tests pass.
- After each implementation increment, run the relevant tests and report the exact commands and results.
- If tests fail, diagnose and fix them before proceeding. Do not weaken, delete, or skip a test merely to obtain a green result.
- Do not claim a test passed unless it was actually run.
- Prefer deterministic algorithms and explicit configuration over unnecessary machine learning.
- Do not introduce a new dependency without explaining why it is needed.
- Keep computer-vision operations, configuration parsing, question-type strategies, review logic, and export logic separate.
- Avoid hardcoded question coordinates, question IDs, question counts, or question ordering in extraction code.
- Do not use absolute pixel coordinates as the persistent template format.
- Do not silently convert missing or uncertain answers to zero, empty strings, or valid answers.
- Preserve the original input PDF and useful intermediate images/crops for debugging, subject to configurable retention.
- Never overwrite source files.
- Keep public functions typed and documented where useful. Prefer clear names and small functions.
- Add tests for bug fixes and new behavior.
- Do not add a GUI or desktop application until the underlying engine and calibration workflow are stable.

## Core architecture

Keep these responsibilities independent:

1. **Input / rendering** — load PDF files and render pages into images at a controlled DPI.
2. **Preprocessing** — grayscale, thresholding, denoising and image-quality checks.
3. **Registration** — detect page fiducials and map the scanned page into canonical template coordinates.
4. **Template configuration** — load, validate and version YAML definitions.
5. **Region extraction** — crop question regions from normalized pages.
6. **Recognition strategies** — separate implementations for scale OMR, multiple-choice OMR and handwriting OCR.
7. **Validation / confidence** — represent selected, unselected, missing, multiple, ambiguous and unreadable outcomes explicitly.
8. **Review artifacts** — save annotated pages and crops that explain what the engine recognized.
9. **Export** — produce structured JSON first; Excel/CSV can consume the structured result later.
10. **Calibration tooling** — visually inspect a canonical blank form, draw/edit regions, preview overlays and export YAML.

The processing engine should be driven by a template object. It should not contain form-specific branches such as `if question_id == "Q1"`.

## Coordinate system and template rules

### Canonical coordinates

- Define a canonical page size for each template version.
- Store question regions in normalized coordinates in the range `[0.0, 1.0]`, relative to the canonical, perspective-corrected page.
- A region is represented by `x`, `y`, `width`, and `height`, with origin at the top-left.
- Validate that all values are finite, dimensions are positive, and `x + width <= 1` and `y + height <= 1`.
- Convert normalized coordinates to pixels only at crop time, using the actual canonical image width and height.
- Do not store coordinates measured from an uncorrected scan.
- Record the canonical page dimensions and the rendering DPI used by calibration. DPI may change at runtime, but the normalized geometry must remain stable.
- Be explicit about page numbering (use zero-based page indices internally; document this in YAML and tooling).

### Fiducial markers

- Prefer four uniquely identifiable fiducial markers, such as ArUco markers with known IDs, placed near the page corners and outside content regions.
- Marker IDs and their expected canonical corner locations belong in template configuration.
- Do not assume that detecting four arbitrary dark squares is sufficient to determine page orientation.
- Validate marker count, identity, ordering, geometry, reprojection/alignment error and resulting homography before accepting a page.
- If marker detection or alignment quality fails, return a page-level failure/review status. Never continue with guessed coordinates.
- Four corner markers correct planar perspective; they do not guarantee correction of curved paper or local page warping. Treat those as out-of-scope until real scan tests demonstrate the need.
- Keep ORB feature matching as an optional fallback only if explicitly justified and tested; do not silently fall back to unreliable registration.

## YAML template contract

Use a versioned schema. The following is an illustrative starting point; implement and validate a formal schema before relying on it:

```yaml
template:
  id: training_feedback
  version: "1.0"
  page:
    width_mm: 210
    height_mm: 297
    canonical_width_px: 2480
    canonical_height_px: 3508
    page_count: 1
    coordinate_system: normalized_top_left

  registration:
    method: aruco
    dictionary: DICT_4X4_50
    markers:
      - id: 10
        corner: top_left
      - id: 11
        corner: top_right
      - id: 12
        corner: bottom_right
      - id: 13
        corner: bottom_left
    max_reprojection_error_px: 4.0

  questions:
    - id: Q1
      type: scale
      page: 0
      region: { x: 0.15, y: 0.20, width: 0.70, height: 0.06 }
      options: [1, 2, 3, 4, 5, 6]
      selection: single
      recognition:
        method: checkbox_fill_ratio
        min_selected_score: 0.55
        max_unselected_score: 0.18
        review_if_ambiguous: true

    - id: Q2
      type: multiple_choice
      page: 0
      region: { x: 0.15, y: 0.30, width: 0.70, height: 0.12 }
      options:
        - id: A
          region: { x: 0.16, y: 0.31, width: 0.025, height: 0.025 }
        - id: B
          region: { x: 0.16, y: 0.35, width: 0.025, height: 0.025 }
      selection: multiple

    - id: Q3
      type: handwritten
      page: 0
      region: { x: 0.12, y: 0.55, width: 0.76, height: 0.20 }
      recognition:
        language: ita
        engine: configurable
```

Important configuration principles:

- The top-level question `region` defines the overall question area.
- For OMR, individual option/checkbox regions should be explicit in the final schema. Do not infer their positions from a broad question crop unless a tested layout strategy explicitly defines the geometry.
- A scale question may use six explicit option regions, or a documented regular-grid definition that expands deterministically into six regions.
- A multiple-choice question must define each option's checkbox region and whether one or multiple selections are permitted.
- A handwritten question defines the crop to send to a handwriting-recognition adapter.
- Recognition thresholds are configuration parameters with documented meaning and validation bounds. They must be calibrated on representative samples, not guessed and treated as universal.
- Reject unknown question types and unsupported schema versions with actionable errors.
- Validate duplicate question IDs, duplicate option IDs, invalid page references, overlapping/invalid regions where prohibited, missing required fields, and inconsistent selection rules.
- Keep schema validation independent of actual image processing.

## Recognition and result semantics

Do not represent every outcome as a bare number or string.

Use structured results with, at minimum:

- `question_id`
- `question_type`
- `status`
- `value`
- `confidence` or per-option scores where available
- `warnings`
- `source_page`
- `source_region`
- optional crop/evidence reference

Statuses should distinguish at least:

- `recognized`
- `unanswered`
- `multiple_selections` (when a single answer is required)
- `ambiguous`
- `unreadable`
- `processing_error`

For checkbox recognition:

- Exclude the printed checkbox border from the fill measurement.
- Measure ink/mark evidence inside the interior, not simply whether any foreground pixel exists.
- Consider fill ratio and spatial distribution; do not rely solely on the median coordinate of all foreground pixels.
- Handle crosses, ticks, filled marks and pencil marks through tests and calibrated strategies.
- Keep per-option scores so a reviewer can understand the decision.
- Distinguish an intentionally blank response from a failed crop or failed recognition.
- Multiple-choice questions must support both single-selection and multi-selection rules.

For handwriting:

- Define an adapter/interface so OCR engines can be swapped without changing the pipeline.
- Keep OCR optional until the OMR and document geometry are stable.
- Preserve the original handwriting crop and OCR output.
- Treat OCR text as a hypothesis, not guaranteed truth; allow review.
- Do not send company or personal data to external services without explicit approval. Prefer local/on-prem inference unless requirements authorize otherwise.

## Calibration and visual debugging workflow

A calibration tool is a required development capability; a full desktop GUI is not required initially.

The minimum useful workflow:

1. Load the blank reference PDF.
2. Render it using the same rendering and canonicalization settings as production.
3. Show the canonical page in an interactive image viewer.
4. Let the developer draw a rectangle for a question or option region.
5. Assign an ID, question type, page and option metadata.
6. Convert selected pixel coordinates into normalized canonical coordinates.
7. Save/update the YAML file.
8. Reload the YAML through the real schema validator.
9. Draw all configured regions back onto the canonical page with labels and colors by type.
10. Save an annotated preview image for inspection.
11. Crop every configured region and save contact sheets or individual crops.
12. Run recognition against sample completed forms and display result/status/score beside each crop.

The first version may be a small OpenCV mouse-based tool or a simple local script. Keep the calibration logic separate from the extraction engine so it can later be reused by a desktop application.

Do not ask developers to repeatedly guess raw pixel coordinates or edit YAML coordinates by hand.

The calibration tool should also support selecting individual option boxes, not only the outer question rectangle.

## Testing strategy and phase gates

Testing is mandatory at every phase. Use `pytest`. Prefer small synthetic fixtures for deterministic unit tests and a version-controlled, anonymized sample corpus for integration tests.

Do not use real personal feedback data in the repository unless it is explicitly approved and anonymized.

Maintain a test corpus with:

- blank reference template
- correctly completed examples
- empty answers
- crosses, ticks, filled boxes and pencil marks
- multiple selections
- faint marks and noisy scans
- small rotation, translation and scale changes
- perspective distortion
- low-resolution and uneven-lighting examples
- handwritten samples for OCR evaluation

Keep ground-truth annotations for expected answers. Track metrics such as answer accuracy, false-positive rate, false-negative rate, ambiguous/review rate and alignment failure rate.

Use deterministic synthetic transformations to expand tests, but do not treat synthetic data as a replacement for real scanner samples.

### Phase 0 — Repository baseline and project skeleton

Goal:
- Inspect the existing repository and current script.
- Record current behavior and dependencies.
- Establish Python environment, formatting/linting choices, pytest and a minimal CI-ready test command.
- Create the proposed package structure without rewriting recognition logic.

Acceptance:
- Existing script is preserved in a clearly identified legacy location or otherwise retained unchanged.
- Project imports successfully.
- `pytest` runs successfully.
- A README explains setup and test commands.
- No extraction behavior is claimed as implemented yet.

### Phase 1 — Domain model and template configuration

Goal:
- Define typed models for templates, pages, regions, questions, options and results.
- Define and validate the YAML schema.
- Create one small example template and invalid-template fixtures.

Acceptance:
- Valid YAML loads into typed models.
- Invalid coordinates, duplicate IDs, unknown question types, missing fields and invalid page references fail with useful messages.
- Tests cover each validation rule.
- No image recognition is required yet.

### Phase 2 — PDF rendering and image diagnostics

Goal:
- Render PDF pages consistently into images at configurable DPI.
- Inspect page count, dimensions, color mode and image quality.
- Save diagnostic outputs.

Acceptance:
- Tests cover valid PDFs, multiple pages, invalid PDFs and rendering dimensions.
- Rendering is deterministic for the same settings.
- No question extraction is required yet.

### Phase 3 — Fiducial detection and canonical alignment

Goal:
- Detect configured markers and map scanned pages to canonical template dimensions.
- Validate marker identities, geometry and alignment quality.
- Generate side-by-side and overlay diagnostics.

Acceptance:
- Tests use known marker positions and controlled rotation, translation, scale and perspective transformations.
- Alignment error is measured against known reference points.
- Missing, duplicated, misidentified or geometrically invalid markers fail safely.
- Do not proceed if alignment is not sufficiently reliable on representative scans.

### Phase 4 — Region extraction and calibration tool

Goal:
- Convert normalized YAML regions to pixel crops from canonical pages.
- Build the initial visual calibration workflow.
- Generate annotated page previews and crop outputs.

Acceptance:
- Round-trip test: draw a region in the viewer, save YAML, reload it and reproduce the same region within rounding tolerance.
- Every crop is inside page bounds and matches expected dimensions.
- Preview labels and regions correspond to YAML.
- Test multiple pages and multiple questions.
- Developers can define question and individual option regions without manually calculating pixel coordinates.

### Phase 5 — OMR strategies

Goal:
- Implement scale and multiple-choice recognition as separate strategies using configured option regions.
- Add fill measurement, border exclusion, per-option scores and ambiguity handling.

Acceptance:
- Unit tests cover empty, selected, ambiguous and multiple-mark cases.
- Integration tests cover the supported mark styles and scan variations in the sample corpus.
- Recognition returns explicit statuses and evidence, not just a guessed answer.
- Thresholds are configurable and validated.
- Measure false positives and false negatives against ground truth.

### Phase 6 — Handwriting recognition adapter

Goal:
- Define a stable handwriting OCR interface and implement a locally executable baseline only after evaluating suitable engines and dependencies.

Acceptance:
- OCR can be enabled/disabled through configuration.
- Input crop and output text are preserved as review evidence.
- Tests cover blank regions, unreadable/low-quality crops and representative handwriting samples.
- Report character/word error metrics on a labeled evaluation set.
- No external data transmission without explicit authorization.

### Phase 7 — End-to-end pipeline and export

Goal:
- Orchestrate rendering, alignment, region extraction, OMR/OCR, validation and structured output.
- Process batches and isolate page-level failures.

Acceptance:
- End-to-end tests use representative multi-page PDFs.
- Output maps every result to its template version and question ID.
- Failures and uncertain answers are not silently converted to valid answers.
- JSON output is stable and documented.
- Excel/CSV export is tested separately from recognition.

### Phase 8 — Human review and operational hardening

Goal:
- Provide an operator-friendly way to review flagged answers and correct them.
- Record corrections separately from raw machine output.
- Add logging, performance measurements and operational documentation.

Acceptance:
- A reviewer can inspect the original page and relevant crop, accept or correct a result, and retain an audit trail.
- Original recognition output is not overwritten by human corrections.
- Batch failures are recoverable and reported.
- Privacy, retention and deployment assumptions are documented.

### Phase 9 — Optional desktop template editor

Only after the engine, schema and calibration workflow are stable:

- Reuse the same configuration schema and validation code.
- Provide visual page/region editing.
- Validate page bounds, overlaps, option geometry and marker layout before saving.
- Preview crops and sample extraction results.
- Never duplicate recognition logic in the UI.

## Recommended initial repository structure

Adapt to existing conventions rather than moving files unnecessarily. A reasonable target is:

```text
project/
├── AGENTS.md
├── README.md
├── pyproject.toml
├── configs/
│   ├── templates/
│   │   └── example_feedback.yaml
│   └── schema/
├── docs/
│   ├── architecture.md
│   ├── template-authoring.md
│   └── testing.md
├── src/
│   └── formflow/
│       ├── __init__.py
│       ├── cli.py
│       ├── config/
│       │   ├── loader.py
│       │   ├── models.py
│       │   └── validator.py
│       ├── document/
│       │   ├── pdf_renderer.py
│       │   ├── preprocessing.py
│       │   └── registration.py
│       ├── regions/
│       │   ├── geometry.py
│       │   └── extractor.py
│       ├── recognition/
│       │   ├── base.py
│       │   ├── scale_omr.py
│       │   ├── multiple_choice_omr.py
│       │   └── handwriting.py
│       ├── validation/
│       │   └── results.py
│       ├── calibration/
│       │   ├── selector.py
│       │   └── preview.py
│       └── export/
│           ├── json_export.py
│           └── excel_export.py
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── fixtures/
│   └── golden/
└── scripts/
    └── calibrate_template.py
```

## Initial implementation boundaries

For the first task, do not implement OMR, OCR, fiducial registration, a GUI, or a complete pipeline.

Start with Phase 0 only:

1. Inspect the repository and current code.
2. Report the existing structure and technical debt relevant to the new architecture.
3. Propose the minimal project skeleton and dependency changes.
4. Preserve the legacy script.
5. Add the test setup and a minimal passing test.
6. Update README with environment setup and test instructions.

Wait for the developer to review the Phase 0 result before starting Phase 1.

## Definition of done for every phase

A phase is complete only when:

- Its acceptance criteria are met.
- Relevant automated tests pass.
- The full existing test suite passes.
- Lint/type checks configured for the project pass, where applicable.
- New configuration or behavior is documented.
- Known limitations are recorded.
- The developer receives a concise summary of changed files, commands run, test results and remaining risks.

Never trade correctness for speed. When a real-world scan exposes a failure, add it as a regression fixture before changing the algorithm.
