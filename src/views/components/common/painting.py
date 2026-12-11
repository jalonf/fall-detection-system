"""Painting functions used by the custom widgets: shadows, text in several lines and small widgets."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QImage,
    QPainter,
    QPixmap,
    QTextLayout,
)
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsBlurEffect,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QWidget,
)

from src.views import icons
from src.views.theme import Colors


# ---------------------------------------------------------------------- shadows
@lru_cache(maxsize=48)
def shadow_pixmap(width: int, height: int, radius: int, blur: int, offset_y: int, alpha: float,
                  dpr: float) -> QPixmap:
    """Returns the shadow of a rounded rectangle, with `blur` pixels of margin on each side.

    The image is (width + 2 * blur) x (height + 2 * blur) and is drawn at the top-left corner of
    the card minus `blur`. It is cached, so it is not calculated again on every repaint.
    """
    full = QSize(width + 2 * blur, height + 2 * blur)
    source = QImage(round(full.width() * dpr), round(full.height() * dpr), QImage.Format.Format_ARGB32_Premultiplied)
    source.fill(Qt.GlobalColor.transparent)
    painter = QPainter(source)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(dpr, dpr)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, round(255 * alpha)))
    painter.drawRoundedRect(QRectF(blur, blur + offset_y, width, height), radius, radius)
    painter.end()

    scene = QGraphicsScene()
    item = QGraphicsPixmapItem(QPixmap.fromImage(source))
    effect = QGraphicsBlurEffect()
    effect.setBlurRadius(blur * dpr)
    effect.setBlurHints(QGraphicsBlurEffect.BlurHint.QualityHint)
    item.setGraphicsEffect(effect)
    scene.addItem(item)
    result = QImage(source.size(), QImage.Format.Format_ARGB32_Premultiplied)
    result.fill(Qt.GlobalColor.transparent)
    painter = QPainter(result)
    scene.render(painter, QRectF(result.rect()), QRectF(source.rect()))
    painter.end()

    pixmap = QPixmap.fromImage(result)
    pixmap.setDevicePixelRatio(dpr)
    return pixmap


# ---------------------------------------------------------------------- text
_FONTS: dict[str, QFont] = {}


@lru_cache(maxsize=256)
def _wrapped(text: str, font_key: str, width: int, max_lines: int) -> tuple[str, ...]:
    if not text:
        return ()
    font = _FONTS[font_key]
    layout = QTextLayout(text, font)
    layout.beginLayout()
    spans: list[tuple[int, int]] = []
    while len(spans) < max_lines:
        line = layout.createLine()
        if not line.isValid():
            break
        line.setLineWidth(width)
        spans.append((line.textStart(), line.textLength()))
    layout.endLayout()

    lines = [text[start:start + length].rstrip() for start, length in spans]
    last_start = spans[-1][0] if spans else 0
    if spans and last_start + spans[-1][1] < len(text):
        metrics = QFontMetricsF(font)
        rest = text[last_start:].replace("\n", " ")
        lines[-1] = metrics.elidedText(rest, Qt.TextElideMode.ElideRight, width)
    return tuple(lines)


def wrap_text(text: str, font: QFont, width: int, max_lines: int = 3) -> tuple[str, ...]:
    """Splits `text` into lines that fit in `width` (the last one is cut with "…" if needed)."""
    key = font.key()
    _FONTS.setdefault(key, QFont(font))
    return _wrapped(text, key, max(1, int(width)), max_lines)


def draw_lines(painter: QPainter, lines: tuple[str, ...], x: float, y: float, width: float,
               line_height: int, align: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft) -> float:
    """Draws the lines one under the other and returns the y position under the last one."""
    for line in lines:
        painter.drawText(QRectF(x, y, width, line_height), int(align | Qt.AlignmentFlag.AlignVCenter), line)
        y += line_height
    return y


def crisp(rect: QRectF, pen_width: float = 1.0) -> QRectF:
    """Moves the rectangle half a pixel so a 1 px line is drawn sharp."""
    half = pen_width / 2
    return rect.adjusted(half, half, -half, -half)


# ---------------------------------------------------------------------- small widgets
class IconView(QLabel):
    """Label that shows an icon, drawn for the pixel ratio of the screen."""

    def __init__(self, name: str, color: str, size: int = 16, parent: QWidget | None = None):
        super().__init__(parent)
        self._color = color
        self._size = size
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.set_icon(name)

    def set_icon(self, name: str, color: str | None = None) -> None:
        """Changes the icon and, optionally, its colour.

        Args:
            name: Name of the icon.
            color: New colour. If None, it does not change.
        """
        if color:
            self._color = color
        self.setPixmap(icons.icon_pixmap(name, self._color, self._size))


class Divider(QFrame):
    """A 1 px line, horizontal (full width) or vertical (fixed length)."""

    def __init__(self, color: str = Colors.N150, *, vertical: bool = False, length: int = 0,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.setStyleSheet(f"background-color: {color}; border: none;")
        if vertical:
            self.setFixedWidth(1)
            if length:
                self.setFixedHeight(length)
        else:
            self.setFixedHeight(1)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)


def transparent_scroll_area(widget: QWidget, *, horizontal: bool = False) -> QScrollArea:
    """Creates a scroll area without border and with a transparent background."""
    area = QScrollArea()
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(
        Qt.ScrollBarPolicy.ScrollBarAsNeeded if horizontal else Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    )
    area.setWidget(widget)
    area.viewport().setAutoFillBackground(False)
    widget.setAutoFillBackground(False)
    return area


# ---------------------------------------------------------------------- surfaces
class Surface(QWidget):
    """Widget painted with one colour, with an optional 1 px border.

    It is opaque, so the images used in the page animations are too. The border is filled instead
    of drawn with a pen, because with some screen scales a 1 px line can lose one side.

    Args:
        color: Background colour.
        border: Border colour, or None.
        parent: Parent widget.
    """

    def __init__(self, color: str, border: str | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self._color = QColor(color)
        self._border = QColor(border) if border else None

    def paintEvent(self, event) -> None:
        """Paints the border, if any, and the surface inside it."""
        painter = QPainter(self)
        if self._border is None:
            painter.fillRect(self.rect(), self._color)
            return
        painter.fillRect(self.rect(), self._border)
        painter.fillRect(self.rect().adjusted(1, 1, -1, -1), self._color)
