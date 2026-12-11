"""RiskResult: risk level of a patient, calculated from the questionnaire."""

from dataclasses import dataclass


@dataclass(frozen=True)
class RiskResult:
    """Result of a risk assessment.

    Attributes:
        level: "LOW", "MEDIUM" or "HIGH". It decides the monitoring strategy.
        probability: Probability (0-1) of an accident at home in the last 12 months (the target
            used in training, the closest thing to a fall at home in the survey).
    """

    level: str
    probability: float
