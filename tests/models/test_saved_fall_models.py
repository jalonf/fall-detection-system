"""Tests of the saved GRU fall models (`load_fall_model` in `src/ai/fall_model.py`).

They load the real `.keras` files of the repository, so they need TensorFlow and take a few seconds.
"""

import numpy as np
import pytest

from src.ai.fall_model import POSE_VALUES, FallModelError, load_fall_model
from src.domain.monitoring_profiles import HighRiskStrategy, LowRiskStrategy

pytestmark = pytest.mark.models

STRATEGIES = [LowRiskStrategy(), HighRiskStrategy()]


@pytest.fixture(scope="module", params=STRATEGIES, ids=lambda strategy: f"{strategy.fps}fps")
def loaded(request):
    """Each saved GRU model, loaded once for the module, with the window length it was trained for."""
    strategy = request.param
    return load_fall_model(strategy.model_path, strategy.fps), strategy.fps


def test_model_returns_a_probability_for_a_zero_window(loaded):
    """A window of the right shape gives one probability between 0 and 1."""
    predict, seq_len = loaded
    probability = predict(np.zeros((1, seq_len, POSE_VALUES), dtype=np.float32))
    assert isinstance(probability, float)
    assert 0.0 <= probability <= 1.0


def test_model_returns_a_probability_for_random_poses(loaded):
    """Random normalised poses (coordinates in [0, 1]) also give a probability between 0 and 1."""
    predict, seq_len = loaded
    rng = np.random.default_rng(0)
    for _ in range(5):
        window = rng.random((1, seq_len, POSE_VALUES), dtype=np.float32)
        assert 0.0 <= predict(window) <= 1.0


def test_model_is_deterministic(loaded):
    """The same window always gives the same probability (no dropout at inference)."""
    predict, seq_len = loaded
    window = np.random.default_rng(1).random((1, seq_len, POSE_VALUES), dtype=np.float32)
    assert predict(window) == pytest.approx(predict(window))


def test_missing_model_file_raises(tmp_path):
    """A model file that does not exist is reported as `FallModelError`, not as a Keras error."""
    with pytest.raises(FallModelError):
        load_fall_model(str(tmp_path / "missing.keras"), 15)


def _save_tiny_model(path, seq_len, outputs):
    """Saves a tiny untrained GRU that takes (seq_len, POSE_VALUES) windows and returns `outputs` values."""
    import tensorflow as tf

    model = tf.keras.Sequential([
        tf.keras.Input((seq_len, POSE_VALUES)),
        tf.keras.layers.GRU(2),
        tf.keras.layers.Dense(outputs, activation="sigmoid"),
    ])
    model.save(path)
    return str(path)


def test_model_for_another_window_length_is_rejected(tmp_path):
    """A model saved for 15-frame windows cannot be used with 30-frame windows."""
    path = _save_tiny_model(tmp_path / "gru15.keras", 15, outputs=1)
    with pytest.raises(FallModelError, match="expects windows"):
        load_fall_model(path, 30)


def test_model_with_more_than_one_output_is_rejected(tmp_path):
    """A model that does not return one probability per window is rejected when it is loaded."""
    path = _save_tiny_model(tmp_path / "two_outputs.keras", 15, outputs=2)
    with pytest.raises(FallModelError, match=r"instead of \(1, 1\)"):
        load_fall_model(path, 15)
