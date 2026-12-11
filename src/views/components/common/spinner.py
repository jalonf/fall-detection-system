"""Loading spinner: a 270 degree arc that keeps rotating."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPen


def paint_arc(painter: QPainter, rect: QRectF, angle: float, color: str, stroke: float = 2.0) -> None:
    """Paints one frame of the spinner (a 270 degree arc).

    Args:
        painter: Painter to draw with.
        rect: Square the arc fits in.
        angle: Rotation, in degrees.
        color: Colour.
        stroke: Line width.
    """
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color), stroke)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    inset = stroke / 2 + 0.5
    painter.drawArc(rect.adjusted(inset, inset, -inset, -inset), round((90 - angle) * 16), -270 * 16)
    painter.restore()


def make_rotation(parent, slot) -> QVariantAnimation:
    """Creates an animation that rotates from 0 to 360 once per second and calls `slot(angle)`."""
    animation = QVariantAnimation(parent)
    animation.setStartValue(0.0)
    animation.setEndValue(360.0)
    animation.setDuration(1000)
    animation.setLoopCount(-1)
    animation.valueChanged.connect(slot)
    return animation
