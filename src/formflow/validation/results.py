"""Structured result semantics shared by future recognition strategies."""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from formflow.config.models import QuestionType, Region


class ResultStatus(str, Enum):
    """Machine processing outcome for a single configured question."""

    RECOGNIZED = "recognized"
    UNANSWERED = "unanswered"
    MULTIPLE_SELECTIONS = "multiple_selections"
    AMBIGUOUS = "ambiguous"
    UNREADABLE = "unreadable"
    PROCESSING_ERROR = "processing_error"


@dataclass(frozen=True)
class QuestionResult:
    """Recognized value plus provenance and optional evidence references."""

    question_id: str
    question_type: QuestionType
    status: ResultStatus
    value: Any
    source_page: int
    source_region: Region
    confidence: float | None = None
    option_scores: dict[str, float] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()
    evidence_ref: str | None = None
