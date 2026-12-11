"""Logic shared by the monitoring controllers (caregivers and administrators)."""

import logging

from PySide6.QtCore import QObject, Signal, Slot
from PySide6.QtGui import QImage

from src.database.models.patient import Patient
from src.domain.monitoring_profiles import MonitoringStrategy, strategy_for
from src.dtos.frame_packet import FramePacket
from src.strings import Messages
from src.threads.alert_thread import AlertThread
from src.threads.fall_detection_thread import FallDetectionThread
from src.threads.video_thread import VideoThread

logger = logging.getLogger(__name__)


class BaseMonitorController(QObject):
    """Creates, connects and stops the threads of each monitoring session.

    Each session (from "Iniciar" to "Detener", or until a video ends) uses three threads, or two
    in test mode. This controller creates and stops all of them:

    * `VideoThread`: reads the camera or the video file and processes each frame.
    * `FallDetectionThread`: gets the poses from the video thread and emits `fall_detected`.
    * `AlertThread`: saves each fall and sends the e-mail (not used in test mode).

    When a fall is detected, the controller shows it and passes it to the alert thread with the
    current frame as the capture. The controller lives in the GUI thread, so its slots run there.

    Stopping does not block the interface: `stop_camera` only asks the video thread to stop, and
    the rest is done when its `finished` signal arrives. Only `shutdown` (sign out or closing the
    window) waits for the thread.

    Subclasses can extend `_show_frame` and `_camera_strategy`.

    Signals:
        fall_stored: A fall has been saved (never in test mode). The Patients page uses it to
            update its counts.

    Args:
        view: The monitoring page.
        current_user: The signed-in user (the alert e-mails go to them).
        patient: The monitored patient, or None (then nothing is saved).
    """

    fall_stored = Signal()

    # Save and e-mail each fall. False in test mode (administrators).
    SENDS_ALERTS = True

    def __init__(self, view, current_user, patient: Patient | None):
        super().__init__()
        self.view = view
        self.user = current_user
        self.patient = patient
        # Threads of the current session (None when nothing is running). Created in `_start`.
        self.video_thread: VideoThread | None = None
        self.fall_detection_thread: FallDetectionThread | None = None
        self.alert_thread: AlertThread | None = None
        self._waiting_first_frame = False
        self._closed = False
        self._last_frame: QImage | None = None   # frame on screen, used as the fall's capture

        self.view.start_requested.connect(self.start_camera)
        self.view.stop_requested.connect(self.stop_camera)

        user_name = getattr(self.user, "name", "Unknown")
        logger.info("%s initialized for user: %s", type(self).__name__, user_name)

    # ------------------------------------------------------------------ start / stop
    @Slot(int)
    def start_camera(self, camera_index):
        """Starts monitoring a camera (if nothing else is running).

        Args:
            camera_index: OpenCV index of the camera chosen in the view.
        """
        if self.video_thread is not None:
            logger.warning("Attempted to start the camera, but a monitoring is already running.")
            return

        self._start(camera_index, self._camera_strategy(), Messages.STARTING_CAMERA.format(index=camera_index))

    def _camera_strategy(self) -> MonitoringStrategy:
        """Camera settings and model for the patient's risk level (HIGH if unknown)."""
        return strategy_for(getattr(self.patient, "risk_level", None))

    @Slot()
    def stop_camera(self):
        """Asks the video thread to stop. The rest is done in `_on_video_thread_finished`."""
        if self.video_thread is None or self.video_thread.isInterruptionRequested():
            return

        logger.info("Stopping the video thread...")
        self.video_thread.requestInterruption()
        self.view.set_stopping()

    def shutdown(self):
        """Stops all the threads and waits for the video thread. Used when signing out or closing.

        Falls already sent to the alert thread are still saved and e-mailed in the background.
        """
        self._closed = True
        video_thread, self.video_thread = self.video_thread, None
        if video_thread is not None:
            logger.info("Shutting down the video thread...")
            video_thread.requestInterruption()
            video_thread.wait()
        self._stop_other_threads()

    def _start(self, source: int | str, strategy: MonitoringStrategy, message: str):
        """Starts a session: creates the threads, connects their signals and starts them.

        Args:
            source: Camera index (int) or video file path (str).
            strategy: Camera settings and model of this monitoring.
            message: What to write in the event log.
        """
        self._waiting_first_frame = True
        self._last_frame = None   # do not reuse a frame from the previous session

        # 1. Create the threads
        self.fall_detection_thread = FallDetectionThread(strategy.model_path, strategy.fps)
        self.video_thread = VideoThread(source, strategy, self.fall_detection_thread)
        if self.SENDS_ALERTS:
            self.alert_thread = AlertThread(self.user, self.patient)

        # 2. Connect the signals before starting the threads, so none is lost
        self.video_thread.frame_available.connect(self._on_frame_available)        # new frame ready
        self.video_thread.source_failed.connect(self._on_source_failed)             # camera or model failed
        self.video_thread.finished.connect(self._on_video_thread_finished)          # session ended
        self.fall_detection_thread.fall_detected.connect(self._on_fall)             # new fall
        if self.alert_thread is not None:
            self.alert_thread.fall_stored.connect(self._on_fall_stored)               # fall saved
            self.alert_thread.notification_sent.connect(self._on_notification_sent)   # e-mail result

        # 3. Start them. The fall detector goes first so its model loads at the same time as
        #    MediaPipe. The alert thread starts by itself with the first fall.
        self.fall_detection_thread.start()
        self.video_thread.start()
        self.view.set_monitoring_state(True)
        self.view.log_event("INFO", message)

    def _stop_other_threads(self):
        """Stops the fall detection thread and the alert thread after the video thread ends.

        The alert thread is closed without waiting, so the falls it already has are still saved
        and e-mailed in the background.
        """
        fall_detection_thread, self.fall_detection_thread = self.fall_detection_thread, None
        if fall_detection_thread is not None:
            fall_detection_thread.stop()
        alert_thread, self.alert_thread = self.alert_thread, None
        if alert_thread is not None:
            alert_thread.shutdown()

    # ------------------------------------------------------------------ thread signals
    def _active_sender(self) -> VideoThread | None:
        """Returns the current video thread if it sent the signal, otherwise None.

        This ignores signals that were still queued from a thread that has already stopped.
        """
        video_thread = self.video_thread
        return video_thread if video_thread is not None and self.sender() is video_thread else None

    @Slot()
    def _on_frame_available(self):
        video_thread = self._active_sender()
        if video_thread is None:
            return

        packet = video_thread.take_frame()
        if packet is None:
            return
        if self._waiting_first_frame:
            self._waiting_first_frame = False
            self.view.log_event("INFO", Messages.STREAM_CONNECTED)
        self._show_frame(packet)

    def _show_frame(self, packet: FramePacket):
        """Shows a processed frame. Subclasses can add more to it."""
        self._last_frame = packet.frame
        self.view.update_video_frame(packet.frame)

    @Slot()
    def _on_video_thread_finished(self):
        video_thread = self._active_sender()
        if video_thread is None:
            return

        video_thread.wait()   # `finished` comes just before the thread really ends
        self.video_thread = None
        self._stop_other_threads()   # no more poses or falls can arrive
        self.view.set_monitoring_state(False)
        self.view.log_event("INFO", Messages.STREAM_DISCONNECTED)
        self.view.clear_video()

    @Slot(str)
    def _on_source_failed(self, message: str):
        if self._active_sender() is not None:
            self.view.log_event("ERROR", message)

    @Slot(float)
    def _on_fall(self, probability: float):
        """Shows a new fall and, if not in test mode, saves it and sends the e-mail."""
        # Ignore falls from a session that has already ended
        if self._closed or self.fall_detection_thread is None or self.sender() is not self.fall_detection_thread:
            return
        logger.warning("Fall detected (%.0f%%)", probability * 100)
        self.view.trigger_fall_alert(Messages.FALL_DETECTED.format(probability=probability))
        if self.alert_thread is None:
            return
        if self.alert_thread.handle(probability, self._last_frame):
            self.view.log_event("INFO", Messages.SENDING_EMAIL)
        else:
            self.view.log_event("INFO", Messages.EMAIL_SKIPPED)

    @Slot()
    def _on_fall_stored(self):
        """A fall was saved: tells the Patients page to update its counts."""
        if not self._closed:
            self.fall_stored.emit()

    @Slot(bool)
    def _on_notification_sent(self, ok: bool):
        if self._closed:   # the e-mail may finish after signing out, when the view is gone
            return
        self.view.log_event(
            "INFO", Messages.EMAIL_SENT if ok else Messages.EMAIL_FAILED
        )
