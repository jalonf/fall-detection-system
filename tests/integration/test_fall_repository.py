"""Integration tests of `FallRepository` on an in-memory SQLite database."""

import datetime

import pytest

from src.database.models.fall_event import FallEvent
from src.database.models.patient import Patient
from src.repositories.fall_repository import FallRepository


@pytest.fixture
def patient(make_user, make_patient):
    """A patient of a caregiver."""
    return make_patient(make_user(), "María")


def test_create_fall_event(memory_db, patient):
    """A fall is stored for the patient with its probability, a timestamp and no e-mail sent yet."""
    # FallEvent stores naive local times (datetime.now), so the test compares with the same.
    before = datetime.datetime.now()
    event = FallRepository().create_fall_event(patient, 0.87)
    after = datetime.datetime.now()
    assert event is not None

    stored = FallEvent.get_by_id(event.id)
    assert stored.patient_id == patient
    assert stored.prediction_probability == pytest.approx(0.87)
    assert stored.notification_sent is False
    assert before <= stored.timestamp <= after
    assert list(patient.falls) == [stored]


def test_mark_notification_sent(patient, make_fall):
    """Marking a stored fall as notified saves the flag in the database."""
    event = make_fall(patient)
    FallRepository().mark_notification_sent(event)
    assert FallEvent.get_by_id(event.id).notification_sent is True


def test_mark_notification_sent_survives_a_database_failure(patient, make_fall, monkeypatch):
    """If the flag cannot be saved, the error is logged and not raised (the alert thread goes on)."""
    event = make_fall(patient)

    def failing_save(self, *args, **kwargs):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(FallEvent, "save", failing_save)
    FallRepository().mark_notification_sent(event)   # must not raise
    monkeypatch.undo()
    assert FallEvent.get_by_id(event.id).notification_sent is False


def test_a_fall_of_an_unknown_patient_is_not_stored(memory_db):
    """A fall of a patient that is not in the database is rejected (foreign key) and returns None."""
    ghost = Patient(id=9999, name="Ghost")   # never saved
    assert FallRepository().create_fall_event(ghost, 0.9) is None
    assert FallEvent.select().count() == 0
