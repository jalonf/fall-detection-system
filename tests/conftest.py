"""Fixtures used by all the tests.

Before the tests run, the database of the application is changed to an in-memory SQLite database,
so the tests never use `app.db`. Each test that uses `memory_db` gets new empty tables.
"""

import bcrypt
import pytest

from src.database.connection import db
from src.database.models.fall_event import FallEvent
from src.database.models.patient import Patient
from src.database.models.user import User
from src.domain.roles import CAREGIVER
from src.repositories.fall_repository import FallRepository
from src.repositories.patient_repository import PatientRepository
from src.repositories.user_repository import UserRepository

MODELS = [User, Patient, FallEvent]

# Same pragmas as the application, without WAL (not used in memory)
db.init(":memory:", pragmas={"foreign_keys": 1})


@pytest.fixture
def memory_db():
    """Empty in-memory database with all the tables, deleted after the test."""
    db.connect(reuse_if_open=True)
    db.create_tables(MODELS)
    yield db
    db.close()


@pytest.fixture(autouse=True)
def fast_bcrypt(monkeypatch):
    """Uses 4 bcrypt rounds instead of 12, so the tests are faster."""
    real_gensalt = bcrypt.gensalt
    monkeypatch.setattr(bcrypt, "gensalt", lambda rounds=4, prefix=b"2b": real_gensalt(rounds, prefix))


# The repositories return None if a row cannot be saved. The factories check that it was saved,
# so the test fails here and the type checker knows the result is not None.

@pytest.fixture
def make_user(memory_db):
    """Creates a caregiver account with `UserRepository` (password "Secret1!")."""

    def _make_user(email="ana@example.com", name="Ana", password="Secret1!", role=CAREGIVER) -> User:
        user = UserRepository().create_user(name=name, email=email, phone="+34 600 000 000",
                                            password=password, role=role)
        assert user is not None
        return user

    return _make_user


@pytest.fixture
def make_patient(memory_db):
    """Creates a patient of a caregiver with `PatientRepository`."""

    def _make_patient(caregiver, name="María", risk_level="HIGH", medical_notes=None) -> Patient:
        patient = PatientRepository().create_patient(caregiver, name, risk_level, medical_notes)
        assert patient is not None
        return patient

    return _make_patient


@pytest.fixture
def make_fall(memory_db):
    """Saves a fall of a patient with `FallRepository`."""

    def _make_fall(patient, probability=0.9) -> FallEvent:
        event = FallRepository().create_fall_event(patient, probability)
        assert event is not None
        return event

    return _make_fall
