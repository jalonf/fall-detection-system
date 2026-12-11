"""Session card at the top of the monitoring screen.

It shows the patient, the camera, the state and the duration of the monitoring.

Each item has a small title with its value under it. The first item is a selector with a badge:
caregivers choose the patient (with its risk badge) and administrators choose a test profile
(with a test mode badge). Then come the camera settings (or the name of the video file), the
state and the duration.

During a fall alert the card turns red, the state blinks and the "Marcar como atendida" button
appears on the right, in empty space, so nothing moves.
"""

from __future__ import annotations

from PySide6.QtCore import QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from src.strings import EM_DASH, Monitor
from src.views.components.common.badge import Badge
from src.views.components.common.button import make_button
from src.views.components.common.painting import Divider, crisp
from src.views.components.common.status_indicator import StatusIndicator
from src.views.theme import (
    Colors,
    Radius,
    Size,
    Space,
    Type,
    make_label,
    make_tabular_label,
    set_props,
)

_SOURCE_WIDTH = 200


def _elide(label: QLabel, text: str, role: str, width: int, mode=Qt.TextElideMode.ElideRight) -> None:
    metrics = QFontMetrics(Type.font(role))
    label.setText(metrics.elidedText(text, mode, width))
    label.setToolTip(text if metrics.horizontalAdvance(text) > width else "")


