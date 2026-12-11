"""Video thread: reads a camera or a video file and processes each frame."""

import logging
import os
import threading
import time

import cv2
import numpy as np
from PySide6.QtCore import QThread, Signal

from src.ai.extractor import LEFT_HIP, RIGHT_HIP, MediaPipeExtractor
from src.ai.fall_model import FallModelError
from src.domain.monitoring_profiles import (
    HighRiskStrategy,
    LowRiskStrategy,
    MonitoringStrategy,
)
from src.dtos.frame_packet import FramePacket
from src.dtos.telemetry import Telemetry
from src.palette import Colors
from src.strings import Messages
from src.threads.fall_detection_thread import FallDetectionThread
from src.threads.frame_utils import (
    FALL_COLOR,
    OK_COLOR,
    censor_face,
    draw_person_box,
    draw_skeleton,
    person_bounds,
    to_qimage,
)

logger = logging.getLogger(__name__)

THREAD_NAME = "video-thread"
DEFAULT_FILE_FPS = 30.0   # used if the video file does not have its frame rate
_STAGE_RGB = bytes.fromhex(Colors.STAGE.lstrip("#"))
SKELETON_BACKGROUND = tuple(reversed(_STAGE_RGB))   # same colour as the panel background (in BGR)
MODEL_FAILED_MESSAGE = Messages.MODEL_FAILED


def strategy_for_file(path: str) -> MonitoringStrategy:
    """Chooses the strategy for a video file from its frame rate (15 or 30 frame model).

    Only the header of the file is read, so it is fast.

    Args:
        path: The video file.

    Returns:
        LowRiskStrategy for 20 FPS or less, otherwise (or if unknown) HighRiskStrategy.
    """
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    cap.release()
    return LowRiskStrategy() if 1 < fps <= 20 else HighRiskStrategy()


