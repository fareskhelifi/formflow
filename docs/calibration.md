# Calibrating a questionnaire

Use the developer viewer when creating a template or revising its layout.
Document processing reuses the saved configuration. Calibration runs locally
and never interprets answers.

## Launch

Use the [project setup](../README.md#environment-setup). The viewer uses
Tkinter from a Python installation with Tcl/Tk, Pillow ImageTk and the existing
`marker-tools` extra for registration. Keep `opencv-python-headless` installed.
No additional OpenCV package is needed. A graphical desktop is required only
for the viewer. To check for Tk support, run `python -m tkinter` and close
the demonstration window. On Windows, enable Tcl/Tk in the Python installer
if it is missing.

From the repository root in PowerShell, use a fresh working file for practice.

```powershell
python scripts/calibrate_template.py `
  --pdf configs/templates/reference_form_v1_gray_8mm_scanned_150dpi.pdf `
  --template configs/templates/gradimenti_pratica_2024_gray_8mm.yaml `
  --dpi 150 `
  --output results/calibration-practice.yaml
```

The PDF must be a blank reference for the selected template. Its page count
and marker layout must match. The viewer registers every page before opening.
A failed registration stops the session. Check the reported zero-based page,
marker IDs and [registration diagnostics](registration.md) before retrying.
The session retains the clean canonical images for navigation. Each RGB page
at 2480 × 3508 occupies about 25 MiB, plus display buffers.

The CLI defaults to 150 DPI. For the supplied scan, registration creates a
2480 × 3508 canonical page with a 300 DPI template reference. The saved
`source_rendering_dpi` records 150. Use the gray 8 mm layout for this PDF.
The existing example questionnaire uses different markers and illustrative regions.

## Draw and inspect

1. Select **Add question**. Supply a unique ID, type and page. The viewer
   numbers pages from 1. YAML and Python use zero-based indices.
2. Select the question row. Drag between opposite corners of the entire
   question area in either direction. A second drag replaces that box.
   **Escape** cancels a drag. **Clear box** preserves the entry.
3. Configure the response areas using the table below. Select each option
   row and draw its own box on the full page, inside the question.
4. Use **+**, **−** and **Fit** for zoom. Scroll with the wheel or scrollbars.
   Toggle **Show regions** to inspect the clean page. The thumbnail displays
   a clean crop of the selected box. **Inspect crop** opens a larger view.
5. Use **Edit ID / details** to rename entries, change type, move a question
   to a page or update metadata. Changing type resets incompatible option and
   recognition settings after a prompt. Moving a question retains its normalized
   boxes. Check their placement on the destination page. **Remove** deletes
   a question and its options, deletes a choice or clears a fixed scale slot.

| Question type | Required details |
| --- | --- |
| Scale | Six slots with ordered values 1–6 are created automatically. Draw each box. Selection is single. |
| Multiple choice | Choose single or multiple. Use **Add option** for at least two unique option IDs and draw each checkbox. |
| Handwritten | Draw one writing area. Language and engine labels default to `ita` and `configurable`. No OCR runs. |

Red rows flag undrawn regions. Incomplete or invalid questions with a
drawable outline appear in red. Gray dashed boxes mark protected fiducial
areas. Use **Validate** for the exact validation error. Valid question and
option colors are listed in the [preview guide](region-extraction.md#optional-previews-and-crop-files).
The viewer preserves existing recognition settings on same-type edits.

## Review and save

- **Save** and **Save as** write a structurally valid layout. Finish drawing
  any incomplete entries first. Incomplete edits exist only in memory. A
  draft may contain no questions and cannot be used for extraction.
- Choose **Mark page reviewed** on each page after inspecting its entries,
  even on intentionally empty pages. Editing a region or metadata clears
  confirmation and resets review for the affected pages.
- Choose **Confirm & save** when the whole form has been checked. Confirmation
  requires at least one question. It records a fingerprint of the layout.
  The software cannot detect a question that was never entered.
- A schema 1.1 source always requires a new output file. For a schema 1.2
  source, the viewer can replace only the file opened for editing or its
  most recent saved copy. Replacement requires an explicit prompt. A changed
  file is protected by a revision check. Use **Save as** to preserve your edits
  elsewhere if the original changed. Avoid concurrent editors.
- The PDF stays unchanged. No preview PNGs or crops are saved by the viewer.
  Use the [optional artifact writer](artifact-lifecycle.md#extraction-diagnostics)
  separately if diagnostic evidence is needed.

To edit a saved layout, launch again with the same PDF and the saved YAML.

```powershell
python scripts/calibrate_template.py --pdf configs/templates/reference_form_v1_gray_8mm_scanned_150dpi.pdf --template results/calibration-practice.yaml --dpi 150
```

Opening a layout starts a new draft review in memory. The file stays unchanged
until you save. Saving a draft over a previously confirmed layout requires
fresh confirmation before extraction. Keep disposable checks under `results/`
and save fully reviewed reusable templates separately under `configs/templates/`.

## Coordinate precision

The viewport uses the actual resized width and height independently. It
accounts for centering and scroll offsets, rounds each edge to the nearest
canonical pixel, and rejects out-of-page or empty selections. The saved
geometry is normalized. Integer canonical edges round-trip through YAML
exactly. At 50% zoom, a one-pixel display step spans two canonical pixels,
so choosing the nearest display edge can introduce one canonical pixel of
error. Fit mode on a small monitor can introduce more. Zoom to 100% or above
for precise checkboxes. Zoom is capped at 200% and 20 million display pixels.

## Manual acceptance procedure

Use a disposable output file. Do not treat this partial exercise as a
calibration of the full company questionnaire.

1. Launch the example. Check that the entire page initially fits, the four
   protected corners align, and no output exists yet.
2. Add a scale and draw its question area. Attempt to validate with a missing
   option. Verify a specific warning, then draw all six options.
3. Zoom, scroll, and draw a box backwards. Compare its clean thumbnail with
   the original page. Hide and restore overlays. Verify the crop stays clean.
4. Add a multiple-choice question and two options. Rename one and change
   selection mode. Try a duplicate ID and an option outside its parent.
   Correct both errors and inspect the saved positions after reopening.
5. Add a handwritten region. Clear, redraw and inspect it. Check removal of
   an unwanted entry. Validate, mark the page reviewed, then redraw a box.
   Verify that confirmation is blocked until the page is reviewed again.
6. With a matching multi-page PDF and template, use **Previous** and **Next**.
   Check that each page shows its own entries. Confirm that skipping a page
   prevents confirmation, including a page with no questions.
7. Review all pages and confirm to a temporary file. Reopen, compare labels
   and boxes, edit a region and use **Save as**. Check that the first layout
   and the original PDF are unchanged. Cancel a replacement to check the prompt.
