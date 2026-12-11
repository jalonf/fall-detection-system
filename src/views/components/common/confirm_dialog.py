"""Confirmation dialog: a 420 px card with title, text, Cancel and an action, over a darker window.

It is drawn inside the window instead of as a separate window, because with a normal modal dialog
Windows plays a sound every time the user clicks the main window. Clicks outside the card are
ignored, the focus stays on the two buttons, and `exec()` / `ask()` wait for the answer. Esc
cancels and Enter presses the focused button.

It appears and disappears with a fade, but `exec()` returns as soon as a button is pressed.
"""

from __future__ import annotations

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QEvent,
    QEventLoop,
    QPropertyAnimation,
    QRect,
    QRectF,
    Qt,
    Slot,
)
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)

from src.strings import Common
from src.views.components.common.button import Button
from src.views.components.common.painting import shadow_pixmap
from src.views.theme import Colors, Motion, Radius, Space, make_label, qcolor

WIDTH = 420
_BLUR, _DY, _ALPHA = 24, 8, 0.16
_DIM = 0.32          # opacity of the dark background
_RISE = 8            # pixels the card moves up while it appears


class ConfirmDialog(QWidget):
    """Confirmation dialog drawn inside the window over a dark background.

    Args:
        parent: Any widget of the window.
        title: Question asked.
        body: Text under the title.
        action: Text of the confirm button.
        destructive: If True, the button is red and the focus starts on Cancel.
    """
    def __init__(self, parent: QWidget, title: str, body: str, action: str, *, destructive: bool = False):
        window = parent.window()
        super().__init__(window)
        self.hide()
        self._window = window
        self._accepted = False
        self._loop: QEventLoop | None = None
        self._previous_focus: QWidget | None = None
        self.setAccessibleName(title)
        self.setAccessibleDescription(body)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.card = QWidget(self)
        layout = self._card_layout = QVBoxLayout(self.card)
        layout.setContentsMargins(Space.S6, Space.S6, Space.S6, Space.S6)
        layout.setSpacing(0)
        self.title_label = make_label(title, "title-md", wrap=True)
        layout.addWidget(self.title_label)
        layout.addSpacing(Space.S2)
        self.body_label = make_label(body, "body", "body", wrap=True)
        layout.addWidget(self.body_label)
        layout.addSpacing(Space.S6)
        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(Space.S2)
        buttons.addStretch(1)
        self.cancel_button = Button(Common.CANCEL, "secondary", "md")
        self.action_button = Button(action, "danger" if destructive else "primary", "md")
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.action_button)
        layout.addLayout(buttons)

        self.cancel_button.clicked.connect(self.reject)
        self.action_button.clicked.connect(self.accept)
        self._initial_focus = self.cancel_button if destructive else self.action_button
        self._delete_when_closed = False
        self._snapshot = QPixmap()
        self._shown = 0.0
        self._fade = QPropertyAnimation(self, b"shown", self)
        self._fade.finished.connect(self._on_fade_finished)
        window.installEventFilter(self)

    def _get_shown(self) -> float:
        return self._shown

    def _set_shown(self, value: float) -> None:
        self._shown = value
        self.update()

    shown = Property(float, _get_shown, _set_shown)

    # ------------------------------------------------------------------ API
    def open(self) -> None:
        """Shows the dialog without waiting (`exec` waits for the answer)."""
        self._previous_focus = QApplication.focusWidget()
        self._place()
        self._snapshot = self.card.grab()
        self.card.hide()                 # an image of the card is shown during the fade
        self.show()
        self.raise_()
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        self._animate(1.0, Motion.BASE, Motion.OUT)

    def exec(self) -> bool:
        """Shows the dialog and waits. Returns True if the user confirms."""
        self.open()
        self._loop = QEventLoop(self)
        self._loop.exec()
        self._loop = None
        return self._accepted

    @Slot()
    def accept(self) -> None:
        """Closes the dialog with a confirmation."""
        self._finish(True)

    @Slot()
    def reject(self) -> None:
        """Closes the dialog without confirming."""
        self._finish(False)

    @staticmethod
    def ask(parent: QWidget, title: str, body: str, action: str, *, destructive: bool = False) -> bool:
        """Asks for confirmation and returns the answer (the dialog deletes itself after closing)."""
        dialog = ConfirmDialog(parent, title, body, action, destructive=destructive)
        dialog._delete_when_closed = True
        return dialog.exec()

    def _finish(self, accepted: bool) -> None:
        if not self.isVisible() or self.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents):
            return               # already answered
        self._accepted = accepted
        self._snapshot = self.card.grab()
        self.card.hide()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)   # the window can be used at once
        if self._previous_focus is not None and self._previous_focus.isVisible():
            self._previous_focus.setFocus(Qt.FocusReason.OtherFocusReason)
        self._animate(0.0, Motion.FAST, Motion.IN)
        if self._loop is not None:
            self._loop.quit()

    def _animate(self, end: float, duration: int, curve) -> None:
        self._fade.stop()
        self._fade.setDuration(duration)
        self._fade.setEasingCurve(QEasingCurve(curve))
        self._fade.setStartValue(self._shown)
        self._fade.setEndValue(end)
        self._fade.start()

    @Slot()
    def _on_fade_finished(self) -> None:
        if self._shown >= 1.0:           # fade finished: show the real card with the focus
            self.card.show()
            self._snapshot = QPixmap()
            self._initial_focus.setFocus(Qt.FocusReason.OtherFocusReason)
            return
        self.hide()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        if self._delete_when_closed:
            self.deleteLater()

    # ------------------------------------------------------------------ geometry
    def card_rect(self) -> QRect:
        """Returns the position and size of the card, centred in the window."""
        height = self._card_layout.totalHeightForWidth(WIDTH)
        rect = QRect(0, 0, WIDTH, height)
        rect.moveCenter(self.rect().center())
        return rect

    def _place(self) -> None:
        self.setGeometry(self._window.rect())
        self.card.setGeometry(self.card_rect())
        self._card_layout.activate()     # calculate the layout before the first image

    def eventFilter(self, watched, event) -> bool:
        """Keeps the dialog covering the whole window when it is resized."""
        if watched is self._window and event.type() == QEvent.Type.Resize and self.isVisible():
            self._place()
        return False

    # ------------------------------------------------------------------ input: the overlay is modal
    def mousePressEvent(self, event) -> None:
        """Ignores the clicks outside the card."""
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        """Ignores the clicks outside the card."""
        event.accept()

    def wheelEvent(self, event) -> None:
        """Ignores scrolling, so the content behind does not move."""
        event.accept()

    def keyPressEvent(self, event) -> None:
        """Esc cancels and Enter presses the focused button."""
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            focused = self.focusWidget()
            (focused if isinstance(focused, QAbstractButton) else self._initial_focus).click()
        event.accept()

    def focusNextPrevChild(self, next_child: bool) -> bool:
        """Tab moves between the two buttons only."""
        target = self.action_button if self.focusWidget() is self.cancel_button else self.cancel_button
        target.setFocus(Qt.FocusReason.TabFocusReason)
        return True

    # ------------------------------------------------------------------ painting
    def paintEvent(self, event) -> None:
        """Paints the dark background, the shadow and the card (an image of it during the fade)."""
        painter = QPainter(self)
        shown = self._shown
        painter.fillRect(self.rect(), qcolor(Colors.N900, _DIM * shown))
        card = self.card.geometry().translated(0, round(_RISE * (1.0 - shown)))
        dpr = round(self.devicePixelRatioF(), 2)
        painter.setOpacity(shown)
        painter.drawPixmap(card.left() - _BLUR, card.top() - _BLUR,
                           shadow_pixmap(card.width(), card.height(), Radius.R_LG, _BLUR, _DY, _ALPHA, dpr))
        painter.setPen(QColor(Colors.N200))
        painter.setBrush(QColor(Colors.N0))
        painter.drawRect(QRectF(card).adjusted(0.5, 0.5, -0.5, -0.5))
        if not self._snapshot.isNull():
            painter.drawPixmap(card.topLeft(), self._snapshot)
