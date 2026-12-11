"""Risk level of a patient, calculated from the health questionnaire (Random Forest)."""

import logging

import numpy as np

from src.dtos.risk_result import RiskResult
from src.paths import RISK_MODEL

logger = logging.getLogger(__name__)


class RiskAssessor:
    """Estimates the fall risk level of a patient from the health questionnaire.

    It uses the Random Forest trained in `training/risk_assessment/train_risk_model.py`. The saved
    file also has the list of questions and the limits of each level. It is loaded the first time
    it is needed.
    """

    def __init__(self, model_path=RISK_MODEL):
        self._model_path = model_path
        self._saved: dict = {}

    def _load(self) -> dict:
        if not self._saved:
            import joblib  # loaded only when the first patient is added

            self._saved = joblib.load(self._model_path)
            logger.info("Risk model loaded from: %s", self._model_path)
        return self._saved

    def assess(self, answers: dict[str, float]) -> RiskResult:
        """Returns the risk level for the answers (keyed by the model's questions)."""
        saved = self._load()
        missing = [name for name in saved["features"] if name not in answers]
        if missing:
            raise ValueError(f"Missing answers for the risk model: {', '.join(missing)}")

        import pandas as pd

        row = pd.DataFrame([answers])[saved["features"]]   # same columns and order as in training
        probability = float(saved["model"].predict_proba(row)[0, 1])
        level = saved["levels"][int(np.digitize(probability, saved["thresholds"]))]
        logger.info("Risk assessed: %s (probability %.3f)", level, probability)
        return RiskResult(level, probability)
