"""Base class for the screens that `Navigator` shows."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget


class ScreenView(QWidget):
    """A full screen of the window (the sign-in screen or a dashboard).

    `Navigator` calls `entered` and `left`, so the screen does not depend on show and hide events
    (which also happen when the window is minimised).
    """

    def entered(self) -> None:
        """Called when the screen is shown."""

    def left(self) -> None:
        """Called when the screen is no longer shown."""
