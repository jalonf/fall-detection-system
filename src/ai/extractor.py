"""3D pose extraction with MediaPipe Pose Landmarker."""

import logging
import os
import time

import cv2
import numpy as np
from dotenv import load_dotenv

from src.ai import preload
from src.dtos.skeleton import Skeleton
from src.paths import POSE_MODEL, from_root

load_dotenv()

logger = logging.getLogger(__name__)

LEFT_HIP, RIGHT_HIP = 23, 24


def _center_on_hips(coords: np.ndarray) -> np.ndarray:
    """Moves the pose so the midpoint of the hips is the origin (where the person stands no longer matters)."""
    return coords - (coords[LEFT_HIP] + coords[RIGHT_HIP]) / 2


class MediaPipeExtractor:
    """Extracts the 3D pose of one person per frame with MediaPipe.

    MediaPipe's VIDEO mode needs strictly increasing timestamps: they come from the monotonic
    clock, so dropped frames or FPS changes never break its tracking.

    Args:
        min_detection_confidence: Minimum confidence to detect (and keep) a person.
        min_tracking_confidence: Minimum confidence to keep tracking between frames.
        model_path: The `.task` model. By default `POSE_LANDMARKER_MODEL_PATH` (a relative path is
            taken from the project root) or, without it, the full pose model.
    """

    def __init__(
        self,
        min_detection_confidence: float = 0.6,
        min_tracking_confidence: float = 0.6,
        model_path: str | None = None,
    ):
        if model_path is None:
            model_path = str(from_root(os.getenv("POSE_LANDMARKER_MODEL_PATH") or POSE_MODEL))
        logger.info("Initializing robust MediaPipeExtractor with model path: %s", model_path)
        # MediaPipe takes seconds to import: `preload` loads it in the background after the window
        # appears, never when the application starts. This waits for it (in the video thread).
        preload.wait()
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
        
        # Strictly increasing timestamp control independent of FPS
        self._last_timestamp_ms = 0
        logger.info("MediaPipe PoseLandmarker successfully initialized.")

    def extract_pose(self, frame_bgr: np.ndarray) -> Skeleton | None:
        """Processes a BGR frame, calculating a safe monotonic timestamp resistant to frame drops or FPS drops.

        Args:
            frame_bgr (np.ndarray): Raw OpenCV frame (H, W, 3) in BGR format.

        Returns:
            A `Skeleton` with the model input (33x3 coordinates in meters centred on the hips) and
            the 2D screen-space landmarks used for drawing, or None when no person is found.
        """
        # 1. Ensure memory continuity and color conversion
        frame_rgb = np.ascontiguousarray(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))
        mp_image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=frame_rgb)

        # 2. Generate a secure, strictly increasing timestamp resilient to variable FPS
        current_ms = int(time.monotonic() * 1000)
        if current_ms <= self._last_timestamp_ms:
            current_ms = self._last_timestamp_ms + 1
        self._last_timestamp_ms = current_ms

        # 3. MediaPipe inference
        result = self._landmarker.detect_for_video(mp_image, current_ms)

        if not result.pose_world_landmarks or not result.pose_landmarks:
            logger.debug("No pose detected in the current frame.")
            return None

        # 4. 3D world landmarks (in meters), centred on the hips: the model input
        landmarks_3d = result.pose_world_landmarks[0]
        pose = _center_on_hips(np.array([(lm.x, lm.y, lm.z) for lm in landmarks_3d], dtype=np.float32))

        # 5. Normalized 2D screen-space landmarks for drawing
        landmarks_2d = result.pose_landmarks[0]

        return Skeleton(
            pose =pose,
            landmarks_2d=landmarks_2d
        )

    def release(self) -> None:
        """Safely releases underlying C++ native resources."""
        logger.info("Releasing MediaPipe landmarker C++ resources...")
        self._landmarker.close()
        logger.info("MediaPipe resources successfully released.")