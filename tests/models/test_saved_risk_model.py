"""Tests of the saved Random Forest risk model (`RiskAssessor` in `src/ai/risk_assessor.py`)."""

import joblib
import pytest

from src.ai.risk_assessor import RiskAssessor
from src.domain import questionnaire as q
from src.domain.monitoring_profiles import RISK_LEVELS
from src.dtos.risk_result import RiskResult
from src.paths import RISK_MODEL

pytestmark = pytest.mark.models


def _answers(pick) -> dict[str, float]:
    """A complete questionnaire: `pick` chooses the answer of each question (first or last option)."""
    answers = {}
    for question in q.QUESTIONS:
        if question.kind == q.CHOICE:
            answers[question.key] = pick([value for _, value in question.options])
        elif question.kind == q.NUMBER:
            answers[question.key] = pick([question.minimum, question.maximum])
        else:
            answers[question.key] = pick([0, 1])
    return answers


HEALTHY = _answers(min)   # youngest, no difficulty, no condition, no medication...
FRAIL = _answers(max)     # oldest, cannot do any activity, every condition...


@pytest.fixture(scope="module")
def assessor():
    """One assessor for the module (the model file is read the first time it is used)."""
    return RiskAssessor()


def test_questionnaire_asks_exactly_what_the_model_needs():
    """The questionnaire's keys are the saved model's features, no more and no fewer."""
    saved = joblib.load(RISK_MODEL)
    assert {question.key for question in q.QUESTIONS} == set(saved["features"])
    assert saved["levels"] == list(RISK_LEVELS)


@pytest.mark.parametrize("answers", [HEALTHY, FRAIL], ids=["healthy", "frail"])
def test_complete_questionnaire_gives_a_valid_level(assessor, answers):
    """A complete questionnaire gives one of the three levels and a probability between 0 and 1."""
    result = assessor.assess(answers)
    assert isinstance(result, RiskResult)
    assert result.level in RISK_LEVELS
    assert 0.0 <= result.probability <= 1.0


def test_a_frail_patient_has_a_higher_risk_than_a_healthy_one(assessor):
    """The frailest answers give a higher probability and level than the healthiest ones."""
    healthy, frail = assessor.assess(HEALTHY), assessor.assess(FRAIL)
    assert frail.probability > healthy.probability
    assert RISK_LEVELS.index(frail.level) >= RISK_LEVELS.index(healthy.level)
    assert frail.level == "HIGH"


def test_answer_order_does_not_matter(assessor):
    """The answers are reordered to the model's columns, so the order they come in does not matter."""
    reversed_answers = dict(reversed(list(FRAIL.items())))
    shuffled, ordered = assessor.assess(reversed_answers), assessor.assess(FRAIL)
    assert shuffled.level == ordered.level
    assert shuffled.probability == pytest.approx(ordered.probability)   # the trees may sum in another order


def test_missing_answers_are_rejected(assessor):
    """A questionnaire without some answers raises `ValueError` naming them."""
    answers = dict(HEALTHY)
    del answers["age"]
    with pytest.raises(ValueError, match="age"):
        assessor.assess(answers)
