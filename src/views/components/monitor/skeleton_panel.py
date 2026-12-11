"""Pose analysis panel (only for administrators), at the top of the right column.

At the top there is the skeleton image drawn by the video thread. Under it, a table with one row
for each metric: name, current value and a graph of the last 30 seconds. The hip height graph is
upside down (0 = top of the image), so a fall shows as the line going down.

`AdminView.show_pose` calls `update_frame` and `update_telemetry` for each frame. Frames are
ignored when monitoring is stopped, and the telemetry is saved and painted 4 times per second.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, QSize, Qt, QTimer, Slot
from PySide6.QtGui import (
    QColor,
    QFontMetrics,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from src.dtos.telemetry import Telemetry
from src.strings import EM_DASH, Pose
from src.views.components.common.panel import Panel
from src.views.components.monitor.video_widget import VideoWidget
from src.views.monitor_state import STOPPED
from src.views.theme import Colors, Radius, Space, Type, make_label, qcolor

VIEW_HEIGHT = 140
ROW_HEIGHT = 38
HISTORY = 120                 # values kept: 30 s, 4 per second
_LABEL_WIDTH = 92
_VALUE_WIDTH = 80


class SkeletonView(VideoWidget):
    """Skeleton image, on the same background colour used by the video thread.

    When there is no image it shows a "no signal" message.
    """

    def __init__(self, parent: QWidget | None = None):
        super().__init__(Colors.STAGE, radius=Radius.R_MD, corner_color=Colors.N0, parent=parent)
        self.setFixedHeight(VIEW_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(Pose.SKELETON)

    def paint_empty(self, painter: QPainter) -> None:
        """Paints the "no signal" message when there is no image."""
        painter.setFont(Type.font("body"))
        painter.setPen(QColor(Colors.S300))
        painter.drawText(self.rect(), int(Qt.AlignmentFlag.AlignCenter), Pose.NO_SIGNAL)

    def paint_overlay(self, painter: QPainter) -> None:
        """Paints the "SKELETON" caption."""
        painter.setFont(Type.font("overline"))
        painter.setPen(QColor(Colors.S300))
        painter.drawText(QRect(10, 10, self.width() - 20, 16),
                         int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), Pose.SKELETON)


@dataclass
class Metric:
    """One telemetry metric: how to show its value and the scale of its graph."""

    key: str
    label: str
    unit: str
    format: Callable[[float], str]
    low: float = 0.0
    high: float | None = 1.0          # None: use the largest recent value
    inverted: bool = False            # True: low values at the top of the graph
    warn_below: float | None = None   # the graph turns amber below this value
    tooltip: str = ""
    samples: deque = field(default_factory=lambda: deque(maxlen=HISTORY))

    @property
    def current(self) -> float | None:
        """The newest value, or None."""
        return self.samples[-1] if self.samples else None

    def scale(self) -> tuple[float, float]:
        """Returns the (low, high) range of the graph. Without `high`, it uses the largest recent value."""
        if self.high is not None:
            return self.low, self.high
        values = [value for value in self.samples if value is not None]
        return self.low, max(20.0, max(values, default=0.0) * 1.25)


class TelemetryTable(QWidget):
    """Table with one row for each metric: name, value (and unit) and its graph.

    Before the first value (monitoring stopped) it shows a short message instead of empty rows.
    """

    def __init__(self, metrics: list[Metric], parent: QWidget | None = None):
        super().__init__(parent)
        self.metrics = metrics
        self.setFixedHeight(ROW_HEIGHT * len(metrics) + 2)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        self._describe()

    def sizeHint(self) -> QSize:
        """Preferred size: one row per metric."""
        return QSize(340, ROW_HEIGHT * len(self.metrics) + 2)

    def push(self, values: dict[str, float | None]) -> None:
        """Adds one value of each metric and repaints.

        Args:
            values: Metric key -> value (None leaves a gap in the graph).
        """
        for metric in self.metrics:
            metric.samples.append(values.get(metric.key))
        self._describe()
        self.update()

    def clear(self) -> None:
        """Removes all the values."""
        for metric in self.metrics:
            metric.samples.clear()
        self._describe()
        self.update()

    def _describe(self) -> None:
        parts = []
        for metric in self.metrics:
            value = metric.current
            shown = f"{metric.format(value)} {metric.unit}".strip() if value is not None else EM_DASH
            parts.append(f"{metric.label}: {shown}")
        self.setAccessibleDescription("; ".join(parts))

    # ------------------------------------------------------------------ geometry
    def _row(self, index: int) -> QRect:
        inner = self.rect().adjusted(1, 1, -1, -1)
        height = inner.height() / len(self.metrics)
        top = round(inner.top() + index * height)
        bottom = round(inner.top() + (index + 1) * height)
        return QRect(inner.left(), top, inner.width(), bottom - top)

    def event(self, event) -> bool:
        """Shows the tooltip of the metric under the pointer."""
        if event.type() == QEvent.Type.ToolTip:
            for index, metric in enumerate(self.metrics):
                if metric.tooltip and self._row(index).contains(event.pos()):
                    QToolTip.showText(event.globalPos(), metric.tooltip, self)
                    return True
            QToolTip.hideText()
            event.ignore()
            return True
        return super().event(event)

    # ------------------------------------------------------------------ painting
    def paintEvent(self, event) -> None:
        """Paints the table: name, value and graph of each metric."""
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(Colors.N0))
        painter.setPen(QColor(Colors.N150))
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        if not any(metric.samples for metric in self.metrics):
            painter.setFont(Type.font("caption"))
            painter.setPen(QColor(Colors.N500))
            painter.drawText(self.rect().adjusted(Space.S6, 0, -Space.S6, 0),
                             int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), Pose.METRICS_EMPTY)
            return
        for index, metric in enumerate(self.metrics):
            row = self._row(index)
            if index:
                painter.fillRect(QRect(row.left(), row.top(), row.width(), 1), QColor(Colors.N150))
            self._paint_row(painter, row, metric)

    def _paint_row(self, painter: QPainter, row: QRect, metric: Metric) -> None:
        x = row.left() + 12
        painter.setFont(Type.font("caption-strong"))
        painter.setPen(QColor(Colors.N600))
        painter.drawText(QRect(x, row.top(), _LABEL_WIDTH - 12, row.height()),
                         int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), metric.label)

        value_x = row.left() + _LABEL_WIDTH
        value = metric.current
        value_font = Type.font("metric", tabular=True)
        painter.setFont(value_font)
        if value is None:
            painter.setPen(QColor(Colors.N500))
            painter.drawText(QRect(value_x, row.top(), _VALUE_WIDTH, row.height()),
                             int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), EM_DASH)
        else:
            text = metric.format(value)
            painter.setPen(QColor(Colors.N900))
            painter.drawText(QRect(value_x, row.top(), _VALUE_WIDTH, row.height()),
                             int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), text)
            if metric.unit:
                metrics = QFontMetrics(value_font)
                baseline = row.top() + (row.height() + metrics.ascent() - metrics.descent()) / 2
                painter.setFont(Type.font("caption"))
                painter.setPen(QColor(Colors.N500))
                painter.drawText(QPointF(value_x + metrics.horizontalAdvance(text) + 4, baseline), metric.unit)

        trend = QRectF(value_x + _VALUE_WIDTH, row.top() + 8, row.right() - 12 - (value_x + _VALUE_WIDTH),
                       row.height() - 16)
        if trend.width() > 24:
            self._paint_trend(painter, trend, metric)

    def _paint_trend(self, painter: QPainter, area: QRectF, metric: Metric) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        guide = QPen(QColor(Colors.N150), 1, Qt.PenStyle.DashLine)
        painter.setPen(guide)
        painter.drawLine(QPointF(area.left(), area.bottom() + 0.5), QPointF(area.right(), area.bottom() + 0.5))

        samples = list(metric.samples)
        if not any(value is not None for value in samples):
            painter.restore()
            return
        low, high = metric.scale()
        span = max(high - low, 1e-9)
        step = area.width() / (HISTORY - 1)
        start_x = area.right() - (len(samples) - 1) * step

        def point(index: int, value: float) -> QPointF:
            ratio = max(0.0, min(1.0, (value - low) / span))
            if not metric.inverted:
                ratio = 1.0 - ratio
            return QPointF(start_x + index * step, area.top() + ratio * area.height())

        current = metric.current
        warn = metric.warn_below is not None and current is not None and current < metric.warn_below
        color = Colors.A600 if warn else Colors.P600

        # Groups of consecutive values (a missing value cuts the line)
        runs: list[list[QPointF]] = [[]]
        for index, value in enumerate(samples):
            if value is None:
                if runs[-1]:
                    runs.append([])
                continue
            runs[-1].append(point(index, value))
        line = QPen(QColor(color), 1.5)
        line.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        for run in runs:
            if len(run) < 2:
                continue
            area_path = QPainterPath(QPointF(run[0].x(), area.bottom()))
            for p in run:
                area_path.lineTo(p)
            area_path.lineTo(QPointF(run[-1].x(), area.bottom()))
            area_path.closeSubpath()
            painter.fillPath(area_path, qcolor(color, 0.10))
            line_path = QPainterPath(run[0])
            for p in run[1:]:
                line_path.lineTo(p)
            painter.setPen(line)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(line_path)
        last = runs[-1][-1] if runs[-1] else None
        if last is not None:
            painter.setPen(QPen(QColor(Colors.N0), 1.5))
            painter.setBrush(QColor(color))
            painter.drawEllipse(last, 3, 3)
        painter.restore()


class SkeletonPanel(Panel):
    """Pose analysis panel: the skeleton image and the telemetry table."""
    def __init__(self, parent: QWidget | None = None):
        super().__init__(Pose.TITLE, subtitle=Pose.SUBTITLE, parent=parent)
        self._state = "idle"
        self._telemetry: Telemetry | None = None
        self.add_action(make_label(Pose.TREND_WINDOW, "caption", "tertiary"))

        self.view = SkeletonView()
        self.metrics = [
            Metric("pose_ms", Pose.POSE_TIME, "ms", lambda v: f"{v:.1f}", high=None, tooltip=Pose.POSE_TIME_TIP),
            Metric("model_ms", Pose.MODEL_TIME, "ms", lambda v: f"{v:.1f}", high=None, tooltip=Pose.MODEL_TIME_TIP),
            Metric("confidence", Pose.CONFIDENCE, "%", lambda v: f"{round(v * 100)}", warn_below=0.5),
            Metric("centroid_y", Pose.HIP_HEIGHT, "", lambda v: f"{v:.3f}", inverted=True,
                   tooltip=Pose.HIP_HEIGHT_TIP),
        ]
        self.table = TelemetryTable(self.metrics)
        body = self.body_layout()
        body.addWidget(self.view)
        body.addSpacing(Space.S3)
        body.addWidget(self.table)

        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._sample)

    # ------------------------------------------------------------------ contract (AdminController)
    @Slot(QImage)
    def update_frame(self, qimage: QImage) -> None:
        """Shows the skeleton image of the newest frame (ignored when stopped).

        Args:
            qimage: Skeleton image cropped around the person.
        """
        if self._state in STOPPED:
            return
        self.view.set_image(qimage)

    @Slot(object)
    def update_telemetry(self, data: Telemetry) -> None:
        """Saves the newest telemetry (the graphs read it 4 times per second).

        Args:
            data: Measurements of the newest frame.
        """
        if self._state in STOPPED:
            return
        self._telemetry = data

    # ------------------------------------------------------------------ state
    def set_state(self, state: str) -> None:
        """Updates the panel with the state: reads values while live and clears when it starts or ends.

        Args:
            state: The monitoring state.
        """
        previous, self._state = self._state, state
        if state == "live":
            self._timer.start()
        else:
            self._timer.stop()
        if state == "starting" or (state in STOPPED and previous not in STOPPED):
            self._telemetry = None
            self.view.clear()
            self.table.clear()

    @Slot()
    def _sample(self) -> None:
        """Adds the latest telemetry to the graphs (4 times per second, only while live)."""
        data = self._telemetry
        values: dict[str, float | None] = {}
        for metric in self.metrics:
            # The key of each metric is the name of a Telemetry field
            raw = getattr(data, metric.key) if data is not None else None
            values[metric.key] = float(raw) if raw is not None else None
        confidence = values.get("confidence")
        if confidence is not None:
            values["confidence"] = max(0.0, min(1.0, confidence))
        self.table.push(values)
