# FormFlow

FormFlow renders scanned feedback questionnaires one page at a time, aligns pages using ArUco markers, and extracts question and option images in memory from a confirmed YAML template. The optional Tkinter calibration viewer lets developers draw regions and review clean crops. Answer recognition and export are planned for later phases.

## Environment setup

Use Python 3.11 or newer. From the repository root, create and activate a virtual environment in PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[test,document-tools,marker-tools]"
```

Run this command in case there is an execution policy error:

```
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

The install is editable so Python imports the package from `src/formflow`. Core dependencies are PyYAML for safe template parsing, PyMuPDF for PDF rendering, and Pillow for image representation and diagnostics. The `test` extra installs pytest. Fiducial registration uses the optional `marker-tools` extra (OpenCV); it is imported only when a registrar is constructed. The legacy scripts have their own historical dependency list in `old-impl/requirements.txt` and are not imported by the new package.

## Project structure

```text
formflow/
├── AGENTS.md                 # Project mission, architecture, and phase gates
├── README.md
├── pyproject.toml            # Package metadata and pytest configuration
├── configs/templates/        # YAML templates, reference DOCX/PDF, marker PNG assets, sample PDF
├── docs/                     # Templates, rendering, registration, and artifact policies
├── old-impl/                 # Preserved 2024 extraction scripts and legacy notes
├── results/                  # Local output from end-to-end PDF tests (Git-ignored)
├── scripts/                  # Calibration launcher and reference form utilities
├── src/
│   └── formflow/
│       ├── artifacts/         # Shared staging, publication, and cleanup
│       ├── calibration/       # Editing session, viewport mapping, and optional Tk viewer
│       ├── config/            # Template validation, readiness, and safe YAML persistence
│       ├── document/          # PDF rendering, ArUco registration, diagnostics, and artifacts
│       ├── regions/           # Geometry, extraction, previews, and optional artifacts
│       └── validation/        # Structured result/status model
└── tests/
    ├── test_package.py       # Package import/version smoke test
    ├── unit/                  # Configuration, geometry, registration, and artifact tests
    ├── integration/           # PDF workflows, calibrated YAML round trips, and extraction
    ├── e2e/                   # Real scans and synthetic questionnaire workflows
    └── fixtures/scans/        # Place the 300 DPI physical reference scan here
```

