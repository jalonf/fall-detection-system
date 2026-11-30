"""Colour tokens of the application: the palette every coloured surface takes its colour from.

Plain `#RRGGBB` strings without Qt, so the layers below the interface can use them too: the alert
e-mail (`src/notifications/template.py`) and the video thread, which draws the skeleton on the stage
colour. The interface reads them through `src/views/theme.py`, which builds its Qt colours, palette and
stylesheet from this class.
"""


class Colors:
    """Colour tokens. Colour is only used to communicate state or action."""

    # Neutrals (blue grey)
    N0 = "#FFFFFF"
    N50 = "#F5F7FA"
    N100 = "#EDF0F4"
    N150 = "#E3E7ED"
    N200 = "#D3D9E2"
    N300 = "#B4BECB"
    N400 = "#8792A4"     # icons and borders only, never text (3.1:1)
    N500 = "#5F6B7E"
    N600 = "#4A5567"
    N700 = "#344052"
    N900 = "#111827"

    # Primary (clinical blue)
    P50 = "#EEF3FB"
    P100 = "#DCE6F7"
    P200 = "#B7CBEE"
    P600 = "#1E4E9E"
    P700 = "#183F82"
    P800 = "#133268"
    BRAND = "#0E2347"    # only the brand panel of the sign-in screens

    # Success
    G50 = "#E8F5EE"
    G200 = "#A8D9BE"
    G500 = "#1F9D5C"
    G600 = "#157347"
    G700 = "#0F5A37"

    # Warning
    A50 = "#FFF5E6"
    A200 = "#F4CB8A"
    A500 = "#D98A0B"
    A600 = "#B36B00"
    A700 = "#8A5200"

    # Danger
    R50 = "#FDEDED"
    R200 = "#F2B3B5"
    R300 = "#E77F83"     # dim phase of the fall-alert pulse
    R600 = "#C0262D"
    R700 = "#A11E24"

    # Stage (dark surfaces behind the video)
    S900 = "#0F151D"
    S800 = "#18212C"
    S700 = "#263241"
    S300 = "#9AA6B6"
    S100 = "#E6EAF0"

    # --- Semantic names, also used outside views/ (the alert e-mail, the video thread): do not rename ---
    BACKGROUND = N50
    SURFACE = N0
    SURFACE_ALT = N100
    BORDER = N200
    BORDER_STRONG = N300
    PRIMARY = P600
    PRIMARY_SOFT = P50
    PRIMARY_BORDER = P200
    DANGER = R600
    DANGER_SOFT = R50
    DANGER_BORDER = R200
    DANGER_TEXT = R700
    TEXT_MAIN = N900
    TEXT_BODY = N700
    TEXT_MUTED = N600
    TEXT_SUBTLE = N500
    TRACK = N150
    STAGE = S900

