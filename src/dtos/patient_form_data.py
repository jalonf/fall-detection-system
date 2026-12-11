"""PatientFormData: data that the new patient form sends to the controller."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class PatientFormData:
    """Data of the new patient form.

    Attributes:
        name: Full name of the patient.
        medical_notes: Optional medical notes ("" if empty).
        risk_answers: Answers to the health questionnaire, by feature name. They are used
            to calculate the risk level.
    """

    name: str
    medical_notes: str = ""
    risk_answers: dict[str, float] = field(default_factory=dict)
