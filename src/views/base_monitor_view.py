"""Monitoring page used by MonitorView and AdminView: session card, video and event log.

It is one page of a dashboard (`DashboardView`), which has the top bar, the tabs and the sign-out.

`BaseMonitorController` uses the signals `start_requested(int)` and `stop_requested`, and the
methods `update_video_frame`, `clear_video`, `set_monitoring_state`, `set_stopping`,
`trigger_fall_alert` and `log_event`. The dashboard uses `state_changed(str)` and `is_running()`.

The state is only changed in `_set_state`, which updates all the components. The fall alert is
handled separately (`_alert_active`).
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import (
    QElapsedTimer,
    QSettings,
    QSize,
    Qt,
    QTime,
    QTimer,
    Signal,
    Slot,
)
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QHBoxLayout, QVBoxLayout, QWidget

from src.domain.monitoring_profiles import MonitoringStrategy, strategy_for
from src.strings import Monitor, risk_level_label
from src.views.components.common.shortcuts import add_shortcut
from src.views.components.monitor.alert_pulse import AlertPulse
from src.views.components.monitor.context_bar import ContextBar
from src.views.components.monitor.event_log import EventLogPanel
from src.views.components.monitor.video_panel import VideoPanel
from src.views.monitor_state import RUNNING, STOPPED, MonitorState
from src.views.theme import Space

__all__ = ["RUNNING", "STOPPED", "BaseMonitorView", "MonitorState", "SourceInfo", "camera_profile", "camera_spec"]


@dataclass(frozen=True)
class SourceInfo:
    """Video source of a monitoring session.

    Attributes:
        kind: "camera" or "file".
        label: Text shown in the interface, for example "Camera 0" or "clip.mp4".
        arg: Camera index or file path (used again by "Reintentar").
    """
    kind: str           # "camera" | "file"
    label: str          # text shown in the interface
    arg: int | str      # camera index or file path


def camera_spec(strategy: MonitoringStrategy) -> str:
    """Returns the camera resolution and frame rate of a strategy ("1280 × 720 · 15 fps")."""
    return Monitor.CAMERA_SPEC.format(width=strategy.width, height=strategy.height, fps=strategy.fps)


def camera_profile(risk_level: str | None) -> tuple[str, str]:
    """Returns the camera settings of a risk level and the text that explains them.

    They come from the same strategies used by the video thread, so the interface always matches.

    Args:
        risk_level: Risk level of the patient, or None.

    Returns:
        The resolution and frame rate ("1280 × 720 · 15 fps") and its tooltip.
    """
    level = (risk_level or "").strip().upper()
    strategy = strategy_for(level)   # HIGH if the level is unknown (like the controller)
    spec = camera_spec(strategy)
    known = level in ("LOW", "MEDIUM", "HIGH")
    tip = (Monitor.CAMERA_SPEC_TIP if known else Monitor.CAMERA_SPEC_DEFAULT_TIP).format(level=risk_level_label(strategy.name))
    return spec, tip


def format_duration(milliseconds: int) -> str:
    """Formats a duration as HH:MM:SS.

    Args:
        milliseconds: Duration in milliseconds (negative values count as 0).

    Returns:
        The text, for example "00:01:05".
    """
    seconds = max(0, milliseconds) // 1000
    return f"{seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"


SIDE_MIN, SIDE_MAX, SIDE_SHARE = 380, 480, 0.27


class _SideColumn(QWidget):
    """Right column: pose analysis (only administrators) and the event log.

    Its width is 27 % of the window, between 380 and 480 px.
    """

    def sizeHint(self) -> QSize:
        return QSize(SIDE_MIN, 600)


class BaseMonitorView(QWidget):
    """Monitoring page used by MonitorView and AdminView.

    Signals:
        start_requested(int): Start the camera with this index.
        stop_requested: Stop the current source.
        state_changed(str): New monitoring state (a `MonitorState` value).

    Subclasses create the first part of the session card (`_make_context_bar`).

    Args:
        parent: Parent widget.
    """
    start_requested = Signal(int)
    stop_requested = Signal()
    state_changed = Signal(str)

    CAN_ANALYSE_FILES = False

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self._state = MonitorState.IDLE
        self._source: SourceInfo | None = None
        self._last_start: SourceInfo | None = None
        self._run_error: str | None = None
        self._stopped_by_user = False
        self._alert_active = False
        self._alert_count = 0
        self._elapsed = QElapsedTimer()
        self._frozen_ms: int | None = None
        self._run_started = False
        self._settings = QSettings()      # preferences of the application (set up in main)
        self._stateful: list = []

        self._camera_spec, self._camera_tip = camera_profile(None)
        self._build()

        self._duration_timer = QTimer(self)
        # Updated 4 times per second: with only 1, a tick that came a few ms early would show
        # the duration one second behind. The text still changes once per second.
        self._duration_timer.setInterval(250)
        self._duration_timer.timeout.connect(self._refresh_duration)
        self.pulse = AlertPulse(self)
        self.pulse.phase_changed.connect(self._on_pulse)

        add_shortcut(self, ("Ctrl+Return", "Ctrl+Enter"), self._toggle_monitoring)
        self._ack_action = add_shortcut(self, ("Esc",), self._acknowledge_alert)
        self._ack_action.setEnabled(False)
        add_shortcut(self, ("Ctrl+L",), self._focus_event_log)
        self._connect_extras()
        self._set_state(MonitorState.IDLE)

    # ------------------------------------------------------------------ construction
    def _build(self) -> None:
        self.setAutoFillBackground(True)      # N50 background (palette Window)
        body_layout = QVBoxLayout(self)
        body_layout.setContentsMargins(Space.S6, Space.S4, Space.S6, Space.S6)
        body_layout.setSpacing(Space.S4)

        # Top: session card (patient, camera, state and duration)
        self.context_bar = self._make_context_bar()
        body_layout.addWidget(self.context_bar)      # full width

        panels = QHBoxLayout()
        panels.setContentsMargins(0, 0, 0, 0)
        panels.setSpacing(Space.S4)
        body_layout.addLayout(panels, 1)

        # Left: the video, using all the available height
        self.video_panel = VideoPanel(can_analyse_files=self.CAN_ANALYSE_FILES)
        panels.addWidget(self.video_panel, 1)

        # Right: pose analysis (administrators) and the event log
        self.side = _SideColumn()
        self.side.setFixedWidth(SIDE_MIN)
        side_layout = QVBoxLayout(self.side)
        side_layout.setContentsMargins(0, 0, 0, 0)
        side_layout.setSpacing(Space.S4)
        self._build_side_panels(side_layout)
        self.event_log = EventLogPanel(self._settings)
        side_layout.addWidget(self.event_log, 1)
        panels.addWidget(self.side, 0)

        self.video_panel.start_clicked.connect(self._start_camera)
        self.video_panel.stop_clicked.connect(self._request_stop)
        self.video_panel.retry_clicked.connect(self._retry)
        self.context_bar.acknowledge_clicked.connect(self._acknowledge_alert)

    def _make_context_bar(self) -> ContextBar:
        """Creates the session card. Its first item is the patient (or test profile) selector."""
        raise NotImplementedError

    def _build_side_panels(self, layout: QVBoxLayout) -> None:
        """AdminView overrides it to add the pose analysis panel above the event log."""

    def _connect_extras(self) -> None:
        """AdminView overrides it to connect its extra actions."""

    # ------------------------------------------------------------------ contract
    @Slot(QImage)
    def update_video_frame(self, qimage: QImage) -> None:
        """Shows a processed frame. The first frame changes the state to LIVE.

        Args:
            qimage: Frame with the person box and the skeleton drawn.
        """
        if self._state in STOPPED:
            return       # frame that arrived after stopping
        if self._state == MonitorState.STARTING:
            self._elapsed.start()      # the duration starts with the first frame
            self._set_state(MonitorState.LIVE)
        self.video_panel.show_frame(qimage)

    @Slot()
    def clear_video(self) -> None:
        """Removes the image. The state (and the ERROR / FINISHED message) stays until the next start."""
        self.video_panel.clear_frame()

    @Slot(bool)
    def set_monitoring_state(self, active: bool) -> None:
        """Starts monitoring (STARTING) or ends it (ERROR, FINISHED or IDLE).

        If a camera ends without pressing "Detener", it is shown as an error.

        Args:
            active: True when a source was started, False when it ended.
        """
        if active:
            self._run_error = None
            self._stopped_by_user = False
            self._run_started = True
            self._frozen_ms = None
            self._elapsed.invalidate()      # it starts with the first frame
            self.video_panel.set_run_error(None)
            self.video_panel.set_source(self._source)
            self._set_state(MonitorState.STARTING)
            return
        if self._state not in RUNNING:
            return
        self._freeze_duration()
        camera = self._source is not None and self._source.kind == "camera"
        if self._run_error is None and camera and not self._stopped_by_user:
            # A camera does not end by itself: if "Detener" was not pressed, it was disconnected
            # or stopped sending frames, so it is shown as an error.
            self._run_error = Monitor.CAMERA_LOST
            self.video_panel.set_run_error(self._run_error)
            self._add_event("ERROR", self._run_error)
            QApplication.alert(self.window(), 0)
        if self._run_error is not None:
            state = MonitorState.ERROR
        elif self._source is not None and self._source.kind == "file" and not self._stopped_by_user:
            state = MonitorState.FINISHED
        else:
            state = MonitorState.IDLE
        self._set_state(state)

    @Slot()
    def set_stopping(self) -> None:
        """Shows that the source is stopping (the user pressed "Detener")."""
        if self._state not in RUNNING:
            return
        self._stopped_by_user = True
        self._freeze_duration()
        self._set_state(MonitorState.STOPPING)

    @Slot(str)
    def trigger_fall_alert(self, message: str) -> None:
        """Shows the fall alert: log message, red session card, blinking and taskbar flash.

        Args:
            message: Text for the log, for example with the probability of the fall.
        """
        now = QTime.currentTime()
        self._add_event("ALERT", message, now)
        self._alert_count = self._alert_count + 1 if self._alert_active else 1
        self.context_bar.set_alert(True, self._alert_count)
        if not self._alert_active:
            self._alert_active = True
            self.pulse.start()
            self._ack_action.setEnabled(True)
        QApplication.alert(self.window(), 0)      # the taskbar button flashes (no sound)

    @Slot(str, str)
    def log_event(self, event_type: str, message: str) -> None:
        """Adds the event to the log. Source errors are also shown on the video panel."""
        kind = (event_type or "INFO").upper()
        self._add_event(kind, message)
        if kind == "ERROR":
            self._run_error = message
            self.video_panel.set_run_error(message)

    # ------------------------------------------------------------------ state
    def state(self) -> MonitorState:
        """Returns the current monitoring state."""
        return self._state

    def is_running(self) -> bool:
        """True from the start of monitoring until it is completely stopped."""
        return self._state in RUNNING

    def _set_state(self, state: MonitorState) -> None:
        self._state = state
        self._refresh_duration()
        self.context_bar.set_state(state)
        self._refresh_source()
        self.video_panel.set_state(state)
        for component in self._stateful:
            component.set_state(state)
        if state == MonitorState.LIVE:
            self._duration_timer.start()
        else:
            self._duration_timer.stop()
        self.state_changed.emit(state.value)

    def _refresh_source(self) -> None:
        """Shows the analysed video file in the session card, or else the camera settings.

        The camera in use is already shown in the selector under the video.
        """
        source = self._source
        if source is not None and source.kind == "file" and self._state != MonitorState.IDLE:
            self.context_bar.set_source(source.label, Monitor.FILE_SPEC, camera=False)
        else:
            self.context_bar.set_source(self._camera_spec, tooltip=self._camera_tip)

    def _set_camera_profile(self, spec: str, tip: str) -> None:
        """Changes the camera settings shown in the session card."""
        self._camera_spec, self._camera_tip = spec, tip
        self._refresh_source()

    def _freeze_duration(self) -> None:
        if self._frozen_ms is None:
            live = self._state != MonitorState.STARTING and self._elapsed.isValid()
            self._frozen_ms = self._elapsed.elapsed() if live else 0      # 0 if stopped before the first frame
        self._refresh_duration()

    @Slot()
    def _refresh_duration(self) -> None:
        if not self._run_started:
            text = None
        elif self._frozen_ms is not None:
            text = format_duration(self._frozen_ms)
        elif self._state == MonitorState.STARTING:
            text = format_duration(0)
        else:
            text = format_duration(self._elapsed.elapsed())
        self.context_bar.set_duration(text)
        self.video_panel.set_duration(text or "")

    def _add_event(self, kind: str, message: str, when: QTime | None = None) -> None:
        self.event_log.add_event(kind, message, when)

    # ------------------------------------------------------------------ user actions
    def _start(self, source: SourceInfo) -> None:
        if self._state in RUNNING:
            return
        self._source = source       # set before emitting, because the controller answers at once
        self._last_start = source
        self._request_source(source)

    def _request_source(self, source: SourceInfo) -> None:
        """Asks the controller to start the source (cameras here, AdminView adds files)."""
        self.start_requested.emit(int(source.arg))

    @Slot(int)
    def _start_camera(self, index: int) -> None:
        self._start(SourceInfo("camera", Monitor.CAMERA_LABEL.format(index=index), index))

    @Slot()
    def _request_stop(self) -> None:
        if self._state in (MonitorState.STARTING, MonitorState.LIVE):
            self.stop_requested.emit()

    @Slot()
    def _retry(self) -> None:
        if self._last_start is not None:
            self._start(self._last_start)

    @Slot()
    def _focus_event_log(self) -> None:
        if self.isVisible():
            self.event_log.focus_events()

    @Slot()
    def _toggle_monitoring(self) -> None:
        if not self.isVisible():        # another tab is shown
            return
        if self._state in STOPPED:
            self._start_camera(self.video_panel.camera_index())
        else:
            self._request_stop()

    @Slot()
    def _acknowledge_alert(self) -> None:
        if not self._alert_active:
            return
        self._alert_active = False
        self._ack_action.setEnabled(False)
        self._alert_count = 0
        self.pulse.stop()
        self.context_bar.set_alert(False)
        self._add_event("INFO", Monitor.ALERT_ACKNOWLEDGED)

    @Slot(float)
    def _on_pulse(self, phase: float) -> None:
        self.context_bar.set_pulse_phase(phase)

    # ------------------------------------------------------------------ events
    def resizeEvent(self, event) -> None:
        """Keeps the side column at 27 % of the width, between 380 and 480 px."""
        super().resizeEvent(event)
        width = max(SIDE_MIN, min(SIDE_MAX, round(self.width() * SIDE_SHARE)))
        if width != self.side.width():
            self.side.setFixedWidth(width)
