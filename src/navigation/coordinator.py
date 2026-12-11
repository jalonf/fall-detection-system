"""Flow of the application: which screen comes next (Coordinator pattern).

    sign-in ──(signed in)──▶ dashboard of the user's role ──(sign out)──▶ sign-in

Views and controllers do not open other screens. They only report events (`on_auth_success`,
`logout_requested`) and the coordinator decides what to show. `_dashboard_for` builds the
dashboard of each role, and `Navigator` changes the screen.
"""

from __future__ import annotations

import logging

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QMainWindow

from src.controllers.admin_controller import AdminController
from src.controllers.auth_controller import AuthController
from src.controllers.monitor_controller import MonitorController
from src.controllers.patients_controller import PatientsController
from src.domain.roles import is_admin
from src.navigation.navigator import Navigator, Screen
from src.views.auth_view import AuthView
from src.views.dashboard_view import AdminDashboardView, CaregiverDashboardView

logger = logging.getLogger(__name__)

# Time the "Sesión iniciada" message is shown before the dashboard appears
SIGN_IN_HOLD_MS = 600


class AppCoordinator:
    """Decides which screen comes next and builds it.

    Args:
        window: The main window; the navigator shows the screens in it.
    """
    def __init__(self, window: QMainWindow):
        self.navigator = Navigator(window)
        self._auth_view = AuthView()
        # The sign-in screen is created once and reused after each sign-out
        self._sign_in = Screen(self._auth_view, (AuthController(self._auth_view, on_auth_success=self.open_dashboard),),
                               persistent=True)
        self._signing_in = False

    def start(self) -> None:
        """Shows the first screen (call it after the window is visible)."""
        self.navigator.show(self._sign_in)

    # ------------------------------------------------------------------ flow
    def open_dashboard(self, user) -> None:
        """Opens the dashboard of the user's role, after a short pause."""
        if self.navigator.current is not self._sign_in or self._signing_in:
            logger.warning("Ignoring a second dashboard request for %s", user.email)
            return
        self._signing_in = True
        QTimer.singleShot(SIGN_IN_HOLD_MS, self.navigator, lambda: self._show_dashboard(user))

    def _show_dashboard(self, user) -> None:
        self._signing_in = False
        if self.navigator.current is self._sign_in:
            self.navigator.show(self._dashboard_for(user))

    def sign_out(self) -> None:
        """Goes back to the sign-in screen (the camera is stopped first)."""
        self.navigator.show(self._sign_in)
        self._auth_view.show_signed_out()

    def shutdown(self) -> None:
        """Called when the window closes, so the current screen can release the camera."""
        self.navigator.shutdown()

    # ------------------------------------------------------------------ screens
    def _dashboard_for(self, user) -> Screen:
        """Builds the dashboard for the user's role: the view and a controller for each page."""
        if is_admin(user):
            # Administrators: no patients, everything in test mode
            view = AdminDashboardView(user_name=user.name, user_role=user.role)
            controllers = (AdminController(view.monitoring, current_user=user),)
        else:
            # Caregivers and medical staff: monitoring and patients
            view = CaregiverDashboardView(user_name=user.name, user_role=user.role)
            monitor = MonitorController(view.monitoring, current_user=user)
            patients = PatientsController(view.patients, user)
            patients.refresh()      # fills the Patients page and the patient selector
            monitor.fall_stored.connect(patients.refresh)   # update the fall counts after each fall
            controllers = (monitor, patients)
        view.logout_requested.connect(self.sign_out)
        return Screen(view, controllers)
