"""Evaluates and trains the two GRU fall-detection models (15 and 30 FPS).

The evaluation is by subject: the people recorded are split into 5 groups (StratifiedGroupKFold)
and each group is predicted by a model trained without any of its videos, so no window of a test
person (nor the window of the same video that overlaps it) is ever seen in training. Two
kinds of results are logged, as the mean and standard deviation over the 5 groups:

- Windows: accuracy, precision, recall, F1 (threshold 0.5) and ROC AUC of every one-second window.
- Videos, as the application decides: every test video is replayed one pose at a time through the
  model with the application's hysteresis. A fall video is detected if it raises an alarm; a
  normal-activity video that raises one is a false alarm.

The pooled confusion matrices go to `docs/<mode>/`. Then the final model is trained with every
subject but a fifth of them, kept apart for early stopping, and saved in `models/fall_detection/`.

    python -m training.fall_detection.train_fall_model                  # evaluate and train
    python -m training.fall_detection.train_fall_model --evaluate-only  # evaluate, keep the models
"""

import os

os.environ["TF_ENABLE_ONEDNN_OPTS"] = "0"
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"

import argparse
import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")   # files only, no window

import matplotlib.pyplot as plt
import numpy as np
import tensorflow as tf
from keras import layers, models
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GroupShuffleSplit, StratifiedGroupKFold

from src.ai.fall_model import POSE_VALUES, is_fall
from src.paths import DOCS_DIR, FALL_MODELS_DIR, FALL_PROCESSED_DIR

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

SEED = 42
FOLDS = 5                     # groups of subjects of the evaluation
VALIDATION_SUBJECTS = 0.2     # share of the training subjects kept apart for early stopping
EPOCHS, BATCH_SIZE, PATIENCE = 20, 32, 4

MODES = (
    # (folder in data/ and docs/, model file, window length)
    ("high_risk_30fps", "fall_gru_high_risk_30fps.keras", 30),
    ("low_risk_15fps", "fall_gru_low_risk_15fps.keras", 15),
)


def load_dataset(folder: Path) -> list[np.ndarray]:
    """The windows (X), their labels (y), and the subject and video each window comes from."""
    try:
        return [np.load(folder / f"{name}_data.npy") for name in ("X", "y", "subject", "video")]
    except FileNotFoundError as err:
        raise FileNotFoundError(
            f"Missing {err.filename}. Build it with: python -m training.fall_detection.build_fall_dataset"
        ) from err


def build_model(seq_len: int) -> tf.keras.Model:
    """The GRU: one second of poses in, the probability of a fall out."""
    model = models.Sequential([
        layers.Input(shape=(seq_len, POSE_VALUES)),
        layers.GRU(64),
        layers.Dropout(0.3),
        layers.Dense(32, activation="relu"),
        layers.Dense(1, activation="sigmoid"),
    ])
    model.compile(optimizer="adam", loss="binary_crossentropy")
    return model


def fit(model: tf.keras.Model, X: np.ndarray, y: np.ndarray, subjects: np.ndarray, seed: int,
        checkpoint: Path | None = None) -> None:
    """Trains with a fifth of the subjects kept apart for early stopping, keeping the best weights.

    With `checkpoint`, the best model is also saved to that file.
    """
    splitter = GroupShuffleSplit(n_splits=1, test_size=VALIDATION_SUBJECTS, random_state=seed)
    train, validation = next(splitter.split(X, groups=subjects))
    callbacks: list[tf.keras.callbacks.Callback] = [
        tf.keras.callbacks.EarlyStopping(monitor="val_loss", patience=PATIENCE, restore_best_weights=True)]
    if checkpoint is not None:
        callbacks.append(tf.keras.callbacks.ModelCheckpoint(str(checkpoint), monitor="val_loss", save_best_only=True))
    model.fit(X[train], y[train], validation_data=(X[validation], y[validation]), epochs=EPOCHS,
              batch_size=BATCH_SIZE, callbacks=callbacks, verbose=0)


def count_alarms(probabilities: np.ndarray) -> int:
    """The alarms the application would raise for these consecutive probabilities (with its hysteresis)."""
    alarms, falling = 0, False
    for probability in probabilities:
        now = is_fall(float(probability), falling)
        alarms += now and not falling
        falling = now
    return alarms


def video_alarms(model: tf.keras.Model, X: np.ndarray, videos: np.ndarray, seq_len: int) -> dict[int, int]:
    """Replays every video one pose at a time, as the application does, and counts its alarms.

    The pose sequence of each video is rebuilt from its windows, which start every half second (the
    step of `build_fall_dataset.window_step`) and are stored in time order.
    """
    step = (seq_len + 1) // 2
    sequences: dict[int, np.ndarray] = {}
    for window, video in zip(X, videos.tolist()):
        known = sequences.get(video)
        sequences[video] = window if known is None else np.concatenate([known, window[seq_len - step:]])

    windows, owners = [], []
    for video, sequence in sequences.items():
        for start in range(len(sequence) - seq_len + 1):
            windows.append(sequence[start:start + seq_len])
            owners.append(video)
    probabilities = model.predict(np.stack(windows), batch_size=1024, verbose=0).ravel()
    owners = np.array(owners)
    return {video: count_alarms(probabilities[owners == video]) for video in sequences}


