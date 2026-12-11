"""Fall detection thread: builds the window of poses (one second) and runs the GRU."""

import collections
import logging
import queue
import threading
import time
from collections.abc import Callable

import numpy as np
from PySide6.QtCore import QThread, Signal

from src.ai.fall_model import POSE_VALUES, FallModelError, is_fall, load_fall_model
from src.dtos.fall_prediction import FallPrediction

logger = logging.getLogger(__name__)

THREAD_NAME = "fall-detection-thread"
MAX_CONSECUTIVE_ERRORS = 10   # errors in a row before the model is considered broken
MAX_INTERPOLATED_GAP_MS = 250  # longer gaps between frames are not interpolated
_STOP = object()              # added to the queue to stop the thread


class FallDetectionThread(QThread):
    """Detects falls from the poses sent by the `VideoThread`.

    It is the second thread of a monitoring session. The video thread gives it one pose per
    frame with `push`. When a fall starts, it emits `fall_detected` and the controller passes the
    fall to the `AlertThread`.

    The model is loaded at the start of `run`, so the window does not freeze and it loads at the
    same time as MediaPipe. The video thread calls `wait_until_ready` before its first frame. If
    the model cannot be loaded, `failed` is set to True.

    The poses arrive through a `queue.Queue`, so none are lost and the video thread never waits.
    Each time this thread wakes up, it takes all the waiting poses and runs the model once on the
    newest window, so it never falls behind.

    The window always covers one second of real time. Poses are taken at the model's frame rate
    using their timestamps (like in training, where videos were reduced to 15 or 30 FPS). If the
    camera is slower than the model, the missing poses are interpolated, so the movement is never
    seen in slow motion. While nobody is seen the last pose is repeated, like in training.

    A fall starts when the probability reaches `FALL_ON` and ends when it goes below `FALL_OFF`
    (hysteresis). `fall_detected` is only emitted when a fall starts.

    `latest` (the last FallPrediction) and `failed` are only written by this thread and read by
    the video thread.

    Signals:
        fall_detected(float): A fall has started, with the model's probability (0-1).

    Args:
        model_path: The `.keras` model trained for this frame rate.
        fps: Frame rate of the model. It is also the window length (one second).
        parent: Parent object.
    """

    fall_detected = Signal(float)        # new fall, with its probability (0-1)

    def __init__(self, model_path: str, fps: int, parent=None):
        super().__init__(parent)
        self.setObjectName(THREAD_NAME)
        self.latest: FallPrediction | None = None
        self.failed = False

        self._model_path = model_path
        self._predict: Callable[[np.ndarray], float] | None = None   # loaded in `run`
        self._ready = threading.Event()                 # set when the model is loaded (or fails)
        self._poses: queue.Queue = queue.Queue()       # (timestamp_ms, pose) sent by the video thread

        # Only used by this thread once it is running
        self._seq_len = fps                                               # poses per window (one second)
        self._window: collections.deque = collections.deque(maxlen=fps)   # poses of the last second
        self._period_ms = 1000 / fps
        self._tolerance_ms = self._period_ms / 4       # small timing error allowed for each sample
        self._next_sample_ms: float | None = None
        self._last_pose: np.ndarray | None = None
        self._last_sample_ms = 0.0                      # timestamp of `_last_pose`
        self._warned_slow_source = False

    # ------------------------------------------------------------------ video thread
    def push(self, timestamp_ms: float, pose: np.ndarray | None) -> None:
        """Adds the pose of a frame to the queue (None if nobody was found). It never blocks.

        Args:
            timestamp_ms: Time of the frame in milliseconds (always increasing).
            pose: Model input for the frame (33 x 3 values), or None.
        """
        self._poses.put((timestamp_ms, pose))

    def wait_until_ready(self) -> None:
        """Waits until the model is loaded or has failed (then `failed` is True)."""
        self._ready.wait()

    # ------------------------------------------------------------------ controller
    def stop(self) -> None:
        """Stops the thread and waits for it to end."""
        self._poses.put(_STOP)
        self.wait()

    # ------------------------------------------------------------------ fall detection thread
    def run(self):
        """Loads the model and then, for each group of poses, runs it and checks for a fall."""
        threading.current_thread().name = THREAD_NAME   # name shown in the log

        # 0. Load the model (this is the slow part)
        try:
            self._predict = load_fall_model(self._model_path, seq_len=self._seq_len)
        except FallModelError:
            logger.exception("The fall model could not be loaded")
            self.failed = True                           # the video thread will stop monitoring
            return
        finally:
            self._ready.set()                            # let the video thread continue
        predict = self._predict
        import tensorflow as tf  # already loaded by `load_fall_model`

        errors = 0
        while True:
            # 1. Wait for poses, then take all the ones waiting
            items = [self._poses.get()]
            while not self._poses.empty():
                items.append(self._poses.get_nowait())

            window_changed = False
            for item in items:
                if item is _STOP:
                    return
                window_changed |= self._add_pose(*item)
            if not window_changed or len(self._window) < self._seq_len:
                continue                                 # nothing new, or less than one second

            # 2. Run the model once on the newest window
            try:
                started = time.perf_counter()
                probability = predict(np.asarray(self._window, dtype=np.float32)[np.newaxis])
                model_ms = (time.perf_counter() - started) * 1000
                errors = 0
            except (ValueError, TypeError, tf.errors.OpError):
                errors += 1
                logger.exception("Inference error (%d in a row)", errors)
                if errors >= MAX_CONSECUTIVE_ERRORS:
                    logger.error("The fall model failed %d times in a row; giving up", errors)
                    self.failed = True                   # the video thread will stop monitoring
                    return
                continue

            # 3. Hysteresis: a fall starts at FALL_ON and ends below FALL_OFF
            was_fall = self.latest is not None and self.latest.is_fall
            falling = is_fall(probability, was_fall)
            self.latest = FallPrediction(is_fall=falling, probability=probability, model_ms=model_ms)
            if falling and not was_fall:
                self.fall_detected.emit(probability)     # received by the controller

    def _add_pose(self, timestamp_ms: float, pose: np.ndarray | None) -> bool:
        """Adds the pose to the window if it is time for a new sample. Returns True if added.

        One pose is taken every 1000 / fps ms, so the window is always one real second. Frames
        that arrive too early are skipped, and missing samples (a slow camera) are interpolated.
        """
        # While nobody is seen, the last pose is repeated (like in training)
        if pose is not None and pose.size == POSE_VALUES:
            current = pose.reshape(POSE_VALUES)
        elif self._last_pose is not None:
            current = self._last_pose
        else:
            return False                                 # nobody seen yet

        next_ms, previous, previous_ms = self._next_sample_ms, self._last_pose, self._last_sample_ms
        if next_ms is None or previous is None or timestamp_ms - previous_ms > MAX_INTERPOLATED_GAP_MS:
            next_ms = timestamp_ms                       # first pose or long gap: start again
        elif timestamp_ms < next_ms - self._tolerance_ms:
            return False                                 # too early, skip this frame
        else:
            # Samples that were missed are interpolated between the previous pose and this one
            while next_ms + self._tolerance_ms < timestamp_ms:
                weight = (next_ms - previous_ms) / (timestamp_ms - previous_ms)
                self._window.append(previous + weight * (current - previous))
                next_ms += self._period_ms
                self._warn_slow_source()

        self._window.append(current)
        self._last_pose, self._last_sample_ms = current, timestamp_ms
        self._next_sample_ms = next_ms + self._period_ms
        return True

    def _warn_slow_source(self) -> None:
        if not self._warned_slow_source:
            self._warned_slow_source = True
            logger.warning("The source delivers fewer than %d FPS: the missing poses are interpolated",
                           self._seq_len)
