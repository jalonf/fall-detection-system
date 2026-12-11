"""Skeleton: the pose that MediaPipe finds in a frame."""

from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass(frozen=True)
class Skeleton:
    """Pose of the person in a frame, in 3D and in 2D.

    Attributes:
        pose: Input of the model: 33 points x (x, y, z) in metres, centred on the hips.
        landmarks_2d: 2D points on the image (x, y from 0 to 1, and visibility), used to draw
            the skeleton, crop the person and blur the face.
    """

    pose: np.ndarray
    landmarks_2d: list[Any]
