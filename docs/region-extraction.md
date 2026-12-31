# In-memory region extraction

`RegionExtractor` reads one registered page at a time. It returns question
and checkbox images in memory, without interpreting marks, reading handwriting
or saving files.

## Inputs

Use a [confirmed schema 1.2 layout](template-authoring.md#calibration-and-extraction-readiness)
for the document being processed. Construction checks the schema, review
fingerprint and pixel bounds once, then groups questions by page. A legacy,
draft, incomplete or changed template fails before any crops are made.

The supplied gray 8 mm scan has a marker-only configuration. Its real question
layout still needs calibration. The [integration test](../tests/integration/test_region_extraction.py)
builds a separate synthetic questionnaire and a matching layout for testing.

## Process a document

```python
from formflow.config import load_template
from formflow.document import FiducialRegistrar, PdfRenderer
from formflow.regions.extractor import RegionExtractor


def inspect_document(pdf_path, template_path):
    template = load_template(template_path)
    extractor = RegionExtractor(template)
    registrar = FiducialRegistrar(template)
    document = PdfRenderer().render(pdf_path, dpi=150)
    if document.page_count != template.page.page_count:
        raise ValueError("Check the PDF page count against the selected template")

    for page in document.pages:
        registration = registrar.register(page.image)
        result = extractor.extract_page(registration, page_index=page.page_index)
        if not result.succeeded:
            print(result.page_index, result.failure_reason, result.message)
            continue
        for question in result.questions:
            print(question.question_id, question.question_type.value, question.image.size)
            for option in question.options:
                print(option.option_id, option.value, option.image.size)
```

Use the same template for registration and extraction. Pass the original
`RegistrationResult` and the zero-based page index from the renderer. The
caller is responsible for matching the correct template and page order.
The extractor checks registration status and canonical dimensions. It cannot
identify a substituted page with the same dimensions. Keep
`registration.registered_page` free of annotations.

## Results

- `PageExtraction` reports the page index, status, failure reason, message and
  questions in their original template order. Check `succeeded` even when
  the tuple is empty. A reviewed page without questions can succeed.
- `ExtractedQuestion` includes the ID, question type, normalized region,
  pixel bounds, image and options. Handwritten questions have no options.
- `ExtractedOption` includes the option ID, configured value, normalized
  region, pixel bounds and image. Scale options retain their numeric values.
  Multiple-choice options use their IDs and have `value=None`.

All [pixel bounds](template-authoring.md#canonical-pixel-bounds) refer to the
full canonical page. Right and bottom are exclusive. Each crop is a separate
Pillow image in the original mode. Editing an option image leaves its parent
question and the registered page intact. The extractor retains no page images
between calls. The current PDF renderer still holds the rendered document in
memory, so release unneeded results as processing proceeds.

## Failure handling

An invalid page index raises `ValueError`. Passing a raw image or diagnostic
object raises `TypeError`. Page failures return `review_required` with **no
partial crops**, even when earlier questions on the page were already cropped.

| Failure reason | Meaning |
| --- | --- |
| `registration_failed` | Registration requested review or reported a failure. Inspect its original diagnostics. |
| `missing_canonical_page` | Registration reported success without an image. |
| `canonical_size_mismatch` | The registered dimensions disagree with the confirmed template. |
| `crop_failed` | A crop failed or had unexpected dimensions. The message identifies the question and any affected option. |
