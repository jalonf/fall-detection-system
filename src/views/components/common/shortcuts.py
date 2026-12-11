"""Keyboard shortcuts of a page."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QWidget


def add_shortcut(widget: QWidget, keys: tuple[str, ...], slot: Callable[[], object]) -> QAction:
    """Adds a keyboard shortcut that works when the focus is inside `widget`.

    Args:
        widget: Page of the shortcut.
        keys: Key combinations, for example ("Ctrl+Return", "Ctrl+Enter").
        slot: Function that is called.

    Returns:
        The action (for example, to enable or disable the shortcut).
    """
    action = QAction(widget)
    action.setShortcuts([QKeySequence(key) for key in keys])
    action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
    action.triggered.connect(slot)
    widget.addAction(action)
    return action
