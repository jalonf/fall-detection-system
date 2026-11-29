"""Unit tests of the fall decision with hysteresis (`is_fall` in `src/ai/fall_model.py`)."""

import pytest

from src.ai.fall_model import FALL_OFF, FALL_ON, is_fall


@pytest.mark.parametrize(
    ("probability", "was_fall", "expected"),
    [
        (0.0, False, False),
        (FALL_ON - 0.01, False, False),   # just below the start threshold: no fall yet
        (FALL_ON, False, True),           # the start threshold itself starts a fall
        (1.0, False, True),
        (1.0, True, True),
        (FALL_ON - 0.01, True, True),     # a fall goes on between both thresholds...
        (FALL_OFF, True, True),           # ...and at the end threshold itself
        (FALL_OFF - 0.01, True, False),   # it ends below FALL_OFF
        (0.0, True, False),
    ],
)
def test_hysteresis(probability, was_fall, expected):
    """A fall starts at FALL_ON and lasts until the probability drops below FALL_OFF."""
    assert is_fall(probability, was_fall) is expected


def test_thresholds_leave_a_hysteresis_band():
    """The end threshold is below the start threshold, so a probability near 0.5 is one fall."""
    assert 0 < FALL_OFF < FALL_ON < 1


def test_a_hovering_probability_is_a_single_fall():
    """A probability that hovers between the thresholds after a fall starts never splits it."""
    was_fall = False
    starts = 0
    for probability in [0.2, 0.65, 0.55, 0.45, 0.58, 0.41, 0.3, 0.2]:
        now = is_fall(probability, was_fall)
        starts += now and not was_fall
        was_fall = now
    assert starts == 1
    assert was_fall is False
