# PDF rendering and diagnostics

`PdfRenderer.render(path, dpi=300, color_mode=ColorMode.RGB)` loads a PDF read-only and returns a `RenderedDocument`. Page indices are zero-based. Each `RenderedPage` contains a Pillow image and `PageDiagnostics`. Use `ColorMode.GRAYSCALE` to request a one-channel `L` image.

The renderer rejects invalid, encrypted, and empty PDFs. A missing input path raises `FileNotFoundError`; invalid rendering options raise `ValueError`. This layer does not preprocess, register, crop, or recognize pages.

## Diagnostics

Each page records pixel width and height, output mode, DPI, mean luminance, luminance standard deviation, dynamic range, and the ratio of pixels whose luminance is at most 64. `uniform_image` is reported when every pixel has the same luminance. These measurements describe the rendered raster; they are not a decision about whether a questionnaire is valid or readable.

## Saving output

`ImageArtifactWriter.write(document, output_dir)` writes `page_0000.png` and subsequent page files plus `render_diagnostics.json`. By default it refuses to overwrite existing files. Pass `overwrite=True` only for a dedicated output folder: it replaces files named by the prior FormFlow report and removes stale page images from that report. It refuses to overwrite unrelated files. The input PDF is never modified. The JSON report stores only the source filename, page count, image diagnostics, and generated page filenames.

The synthetic integration tests build PDFs in temporary directories, render at known DPIs, save artifacts, compare repeat renders, and verify that source bytes are unchanged. The end-to-end test also renders every PDF in `configs/templates/` at 150 DPI. Each input gets a persistent, descriptive folder under `results/`; rerunning the test replaces that test's prior artifacts. `results/` outputs are ignored by Git because they are generated from source PDFs.
