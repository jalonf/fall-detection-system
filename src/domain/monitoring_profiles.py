"""Monitoring strategies (Strategy pattern): camera settings and fall model for each risk level.

They are used by the threads (to open the camera and load the model), the controllers (to choose
one) and the views (to show the camera settings), so they are kept here in the domain.
"""

from src.paths import FALL_MODELS_DIR


class MonitoringStrategy:
    """How a patient is monitored: camera resolution and FPS, and the model for those FPS.

    Each subclass just sets the values.

    Attributes:
        name: Risk level ("LOW", "MEDIUM" or "HIGH").
        width: Camera width in pixels.
        height: Camera height in pixels.
        fps: Frames per second. It is also the window size of the model (one second).
        model_path: The `.keras` model trained for those FPS.
    """

    name: str
    width: int
    height: int
    fps: int
    model_path: str


class LowRiskStrategy(MonitoringStrategy):
    """LOW risk: 640 x 480 at 15 FPS, with the 15-frame model."""
    name = "LOW"
    width, height, fps = 640, 480, 15
    model_path = str(FALL_MODELS_DIR / "fall_gru_low_risk_15fps.keras")


class MediumRiskStrategy(MonitoringStrategy):
    """MEDIUM risk: 1280 x 720 at 15 FPS, with the 15-frame model."""
    name = "MEDIUM"
    width, height, fps = 1280, 720, 15
    model_path = str(FALL_MODELS_DIR / "fall_gru_low_risk_15fps.keras")


class HighRiskStrategy(MonitoringStrategy):
    """HIGH risk: 1280 x 720 at 30 FPS, with the 30-frame model."""
    name = "HIGH"
    width, height, fps = 1280, 720, 30
    model_path = str(FALL_MODELS_DIR / "fall_gru_high_risk_30fps.keras")


_STRATEGIES: dict[str, type[MonitoringStrategy]] = {
    "LOW": LowRiskStrategy,
    "MEDIUM": MediumRiskStrategy,
    "HIGH": HighRiskStrategy,
}
RISK_LEVELS = tuple(_STRATEGIES)   # ("LOW", "MEDIUM", "HIGH")
# The strictest level. Used when the level of a patient is unknown, and as the first test
# profile of the administrators.
DEFAULT_RISK_LEVEL = HighRiskStrategy.name


def strategy_for(risk_level: str | None) -> MonitoringStrategy:
    """Returns the monitoring strategy for a risk level.

    If the level is unknown or missing, `DEFAULT_RISK_LEVEL` (HIGH) is used.
    """
    strategy_cls = _STRATEGIES.get((risk_level or "").upper(), _STRATEGIES[DEFAULT_RISK_LEVEL])
    return strategy_cls()
