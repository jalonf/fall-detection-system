"""Design values and theme of the application.

Spacing, sizes, corner radii, animation times and text styles are defined here, and the colours
come from `src/palette.py`. `style.qss` uses them through @TOKEN@ markers that `ThemeManager`
replaces, and the custom painted widgets use the same classes, so everything looks the same.
Sizes used by only one component are constants in the file of that component.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

from PySide6.QtCore import QEasingCurve
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from src.palette import Colors


def qcolor(value: str, alpha: float = 1.0) -> QColor:
    """Returns a QColor from a #RRGGBB colour, with an optional opacity (0-1)."""
    color = QColor(value)
    if alpha < 1.0:
        color.setAlphaF(alpha)
    return color


def mix(first: str, second: str, amount: float) -> QColor:
    """Mixes two colours: 0 gives `first` and 1 gives `second`."""
    a, b = QColor(first), QColor(second)
    return QColor(
        round(a.red() + (b.red() - a.red()) * amount),
        round(a.green() + (b.green() - a.green()) * amount),
        round(a.blue() + (b.blue() - a.blue()) * amount),
    )


# ---------------------------------------------------------------------- typography
@dataclass(frozen=True)
class TypeSpec:
    """Text style of one role.

    Attributes:
        px: Font size in pixels.
        weight: 400 (regular) or 600 (semibold).
        line: Line height in pixels.
        tracking: Letter spacing in pixels.
    """
    px: int
    weight: int
    line: int
    tracking: float = 0.0


_WEIGHTS = {400: QFont.Weight.Normal, 600: QFont.Weight.DemiBold}


class Type:
    """Text styles. A label gets one with `label.setProperty("type", role)`."""

    ROLES: ClassVar[dict[str, TypeSpec]] = {
        "display": TypeSpec(28, 600, 36, -0.2),
        "title-lg": TypeSpec(22, 600, 28, -0.1),
        "title-md": TypeSpec(16, 600, 22),
        "title-sm": TypeSpec(14, 600, 20),
        "lead": TypeSpec(14, 400, 22),          # only the text of the brand panel
        "body": TypeSpec(13, 400, 20),
        "body-strong": TypeSpec(13, 600, 20),
        "caption": TypeSpec(12, 400, 16),
        "caption-strong": TypeSpec(12, 600, 16),
        "overline": TypeSpec(11, 600, 16, 0.6),
        "metric": TypeSpec(16, 600, 22),
    }

    _cache: ClassVar[dict[tuple[str, bool], QFont]] = {}

    @classmethod
    def font(cls, role: str, *, tabular: bool = False) -> QFont:
        """Returns the font of a role, based on the application font."""
        key = (role, tabular)
        font = cls._cache.get(key)
        if font is None:
            spec = cls.ROLES[role]
            font = QFont(QApplication.font())
            font.setPixelSize(spec.px)
            font.setWeight(_WEIGHTS[spec.weight])
            if spec.tracking:
                font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spec.tracking)
            if tabular:
                font.setFeature(QFont.Tag("tnum"), 1)
            cls._cache[key] = font
        return QFont(font)

    @classmethod
    def line_height(cls, role: str) -> int:
        """Returns the line height of a role.

        Args:
            role: Type role (see `ROLES`).

        Returns:
            Line height in pixels.
        """
        return cls.ROLES[role].line

    @classmethod
    def reset_cache(cls) -> None:
        """Clears the saved fonts (when the application font changes)."""
        cls._cache.clear()

    @classmethod
    def qss(cls) -> str:
        """Returns the `QLabel[type="<role>"]` rules that are added to the stylesheet."""
        rules = []
        for role, spec in cls.ROLES.items():
            rules.append(
                f'QLabel[type="{role}"] {{ font-size: {spec.px}px; font-weight: {spec.weight}; '
                f"letter-spacing: {spec.tracking:g}px; }}"
            )
        return "\n".join(rules) + "\n"


# ---------------------------------------------------------------------- spacing, sizes, shape, motion
class Space:
    """Spacing values (multiples of 4). All margins and gaps use them."""

    S1 = 4
    S2 = 8
    S3 = 12
    S4 = 16
    S5 = 20
    S6 = 24
    S8 = 32
    S10 = 40


class Size:
    """Heights of controls and bars, and icon sizes, in pixels."""
    H_SM = 28           # icon buttons in headers, filter combo
    H_MD = 36           # panel buttons and combos
    H_LG = 40           # form inputs and buttons
    TOPBAR = 56
    CONTEXT_BAR = 60
    PANEL_HEADER = 48
    PANEL_FOOTER = 56
    ICON_SM = 16
    ICON_MD = 20
    ICON_LG = 32


class Radius:
    """Corner radii: square panels and slightly rounded controls."""

    R_SM = 2            # badges, checkboxes, tooltips, pills
    R_MD = 2            # buttons, inputs, segments, callouts
    R_LG = 0            # panels, toasts, dialogs: square
    R_INNER = R_MD - 1  # first / last segment inside a bordered control


class Motion:
    """Animation durations (ms) and easing curves.

    Things that appear slow down at the end (`OUT`), things that leave speed up (`IN`), and
    leaving is faster. Fades use `FADE`. If a new animation starts, the old one ends at once, so
    the user never has to wait.
    """
    FAST = 150          # closing toasts and dialogs
    BASE = 200          # opening small things, scrolling to a field
    SLOW = 280          # pages and form sections
    PAGE = 360          # change between screens (sign-in and dashboard)
    PULSE = 1200        # one blink of the fall alert
    OUT = QEasingCurve.Type.OutCubic
    IN = QEasingCurve.Type.InCubic
    FADE = QEasingCurve.Type.InOutSine


