# Physical scanner samples

Save the scan of the printed `reference_form_v1.pdf` here as
`reference_form_v1_300dpi.pdf`. Use A4, 300 DPI, grayscale or RGB, and PDF
output. Print the source at 100% / actual size. Disable fit-to-page, auto-crop,
resizing, and automatic deskew where the scanner offers those settings. Keep all
four page corners and the surrounding white marker quiet zones in the scan.

The E2E PDF rendering test discovers PDFs in this directory automatically and
renders them at 300 DPI into `results/e2e_<name>_pdf_render_300dpi/`. These scans
are inputs for rendering and later registration tests; fiducial detection is not
implemented yet. Do not add completed forms containing personal feedback unless
they are approved and anonymized.
