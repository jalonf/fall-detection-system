"""FallPrediction: result of the fall model for the last window."""

from dataclasses import dataclass


@dataclass(frozen=True)
class FallPrediction:
    """Result of the fall detection thread for the last window of poses.

    Attributes:
        is_fall: True while there is a fall (decided with hysteresis).
        probability: Probability (0-1) given by the model.
        model_ms: Time the GRU took, in ms.
    """

    is_fall: bool
    probability: float
    model_ms: float = 0.0
