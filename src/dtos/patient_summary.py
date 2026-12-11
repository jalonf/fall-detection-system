"""PatientSummary: a patient as shown in the Patients page and in the patient selector."""

import datetime
from dataclasses import dataclass


@dataclass(frozen=True)
class PatientSummary:
    """A patient with the data the interface shows.

    Attributes:
        id: Id of the patient in the database.
        name: Full name.
        risk_level: "LOW", "MEDIUM" or "HIGH".
        medical_notes: Medical notes, or "".
        added_at: When the patient was added.
        fall_count: Number of falls saved for the patient.
        last_fall_at: Date of the last fall, or None.
    """

    id: int
    name: str
    risk_level: str
    medical_notes: str
    added_at: datetime.datetime
    fall_count: int = 0
    last_fall_at: datetime.datetime | None = None
