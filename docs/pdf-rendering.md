# PDF rendering and diagnostics

`PdfRenderer.render(path, dpi=300, color_mode=ColorMode.RGB)` loads a PDF read-only and returns a `RenderedDocument`. Page indices are zero-based. Each `RenderedPage` contains a Pillow image and `PageDiagnostics`. Use `ColorMode.GRAYSCALE` to request a one-channel `L` image.

The renderer rejects invalid, encrypted, and empty PDFs. A missing input path raises `FileNotFoundError`; invalid rendering options raise `ValueError`. This layer does not preprocess, register, crop, or recognize pages.

## Page-by-page rendering

`PdfRenderer.iter_pages(path, dpi=150)` yields one independent `RenderedPage`
per request in zero-based order. It uses the same rendering and diagnostics
as `render()`, which collects the iterator into a `RenderedDocument` for callers
that need all pages and the page count together.

```python
from contextlib import closing
from formflow.document import PdfRenderer

with closing(PdfRenderer().iter_pages("form.pdf", dpi=150)) as pages:
    for page in pages:
        print(page.page_index, page.image.size, page.diagnostics.warnings)
```

Opening and input validation happen on the first request. The PDF closes when
the iterator finishes or rendering raises an error. Use `closing` as above
when the caller might break out of the loop or raise during processing.
Already yielded images remain usable after the document closes. To bound
memory consumption, consume each page and release its images and crops
instead of accumulating references. A later page can fail after earlier
pages have been delivered.

## Diagnostics

Each page records pixel width and height, output mode, DPI, mean luminance, luminance standard deviation, dynamic range, and the ratio of pixels whose luminance is at most 64. `uniform_image` is reported when every pixel has the same luminance. These measurements describe the rendered raster; they are not a decision about whether a questionnaire is valid or readable.

## Saving output

`ImageArtifactWriter.write(document, output_dir)` writes `page_0000.png` and subsequent page files plus `render_diagnostics.json`. By default it refuses to overwrite existing files. Pass `overwrite=True` only for a dedicated output folder: it replaces files named by the prior FormFlow report and removes stale page images from that report. It refuses to overwrite unrelated files. The input PDF is never modified. The JSON report stores only the source filename, page count, image diagnostics, and generated page filenames.

The synthetic integration tests build PDFs in temporary directories, render at known DPIs, save artifacts, compare repeat renders, and verify that source bytes are unchanged. The end-to-end test also renders every PDF in `configs/templates/` at 150 DPI. Each input gets a persistent, descriptive folder under `results/`; rerunning the test replaces that test's prior artifacts. `results/` outputs are ignored by Git because they are generated from source PDFs.
