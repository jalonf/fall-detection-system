"""Heading of the sign-in and sign-up pages: an icon, the title and the subtitle.

The icon is in a 48 px square without border, so it does not look like a button of the form.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from src.views import icons
from src.views.theme import Colors, Radius, Space, Type, make_label, set_props

TILE = 48
_ICON = 24
WIDE_PAGE = 960   # from this page width, the title is bigger


class IconTile(QWidget):
    """48 px square with an icon, shown in the page heading.

    Args:
        icon: Name of the icon (see `icons.ICONS`).
        parent: Parent widget.
    """
    def __init__(self, icon: str, parent: QWidget | None = None):
        super().__init__(parent)
        self._icon = icon
        self.setFixedSize(TILE, TILE)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, event) -> None:
        """Paints the P50 square and the icon centred on it."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(Colors.P50))
        painter.drawRoundedRect(QRectF(self.rect()), Radius.R_MD, Radius.R_MD)
        offset = (TILE - _ICON) / 2
        painter.drawPixmap(QPointF(offset, offset), icons.icon_pixmap(self._icon, Colors.P600, _ICON,
                                                                      self.devicePixelRatioF()))


class PageHeading(QWidget):
    """Icon, title (bigger on wide screens) and the subtitle under it.

    Args:
        icon: Name of the icon.
        title: Title of the page.
        subtitle: Text under the title.
        parent: Parent widget.
    """

    def __init__(self, icon: str, title: str, subtitle: str, parent: QWidget | None = None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(Space.S4)
        row.addWidget(IconTile(icon), 0, Qt.AlignmentFlag.AlignVCenter)

        text = QVBoxLayout()
        text.setContentsMargins(0, 0, 0, 0)
        text.setSpacing(Space.S1)
        self.title = make_label(title, "title-lg")
        self.subtitle = make_label(subtitle, "body", "secondary", wrap=True)
        text.addWidget(self.title)
        text.addWidget(self.subtitle)
        row.addLayout(text, 1)

    def fit_to(self, page_width: int) -> None:
        """Makes the title bigger if the page is wide, or normal otherwise.

        Args:
            page_width: Width of the page.
        """
        role = "display" if page_width >= WIDE_PAGE else "title-lg"
        if self.title.property("type") != role:
            set_props(self.title, type=role)
            self.title.setMinimumHeight(Type.line_height(role))