def evaluate_by_subject(X: np.ndarray, y: np.ndarray, subjects: np.ndarray, videos: np.ndarray, seq_len: int,
                        mode: str) -> None:
    """Cross-validation by subject: every window and video is predicted by a model that never saw that person."""
    folds = StratifiedGroupKFold(n_splits=FOLDS, shuffle=True, random_state=SEED)
    per_fold = []
    window_true, window_pred, video_true, video_alarm = [], [], [], []

    for fold, (train, test) in enumerate(folds.split(X, y, groups=subjects), start=1):
        tf.keras.utils.set_random_seed(SEED + fold)
        model = build_model(seq_len)
        fit(model, X[train], y[train], subjects[train], seed=SEED + fold)

        # Windows, at 0.5
        probability = model.predict(X[test], verbose=0).ravel()
        truth, prediction = y[test].astype(int), (probability >= 0.5).astype(int)

        # Videos, as the application decides
        alarms = video_alarms(model, X[test], videos[test], seq_len)
        label = dict(zip(videos[test].tolist(), truth.tolist()))
        raised = np.array([count > 0 for count in alarms.values()])
        fall_video = np.array([label[video] == 1 for video in alarms])

        scores = {
            "accuracy": accuracy_score(truth, prediction),
            "precision": precision_score(truth, prediction, zero_division=0),
            "recall": recall_score(truth, prediction, zero_division=0),
            "f1": f1_score(truth, prediction, zero_division=0),
            "roc_auc": roc_auc_score(truth, probability),
            "falls_detected": raised[fall_video].mean(),
            "adl_false_alarms": raised[~fall_video].mean(),
        }
        per_fold.append(scores)
        logger.info("[%s] fold %d (subjects %s): %s", mode, fold, sorted(set(subjects[test].tolist())),
                    ", ".join(f"{name} {value:.3f}" for name, value in scores.items()))

        window_true += truth.tolist()
        window_pred += prediction.tolist()
        video_true += fall_video.astype(int).tolist()
        video_alarm += raised.astype(int).tolist()

    for name in per_fold[0]:
        values = [scores[name] for scores in per_fold]
        logger.info("[%s] %-17s %.3f ± %.3f", mode, name, np.mean(values), np.std(values))

    # Pooled confusion matrices: windows (at 0.5) and videos (as the application).
    _, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4))
    for ax, true, predicted, title in ((ax1, window_true, window_pred, "Windows, unseen subjects"),
                                       (ax2, video_true, video_alarm, "Videos, with the app's alarm")):
        matrix = confusion_matrix(true, predicted, labels=[0, 1])
        ConfusionMatrixDisplay(matrix, display_labels=["ADL", "Fall"]).plot(cmap="Blues", ax=ax, colorbar=False)
        ax.set_title(f"{title} - {mode}")
    ax2.set_xlabel("Alarm raised (ADL = no, Fall = yes)")
    plt.savefig(DOCS_DIR / mode / "confusion_matrix.png", dpi=300, bbox_inches="tight")
    plt.close()


def train_final_model(X: np.ndarray, y: np.ndarray, subjects: np.ndarray, seq_len: int, model_path: Path) -> None:
    """Trains the model the application uses and saves it."""
    tf.keras.utils.set_random_seed(SEED)
    model_path.parent.mkdir(parents=True, exist_ok=True)
    fit(build_model(seq_len), X, y, subjects, seed=SEED, checkpoint=model_path)
    logger.info("Model saved at '%s'.", model_path)


def main(argv: list[str] | None = None) -> None:
    """Evaluates both models by subject and, unless --evaluate-only, trains and saves them."""
    parser = argparse.ArgumentParser(prog="python -m training.fall_detection.train_fall_model")
    parser.add_argument("--evaluate-only", action="store_true", help="evaluate by subject and keep the saved models")
    args = parser.parse_args(argv)

    for mode, model_file, seq_len in MODES:
        try:
            X, y, subjects, videos = load_dataset(FALL_PROCESSED_DIR / mode)
        except FileNotFoundError as err:
            logger.error("%s", err)
            continue
        logger.info("[%s] %d windows (%d falls) from %d videos of %d subjects", mode, len(y), int(y.sum()),
                    len(np.unique(videos)), len(np.unique(subjects)))
        (DOCS_DIR / mode).mkdir(parents=True, exist_ok=True)
        evaluate_by_subject(X, y, subjects, videos, seq_len, mode)
        if not args.evaluate_only:
            train_final_model(X, y, subjects, seq_len, FALL_MODELS_DIR / model_file)


if __name__ == "__main__":
    main()
