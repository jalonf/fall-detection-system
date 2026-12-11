"""Unit tests of the health questionnaire and the user roles (`src/domain/`)."""

from types import SimpleNamespace

import pytest

from src.domain import questionnaire as q
from src.domain.roles import (
    ADMINISTRATOR,
    CAREGIVER,
    MEDICAL_STAFF,
    ROLES,
    SIGNUP_ROLES,
    is_admin,
)

# ------------------------------------------------------------------ questionnaire

# Questions that must be answered in each section (a CHECK left empty already means "no").
EXPECTED_REQUIRED = {
    "patient": ["age", "sex_female"],
    "condition": ["self_rated_health", "activity_limitation", "pain_level", "physical_activity"],
    "activities": ["walk_500m_difficulty", "stairs_difficulty", "sit_stand_difficulty", "bathing_difficulty",
                   "heavy_chores_difficulty", "concentration_difficulty", "vision_difficulty",
                   "hearing_difficulty"],
    "conditions": [],
    "medication": ["n_prescribed_med_types"],
}


@pytest.mark.parametrize("section", q.SECTIONS, ids=lambda section: section.key)
def test_required_questions_per_section(section):
    """Each section requires its CHOICE and NUMBER questions, in the order of the form."""
    required = [question.key for question in q.questions_in(section) if question.required]
    assert required == EXPECTED_REQUIRED[section.key]


def test_only_check_questions_are_optional():
    """CHECK questions are optional; CHOICE and NUMBER ones are required."""
    for question in q.QUESTIONS:
        assert question.required == (question.kind != q.CHECK)


def test_sections_split_the_questions_without_gaps():
    """Each question is in only one section, and the sections keep the order of the questions."""
    by_section = [question for section in q.SECTIONS for question in q.questions_in(section)]
    assert by_section == list(q.QUESTIONS)


def test_question_keys_are_unique():
    """Each question is a different model feature."""
    keys = [question.key for question in q.QUESTIONS]
    assert len(keys) == len(set(keys))


def test_choice_questions_have_numeric_options():
    """Each CHOICE has at least two options, each one with a different number for the model."""
    for question in q.QUESTIONS:
        if question.kind == q.CHOICE:
            values = [value for _, value in question.options]
            assert len(values) >= 2
            assert len(values) == len(set(values))
            assert all(isinstance(value, int | float) for value in values)


def test_number_questions_have_a_valid_range():
    """Each NUMBER has a minimum lower than its maximum, and the age starts at 65 like in the risk dataset."""
    for question in q.QUESTIONS:
        if question.kind == q.NUMBER:
            assert question.minimum < question.maximum
    age = next(question for question in q.QUESTIONS if question.key == "age")
    assert age.minimum == 65


# ------------------------------------------------------------------ roles

def test_is_admin_only_for_administrators():
    """`is_admin` is True only for the administrator role."""
    assert is_admin(SimpleNamespace(role=ADMINISTRATOR)) is True
    assert is_admin(SimpleNamespace(role=CAREGIVER)) is False
    assert is_admin(SimpleNamespace(role=MEDICAL_STAFF)) is False


def test_is_admin_without_a_role():
    """Anything without a role (or None) is not an administrator."""
    assert is_admin(None) is False
    assert is_admin(object()) is False


def test_sign_up_never_offers_the_administrator_role():
    """Sign-up only offers the monitoring roles, and all of them are valid roles."""
    assert ADMINISTRATOR not in SIGNUP_ROLES
    assert set(SIGNUP_ROLES) < set(ROLES)
