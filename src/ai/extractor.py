"""3D pose extraction with MediaPipe Pose Landmarker."""

import logging
import time

import cv2
import numpy as np

from src.dtos.skeleton import Skeleton
from src.paths import POSE_MODEL

logger = logging.getLogger(__name__)

LEFT_HIP, RIGHT_HIP = 23, 24


def _center_on_hips(coords: np.ndarray) -> np.ndarray:
    """Centres the pose on the hips, so it does not matter where the person is standing."""
    return coords - (coords[LEFT_HIP] + coords[RIGHT_HIP]) / 2


class MediaPipeExtractor:
    """Gets the 3D pose of one person in each frame using MediaPipe.

    MediaPipe's VIDEO mode needs timestamps that always increase, so they are taken from the
    monotonic clock.

    Args:
        min_detection_confidence: Minimum confidence to detect a person.
        min_tracking_confidence: Minimum confidence to keep following them between frames.
        model_path: The `.task` model file. By default `POSE_MODEL` (the full model).
    """

    def __init__(
        self,
        min_detection_confidence: float = 0.6,
        min_tracking_confidence: float = 0.6,
        model_path: str | None = None,
    ):
        if model_path is None:
            model_path = str(POSE_MODEL)
        logger.info("Initializing robust MediaPipeExtractor with model path: %s", model_path)
        # MediaPipe is slow to import, so it is imported here, when monitoring starts,
        # and not when the application opens.
        import mediapipe as mp
        from mediapipe.tasks.python.core.base_options import BaseOptions
        from mediapipe.tasks.python.vision.core.vision_task_running_mode import (
            VisionTaskRunningMode as RunningMode,
        )
        from mediapipe.tasks.python.vision.pose_landmarker import (
            PoseLandmarker,
            PoseLandmarkerOptions,
        )

        self._mp = mp
        options = PoseLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=model_path),
            running_mode=RunningMode.VIDEO,
            num_poses=1,
            min_pose_detection_confidence=min_detection_confidence,
            min_pose_presence_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
            output_segmentation_masks=False,
        )
        self._landmarker = PoseLandmarker.create_from_options(options)
        
        # Last timestamp sent to MediaPipe (each new one must be greater)
        self._last_timestamp_ms = 0
        logger.info("MediaPipe PoseLandmarker successfully initialized.")

    def extract_pose(self, frame_bgr: np.ndarray) -> Skeleton | None:
        """Finds the pose of the person in a frame.

        Args:
            frame_bgr: OpenCV frame (H, W, 3) in BGR.

        Returns:
            A `Skeleton` with the 33 3D points in metres centred on the hips (the model input)
            and the 2D points used to draw it, or None if no person is found.
        """
        # 1. Convert the frame to RGB, which is what MediaPipe expects
        frame_rgb = np.ascontiguousarray(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))
        mp_image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=frame_rgb)

        # 2. Timestamp in ms, always greater than the previous one
        current_ms = int(time.monotonic() * 1000)
        if current_ms <= self._last_timestamp_ms:
            current_ms = self._last_timestamp_ms + 1
        self._last_timestamp_ms = current_ms

        # 3. Run MediaPipe
        result = self._landmarker.detect_for_video(mp_image, current_ms)

        if not result.pose_world_landmarks or not result.pose_landmarks:
            logger.debug("No pose detected in the current frame.")
            return None

        # 4. 3D points in metres, centred on the hips (this is what the GRU receives)
        landmarks_3d = result.pose_world_landmarks[0]
        pose = _center_on_hips(np.array([(lm.x, lm.y, lm.z) for lm in landmarks_3d], dtype=np.float32))

        # 5. 2D points on the image, used to draw the skeleton
        landmarks_2d = result.pose_landmarks[0]

        return Skeleton(
            pose =pose,
            landmarks_2d=landmarks_2d
        )

    def release(self) -> None:
        """Frees the resources used by MediaPipe."""
        logger.info("Releasing MediaPipe landmarker C++ resources...")
        self._landmarker.close()
        logger.info("MediaPipe resources successfully released.")