"""Controller of the administrator's screen (test mode)."""

import logging
import os

from PySide6.QtCore import Slot

from src.controllers.base_monitor_controller import BaseMonitorController
from src.domain.monitoring_profiles import MonitoringStrategy, strategy_for
from src.domain.roles import is_admin
from src.dtos.frame_packet import FramePacket
from src.strings import Messages, risk_level_label
from src.threads.video_thread import strategy_for_file

logger = logging.getLogger(__name__)


class AdminController(BaseMonitorController):
    """Controller for administrators, who are the testers of the application.

    They have no patients, so everything runs in test mode: falls are shown and logged but not
    saved or sent by e-mail. They can also choose a test profile (the camera and model of a risk
    level), analyse video files and see the skeleton and telemetry panels.

    Args:
        view: The AdminView (monitoring page) it drives.
        current_user: The signed-in administrator.

    Raises:
        PermissionError: If `current_user` is not an administrator.
    """

    SENDS_ALERTS = False

    def __init__(self, view, current_user):
        if not is_admin(current_user):
            raise PermissionError("The administration screen is only for administrators")
        super().__init__(view, current_user, patient=None)
        self.view.upload_requested.connect(self.start_video_file)

    def _camera_strategy(self) -> MonitoringStrategy:
        """Uses the test profile chosen in the view."""
        strategy = strategy_for(self.view.test_profile())
        self.view.log_event("INFO", Messages.TEST_MODE.format(level=risk_level_label(strategy.name)))
        return strategy

    @Slot(str)
    def start_video_file(self, file_path):
        """Starts analysing a video file in test mode (if nothing else is running).

        Args:
            file_path: The video file chosen in the view.
        """
        if self.video_thread is not None:
            logger.warning("Attempted to process a video file, but a monitoring is already running.")
            return

        # The model is chosen from the video's frame rate. Nothing is saved or e-mailed.
        self._start(file_path, strategy_for_file(file_path), Messages.PROCESSING_FILE.format(name=os.path.basename(file_path)))

    def _show_frame(self, packet: FramePacket):
        super()._show_frame(packet)
        self.view.show_pose(packet.skeleton, packet.telemetry)
