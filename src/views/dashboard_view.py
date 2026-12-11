"""Dashboards: the screen shown after signing in.

A dashboard has a top bar (logo, tabs or title, date and account menu) and one page per tab.
The dashboard changes between pages and connects them.

* `AdminDashboardView`: only one page, the administrator's monitoring (`AdminView`).
* `CaregiverDashboardView`: two tabs, monitoring (`MonitorView`) and patients (`PatientsPage`).

The dashboard emits `logout_requested` when the user signs out.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import QStackedWidget, QVBoxLayout, QWidget

from src.dtos.patient_summary import PatientSummary
from src.strings import Monitor
from src.views.admin_view import AdminView
from src.views.base_monitor_view import BaseMonitorView
from src.views.components.common.confirm_dialog import ConfirmDialog
from src.views.components.common.page_transition import PageTransition
from src.views.components.common.shortcuts import add_shortcut
from src.views.components.common.toast import ToastHost
from src.views.components.monitor.topbar import Topbar
from src.views.components.patients.patients_page import PatientsPage
from src.views.monitor_view import MonitorView
from src.views.screen_view import ScreenView
from src.views.theme import Motion, Size, Space

TAB_SHIFT = 12       # pixels the old page moves during the tab change animation


class DashboardView(ScreenView):
    """Top bar and one page per tab. The first page is always the monitoring page.

    Subclasses create the pages (`_make_monitoring`, `_make_other_pages`) and set the tab names
    (`TABS`) or, if there is only one page, its `TITLE`.

    Signals:
        logout_requested: The user signed out (and confirmed it if monitoring was running).

    Args:
        user_name: Name of the signed-in user.
        user_role: Role of the user, shown under the name.
        parent: Parent widget.
    """
    logout_requested = Signal()

    TITLE = ""
    TABS: tuple[str, ...] = ()

    def __init__(self, user_name: str = "", user_role: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self._signing_out = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.monitoring = self._make_monitoring()
        pages = [self.monitoring, *self._make_other_pages()]
        if self.TABS and len(self.TABS) != len(pages):
            raise ValueError("A dashboard with tabs needs one tab per page")

        self.topbar = Topbar(user_name, user_role, tabs=self.TABS, title=self.TITLE)
        self.topbar.sign_out_clicked.connect(self._request_sign_out)
        self.topbar.tab_changed.connect(self.show_tab)
        layout.addWidget(self.topbar)
        self._page_list: list[QWidget] = pages
        self._pages = QStackedWidget()
        for page in pages:
            self._pages.addWidget(page)
        layout.addWidget(self._pages, 1)
        self._tab_transition = PageTransition(self, shift=TAB_SHIFT, duration=Motion.SLOW, crossfade=True)

        add_shortcut(self, (Monitor.SIGN_OUT_SHORTCUT,), self._request_sign_out)
        self.monitoring.state_changed.connect(self._on_monitoring_state)
        self._connect_pages()

    # ------------------------------------------------------------------ hooks
    def _make_monitoring(self) -> BaseMonitorView:
        """Creates the monitoring page (first tab)."""
        raise NotImplementedError

    def _make_other_pages(self) -> list[QWidget]:
        """Creates the pages of the other tabs, in order."""
        return []

    def _connect_pages(self) -> None:
        """Connects the pages to each other after they are created."""

    def _on_monitoring_state(self, _state: str) -> None:
        """Called when the monitoring state changes (for example, to lock tabs)."""

    # ------------------------------------------------------------------ tabs
    @Slot(int)
    def show_tab(self, index: int) -> None:
        """Shows the page of a tab (nothing happens if the tab is locked)."""
        if self.TABS and not self.topbar.tabs[index].isEnabled():
            self.topbar.set_current_tab(self._pages.currentIndex())
            return
        forward = index > self._pages.currentIndex()
        self._tab_transition.slide(self._pages, self._page_list[index], forward)
        if self.TABS:
            self.topbar.set_current_tab(index)
        self._focus_page()

    def _focus_page(self) -> None:
        """Gives the keyboard focus to the monitoring page, so its shortcuts work."""
        if self._pages.currentWidget() is self.monitoring:
            self.monitoring.setFocus(Qt.FocusReason.OtherFocusReason)

    def _lock_tab(self, index: int, locked: bool, reason: str) -> None:
        """Locks a tab (the tooltip says why) or unlocks it."""
        self.topbar.set_tab_enabled(index, not locked, reason)

    # ------------------------------------------------------------------ signing out
    @Slot()
    def _request_sign_out(self) -> None:
        """Signs out. If monitoring is running, it asks first because it will be stopped."""
        if self._signing_out:
            return
        if self.monitoring.is_running() and not ConfirmDialog.ask(
                self, Monitor.CONFIRM_SIGN_OUT_TITLE, Monitor.CONFIRM_SIGN_OUT_BODY,
                Monitor.CONFIRM_SIGN_OUT_ACTION, destructive=True):
            return
        self._signing_out = True
        self.logout_requested.emit()

    # ------------------------------------------------------------------ life cycle
    def entered(self) -> None:
        """Closes the sign-in messages. New ones appear under the top bar."""
        host = ToastHost.for_widget(self)
        host.dismiss_all()      # close the "Sesión iniciada" message
        host.set_top_inset(Size.TOPBAR + Space.S4)
        self._focus_page()


class AdminDashboardView(DashboardView):
    """Dashboard of the administrators: only the monitoring page, in test mode."""
    TITLE = Monitor.ADMIN_TITLE

    def _make_monitoring(self) -> AdminView:
        return AdminView()


class CaregiverDashboardView(DashboardView):
    """Dashboard of caregivers and medical staff: monitoring and patients tabs.

    How the two pages are connected:

    * the list of the Patients page fills the patient selector of the monitoring page;
    * if there are no patients, the monitoring tab is locked and the Patients tab is shown;
      otherwise the dashboard opens on the monitoring tab;
    * while monitoring is running, the Patients tab is locked, so the monitored patient
      cannot be deleted.
    """
    TABS = (Monitor.TAB_MONITORING, Monitor.TAB_PATIENTS)
    MONITORING_TAB, PATIENTS_TAB = 0, 1

    monitoring: MonitorView

    def _make_monitoring(self) -> MonitorView:
        return MonitorView()

    def _make_other_pages(self) -> list[QWidget]:
        self.patients = PatientsPage()
        return [self.patients]

    def _connect_pages(self) -> None:
        self.patients.patients_changed.connect(self._on_patients_changed)
        self._refresh_locks()

    @Slot(list)
    def _on_patients_changed(self, patients: list[PatientSummary]) -> None:
        self.monitoring.set_patients(patients)
        self._refresh_locks()
        if not patients:
            self.show_tab(self.PATIENTS_TAB)

    def _on_monitoring_state(self, _state: str) -> None:
        self._refresh_locks()

    def _refresh_locks(self) -> None:
        self._lock_tab(self.PATIENTS_TAB, self.monitoring.is_running(), Monitor.TAB_PATIENTS_LOCKED)
        self._lock_tab(self.MONITORING_TAB, not self.monitoring.has_patients(), Monitor.TAB_MONITORING_LOCKED)
