"""Monitoring page for caregivers and medical staff, with a patient selector.

The risk level of the chosen patient decides the camera settings and the fall model. While
monitoring is running the selector is locked, so the patient cannot change.

The dashboard (`CaregiverDashboardView`) gives the page the list of patients with `set_patients`.
The controller reads the chosen patient with `selected_patient_id()`.
"""

from __future__ import annotations

from PySide6.QtCore import Slot

from src.dtos.patient_summary import PatientSummary
from src.strings import Monitor
from src.views.base_monitor_view import BaseMonitorView, camera_profile
from src.views.components.common.badge import Badge, risk_badge
from src.views.components.common.inputs import Combo
from src.views.components.monitor.context_bar import ContextBar
from src.views.monitor_state import RUNNING, MonitorState

SETTINGS_PATIENT = "monitor/patient"
_PATIENT_COMBO_WIDTH = 220


class MonitorView(BaseMonitorView):
    """Monitoring page for caregivers and medical staff."""

    CAN_ANALYSE_FILES = False

    # ------------------------------------------------------------------ construction
    def _make_context_bar(self) -> ContextBar:
        self._levels: dict[int, str] = {}
        self.patient_combo = Combo(size="sm", width=_PATIENT_COMBO_WIDTH, accessible_name=Monitor.PATIENT_COMBO)
        self.patient_combo.setToolTip(Monitor.PATIENT_COMBO_TIP)
        self.risk_badge = Badge("", "neutral")
        return ContextBar(Monitor.STRIP_PATIENT, self.patient_combo, self.risk_badge)

    def _connect_extras(self) -> None:
        self.patient_combo.currentIndexChanged.connect(self._on_patient_chosen)
        self.set_patients([])

    # ------------------------------------------------------------------ state
    def _set_state(self, state: MonitorState) -> None:
        super()._set_state(state)
        self._refresh_lock()

    def _refresh_lock(self) -> None:
        """The selector is enabled only if there are patients and monitoring is not running."""
        self.patient_combo.setEnabled(self.has_patients() and self.state() not in RUNNING)

    # ------------------------------------------------------------------ patients
    def selected_patient_id(self) -> int | None:
        """Id of the chosen patient, or None if there are no patients."""
        return self.patient_combo.currentData()

    def has_patients(self) -> bool:
        """True if there is at least one patient."""
        return self.patient_combo.count() > 0

    @Slot(list)
    def set_patients(self, patients: list[PatientSummary]) -> None:
        """Fills the selector again, keeping the chosen patient if it still exists.

        Args:
            patients: The caregiver's patients, oldest first.
        """
        current = self.patient_combo.currentData()
        wanted = current if current is not None else self._settings.value(SETTINGS_PATIENT, None, int)
        self.patient_combo.blockSignals(True)
        self.patient_combo.clear()
        for patient in patients:
            self.patient_combo.addItem(patient.name, patient.id)
        index = self.patient_combo.findData(wanted) if wanted is not None else -1
        self.patient_combo.setCurrentIndex(index if index >= 0 else 0 if patients else -1)
        self.patient_combo.blockSignals(False)
        self._levels = {patient.id: patient.risk_level for patient in patients}
        self._refresh_lock()
        self._on_patient_chosen()

    @Slot()
    def _on_patient_chosen(self, *_args) -> None:
        """Shows the risk level and camera settings of the chosen patient and saves the choice."""
        patient_id = self.patient_combo.currentData()
        level = self._levels.get(patient_id) if patient_id is not None else None
        if level is not None:
            self.risk_badge.set_badge(*risk_badge(level))
            self._settings.setValue(SETTINGS_PATIENT, patient_id)
        self.risk_badge.setVisible(level is not None)
        self._set_camera_profile(*camera_profile(level))
