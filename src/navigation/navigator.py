"""Shows one screen at a time and creates and destroys them.

A `Screen` is a view and its controllers. `Navigator.show(screen)`:

1. stops the controllers of the old screen first (for example, it releases the camera);
2. fades from the old view to the new one and calls `entered()` on the new view;
3. when the fade ends, calls `left()` on the old view and destroys it, unless it is
   `persistent` (the sign-in screen is reused).

The navigator does not decide which screen comes next, that is done by `AppCoordinator`.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from PySide6.QtCore import QObject, Slot
from PySide6.QtWidgets import QMainWindow, QStackedWidget, QVBoxLayout, QWidget

from src.views.components.common.page_transition import PageTransition
from src.views.screen_view import ScreenView
from src.views.theme import Motion

logger = logging.getLogger(__name__)


@dataclass(eq=False)
class Screen:
    """A view and its controllers (one for each page of a dashboard).

    Attributes:
        view: The view that is shown.
        controllers: Its controllers. Their `shutdown()` is called when leaving the screen.
        persistent: If True, the screen is kept and reused instead of destroyed.
    """
    view: ScreenView
    controllers: tuple[object, ...] = ()
    persistent: bool = False

    def name(self) -> str:
        """Returns the class name of the view (for the log)."""
        return type(self.view).__name__

    def stop(self) -> None:
        """Calls `shutdown()` on the controllers that have it, to release the camera and threads."""
        for controller in self.controllers:
            shutdown = getattr(controller, "shutdown", None)
            if callable(shutdown):
                shutdown()


class Navigator(QObject):
    """Shows the screens inside the main window.

    Args:
        window: The main window.
    """

    def __init__(self, window: QMainWindow):
        super().__init__(window)
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 0, 0)
        self._stack = QStackedWidget()
        layout.addWidget(self._stack)
        window.setCentralWidget(host)
        # The fade is inside the central widget, so the toasts stay on top of it
        self._transition = PageTransition(host, shift=0, duration=Motion.PAGE, crossfade=True)
        self._transition.finished.connect(self._on_transition_finished)
        self._current: Screen | None = None
        self._leaving: list[Screen] = []

    @property
    def current(self) -> Screen | None:
        """The current screen, or None before the first one."""
        return self._current

    def show(self, screen: Screen) -> None:
        """Shows `screen` (the steps are explained at the top of this file)."""
        previous = self._current
        if previous is screen:
            return
        logger.info("Navigating from [%s] to [%s]", previous.name() if previous else "None", screen.name())
        self._transition.finish()        # end any fade that is still running
        if previous is not None:
            previous.stop()
            self._leaving.append(previous)
        if self._stack.indexOf(screen.view) < 0:
            self._stack.addWidget(screen.view)
        self._current = screen
        self._transition.slide(self._stack, screen.view)
        screen.view.entered()

    def shutdown(self) -> None:
        """Stops the controllers of the current screen (when the window closes)."""
        self._transition.finish()
        if self._current is not None:
            self._current.stop()

    @Slot()
    def _on_transition_finished(self) -> None:
        leaving, self._leaving = self._leaving, []
        for screen in leaving:
            if screen is self._current:
                continue
            screen.view.left()
            if not screen.persistent:
                self._stack.removeWidget(screen.view)
                screen.view.deleteLater()
                logger.debug("Screen %s destroyed", screen.name())
