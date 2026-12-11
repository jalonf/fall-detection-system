"""Integration tests of `PatientRepository` on an in-memory SQLite database."""

import pytest

from src.database.models.fall_event import FallEvent
from src.database.models.patient import Patient
from src.repositories.patient_repository import PatientRepository


@pytest.fixture
def repo(memory_db):
    """A repository working on the in-memory database."""
    return PatientRepository()


@pytest.fixture
def ana(make_user):
    """A caregiver."""
    return make_user(email="ana@example.com", name="Ana")


@pytest.fixture
def luis(make_user):
    """Another caregiver."""
    return make_user(email="luis@example.com", name="Luis")


def test_create_patient(repo, ana):
    """A new patient is linked to the caregiver with its risk level, and the notes have no extra spaces."""
    patient = repo.create_patient(ana, "María", "MEDIUM", medical_notes="  vértigo  ")
    assert patient is not None
    stored = Patient.get_by_id(patient.id)
    assert stored.caregiver_id == ana
    assert (stored.name, stored.risk_level, stored.medical_notes) == ("María", "MEDIUM", "vértigo")


def test_patient_of_an_unknown_caregiver_is_not_saved(repo, memory_db):
    """A patient whose caregiver is not in the database is rejected (foreign key) and returns None."""
    assert repo.create_patient(9999, "María", "HIGH") is None
    assert Patient.select().count() == 0


def test_delete_reports_a_database_failure(repo, ana, make_patient, monkeypatch):
    """If the database fails while deleting, `delete_patient` returns False and the patient stays."""
    maria = make_patient(ana, "María")

    def failing_delete(self, *args, **kwargs):
        raise RuntimeError("disk I/O error")

    monkeypatch.setattr(Patient, "delete_instance", failing_delete)
    assert repo.delete_patient(maria.id, ana) is False
    assert Patient.get_or_none(Patient.id == maria.id) is not None


def test_empty_notes_are_stored_as_null(repo, ana):
    """Notes left empty are stored as NULL."""
    patient = repo.create_patient(ana, "María", "LOW", medical_notes="")
    assert patient is not None
    assert Patient.get_by_id(patient.id).medical_notes is None


def test_a_caregiver_can_have_several_patients(repo, ana, make_patient):
    """A caregiver has any number of patients (1:N), listed oldest first."""
    for name in ("María", "José", "Carmen"):
        make_patient(ana, name)
    summaries = repo.get_summaries(ana)
    assert [summary.name for summary in summaries] == ["María", "José", "Carmen"]
    assert all(summary.medical_notes == "" for summary in summaries)


def test_summaries_count_the_falls_of_each_patient(repo, ana, make_patient, make_fall):
    """Each summary has the number of falls and the last one. Patients without falls are also listed."""
    maria = make_patient(ana, "María")
    make_patient(ana, "José", "LOW")
    make_fall(maria, 0.8)
    latest = make_fall(maria, 0.9)

    by_name = {summary.name: summary for summary in repo.get_summaries(ana)}
    assert by_name["María"].fall_count == 2
    assert by_name["María"].last_fall_at == latest.timestamp
    assert by_name["José"].fall_count == 0
    assert by_name["José"].last_fall_at is None


def test_a_caregiver_only_lists_their_own_patients(repo, ana, luis, make_patient):
    """The list of a caregiver never has the patients of another caregiver."""
    make_patient(ana, "María")
    make_patient(luis, "Pedro", "LOW")
    assert [summary.name for summary in repo.get_summaries(ana)] == ["María"]
    assert [summary.name for summary in repo.get_summaries(luis.id)] == ["Pedro"]   # also by id


def test_a_caregiver_cannot_read_another_caregivers_patient(repo, ana, luis, make_patient):
    """Reading the patient of another caregiver returns None, as if it did not exist."""
    pedro = make_patient(luis, "Pedro", "LOW")
    assert repo.get_patient(pedro.id, ana) is None
    assert repo.get_patient(pedro.id, luis) == pedro


def test_a_caregiver_cannot_delete_another_caregivers_patient(repo, ana, luis, make_patient):
    """Deleting the patient of another caregiver fails and the patient is not changed."""
    pedro = make_patient(luis, "Pedro", "LOW")
    assert repo.delete_patient(pedro.id, ana) is False
    assert Patient.get_or_none(Patient.id == pedro.id) is not None


def test_delete_a_missing_patient(repo, ana):
    """Deleting a patient that does not exist returns False."""
    assert repo.delete_patient(9999, ana) is False


def test_delete_removes_the_patient_and_their_falls(repo, ana, make_patient, make_fall):
    """Deleting a patient also deletes their falls, and only theirs."""
    maria = make_patient(ana, "María")
    jose = make_patient(ana, "José", "LOW")
    make_fall(maria, 0.8)
    make_fall(jose, 0.7)

    assert repo.delete_patient(maria.id, ana) is True
    assert Patient.get_or_none(Patient.id == maria.id) is None
    assert FallEvent.select().where(FallEvent.patient_id == maria.id).count() == 0
    assert FallEvent.select().where(FallEvent.patient_id == jose.id).count() == 1
