"""Immutable editing records for regions that may still need drawing."""

from dataclasses import dataclass

from formflow.config import (
    Option,
    Question,
    QuestionType,
    RecognitionSettings,
    Region,
    SelectionMode,
    TemplateValidationError,
)


@dataclass(frozen=True)
class DraftOption:
    id: str
    region: Region | None = None
    value: int | str | None = None


@dataclass(frozen=True)
class DraftQuestion:
    id: str
    type: QuestionType
    page: int
    region: Region | None = None
    options: tuple[DraftOption, ...] = ()
    selection: SelectionMode | None = None
    recognition: RecognitionSettings | None = None

    @classmethod
    def from_question(cls, question: Question) -> "DraftQuestion":
        options = tuple(DraftOption(o.id, o.region, o.value) for o in question.options)
        return cls(
            question.id, question.type, question.page, question.region,
            options, question.selection, question.recognition,
        )

    def option(self, option_id: str) -> DraftOption:
        for option in self.options:
            if option.id == option_id:
                return option
        raise ValueError(f"Unknown option {option_id!r} in question {self.id!r}")

    def complete(self) -> Question:
        """Only fully drawn records may enter the normal schema validator."""
        if self.region is None:
            raise TemplateValidationError(f"Draw the region for question {self.id!r}")
        if self.type is QuestionType.MULTIPLE_CHOICE and len(self.options) < 2:
            raise TemplateValidationError(f"Question {self.id!r} needs at least two options")
        options = []
        for option in self.options:
            if option.region is None:
                raise TemplateValidationError(f"Draw option {option.id!r} for question {self.id!r}")
            options.append(Option(option.id, option.region, option.value))
        return Question(
            self.id, self.type, self.page, self.region, tuple(options), self.selection, self.recognition,
        )
