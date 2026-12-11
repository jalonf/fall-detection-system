"""Telemetry: measurements of a processed frame, shown in the administrator's panel."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Telemetry:
    """Measurements of a processed frame.

    The field names are the same as the keys of the panel's metrics (`skeleton_panel.Metric.key`).

    Attributes:
        pose_ms: Time spent on the frame in the video thread (pose and face blur), in ms.
        model_ms: Time the GRU took on its last window, in ms. None before the first window.
        confidence: Mean visibility of the points (0-1). 0 if nobody is detected.
        centroid_y: Height of the middle of the hips (0 = top of the image, 1 = bottom), or None
            if the hips cannot be seen well.
    """

    pose_ms: float
    model_ms: float | None = None
    confidence: float = 0.0
    centroid_y: float | None = None
