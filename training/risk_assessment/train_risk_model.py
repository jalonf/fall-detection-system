"""Trains and evaluates the Random Forest that sets the patient's risk level.

It logs the cross-validated AUC and the observed event rate per level, saves the confusion
matrices in `docs/risk_assessment/` and stores the model, its questions and the limits of each
level in `models/risk_model/risk_random_forest.joblib`.

    python -m training.risk_assessment.train_risk_model
"""

import logging

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import ConfusionMatrixDisplay, confusion_matrix, roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict

from src.paths import DOCS_DIR, RISK_MODEL
from training.risk_assessment.build_risk_dataset_esde import (
    DATASET_FILE,
    PREDICTOR_COLUMNS,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

TARGET = "y_accident_home"             # accident at home in the last 12 months: the survey's closest proxy of a fall at home
LEVELS = ["LOW", "MEDIUM", "HIGH"]
LEVEL_PERCENTILES = (50, 80)           # LOW: lowest 50 % of the probabilities, HIGH: highest 20 %
RANDOM_STATE = 42


def build_model() -> RandomForestClassifier:
    """The Random Forest and its hyperparameters (chosen by comparing configurations with cross-validation)."""
    return RandomForestClassifier(
        n_estimators=500,        # number of trees
        min_samples_leaf=30,     # every leaf groups at least 30 people: avoids memorizing individuals
        max_features=3,          # each split only looks at 3 random questions: makes the trees different
        n_jobs=-1,
        random_state=RANDOM_STATE,
    )


def save_confusion_matrices(y: pd.Series, levels: pd.Series) -> None:
    """Draws one confusion matrix for each way of using the level: flag from MEDIUM, or flag only at HIGH."""
    rules = {"MEDIUM or HIGH": levels != "LOW", "HIGH only": levels == "HIGH"}
    _, axes = plt.subplots(1, len(rules), figsize=(11, 4))
    for ax, (rule, flagged) in zip(axes, rules.items()):
        matrix = confusion_matrix(y, flagged.astype(int), labels=[0, 1])
        ConfusionMatrixDisplay(matrix, display_labels=["No", "Yes"]).plot(cmap="Blues", ax=ax, colorbar=False)
        ax.set(title=f"Flagged when the level is {rule}", xlabel="Flagged by the model", ylabel="Had the event")

        tn, fp, fn, tp = matrix.ravel()
        logger.info("%s -> sensitivity (events found) %.2f, specificity %.2f, precision %.2f",
                    rule, tp / (tp + fn), tn / (tn + fp), tp / (tp + fp))

    docs_dir = DOCS_DIR / "risk_assessment"
    docs_dir.mkdir(parents=True, exist_ok=True)
    plt.savefig(docs_dir / "confusion_matrix.png", dpi=300, bbox_inches="tight")
    plt.close()


def main() -> None:
    """Evaluates the model with cross-validation and saves the final one."""
    data = pd.read_csv(DATASET_FILE)
    X, y = data[PREDICTOR_COLUMNS], data[TARGET]
    logger.info("Loaded %d people, %d questions. People with the event: %.1f%%", len(X), X.shape[1], 100 * y.mean())

    # 1. Cross-validation: every person is predicted by a model that has NOT seen them,
    #    so the probabilities are honest (the final model would be too optimistic on its own data).
    model = build_model()
    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)
    probabilities = cross_val_predict(model, X, y, cv=folds, method="predict_proba")[:, 1]
    logger.info("Cross-validated AUC: %.3f (0.5 is chance, 1 is perfect)", roc_auc_score(y, probabilities))

    # 2. Risk levels: the limits are percentiles of those probabilities (the application uses
    #    the same np.digitize, see src/ai/risk_assessor.py).
    thresholds = np.percentile(probabilities, LEVEL_PERCENTILES).tolist()
    levels = pd.Series(np.array(LEVELS)[np.digitize(probabilities, thresholds)], name="level")
    report = y.groupby(levels).agg(people="count", events="sum", event_rate="mean").loc[LEVELS]
    logger.info("Probability limits: LOW < %.3f <= MEDIUM < %.3f <= HIGH", *thresholds)
    logger.info("People and observed event rate per level:\n%s", report.round(3).to_string())
    save_confusion_matrices(y, levels)

    # 3. Final model, trained with all the data, saved with what the application needs to use it.
    model.fit(X, y)
    importance = pd.Series(model.feature_importances_, index=X.columns).sort_values(ascending=False)
    logger.info("Most important questions:\n%s", importance.head(10).round(3).to_string())

    RISK_MODEL.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "features": list(X.columns), "thresholds": thresholds, "levels": LEVELS}, RISK_MODEL)
    logger.info("Model saved at '%s'.", RISK_MODEL)


if __name__ == "__main__":
    main()