See [canonical coordinates](docs/template-authoring.md#canonical-pixel-bounds) for
rounding and crop conventions. See [diagnostic artifact storage](docs/artifact-lifecycle.md)
for safe reruns and retention of review evidence.

The blank marker reference form is defined by `configs/templates/reference_form.yaml`; its editable DOCX and print-ready PDF are in the same folder. Four 10 mm black ArUco markers sit 8 mm from the page edges, using `DICT_4X4_50` and IDs 10–13. The smaller 8 mm gray (#606060) candidate keeps the same corner placement and IDs: see `reference_form_v1_gray_8mm.pdf`, `Gradimenti_pratica_2024_marked_gray_8mm.docx`, and `gradimenti_pratica_2024_gray_8mm.yaml`. Both supplied scans (150 DPI and 300 DPI) retain all four configured IDs when rendered at 150 DPI. The 150 DPI sample also passes canonical alignment with a maximum marker reprojection error below the template's 4 px limit. This validates the sample geometry, not curved-page correction or broad scanner variability. The original `Gradimenti_pratica_2024_MODIFICATO.docx` is preserved. See [registration design and diagnostics](docs/registration.md) and [the print and scan instructions](docs/template-authoring.md#printable-fiducial-reference).

## Template configuration

Schema `1.1` remains available for registration. Schema `1.2` adds drafts,
explicit confirmation and layout change detection. The [template authoring guide](docs/template-authoring.md#calibration-and-extraction-readiness)
explains how to create a draft, check extraction readiness and replace an
opened configuration safely. The example questionnaire uses illustrative
coordinates. The real scan still needs visual calibration.

## Interactive calibration

From the repository root in an activated environment, launch the viewer with
the 150 DPI reference scan and its matching gray marker layout.

```powershell
python scripts/calibrate_template.py --pdf configs/templates/reference_form_v1_gray_8mm_scanned_150dpi.pdf --template configs/templates/gradimenti_pratica_2024_gray_8mm.yaml --dpi 150 --output results/calibration-practice.yaml
```

Add a question, select a row and drag on the page. Draw each option separately.
Review every page before confirming. To reopen a saved layout, pass its YAML
as `--template`. See [calibration and manual acceptance](docs/calibration.md)
for zoom controls, safe saving, and how to verify the result.

## In-memory region extraction

Use the [region extraction guide](docs/region-extraction.md) to pass a successful
registration result to `RegionExtractor`. It returns independent Pillow images
for every configured question and option on one page. No artifact writer is required.
The [two-page integration test](tests/integration/test_region_extraction.py)
demonstrates the workflow with a synthetic PDF and a confirmed template.

Use [page-by-page rendering](docs/pdf-rendering.md#page-by-page-rendering) to
avoid retaining an entire document's rasters. The [preview and crop example](docs/region-extraction.md#optional-previews-and-crop-files)
shows how to save selected diagnostics. The synthetic 150 DPI test writes
two page previews, clean crops, and per-page JSON reports in
`results/e2e_synthetic_region_artifacts_150dpi/`.

## Running tests

With the virtual environment active and the test extra installed:

```powershell
# Run all tests
python -m pytest

# Show every individual test execution
python -m pytest -v

# Run only this test file
python -m pytest tests/unit/test_template_validation.py -v

# Test region extraction and the YAML-to-crop round trip
python -m pytest tests/unit/test_region_extractor.py tests/integration/test_region_extraction.py tests/integration/test_template_persistence.py -v

# Run only the parameterized test, -k match test name with keyword
python -m pytest tests/unit/test_template_validation.py -k invalid_templates -v

# Run the real sample PDF end-to-end rendering test
python -m pytest tests/e2e/test_sample_form_pdf.py -v

# Run only one test by name  
# -v for verbose -> Displays each test name and its result (PASSED/FAILED).
# -s -> Displays print() output directly in the terminal.
python -m pytest tests/unit/test_template_validation.py::test_unknown_fields_are_rejected -v -s

# discover which tests are discovered by pytest
python -m pytest --collect-only

# Run end to end tests
pytest -m e2e

# Test the supplied 150 DPI and 300 DPI gray-marker scans at the preferred 150 DPI
python -m pytest tests/e2e/test_gray_8mm_scanned_marker_workflow.py -v

# Test marker detection and canonical alignment on the 150 DPI scan
python -m pytest tests/e2e/test_gray_8mm_registered_scan.py -v

# Inspect the two-page synthetic form, previews, and clean crops
python -m pytest tests/e2e/test_streaming_region_artifacts.py -v
```

Rebuild the reduced reference markers and reference form after changing their validated template:

```powershell
python scripts/generate_reference_markers.py
python scripts/export_reference_form_layout.py
python scripts/build_reference_form.py
python scripts/build_reference_form_pdf.py
```

Create a fresh marked copy of the provided practice form (the source is read-only):

```powershell
python scripts/add_markers_to_form_docx.py
```

Generate the smaller gray comparison candidate without changing the black baseline:

```powershell
python scripts/generate_reference_markers.py --template configs/templates/gradimenti_pratica_2024_gray_8mm.yaml --output-dir configs/templates/marker_assets_gray_8mm --gray-level 96
```

Export that derived DOCX to PDF with Word using **File → Export → Create PDF/XPS**. Print at 100% scale and scan without auto-cropping or resizing. The digital PDF has been checked at 300 DPI; a physical scanner sample is still needed to establish the smallest reliable marker size for your scanner.

The scanned marker test renders both supplied scans at 150 DPI, verifies configured IDs and corner assignments, and writes PNGs plus diagnostics reports into per-input, Git-ignored `results/` folders. The registration E2E test additionally produces the canonical page, source overlay, canonical marker overlay, side-by-side comparison, and reprojection report under `results/e2e_gray_8mm_fiducial_alignment_150dpi/`; reruns replace that test's prior artifacts. See [PDF rendering and diagnostics](docs/pdf-rendering.md) and [registration design and diagnostics](docs/registration.md).

## Legacy implementation

The original practice and theory scripts are preserved under `old-impl/`. Their workflow is interactive and form-specific: select a completed PDF, use a fixed blank-form PDF next to the script, process image-based pages with OpenCV, allow manual correction in a window when recognition is incomplete, and save annotated page images and an XLSX result beside the input. Run the appropriate script from the repository root with:

```powershell
python .\old-impl\LetturaGradimenti_PRATICA_2024.py
# or
python .\old-impl\LetturaGradimenti_TEORIA_2024.py
```

The required blank reference PDFs are not currently present in `old-impl/`; provide the matching `Gradimento_VUOTO_...2024.pdf` next to the chosen script before running it. Install legacy dependencies separately with `python -m pip install -r .\old-impl\requirements.txt`. Those pinned dependencies are retained for reference and are not dependencies of the new `formflow` package.
