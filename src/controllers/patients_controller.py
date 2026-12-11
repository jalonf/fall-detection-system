"""Controller of the Patients page: list, add and delete patients."""

import logging

from PySide6.QtCore import QObject, Slot

from src.ai.risk_assessor import RiskAssessor
from src.domain.monitoring_profiles import DEFAULT_RISK_LEVEL
from src.dtos.patient_form_data import PatientFormData
from src.repositories.patient_repository import PatientRepository
from src.strings import Messages

logger = logging.getLogger(__name__)

# Used if the risk level cannot be calculated (the strictest monitoring)
FALLBACK_RISK_LEVEL = DEFAULT_RISK_LEVEL


class PatientsController(QObject):
    """Handles the Patients page (`PatientsPage`) of a caregiver.

    The risk level of each new patient is calculated here from the health questionnaire.

    Args:
        page: The Patients page.
        caregiver: The signed-in caregiver. They can only see and change their own patients.
    """

    def __init__(self, page, caregiver):
        super().__init__()
        self.page = page
        self.caregiver = caregiver
        self.patient_repo = PatientRepository()
        self.risk_assessor = RiskAssessor()
        self.page.add_requested.connect(self.add_patient)
        self.page.delete_requested.connect(self.delete_patient)

    @Slot()
    def refresh(self) -> None:
        """Loads the caregiver's patients into the page."""
        self.page.set_patients(self.patient_repo.get_summaries(self.caregiver))

    def _assess_risk(self, answers: dict[str, float]) -> str:
        """Calculates the patient's risk level, or uses the strictest one if it fails."""
        try:
            return self.risk_assessor.assess(answers).level
        except Exception:   # the patient is added anyway (missing model, wrong answers...)
            logger.exception("The risk level could not be calculated; using %s to be safe", FALLBACK_RISK_LEVEL)
            return FALLBACK_RISK_LEVEL

    @Slot(object)      # PatientFormData
    def add_patient(self, data: PatientFormData) -> None:
        """Calculates the new patient's risk level and saves the patient."""
        risk_level = self._assess_risk(data.risk_answers)
        patient = self.patient_repo.create_patient(self.caregiver, data.name, risk_level, data.medical_notes)
        if patient is None:
            self.page.show_error(Messages.PATIENT_NOT_SAVED)
            return
        logger.info("Patient added with risk level %s", risk_level)
        self.refresh()
        self.page.show_patient_added(patient.name, risk_level)

    @Slot(int)
    def delete_patient(self, patient_id: int) -> None:
        """Deletes a patient and their saved falls."""
        patient = self.patient_repo.get_patient(patient_id, self.caregiver)
        name = patient.name if patient is not None else ""
        if not self.patient_repo.delete_patient(patient_id, self.caregiver):
            self.page.show_error(Messages.PATIENT_NOT_DELETED)
            return
        self.refresh()
        self.page.show_patient_deleted(name)
