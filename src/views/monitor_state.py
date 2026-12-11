"""States of a monitoring session, used by the monitoring page and its components."""

from __future__ import annotations

from enum import StrEnum


class MonitorState(StrEnum):
    """States of a monitoring session. It is a StrEnum, so "live" == LIVE."""
    IDLE = "idle"
    STARTING = "starting"
    LIVE = "live"
    STOPPING = "stopping"
    ERROR = "error"
    FINISHED = "finished"


RUNNING = (MonitorState.STARTING, MonitorState.LIVE, MonitorState.STOPPING)
STOPPED = (MonitorState.IDLE, MonitorState.ERROR, MonitorState.FINISHED)