class VideoThread(QThread):
    """Reads each frame, gets the pose, blurs the face and draws on the image.

    It is the first thread of a monitoring session. There are three threads (two in test mode)
    and the controller creates and stops all of them:

    1. **VideoThread** (this one): reads the frames, gets the pose, blurs the face, draws, sends
       the frame to the interface and the pose to the fall detection thread.
    2. **FallDetectionThread**: builds the one-second window, runs the GRU and emits
       `fall_detected` when a fall starts. This thread only sends it poses (`push`) and reads
       `latest` (to draw in red) and `failed`.
    3. **AlertThread** (not in test mode): saves the fall and sends the e-mail.

    The source can be a camera or a video file:

    * **Camera:** opened with the resolution and FPS of the strategy. The time of each frame comes
      from the clock.
    * **Video file:** read as fast as possible. The time of each frame comes from its position in
      the video (frame number / FPS). The thread ends when the file ends.

    Opening the source and starting MediaPipe are done in `run`, so the window does not freeze.
    To stop the thread, call `requestInterruption()` and wait for `finished`.

    Only the newest frame is kept for the interface (see `take_frame`). If the interface is slow,
    old frames are dropped, so the image never lags behind the camera. Every frame is analysed
    even if it is not shown.

    Args:
        source: Camera index (int) or path of a video file (str).
        strategy: Camera settings and model (for a file, see `strategy_for_file`).
        fall_detection_thread: The thread that receives the poses.
        parent: Parent object.
    """

    frame_available = Signal()           # a new FramePacket can be taken with `take_frame`
    source_failed = Signal(str)          # the source could not be opened or something failed

    def __init__(self, source: int | str, strategy: MonitoringStrategy,
                 fall_detection_thread: FallDetectionThread, parent=None):
        super().__init__(parent)
        self.setObjectName(THREAD_NAME)
        self.source = source
        self.strategy = strategy
        self.fall_detection_thread = fall_detection_thread
        if isinstance(source, int):
            self.source_label = f"camera {source}"
        else:
            self.source_label = f"video file {os.path.basename(source)}"
        self._last_landmarks = None      # kept when nobody is found, so the drawing does not flicker

        # Newest frame, shared with the GUI thread and protected by a lock
        self._frame_lock = threading.Lock()
        self._latest_frame: FramePacket | None = None

    # ------------------------------------------------------------------ GUI thread
    def take_frame(self) -> FramePacket | None:
        """Returns the newest frame and clears it (called from the GUI thread)."""
        with self._frame_lock:
            packet, self._latest_frame = self._latest_frame, None
        return packet

    # ------------------------------------------------------------------ video thread
    def run(self):
        """Opens the source, starts MediaPipe, processes frames until it is stopped and cleans up."""
        threading.current_thread().name = THREAD_NAME   # name shown in the log
        fall_detection_thread = self.fall_detection_thread

        # 1. Open the source: a camera with the strategy's settings, or a video file
        cap = cv2.VideoCapture(self.source)
        if isinstance(self.source, int):                 # camera
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.strategy.width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.strategy.height)
            cap.set(cv2.CAP_PROP_FPS, self.strategy.fps)
            frame_ms = None                              # live frames: use the clock
        else:                                            # video file: use the position in the video
            fps = cap.get(cv2.CAP_PROP_FPS)
            frame_ms = 1000 / (fps if fps > 1 else DEFAULT_FILE_FPS)

        extractor: MediaPipeExtractor | None = None
        try:
            if not cap.isOpened():
                logger.error("Could not open %s", self.source_label)
                self.source_failed.emit(
                    Messages.CAMERA_NOT_OPENED.format(index=self.source) if isinstance(self.source, int)
                    else Messages.FILE_NOT_OPENED.format(name=os.path.basename(self.source)))
                return
            logger.info("Starting %s with %s strategy", self.source_label, self.strategy.name)

            # 2. Start MediaPipe (the fall model loads at the same time in the other thread)
            #    and wait for the model, so no frame of a video is skipped.
            extractor = MediaPipeExtractor()
            fall_detection_thread.wait_until_ready()

            # 3. Process frames until "Detener" or the end of the source
            frame_index = 0
            while not self.isInterruptionRequested():
                if fall_detection_thread.failed:
                    raise FallModelError("The fall model could not be loaded or stopped working")
                ok, frame = cap.read()
                if not ok or frame is None:
                    break
                timestamp_ms = time.monotonic() * 1000 if frame_ms is None else frame_index * frame_ms
                frame_index += 1
                self._process_frame(frame, timestamp_ms, extractor, fall_detection_thread)

        except FallModelError:
            # Stop if the model does not work, so it does not look like it is still monitoring
            logger.exception("The video pipeline stopped: the fall model cannot be used")
            self.source_failed.emit(MODEL_FAILED_MESSAGE)
        except Exception:
            logger.exception("The video pipeline stopped because of an unexpected error")
            self.source_failed.emit(Messages.UNEXPECTED_STOP)
        finally:
            # 4. Release the source and MediaPipe. Wait for the fall model to finish loading
            #    so the controller can stop that thread straight away.
            logger.info("Releasing resources...")
            cap.release()
            if extractor is not None:
                extractor.release()
            fall_detection_thread.wait_until_ready()

    def _process_frame(self, frame, timestamp_ms: float, extractor: MediaPipeExtractor,
                       fall_detection_thread: FallDetectionThread) -> None:
        """Processes one BGR frame and sends the results on."""
        started = time.perf_counter()

        # 1. Pose. If nobody is found, keep the last points so the drawing does not flicker
        skeleton = extractor.extract_pose(frame_bgr=frame)
        if skeleton:
            self._last_landmarks = skeleton.landmarks_2d
        landmarks = self._last_landmarks

        # 2. Privacy: blur the face before drawing, showing or sending anything
        if landmarks:
            censor_face(frame, landmarks)

        # 3. Send the pose to the fall detection thread (it does not wait)
        fall_detection_thread.push(timestamp_ms, skeleton.pose if skeleton else None)

        # 4. Drawing and telemetry (in red while there is a fall)
        prediction = fall_detection_thread.latest
        is_fall = prediction is not None and prediction.is_fall
        pose_ms = (time.perf_counter() - started) * 1000
        confidence, centroid_y = 0.0, None
        skeleton_view = np.full(frame.shape, SKELETON_BACKGROUND, dtype=np.uint8)

        if landmarks:
            height, width, _ = frame.shape
            color = FALL_COLOR if is_fall else OK_COLOR

            box = person_bounds(landmarks, width, height, margin=25)
            if box:
                draw_person_box(frame, box, is_fall)
            draw_skeleton(frame, landmarks, color, size=2)
            draw_skeleton(skeleton_view, landmarks, color, size=4)

            # Crop the skeleton image around the person
            crop = person_bounds(landmarks, width, height, margin=60)
            if crop:
                x1, y1, x2, y2 = crop
                skeleton_view = skeleton_view[y1:y2, x1:x2]

            confidence = sum(lm.visibility for lm in landmarks) / len(landmarks)
            hips = (landmarks[LEFT_HIP], landmarks[RIGHT_HIP])
            if all(hip.visibility > 0.5 for hip in hips):
                centroid_y = (hips[0].y + hips[1].y) / 2

        # 5. Save the frame for the interface (replacing the old one if it was not taken) and
        #    only emit the signal if there was no frame waiting.
        telemetry = Telemetry(pose_ms=pose_ms, model_ms=prediction.model_ms if prediction else None,
                              confidence=confidence, centroid_y=centroid_y)
        packet = FramePacket(to_qimage(frame), to_qimage(skeleton_view), telemetry)
        with self._frame_lock:
            notify = self._latest_frame is None
            self._latest_frame = packet
        if notify:
            self.frame_available.emit()
