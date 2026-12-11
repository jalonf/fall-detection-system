"""Alert thread: saves each fall and sends the e-mail to the caregiver."""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, Signal
from PySide6.QtGui import QImage, QImageWriter

from src.database.connection import db
from src.dtos.fall_alert import FallAlert
from src.notifications.email_notifier import EmailNotifier
from src.repositories.fall_repository import FallRepository
from src.strings import Messages

logger = logging.getLogger(__name__)

THREAD_NAME = "alert-thread"
EMAIL_COOLDOWN_S = 60      # at most one e-mail per minute (all falls are saved anyway)
SNAPSHOT_QUALITY = 85      # JPEG quality of the capture sent in the e-mail


class AlertThread(QObject):
    """Saves each fall and sends the alert e-mail without blocking the video or the window.

    It is the third thread of a monitoring session (administrators do not use it). The controller
    creates it, gives it each fall and closes it when monitoring stops.

    `handle` is called from the GUI thread and returns straight away. The work is done in a
    separate thread (`alert-thread`, a `ThreadPoolExecutor` with one worker). For each fall it:

    1. saves the `FallEvent` in the database and emits `fall_stored`;
    2. converts the capture to JPEG (only in memory) and sends the e-mail;
    3. marks the fall as notified and emits `notification_sent`.

    Falls are processed one by one. All of them are saved, but only one e-mail is sent every
    `EMAIL_COOLDOWN_S` seconds, so the caregiver does not get lots of e-mails for one fall.

    Signals:
        fall_stored: A fall has been saved in the database.
        notification_sent(bool): Whether the e-mail was sent.

    Args:
        user: The signed-in caregiver (the e-mails go to them).
        patient: The monitored patient, or None (then nothing is saved).
    """

    fall_stored = Signal()
    notification_sent = Signal(bool)

    def __init__(self, user, patient=None):
        super().__init__()
        self.user = user
        self.patient = patient
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix=THREAD_NAME)
        self._last_email_at = float("-inf")
        self._closed = False

    # ------------------------------------------------------------------ GUI thread
    def handle(self, probability: float, frame: QImage | None) -> bool:
        """Queues a new fall to be saved and, if no e-mail was sent recently, e-mailed.

        Args:
            probability: Probability (0-1) given by the model.
            frame: Frame on screen when the fall was detected (face already blurred), or None.

        Returns:
            True if an e-mail will be sent. False if the fall is only saved (an e-mail was sent
            less than `EMAIL_COOLDOWN_S` ago) or the thread is closed. If an e-mail fails, the
            next fall tries again.
        """
        if self._closed:
            return False

        now = time.monotonic()
        send_email = now - self._last_email_at >= EMAIL_COOLDOWN_S
        if send_email:
            self._last_email_at = now
        timestamp = datetime.now().astimezone().strftime("%d/%m/%Y %H:%M:%S")
        self._executor.submit(self._process, probability, frame, timestamp, send_email)
        return send_email

    def shutdown(self) -> None:
        """Stops taking new falls. The ones already queued are still saved and e-mailed.

        It does not wait, so stopping or signing out is never blocked by the e-mail server.
        Python waits for this thread before the program exits, so no alert is lost.
        """
        self._closed = True
        self._executor.shutdown(wait=False)

    # ------------------------------------------------------------------ alert thread
    def _process(self, probability: float, frame: QImage | None, timestamp: str, send_email: bool) -> None:
        """Runs in the alert thread: saves the fall, sends the e-mail and marks it as sent."""
        try:
            # 1. Save the fall (this thread uses its own database connection)
            fall_event = None
            if self.patient is not None:
                with db.connection_context():
                    fall_event = FallRepository().create_fall_event(self.patient, probability)
                if fall_event is not None:
                    self.fall_stored.emit()   # the Patients page updates its counts
            if not send_email:
                return

            # 2. Send the e-mail with the capture (it is never saved to disk)
            alert = FallAlert(
                patient_name=getattr(self.patient, "name", None) or self.user.name,
                medical_notes=getattr(self.patient, "medical_notes", None) or Messages.NO_NOTES,
                probability=probability,
                timestamp=timestamp,
                snapshot=encode_jpeg(frame),
            )
            ok = EmailNotifier(self.user.email).send(alert)
            if not ok:
                self._last_email_at = float("-inf")   # failed, so the next fall can try again

            # 3. Mark it as sent and tell the interface
            if ok and fall_event is not None:
                with db.connection_context():
                    FallRepository().mark_notification_sent(fall_event)
            self.notification_sent.emit(ok)
        except Exception:   # an error with one alert must not stop the thread
            logger.exception("Unexpected error while handling a fall alert")
            if send_email:
                self._last_email_at = float("-inf")
                self.notification_sent.emit(False)


def encode_jpeg(image: QImage | None) -> bytes | None:
    """Converts the image to JPEG in memory (nothing is saved to disk).

    QImage can be used outside the GUI thread, so this runs in the alert thread.

    Args:
        image: The frame to encode, or None.

    Returns:
        The JPEG bytes, or None if there is no image or it could not be converted.
    """
    if image is None or image.isNull():
        return None
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    writer = QImageWriter(buffer, b"jpg")
    writer.setQuality(SNAPSHOT_QUALITY)
    ok = writer.write(image)
    buffer.close()
    return bytes(data.data()) if ok else None
