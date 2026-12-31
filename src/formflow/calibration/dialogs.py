"""Tk question metadata form. Option and region edits remain in the session."""

import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from formflow.calibration.drafts import DraftQuestion
from formflow.calibration.session import CalibrationSession
from formflow.config import QuestionType, SelectionMode


class QuestionDialog(simpledialog.Dialog):
    """Create or edit one question, preserving existing options when possible."""

    def __init__(
        self, parent: tk.Tk, session: CalibrationSession, page_index: int, question: DraftQuestion | None,
    ) -> None:
        self.session = session
        self.question = question
        self.page_index = page_index
        super().__init__(parent, "Edit question" if question else "Add question")

    def body(self, master: tk.Frame) -> ttk.Entry:
        q = self.question
        recognition = q.recognition if q else None
        self.identifier = tk.StringVar(self, q.id if q else "")
        self.kind = tk.StringVar(self, q.type.value if q else QuestionType.SCALE.value)
        self.page = tk.StringVar(self, str(self.page_index + 1))
        self.selection = tk.StringVar(self, q.selection.value if q and q.selection else "multiple")
        self.language = tk.StringVar(self, (recognition.language if recognition else None) or "ita")
        self.engine = tk.StringVar(self, (recognition.engine if recognition else None) or "configurable")
        identifier = ttk.Entry(master, textvariable=self.identifier)
        kind = ttk.Combobox(master, textvariable=self.kind, state="readonly", values=[t.value for t in QuestionType])
        page = ttk.Spinbox(master, from_=1, to=self.session.page_count, textvariable=self.page)
        self.mode = ttk.Combobox(master, textvariable=self.selection, values=[s.value for s in SelectionMode])
        self.lang = ttk.Entry(master, textvariable=self.language)
        self.adapter = ttk.Entry(master, textvariable=self.engine)
        fields = [
            ("Question ID", identifier), ("Type", kind), ("Page (1-based)", page),
            ("Choice selection", self.mode), ("Language", self.lang), ("Engine label", self.adapter),
        ]
        for row, (label, field) in enumerate(fields):
            ttk.Label(master, text=label).grid(row=row, column=0, sticky="w", padx=8, pady=6)
            field.grid(row=row, column=1, sticky="ew", padx=8, pady=6)
        kind.bind("<<ComboboxSelected>>", self._sync_fields)
        self._sync_fields()
        return identifier

    def _sync_fields(self, event=None) -> None:
        kind = QuestionType(self.kind.get())
        self.mode.configure(state="readonly" if kind is QuestionType.MULTIPLE_CHOICE else "disabled")
        if kind is QuestionType.SCALE:
            self.selection.set("single")
        for field in (self.lang, self.adapter):
            field.configure(state="normal" if kind is QuestionType.HANDWRITTEN else "disabled")

    def validate(self) -> bool:
        """Only dismiss the form after an accepted session change."""
        kind = QuestionType(self.kind.get())
        q = self.question
        try:
            page = int(self.page.get())
            if not 1 <= page <= self.session.page_count:
                raise ValueError(f"Choose a page from 1 to {self.session.page_count}")
            if kind is QuestionType.HANDWRITTEN and not (self.language.get().strip() and self.engine.get().strip()):
                raise ValueError("Handwriting requires a language and engine label")
            if q and kind is not q.type and not messagebox.askyesno(
                "Change type?", "Changing type resets the options and recognition settings. Continue?", parent=self,
            ):
                return False
            self.session.put_question(
                self.identifier.get(), kind, page - 1, previous_id=q.id if q else None,
                selection=SelectionMode(self.selection.get()) if kind is QuestionType.MULTIPLE_CHOICE else None,
                language=self.language.get().strip(), engine=self.engine.get().strip(),
            )
        except ValueError as error:
            messagebox.showerror("Check question", str(error), parent=self)
            return False
        self.result = self.identifier.get()
        return True
