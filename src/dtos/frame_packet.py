"""FramePacket: what the interface shows for each processed frame."""

from dataclasses import dataclass

from PySide6.QtGui import QImage

from src.dtos.telemetry import Telemetry


@dataclass(frozen=True)
class FramePacket:
    """Everything the interface needs to show a processed frame.

    Attributes:
        frame: Camera image with the box and the skeleton drawn on it.
        skeleton: Only the skeleton, cropped around the person.
        telemetry: Measurements of the frame (for the administrator's panel).
    """

    frame: QImage
    skeleton: QImage
    telemetry: Telemetry
