"""FallAlert: the data of the fall alert e-mail."""

from dataclasses import dataclass


@dataclass(frozen=True)
class FallAlert:
    """Information about a fall that is sent to the caregiver.

    Attributes:
        patient_name: Name of the person who fell (the user's name if there is no patient).
        medical_notes: Medical notes of the patient, or "Sin notas".
        probability: Probability (0-1) given by the model.
        timestamp: Date and time of the fall, already formatted.
        snapshot: JPEG of the frame of the fall (only kept in memory, never saved), or None.
    """

    patient_name: str
    medical_notes: str
    probability: float
    timestamp: str
    snapshot: bytes | None = None
