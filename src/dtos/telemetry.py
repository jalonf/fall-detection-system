"""Telemetry: the measurements of one processed frame, shown in the administrators' pose panel."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Telemetry:
    """Measurements of one processed frame.

    The field names are also the keys of the pose panel's metrics (`skeleton_panel.Metric.key`).

    Attributes:
        pose_ms: Time the video thread spent on the frame (MediaPipe pose and face blur), in ms.
        model_ms: Time the GRU took on its latest window (in the fall detection thread), in ms;
            None before its first window.
        confidence: Mean visibility of the landmarks (0-1); 0 when nobody is detected.
        centroid_y: Normalised height of the hips' midpoint (0 = top of the frame, 1 = bottom),
            or None when the hips are not visible enough.
    """

    pose_ms: float
    model_ms: float | None = None
    confidence: float = 0.0
    centroid_y: float | None = None