class ContextBar(QWidget):
    """Session card (see the top of the file).

    Signals:
        acknowledge_clicked: The user marked the fall alert as attended.

    Args:
        caption: Title of the first item (patient or test profile).
        selector: Combo box of the first item.
        badge: Badge next to it (risk level or test mode).
        parent: Parent widget.
    """
    acknowledge_clicked = Signal()

    def __init__(self, caption: str, selector: QWidget, badge: Badge, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("ContextBar")
        self.setFixedHeight(Size.CONTEXT_BAR)
        self._alert = False
        self._state = "idle"

        layout = self._layout = QHBoxLayout(self)
        layout.setContentsMargins(Space.S5, 1, Space.S4, 1)     # inside the 1 px border
        layout.setSpacing(0)

        # Patient (or test profile) and its badge
        selector_row = QHBoxLayout()
        selector_row.setContentsMargins(0, 0, 0, 0)
        selector_row.setSpacing(Space.S2)
        selector_row.addWidget(selector)
        self.badge = badge
        selector_row.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
        self._add_item(layout, caption, selector_row)

        # Camera settings, or the name of the video file
        source_row = QHBoxLayout()
        source_row.setContentsMargins(0, 0, 0, 0)
        source_row.setSpacing(Space.S2)
        self.source = make_label(EM_DASH, "body-strong")
        self.source_detail = make_label("", "caption", "secondary")
        source_row.addWidget(self.source)
        source_row.addWidget(self.source_detail, 0, Qt.AlignmentFlag.AlignVCenter)
        self.source_label = self._add_item(layout, Monitor.STRIP_CAMERA, source_row, divider=True)

        reserve = (*Monitor.STATUS_TEXT.values(), Monitor.STATUS_ALERT_COUNT.format(n=99))
        self.status = StatusIndicator(reserve=reserve)
        self._add_item(layout, Monitor.STRIP_STATUS, self.status, divider=True)

        self.duration = make_tabular_label(EM_DASH, "body-strong", "tertiary", sample="00:00:00")
        self._add_item(layout, Monitor.STRIP_DURATION, self.duration, divider=True)
        layout.addStretch(1)

        # "Marcar como atendida" button on the right (in empty space, so nothing moves)
        self.acknowledge = make_button(Monitor.ACKNOWLEDGE, "danger", "md", "check", tooltip=Monitor.ACKNOWLEDGE_TIP)
        self.acknowledge.clicked.connect(self.acknowledge_clicked)
        policy = self.acknowledge.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.acknowledge.setSizePolicy(policy)
        self.acknowledge.hide()
        layout.addWidget(self.acknowledge, 0, Qt.AlignmentFlag.AlignVCenter)
        self.set_state("idle")

    def _add_item(self, layout: QHBoxLayout, label: str, value, *, divider: bool = False) -> QLabel:
        if divider:
            layout.addSpacing(Space.S6)
            layout.addWidget(Divider(Colors.N150, vertical=True, length=32), 0, Qt.AlignmentFlag.AlignVCenter)
            layout.addSpacing(Space.S6)
        column = QVBoxLayout()
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(2)
        column.addStretch(1)
        caption = make_label(label, "overline", "tertiary")
        column.addWidget(caption)
        # All the values have the height of the selector, so the titles are aligned
        row = QWidget()
        row.setFixedHeight(Size.H_SM)
        row_layout = value if isinstance(value, QHBoxLayout) else QHBoxLayout()
        if isinstance(value, QWidget):
            row_layout.addWidget(value, 0, Qt.AlignmentFlag.AlignVCenter)
            value.setAccessibleName(label.title())
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.addStretch(1)
        row.setLayout(row_layout)
        column.addWidget(row)
        column.addStretch(1)
        layout.addLayout(column)
        return caption

    # ------------------------------------------------------------------ API
    def set_state(self, state: str) -> None:
        """Shows a monitoring state (the status indicator uses the same names)."""
        self._state = str(state)
        if not self._alert:
            self.status.set_status(self._state, Monitor.STATUS_TEXT[self._state])

    def set_source(self, label: str | None, detail: str = "", tooltip: str = "", *, camera: bool = True) -> None:
        """Shows the camera settings ("1280 × 720 · 15 fps"), or the name of the video file."""
        self.source_label.setText(Monitor.STRIP_CAMERA if camera else Monitor.STRIP_FILE)
        if label:
            _elide(self.source, label, "body-strong", _SOURCE_WIDTH, Qt.TextElideMode.ElideMiddle)
            set_props(self.source, tone="")
        else:
            self.source.setText(EM_DASH)
            set_props(self.source, tone="tertiary")
        self.source_detail.setText(detail)
        self.source_detail.setVisible(bool(detail))
        self.source_detail.setToolTip(tooltip)
        self.source.setToolTip(self.source.toolTip() or tooltip)

    def set_duration(self, text: str | None) -> None:
        """Shows the duration of the monitoring.

        Args:
            text: "HH:MM:SS", or None to show a dash.
        """
        if text != self.duration.text():
            self.duration.setText(text or EM_DASH)
            set_props(self.duration, tone="" if text else "tertiary")

    def set_alert(self, active: bool, count: int = 1) -> None:
        """Shows the fall alert (with the number of falls since it was last attended) or removes it."""
        changed = active != self._alert
        self._alert = active
        if active:
            text = Monitor.STATUS_TEXT["alert"] if count <= 1 else Monitor.STATUS_ALERT_COUNT.format(n=count)
            self.status.set_status("alert", text)
        else:
            self.status.set_status(self._state, Monitor.STATUS_TEXT[self._state])
        self.acknowledge.setVisible(active)
        if changed:
            self.update()

    def set_pulse_phase(self, phase: float) -> None:
        """Changes the colour of the status triangle while it blinks.

        Args:
            phase: 0 to 1.
        """
        self.status.set_pulse_phase(phase)

    # ------------------------------------------------------------------ painting
    def sizeHint(self) -> QSize:
        """Preferred size: width of the content and fixed height."""
        return QSize(self._layout.sizeHint().width(), Size.CONTEXT_BAR)

    def paintEvent(self, event) -> None:
        """Paints the card with a 1 px border (red with a bar on the left during an alert)."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        outline = QPainterPath()
        outline.addRoundedRect(crisp(QRectF(self.rect())), Radius.R_LG, Radius.R_LG)
        painter.fillPath(outline, QColor(Colors.R50 if self._alert else Colors.N0))
        if self._alert:
            painter.save()
            painter.setClipPath(outline)
            painter.fillRect(QRect(0, 0, 3, self.height()), QColor(Colors.R600))
            painter.restore()
        painter.setPen(QPen(QColor(Colors.R200 if self._alert else Colors.N200), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(outline)
