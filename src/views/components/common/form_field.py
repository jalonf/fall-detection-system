"""Form field: label, control and a help or error message."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from src.strings import Common
from src.views.components.common.painting import IconView
from src.views.theme import Colors, make_label, set_props


class FieldMessage(QWidget):
    """Help text or error message (red, with an icon) shown under a control."""

    def __init__(self, help_text: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self._help = help_text
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 6, 0, 0)
        layout.setSpacing(6)
        self._icon = IconView("alert-circle", Colors.R700, 12)
        icon_box = QVBoxLayout()
        icon_box.setContentsMargins(0, 2, 0, 0)
        icon_box.addWidget(self._icon)
        icon_box.addStretch(1)
        layout.addLayout(icon_box)
        self._text = make_label("", "caption", "secondary", wrap=True)
        self._text.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        layout.addWidget(self._text, 1)
        self.set_error(None)

    def set_error(self, message: str | None) -> None:
        """Shows an error, or the help text if there is no error.

        Args:
            message: The error, or None or "" for no error.
        """
        error = bool(message)
        self._icon.setVisible(error)
        text = message if error else self._help
        self._text.setText(text or "")
        set_props(self._text, tone="danger" if error else "secondary")
        self.setVisible(bool(text))

    def text(self) -> str:
        """Returns the text shown, or "" if the message is hidden."""
        parent = self.parentWidget()
        shown = self.isVisibleTo(parent) if parent is not None else not self.isHidden()
        return self._text.text() if shown else ""


class FormField(QWidget):
    """Form field: a label, the control and a message under it.

    `set_error(msg)` marks the control as invalid (red border) and shows `msg`. An empty string
    marks it as invalid without a message, and None clears the error.
    """

    def __init__(self, label: str, control: QWidget, *, help_text: str = "", optional: bool = False,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.control = control
        self._help = help_text
        self._invalid = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)
        self.label: QLabel = make_label(label, "body-strong", "body")
        self.label.setBuddy(control)
        header.addWidget(self.label)
        header.addStretch(1)
        if optional:
            header.addWidget(make_label(Common.OPTIONAL, "caption", "tertiary"))
        layout.addLayout(header)
        layout.addSpacing(6)
        layout.addWidget(control)
        self._message = FieldMessage(help_text)
        layout.addWidget(self._message)

        if not control.accessibleName():
            control.setAccessibleName(label)
        if help_text:
            control.setAccessibleDescription(help_text)

    def set_error(self, message: str | None) -> None:
        """Marks the control as invalid and shows a message, or clears the error.

        Args:
            message: The error. "" marks it as invalid without a message and None clears it.
        """
        self._invalid = message is not None
        set_invalid = getattr(self.control, "set_invalid", None)     # only inputs that paint their own border
        if callable(set_invalid):
            set_invalid(self._invalid)
        else:
            set_props(self.control, invalid=self._invalid)
        self._message.set_error(message or None)
        self.control.setAccessibleDescription(message or self._help)

    def has_error(self) -> bool:
        """True if the field is marked as invalid."""
        return self._invalid
