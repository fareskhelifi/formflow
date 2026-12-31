"""Headless editing, review and confirmation of registered template pages."""

from collections.abc import Iterable
from contextlib import closing
from dataclasses import replace
from pathlib import Path

from PIL import Image

from formflow.calibration.drafts import DraftOption, DraftQuestion
from formflow.config import (
    QuestionType,
    RecognitionSettings,
    SelectionMode,
    Template,
    TemplateSnapshot,
    TemplateValidationError,
    confirm_calibration,
    create_calibration_draft,
    open_template,
    save_template,
)
from formflow.config.serializer import validate_template_model
from formflow.config.readiness import validate_response_regions
from formflow.document import FiducialRegistrar, PdfRenderer, RegistrationResult
from formflow.regions.extractor import crop_region
from formflow.regions.geometry import PageSize, PixelBounds, normalized_to_pixel_bounds, pixel_bounds_to_normalized
from formflow.regions.preview import RegionKey, RegionOutline, RegionPreviewBuilder


def _check_id(identifier: str) -> None:
    if not identifier or identifier.strip() != identifier:
        raise ValueError("Provide a nonempty ID without leading or trailing spaces")


class CalibrationSession:
    """Keep edits separate from the validated template and clean reference images."""

    def __init__(
        self, template: Template, registrations: Iterable[RegistrationResult], *, source_rendering_dpi: int,
    ) -> None:
        self._base = create_calibration_draft(template, source_rendering_dpi=source_rendering_dpi)
        self._pages: list[RegistrationResult] = []
        for index, result in enumerate(registrations):
            if index >= template.page.page_count:
                raise ValueError("Reference PDF has more pages than the template")
            page = result.registered_page
            if not result.succeeded or result.failure_reason is not None or page is None:
                raise ValueError(f"Page {index} failed registration: {result.message or 'no usable image'}")
            if page.size != self.size:
                raise ValueError(f"Page {index} has incorrect canonical dimensions")
            self._pages.append(result)
        if len(self._pages) != template.page.page_count:
            raise ValueError("Reference PDF has fewer pages than the template")
        self._questions = tuple(DraftQuestion.from_question(q) for q in template.questions)
        self._reviewed: set[int] = set()
        self._snapshot: TemplateSnapshot | None = None
        self._confirmed: Template | None = None
        self._dirty = False

    @classmethod
    def open(cls, pdf: Path | str, template_path: Path | str, *, dpi: int = 150) -> "CalibrationSession":
        """Register all reference pages once. Reopened layouts start a fresh review."""
        snapshot = open_template(template_path)
        registrar = FiducialRegistrar(snapshot.template)
        with closing(PdfRenderer().iter_pages(pdf, dpi=dpi)) as pages:
            registrations = (registrar.register(page.image) for page in pages)
            session = cls(snapshot.template, registrations, source_rendering_dpi=dpi)
        session._snapshot = snapshot
        return session

    @property
    def size(self) -> PageSize:
        return self._base.page.canonical_width_px, self._base.page.canonical_height_px

    @property
    def page_count(self) -> int:
        return len(self._pages)

    @property
    def questions(self) -> tuple[DraftQuestion, ...]:
        return self._questions

    @property
    def reviewed_pages(self) -> frozenset[int]:
        return frozenset(self._reviewed)

    @property
    def confirmed(self) -> bool:
        return self._confirmed is not None

    @property
    def dirty(self) -> bool:
        return self._dirty

    @property
    def editable_path(self) -> Path | None:
        """Legacy templates can only be saved to a new file."""
        if self._snapshot and self._snapshot.template.schema_version == "1.2":
            return self._snapshot.path
        return None

    def _check_page(self, index: int) -> None:
        if type(index) is not int or not 0 <= index < self.page_count:
            raise ValueError(f"Page index must be in 0..{self.page_count - 1}")

    def question(self, question_id: str) -> DraftQuestion:
        for question in self.questions:
            if question.id == question_id:
                return question
        raise ValueError(f"Unknown question {question_id!r}")

    def _change(self, old: DraftQuestion | None, new: DraftQuestion | None) -> None:
        if old == new:
            return
        if new is None:
            self._questions = tuple(q for q in self.questions if q != old)
        elif old is None:
            self._questions += (new,)
        else:
            self._questions = tuple(new if q == old else q for q in self.questions)
        self._reviewed.difference_update(q.page for q in (old, new) if q is not None)
        self._confirmed = None
        self._dirty = True

    def put_question(
        self, question_id: str, kind: QuestionType, page_index: int, *,
        previous_id: str | None = None, selection: SelectionMode | None = None,
        language: str | None = None, engine: str | None = None,
    ) -> None:
        """Add or edit metadata. Changing type resets incompatible option definitions."""
        self._check_page(page_index)
        _check_id(question_id)
        old = self.question(previous_id) if previous_id is not None else None
        if any(q.id == question_id and q != old for q in self.questions):
            raise ValueError(f"Duplicate question ID {question_id!r}")
        existing = old if old is not None and old.type is kind else None
        options = existing.options if existing else ()
        recognition = existing.recognition if existing else None
        if kind is QuestionType.SCALE:
            if selection not in (None, SelectionMode.SINGLE):
                raise ValueError("A scale requires single selection")
            selection = SelectionMode.SINGLE
            if existing is None:
                options = tuple(DraftOption(str(i), value=i) for i in range(1, 7))
        elif kind is QuestionType.MULTIPLE_CHOICE:
            selection = selection or (existing.selection if existing else SelectionMode.MULTIPLE)
            if not isinstance(selection, SelectionMode):
                raise ValueError("Choose single or multiple selection")
        elif kind is QuestionType.HANDWRITTEN:
            if selection is not None:
                raise ValueError("Handwriting cannot have a selection mode")
            recognition = recognition or RecognitionSettings(language="ita", engine="configurable")
            recognition = replace(
                recognition,
                language=language if language is not None else recognition.language,
                engine=engine if engine is not None else recognition.engine,
            )
        else:
            raise ValueError("Unknown question type")
        self._change(old, DraftQuestion(
            question_id, kind, page_index, old.region if old else None, options, selection, recognition,
        ))

    def put_option(self, question_id: str, option_id: str, *, previous_id: str | None = None) -> None:
        """Add a multiple-choice option or rename an existing checkbox without losing its box."""
        question = self.question(question_id)
        _check_id(option_id)
        if any(o.id == option_id and o.id != previous_id for o in question.options):
            raise ValueError(f"Duplicate option ID {option_id!r}")
        if previous_id is not None:
            old = question.option(previous_id)
            options = tuple(replace(o, id=option_id) if o == old else o for o in question.options)
        elif question.type is QuestionType.MULTIPLE_CHOICE:
            options = (*question.options, DraftOption(option_id))
        else:
            raise ValueError("Only multiple-choice questions accept additional options")
        self._change(question, replace(question, options=options))

    def remove(self, key: RegionKey) -> None:
        """Remove a question or choice. Fixed scale slots can only have their boxes cleared."""
        question_id, option_id = key
        question = self.question(question_id)
        if option_id is None:
            self._change(question, None)
        elif question.type is QuestionType.SCALE:
            self.set_bounds(key, None)
        else:
            option = question.option(option_id)
            self._change(question, replace(question, options=tuple(o for o in question.options if o != option)))

    def set_bounds(self, key: RegionKey, bounds: PixelBounds | None) -> None:
        """Draw, redraw or clear a question or option using full canonical page edges."""
        question_id, option_id = key
        question = self.question(question_id)
        region = pixel_bounds_to_normalized(bounds, self.size) if bounds is not None else None
        if option_id is None:
            self._change(question, replace(question, region=region))
        else:
            option = question.option(option_id)
            options = tuple(replace(o, region=region) if o == option else o for o in question.options)
            self._change(question, replace(question, options=options))

    def _validate(self, questions: Iterable[DraftQuestion]) -> Template:
        complete = tuple(q.complete() for q in questions)
        validated = validate_template_model(replace(self._base, questions=complete))
        if complete:
            validate_response_regions(validated)
        return validated

    def validate(self) -> Template:
        """Build a strict schema 1.2 draft. This never implies human review."""
        return self._validate(self.questions)

    def review_page(self, page_index: int) -> None:
        """Record explicit review only after validating the selected page."""
        self._check_page(page_index)
        self._validate(q for q in self.questions if q.page == page_index)
        self._reviewed.add(page_index)

    def confirm(self) -> Template:
        """Confirm the exact current revision after every page has been reviewed."""
        self._confirmed = confirm_calibration(self.validate(), reviewed_pages=self._reviewed)
        self._dirty = True
        return self._confirmed

    def save(self, path: str | Path, *, overwrite: bool = False) -> TemplateSnapshot:
        """Save the current revision, respecting the original file snapshot."""
        if overwrite and self.editable_path is None:
            raise ValueError("Save the layout to a new file to preserve the original template")
        snapshot = save_template(
            self._confirmed or self.validate(), path, overwrite=overwrite, original=self._snapshot,
        )
        self._snapshot = snapshot
        self._dirty = False
        return snapshot

    def crop(self, key: RegionKey) -> Image.Image | None:
        """Inspect one drawn box on the clean reference, even during incomplete edits."""
        question_id, option_id = key
        q = self.question(question_id)
        region = q.region if option_id is None else q.option(option_id).region
        if region is None:
            return None
        return crop_region(self._pages[q.page].registered_page, region)[1]

    def clean_page(self, page_index: int) -> Image.Image:
        """Return a disposable clean copy for inspection without labels."""
        self._check_page(page_index)
        return self._pages[page_index].registered_page.copy()

    def preview(self, page_index: int, selected: RegionKey | None = None) -> Image.Image:
        """Show drawable regions, highlighting incomplete questions and invalid layouts."""
        self._check_page(page_index)
        outlines = []
        invalid = set()
        questions = [q for q in self.questions if q.page == page_index]
        for index, q in enumerate(questions):
            try:
                self._validate([q])
            except TemplateValidationError:
                invalid.add((q.id, None))
            for other in questions[:index]:
                if q.region and other.region and q.region.overlaps(other.region):
                    invalid.update(((q.id, None), (other.id, None)))
            items = [(None, q.region), *((o.id, o.region) for o in q.options)]
            for option_id, region in items:
                if region is not None:
                    try:
                        normalized_to_pixel_bounds(region, self.size)
                    except ValueError:
                        continue  # Subpixel boxes from existing YAML need redrawing.
                    outlines.append(RegionOutline((q.id, option_id), q.type, region))
        return RegionPreviewBuilder(self._base).build(
            self._pages[page_index], page_index, selected=selected, invalid=invalid, outlines=outlines,
        )
