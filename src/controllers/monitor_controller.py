"""Controller of the monitoring page for caregivers and medical staff."""

import logging

from PySide6.QtCore import Slot

from src.controllers.base_monitor_controller import BaseMonitorController
from src.repositories.patient_repository import PatientRepository

logger = logging.getLogger(__name__)


class MonitorController(BaseMonitorController):
    """Monitoring controller for caregivers and medical staff.

    It monitors the patient chosen in the view: the camera uses that patient's risk level, and
    each fall is saved for them and e-mailed to the user. The patient is read from the database
    when monitoring starts. Patients are managed by `PatientsController`.

    Args:
        view: The MonitorView (monitoring page) it drives.
        current_user: The signed-in caregiver.
    """

    def __init__(self, view, current_user):
        super().__init__(view, current_user, patient=None)
        self.patient_repo = PatientRepository()

    @Slot(int)
    def start_camera(self, camera_index):
        """Starts monitoring the patient chosen in the view (a patient is required)."""
        if self.video_thread is None:      # the patient cannot change during a session
            patient_id = self.view.selected_patient_id()
            self.patient = None if patient_id is None else self.patient_repo.get_patient(patient_id, self.user)
        if self.patient is None:
            logger.warning("Monitoring not started: the user has no patient selected")
            return
        super().start_camera(camera_index)
