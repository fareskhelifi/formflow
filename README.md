# FormFlow

FormFlow is being developed as a configurable, testable pipeline for extracting structured answers from scanned feedback questionnaires. It currently provides versioned YAML template loading and validation, plus PDF rendering and image diagnostics; alignment, recognition, calibration, and export are not implemented yet.

## Environment setup

Use Python 3.11 or newer. From the repository root, create and activate a virtual environment in PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[test]"
```

Run this command in case there is an execution policy error:

```
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

The install is editable so Python imports the package from `src/formflow`. Runtime dependencies are PyYAML for safe template parsing, PyMuPDF for PDF rendering, and Pillow for image representation and diagnostics. The `test` extra installs pytest. The legacy scripts have their own historical dependency list in `old-impl/requirements.txt` and are not imported by the new package.

## Project structure

```text
formflow/
├── AGENTS.md                 # Project mission, architecture, and phase gates
├── README.md
├── pyproject.toml            # Package metadata and pytest configuration
├── configs/templates/        # Example YAML template and real sample PDF
├── docs/                     # Template authoring documentation
├── old-impl/                 # Preserved 2024 extraction scripts and legacy notes
├── results/                  # Local output from end-to-end PDF tests (Git-ignored)
├── src/
│   └── formflow/
│       ├── config/            # Typed models, loader, and schema validation
│       ├── document/          # PDF rendering, diagnostics, and artifact writing
│       └── validation/        # Structured result/status model
└── tests/
    ├── test_package.py       # Package import/version smoke test
    ├── unit/                  # Configuration, diagnostic, and rendering tests
    ├── integration/           # Synthetic PDF rendering workflow tests
    └── e2e/                   # Real sample PDF workflow tests
```

The package uses a `src/` layout. Preprocessing, registration, recognition, calibration, and GUI modules remain out of scope until their phases begin.

## Running tests

With the virtual environment active and the test extra installed:

```powershell
# Run all tests
python -m pytest

# Show every individual test execution
python -m pytest -v

# Run only this test file
python -m pytest tests/unit/test_template_validation.py -v

# Run only the parameterized test, -k match test name with keyword
python -m pytest tests/unit/test_template_validation.py -k invalid_templates -v

# Run the real sample PDF end-to-end rendering test
python -m pytest tests/e2e/test_sample_form_pdf.py -v

# Run only one test by name  
# -v for verbose -> Displays each test name and its result (PASSED/FAILED).
# -s -> Displays print() output directly in the terminal.
python -m pytest tests/unit/test_template_validation.py::test_unknown_fields_are_rejected -v -s

#discover which tests are discovered by pytest 
python -m pytest --collect-only
```

Integration tests create temporary, deterministic PDF files. The end-to-end test renders each PDF in `configs/templates/` and writes PNGs plus diagnostics JSON into its own descriptive, Git-ignored `results/` folder. Reruns replace only artifacts listed in that test's previous report. See [PDF rendering and diagnostics](docs/pdf-rendering.md) for details.

## Legacy implementation

The original practice and theory scripts are preserved under `old-impl/`. Their workflow is interactive and form-specific: select a completed PDF, use a fixed blank-form PDF next to the script, process image-based pages with OpenCV, allow manual correction in a window when recognition is incomplete, and save annotated page images and an XLSX result beside the input. Run the appropriate script from the repository root with:

```powershell
python .\old-impl\LetturaGradimenti_PRATICA_2024.py
# or
python .\old-impl\LetturaGradimenti_TEORIA_2024.py
```

The required blank reference PDFs are not currently present in `old-impl/`; provide the matching `Gradimento_VUOTO_...2024.pdf` next to the chosen script before running it. Install legacy dependencies separately with `python -m pip install -r .\old-impl\requirements.txt`. Those pinned dependencies are retained for reference and are not dependencies of the new `formflow` package.
