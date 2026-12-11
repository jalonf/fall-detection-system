"""Loads the GRU fall model and decides when there is a fall."""

import logging
from collections.abc import Callable

import numpy as np

logger = logging.getLogger(__name__)

POSE_VALUES = 99   # values per frame: 33 points x (x, y, z)
FALL_ON = 0.6      # a fall starts when the probability reaches this value
FALL_OFF = 0.4     # and ends when it goes below this one


def is_fall(probability: float, was_fall: bool) -> bool:
    """Decides if the window is a fall, using two thresholds (hysteresis).

    A fall starts at FALL_ON and lasts until the probability goes below FALL_OFF. This way a
    probability that moves around 0.5 counts as one fall and not several. The training scripts
    use the same function.

    Args:
        probability: The model's output for the newest window (0-1).
        was_fall: Whether the previous window was a fall.
    """
    return probability >= (FALL_OFF if was_fall else FALL_ON)


class FallModelError(RuntimeError):
    """Error raised when the fall model cannot be loaded or keeps failing.

    Without the model no fall would ever be detected, so monitoring stops and shows the error.
    """


def load_fall_model(model_path: str, seq_len: int) -> Callable[[np.ndarray], float]:
    """Loads the Keras model and checks that it accepts our windows.

    A window of zeros is passed through the model once, so a wrong file fails here and not
    during monitoring. The model is called directly instead of with `model.predict()` because
    it is faster for a single window.

    Args:
        model_path: The `.keras` file.
        seq_len: Poses per window (one second at the model's frame rate).

    Returns:
        A function that takes a (1, seq_len, POSE_VALUES) float32 window and returns the
        probability (0-1) that it shows a fall.

    Raises:
        FallModelError: If the file cannot be loaded or the model does not return one
            probability for these windows.
    """
    # TensorFlow is slow to import, so it is imported here, when monitoring starts,
    # and not when the application opens.
    import tensorflow as tf

    try:
        model = tf.keras.models.load_model(model_path, compile=False)
    except Exception as err:   # Keras can raise many different errors here
        raise FallModelError(f"Could not load the fall model {model_path}: {err}") from err

    # A GRU accepts windows of any length, so a wrong length would not fail, it would just predict badly.
    declared = tuple(model.input_shape[1:])
    if declared not in ((seq_len, POSE_VALUES), (None, POSE_VALUES)):
        raise FallModelError(
            f"The fall model {model_path} expects windows of shape {declared}, "
            f"but the pipeline sends ({seq_len}, {POSE_VALUES})"
        )

    try:
        output = model(np.zeros((1, seq_len, POSE_VALUES), dtype=np.float32), training=False)
    except Exception as err:
        raise FallModelError(f"The fall model {model_path} cannot run on the window: {err}") from err
    if tuple(output.shape) != (1, 1):
        raise FallModelError(f"The fall model {model_path} returns shape {tuple(output.shape)} instead of (1, 1)")

    logger.info("Fall model loaded: %s", model_path)
    return lambda window: float(model(window, training=False)[0][0])
