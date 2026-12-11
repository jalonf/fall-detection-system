"""Animation between two pages of a stack: a horizontal slide or a fade.

It is used for every page change: between screens, tabs, sign-in and sign-up, the patient list
and the new patient form, and the steps of a form.

A layer over the stack paints images of the pages, moving and fading them, and then shows the
real page. Everything is controlled by one animated value, `progress` (0 to 1).

* Slide (`crossfade=False`): the old page disappears first and then the new one appears, so the
  two are never seen on top of each other.
* Fade (`crossfade=True`): the new page is already shown underneath (a video keeps playing) and
  only the image of the old page fades out over it.
"""

from __future__ import annotations

from PySide6.QtCore import (
    Property,
    QAbstractAnimation,
    QCoreApplication,
    QEasingCurve,
    QEvent,
    QPropertyAnimation,
    Signal,
    Slot,
)
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QStackedWidget, QWidget

from src.views.theme import Colors, Motion

_OUT_UNTIL = 0.35      # slide: the old page is gone at this point (0..1)
_IN_FROM = 0.2         # and the new one starts to appear here


class PageTransition(QWidget):
    """Layer that slides or fades between two pages of a QStackedWidget.

    Args:
        parent: Parent of the stack (the layer is placed over the stack).
        background: Colour behind the pages during a slide.
        shift: Pixels the pages move (0: they do not move).
        duration: Duration of the animation, in ms.
        crossfade: Fade instead of slide (see the top of the file).

    Signals:
        finished: The animation ended and the new page is the current one.
    """
    finished = Signal()

    def __init__(self, parent: QWidget, *, background: str = Colors.N0, shift: float = 24.0,
                 duration: int = Motion.SLOW, crossfade: bool = False):
        super().__init__(parent)
        self.hide()
        self._background = QColor(background)
        self._shift = shift
        self._crossfade = crossfade
        self._from = QPixmap()
        self._to = QPixmap()
        self._direction = 1.0
        self._progress = 0.0
        self._animation = QPropertyAnimation(self, b"progress", self)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.setDuration(duration)
        self._animation.setEasingCurve(QEasingCurve(Motion.FADE if crossfade else Motion.OUT))
        self._animation.finished.connect(self._on_finished)

    def _get_progress(self) -> float:
        return self._progress

    def _set_progress(self, value: float) -> None:
        self._progress = value
        self.update()

    progress = Property(float, _get_progress, _set_progress)

    # ------------------------------------------------------------------ API
    def is_running(self) -> bool:
        """True while an animation is running."""
        return self._animation.state() == QAbstractAnimation.State.Running

    def slide(self, stack: QStackedWidget, target: QWidget, forward: bool = True) -> None:
        """Changes the current page of `stack` to `target`, with an animation if it is visible.

        Args:
            stack: The stack.
            target: One of the pages of the stack.
            forward: If True the new page comes from the right, otherwise from the left.
        """
        current = stack.currentWidget()
        if current is target:
            return
        self.finish()               # end any animation that is still running
        if not stack.isVisible() or current is None:
            stack.setCurrentWidget(target)
            self.finished.emit()
            return
        self._from = current.grab()
        if self._crossfade:
            stack.setCurrentWidget(target)
        else:
            target.setGeometry(current.geometry())
            layout = target.layout()
            if layout is not None:
                layout.activate()
            stack.setCurrentWidget(target)
            # Some pages (the step forms) update their layout when shown, so it is applied
            # first and the image looks like the final page.
            for _ in range(3):
                QCoreApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
            self._to = target.grab()

        self._direction = 1.0 if forward else -1.0
        self._progress = 0.0
        self.setGeometry(stack.geometry())
        self.show()
        self.raise_()
        self._animation.start()

    def finish(self) -> None:
        """Ends the running animation straight away."""
        if self.is_running():
            self._animation.stop()
            self._on_finished()

    # ------------------------------------------------------------------ internals
    @Slot()
    def _on_finished(self) -> None:
        self.hide()
        self._from = QPixmap()
        self._to = QPixmap()
        self.finished.emit()

    def paintEvent(self, event) -> None:
        """Paints the images of the pages with their current position and opacity."""
        painter = QPainter(self)
        progress = self._progress
        offset = self._shift * self._direction
        if self._crossfade:
            if not self._from.isNull():
                painter.setOpacity(1.0 - progress)
                painter.drawPixmap(round(-offset * progress), 0, self._from)
            return
        painter.fillRect(self.rect(), self._background)
        if not self._from.isNull() and progress < _OUT_UNTIL:
            painter.setOpacity(1.0 - progress / _OUT_UNTIL)
            painter.drawPixmap(round(-offset * progress), 0, self._from)
        if not self._to.isNull() and progress > _IN_FROM:
            painter.setOpacity((progress - _IN_FROM) / (1.0 - _IN_FROM))
            painter.drawPixmap(round(offset * (1.0 - progress)), 0, self._to)
