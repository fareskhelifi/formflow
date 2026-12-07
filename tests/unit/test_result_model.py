"""Tests for the structured result domain model."""

from formflow.config import QuestionType, Region
from formflow.validation import QuestionResult, ResultStatus


def test_question_result_retains_status_value_and_provenance() -> None:
    region = Region(x=0.1, y=0.2, width=0.3, height=0.04)
    result = QuestionResult(
        question_id="Satisfaction",
        question_type=QuestionType.SCALE,
        status=ResultStatus.AMBIGUOUS,
        value=None,
        source_page=0,
        source_region=region,
        option_scores={"1": 0.12, "2": 0.48},
        warnings=("Two options have similar scores",),
        evidence_ref="crops/page_0_satisfaction.png",
    )

    assert result.status is ResultStatus.AMBIGUOUS
    assert result.value is None
    assert result.source_region is region
    assert result.option_scores["2"] == 0.48
    assert result.evidence_ref == "crops/page_0_satisfaction.png"
