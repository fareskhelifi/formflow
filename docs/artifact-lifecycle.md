# Diagnostic artifact storage

Rendering and registration return in-memory results. Build overlays only
when needed. Call a writer explicitly to save diagnostic images and a report.
Each writer selects the images and defines its own JSON format.

| Writer | Ownership report | Entries in `artifact_files` |
| --- | --- | --- |
| `ImageArtifactWriter` | `render_diagnostics.json` | Numbered page PNGs only |
| `RegistrationArtifactWriter` | `registration_report.json` | Available registration PNGs and the report itself |
| `RegionArtifactWriter` | `page_0000_extraction_report.json` for page zero | Requested PNGs for that page only |

Use a dedicated directory for each reusable debug run. All three writers can use
the same directory in sequence. By default, existing targets cause an error.
With `overwrite=True`, the shared `ArtifactPublisher` checks the prior report's
format, schema version, and permitted names before replacing any files.
It refuses unlisted targets and symbolic links. The rendering writer also
protects the source PDF during replacement and cleanup.

The publisher stages all PNGs and JSON in a temporary directory under the
destination. A staging failure leaves previous outputs intact. It publishes
the images first, then the report, and finally removes obsolete images listed
in the previous report. For example, a failed registration rerun clears the
old canonical page and comparison image. Temporary files are cleaned up on
normal exit and on exceptions.

## Extraction diagnostics

Each page has its own report so a streamed rerun can update one page without
deleting another page's crops. The report records the status, failure details,
full IDs, normalized regions, half-open pixel bounds, and requested filenames.
Omitted PNGs have a null filename. Crop filenames use the page number, short
ASCII prefixes and a digest of each original ID. Duplicate output paths fail
before publication. Inspect the JSON to map names back to IDs.

Debug reruns require `overwrite=True`. A failed page can replace a previous
success report and clear stale crops. A page that is never visited on a
shorter or interrupted run keeps its previous files. Use a fresh directory
for a different input or page count.

For manual review, choose a unique directory once per document and attempt.
Pass `review=True` to every region write there. This uses a distinct report
format, rejects overwriting and prevents later debug writes from claiming
the same page. For example, given an extraction result and a writer,

```python
from pathlib import Path
from uuid import uuid4

review_dir = Path("results/review") / uuid4().hex
writer.write(result, review_dir, review=True)
```

Only the region writer understands this review flag. Other writers should
also use that unique directory with their default overwrite protection.

## Operational limits

- Publication happens one file at a time. An interruption during publication
  can leave mixed results, and a cleanup failure can leave stale files. Inspect
  the directory after a failure and retry in a fresh directory if necessary.
- Use one writer at a time per directory. There is no locking or rollback.
  New files use a non-replacing rename on Windows and require hard-link
  support on POSIX.
- The report establishes ownership by filename. It cannot detect manual
  edits to previously managed files or infer that debug files need review.
  Keep review evidence in a separate directory per document and attempt,
  with overwriting disabled. Reserve reusable folders for disposable diagnostics.
- Images can contain personal feedback. Limit access and retain only what
  is needed. The Git-ignored `results/` directory has no automatic expiry.
