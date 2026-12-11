"""Image functions for the video thread: drawing, face blur and conversion to Qt.

They all work with BGR NumPy frames (OpenCV format). The drawing functions change the frame
they receive instead of returning a copy.
"""

import logging
from functools import cache
from typing import Any

import cv2
import numpy as np
from PySide6.QtGui import QImage

from src.strings import Video

logger = logging.getLogger(__name__)


@cache
def _mediapipe_drawing() -> tuple[Any, Any, Any]:
    """Returns the MediaPipe drawing helpers and pose connections.

    They are imported the first time a skeleton is drawn, not when the application starts.
    """
    from mediapipe.framework.formats import landmark_pb2
    from mediapipe.python.solutions import drawing_utils, pose
    return landmark_pb2, drawing_utils, pose

# BGR colours
FALL_COLOR = (0, 0, 255)
OK_COLOR = (0, 255, 127)
WHITE = (255, 255, 255)

MIN_VISIBILITY = 0.3   # points with less visibility are not used for the person's box
FACE_LANDMARKS = 11    # MediaPipe points 0-10: nose, eyes, ears and mouth
FACE_BLUR_PX = 8       # the face is reduced to this size and then enlarged again (pixelated)
MIN_FACE_PX = 8        # smaller faces (far away) are not blurred


def person_bounds(landmarks, width: int, height: int, margin: int = 0):
    """Returns the box (x1, y1, x2, y2) around the visible points plus `margin`, or None."""
    visible = [lm for lm in landmarks if lm.visibility > MIN_VISIBILITY]
    if not visible:
        return None

    xs = [int(lm.x * width) for lm in visible]
    ys = [int(lm.y * height) for lm in visible]
    return (
        max(0, min(xs) - margin),
        max(0, min(ys) - margin),
        min(width, max(xs) + margin),
        min(height, max(ys) + margin),
    )


def censor_face(frame, landmarks) -> None:
    """Blurs the face so it is not shown on screen or in the capture."""
    height, width, _ = frame.shape
    xs = [int(lm.x * width) for lm in landmarks[:FACE_LANDMARKS]]
    ys = [int(lm.y * height) for lm in landmarks[:FACE_LANDMARKS]]

    # Box of the face with some margin (more on top, for the forehead and hair)
    margin_x = int((max(xs) - min(xs)) * 0.4)
    margin_y = int((max(ys) - min(ys)) * 0.5)
    x1, x2 = max(0, min(xs) - margin_x), min(width, max(xs) + margin_x)
    y1, y2 = max(0, min(ys) - int(margin_y * 1.5)), min(height, max(ys) + margin_y)
    face_w, face_h = x2 - x1, y2 - y1
    if min(face_w, face_h) < MIN_FACE_PX:
        return

    # Reduce and enlarge the face (pixelate). It hides the face as well as a big Gaussian blur
    # but is much faster when the face is close to the camera.
    scale = FACE_BLUR_PX / max(face_w, face_h)
    tiny = cv2.resize(frame[y1:y2, x1:x2], (max(1, round(face_w * scale)), max(1, round(face_h * scale))),
                      interpolation=cv2.INTER_AREA)
    frame[y1:y2, x1:x2] = cv2.resize(tiny, (face_w, face_h), interpolation=cv2.INTER_LINEAR)


def draw_person_box(frame, box, is_fall: bool) -> None:
    """Draws a box around the person with a label: green 'PERSONA' or red 'ALERTA'."""
    x1, y1, x2, y2 = box
    color, label, thickness = (FALL_COLOR, Video.FALL, 3) if is_fall else (OK_COLOR, Video.PERSON, 2)

    cv2.rectangle(frame, (x1, y1), (x2, y2), color, 1, cv2.LINE_AA)

    for x, dx in ((x1, 20), (x2, -20)):
        for y, dy in ((y1, 20), (y2, -20)):
            cv2.line(frame, (x, y), (x + dx, y), color, thickness, cv2.LINE_AA)
            cv2.line(frame, (x, y), (x, y + dy), color, thickness, cv2.LINE_AA)

    # Label above the box (inside the image)
    text_w, text_h = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, thickness - 1)[0]
    text_y = max(y1 - 6, text_h + 6)
    cv2.rectangle(frame, (x1, text_y - text_h - 4), (x1 + text_w, text_y + 2), color, -1)
    cv2.putText(
        frame, label, (x1, text_y), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
        WHITE if is_fall else color, thickness - 1, cv2.LINE_AA,
    )


def draw_skeleton(image, landmarks, color, size: int) -> None:
    """Draws the skeleton lines in white and the joints in `color`."""
    pb2, mp_drawing, mp_pose = _mediapipe_drawing()
    landmark_list = pb2.NormalizedLandmarkList(landmark=[
        pb2.NormalizedLandmark(x=lm.x, y=lm.y, z=lm.z, visibility=lm.visibility)
        for lm in landmarks
    ])
    mp_drawing.draw_landmarks(
        image, landmark_list, mp_pose.POSE_CONNECTIONS,
        mp_drawing.DrawingSpec(color=WHITE, thickness=size, circle_radius=size),
        mp_drawing.DrawingSpec(color=color, thickness=size),
    )


def to_qimage(bgr) -> QImage:
    """Converts a BGR array to a QImage.

    Qt can read BGR directly, so no colour conversion is needed. `.copy()` makes the QImage
    independent of the NumPy array, which is reused for the next frame.

    Args:
        bgr: Image (H, W, 3), it can be a crop.

    Returns:
        A QImage with its own copy of the data.
    """
    bgr = np.ascontiguousarray(bgr)   # a crop is not contiguous in memory
    height, width, _ = bgr.shape
    return QImage(bgr.data, width, height, bgr.strides[0], QImage.Format.Format_BGR888).copy()