# ---------------------------------------------------------------------- widget helpers
def set_props(widget: QWidget, **props) -> None:
    """Sets properties used by the stylesheet and updates the style of the widget."""
    changed = False
    for name, value in props.items():
        if isinstance(value, bool):
            value = "true" if value else "false"
        if widget.property(name) != value:
            widget.setProperty(name, value)
            changed = True
    if changed:
        style = widget.style()
        style.unpolish(widget)
        style.polish(widget)
        widget.update()


def make_label(text: str = "", role: str = "body", tone: str | None = None, *,
               wrap: bool = False, parent: QWidget | None = None) -> QLabel:
    """Creates a QLabel with a text style (and colour tone)."""
    label = QLabel(text, parent)
    label.setProperty("type", role)
    if tone:
        label.setProperty("tone", tone)
    label.setWordWrap(wrap)
    if not wrap:
        label.setMinimumHeight(Type.line_height(role))
    return label


def make_tabular_label(text: str, role: str, tone: str | None = None, *, sample: str = "",
                       parent: QWidget | None = None) -> QLabel:
    """Creates a label with tabular figures, for clocks, durations and metrics.

    All the digits have the same width, so the text does not move when it changes. With
    `sample` the width of the label is fixed.

    Args:
        text: Initial text.
        role: Type role (see `Type.ROLES`).
        tone: Colour tone of the stylesheet, or None.
        sample: Widest text it will show (it fixes the width).
        parent: Parent widget.

    Returns:
        The label.
    """
    label = QLabel(text, parent)
    label.setFont(Type.font(role, tabular=True))
    if tone:
        label.setProperty("tone", tone)
    label.setMinimumHeight(Type.line_height(role))
    if sample:
        label.setFixedWidth(label.fontMetrics().horizontalAdvance(sample) + 2)
    return label


C = Colors


# ---------------------------------------------------------------------- theme
class ThemeManager:
    """Applies the theme to the application: style, palette, font and stylesheet."""
    STYLESHEET = Path(__file__).with_name("style.qss")
    ASSETS = Path(__file__).with_name("assets")   # images of the stylesheet (arrows, check marks)
    _MARKER = re.compile(r"@([A-Z][A-Z0-9_]*)@")

    @classmethod
    def setup_theme(cls, app: QApplication) -> None:
        """Applies the Fusion style, the palette, the font and the stylesheet (only once)."""
        app.setStyle("Fusion")
        app.setPalette(cls.palette())
        app.setFont(cls.app_font())
        Type.reset_cache()
        app.setStyleSheet(cls.stylesheet())

    @staticmethod
    def app_font() -> QFont:
        """Returns the application font: Segoe UI (Arial as fallback), 13 px."""
        font = QFont()
        font.setFamilies(["Segoe UI", "Arial"])
        font.setPixelSize(13)
        font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        return font

    @staticmethod
    def palette() -> QPalette:
        """Returns the palette built from the colour tokens."""
        palette = QPalette()
        role = QPalette.ColorRole
        roles = {
            role.Window: C.N50, role.WindowText: C.N900, role.Base: C.N0, role.AlternateBase: C.N50,
            role.Text: C.N900, role.PlaceholderText: C.N500, role.Button: C.N0, role.ButtonText: C.N900,
            role.Highlight: C.P600, role.HighlightedText: C.N0, role.ToolTipBase: C.N900,
            role.ToolTipText: C.N0, role.Link: C.P600, role.LinkVisited: C.P700, role.BrightText: C.N0,
            role.Light: C.N0, role.Midlight: C.N100, role.Mid: C.N300, role.Dark: C.N400, role.Shadow: C.N400,
        }
        for color_role, value in roles.items():
            palette.setColor(color_role, QColor(value))
        disabled = QPalette.ColorGroup.Disabled
        for color_role in (role.Text, role.ButtonText, role.WindowText):
            palette.setColor(disabled, color_role, QColor(C.N400))
        return palette

    @classmethod
    def tokens(cls) -> dict[str, str]:
        """Returns the values of the @TOKEN@ markers: colours, spacing, sizes, radii and assets.

        Qt reads relative `url()`s from the working directory, so @ASSETS@ is the full path of
        `views/assets/`.
        """
        tokens: dict[str, str] = {"ASSETS": cls.ASSETS.as_posix()}
        for name, value in vars(Colors).items():
            if name.isupper() and isinstance(value, str):
                tokens[name] = value
        for source in (Space, Size, Radius):
            for name, value in vars(source).items():
                if name.isupper() and isinstance(value, int):
                    tokens[name] = f"{value}px"
        return tokens

    @classmethod
    def stylesheet(cls) -> str:
        """Builds the stylesheet: the text rules and `style.qss` with the tokens replaced.

        Raises:
            KeyError: If `style.qss` uses a token that does not exist.
        """
        tokens = cls.tokens()

        def substitute(match: re.Match) -> str:
            name = match.group(1)
            if name not in tokens:
                raise KeyError(f"Unknown style token @{name}@ in {cls.STYLESHEET.name}")
            return tokens[name]

        template = cls.STYLESHEET.read_text(encoding="utf-8")
        return Type.qss() + cls._MARKER.sub(substitute, template)
