"""Fall detection thread: builds the one-second pose window and runs the GRU on it."""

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
MAX_CONSECUTIVE_ERRORS = 10   # inference failures in a row before the model is given up as broken
MAX_INTERPOLATED_GAP_MS = 250  # longer gaps between frames (a stalled camera) are not filled in
_STOP = object()              # put in the queue to end the thread


class FallDetectionThread(QThread):
    """Fall detection thread: detects falls from the poses the `VideoThread` sends.

    It is the second of the three threads of a monitoring session. The controller creates, starts
    and stops it, and connects to its `fall_detected` signal; the `VideoThread` hands it a pose per
    frame. When a fall starts, this thread emits `fall_detected` and the controller hands the fall
    to the `AlertThread`.

    The model is loaded at the start of `run`, in this thread, so the window never freezes and it
    loads at the same time as MediaPipe (in the video thread). `wait_until_ready` lets the video
    thread wait for it before its first frame. If it cannot be loaded, `failed` is set.

    The video thread calls `push(timestamp_ms, pose)` once per frame; it never waits. The poses
    travel through a `queue.Queue` (which has its own lock and wake-up), so no pose is lost.
    Every time this thread wakes up it takes all the poses waiting, adds them to the window and
    runs the model once, on the newest window: if it ever falls behind, it catches up instead of
    lagging.

    The window always covers one second of real time: poses are sampled by their timestamp at
    the model's frame rate, so a camera that delivers more frames than asked does not squeeze
    the window (as in training, where the videos were subsampled to 15 or 30 FPS). A camera that
    delivers fewer (a webcam that cannot reach 30 FPS at 1280 x 720) does not stretch it either:
    the sampling instants it misses are filled in by linear interpolation between its frames, so
    the model never sees the movement in slow motion. While nobody is seen, the last pose is
    repeated, as in training; before the first person is seen nothing is added (training pads
    those frames with zeros instead), so the first window only starts once someone is in view.

    Hysteresis decides what a fall is: it starts when the probability reaches `FALL_ON` and ends
    when it drops below `FALL_OFF`, so a probability hovering around 0.5 is one fall, not many.
    `fall_detected` is emitted (from this thread) only when a fall starts.

    `latest` (a FallPrediction: the current state and the last probability) and `failed` (the
    model did not load or keeps failing) are written only by this thread and read by the video
    thread; replacing a reference is atomic.

    Signals:
        fall_detected(float): A fall has just started, with the model's probability (0-1).

    Args:
        model_path: The `.keras` model trained for this frame rate.
        fps: Frame rate the model was trained for; it is also the window length (one second).
        parent: Parent object.
    """

    fall_detected = Signal(float)        # a fall has just started: probability (0-1)

    def __init__(self, model_path: str, fps: int, parent=None):
        super().__init__(parent)
        self.setObjectName(THREAD_NAME)
        self.latest: FallPrediction | None = None
        self.failed = False

        self._model_path = model_path
        self._predict: Callable[[np.ndarray], float] | None = None   # loaded at the start of `run`
        self._ready = threading.Event()                 # set once the model is loaded (or failed to)
        self._poses: queue.Queue = queue.Queue()       # (timestamp_ms, pose) from the video thread

        # Only this thread touches these once it runs.
        self._seq_len = fps                                               # poses per window (one second)
        self._window: collections.deque = collections.deque(maxlen=fps)   # the last second of poses
        self._period_ms = 1000 / fps
        self._tolerance_ms = self._period_ms / 4       # camera jitter accepted around each sample
        self._next_sample_ms: float | None = None
        self._last_pose: np.ndarray | None = None
        self._last_sample_ms = 0.0                      # timestamp of the frame of `_last_pose`
        self._warned_slow_source = False

    # ------------------------------------------------------------------ video thread
    def push(self, timestamp_ms: float, pose: np.ndarray | None) -> None:
        """Hands over the pose of one frame (None when nobody was found). Never blocks.

        Args:
            timestamp_ms: When the frame was taken, in milliseconds (any origin, increasing).
            pose: The model input of the frame (33 x 3 values), or None.
        """
        self._poses.put((timestamp_ms, pose))

    def wait_until_ready(self) -> None:
        """Blocks until the model is loaded, or failed to load (then `failed` is True)."""
        self._ready.wait()

    # ------------------------------------------------------------------ controller
    def stop(self) -> None:
        """Ends the thread and waits for it."""
        self._poses.put(_STOP)
        self.wait()

    # ------------------------------------------------------------------ fall detection thread
    def run(self):
        """Loads the model, then waits for poses, runs the model and decides whether a fall started."""
        threading.current_thread().name = THREAD_NAME   # shown in the log as the thread name

        # 0. Load the model (the slow part of starting).
        try:
            self._predict = load_fall_model(self._model_path, seq_len=self._seq_len)
        except FallModelError:
            logger.exception("The fall model could not be loaded")
            self.failed = True                           # the video thread stops the monitoring
            return
        finally:
            self._ready.set()                            # the video thread can go on either way
        predict = self._predict
        import tensorflow as tf  # already loaded by `load_fall_model`, in this thread

        errors = 0
        while True:
            # 1. Sleep until the video thread sends something, then take everything waiting.
            items = [self._poses.get()]
            while not self._poses.empty():
                items.append(self._poses.get_nowait())

            window_changed = False
            for item in items:
                if item is _STOP:
                    return
                window_changed |= self._add_pose(*item)
            if not window_changed or len(self._window) < self._seq_len:
                continue                                 # nothing new, or not one second yet

            # 2. Run the model once, on the newest window.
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
                    self.failed = True                   # the video thread stops the monitoring
                    return
                continue

            # 3. Hysteresis: a fall starts at FALL_ON and lasts until the probability drops below FALL_OFF.
            was_fall = self.latest is not None and self.latest.is_fall
            falling = is_fall(probability, was_fall)
            self.latest = FallPrediction(is_fall=falling, probability=probability, model_ms=model_ms)
            if falling and not was_fall:
                self.fall_detected.emit(probability)     # Qt queues it to the controller

    def _add_pose(self, timestamp_ms: float, pose: np.ndarray | None) -> bool:
        """Adds the pose to the window if it falls on a sampling instant. Returns True if added.

        Sampling takes one pose every 1000 / fps ms, so the window always covers one real second:
        frames that arrive before the next instant are skipped, and the instants missed between two
        frames (a camera slower than the model) are interpolated between them.
        """
        # While nobody is seen, the last pose is repeated (as in training).
        if pose is not None and pose.size == POSE_VALUES:
            current = pose.reshape(POSE_VALUES)
        elif self._last_pose is not None:
            current = self._last_pose
        else:
            return False                                 # nobody seen yet: nothing to repeat

        next_ms, previous, previous_ms = self._next_sample_ms, self._last_pose, self._last_sample_ms
        if next_ms is None or previous is None or timestamp_ms - previous_ms > MAX_INTERPOLATED_GAP_MS:
            next_ms = timestamp_ms                       # first pose, or after a long gap: start again here
        elif timestamp_ms < next_ms - self._tolerance_ms:
            return False                                 # too early: skip this frame
        else:
            # Instants this frame came too late for: interpolated between the previous frame and this one.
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
