"""Builds the fall-detection dataset: videos to pose sequences.

Every video of `data/fall_detection/raw/VideoDataset/` (ADL = normal activity, Fall = fall) goes
through MediaPipe once, with a new extractor per video, as when the application starts the camera;
its poses (33 x 3 values per frame, as the application extracts them) are then subsampled to 15 and
30 FPS and cut into one-second windows every half second, from the end of the video back (the
beginning, before the action, is what is left out). The arrays are written to
`data/fall_detection/processed/`, one folder per model: the windows (X_data), their labels (y_data),
and the subject (subject_data, from the SBJ_xx folder) and video (video_data) each one comes from,
so the evaluation can keep a person's videos out of training.

    python -m training.fall_detection.build_fall_dataset
"""

import os

os.environ["TF_ENABLE_ONEDNN_OPTS"] = "0"
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"
os.environ["GLOG_minloglevel"] = "3"

import logging
import re
from pathlib import Path

import cv2
import numpy as np
from tqdm import tqdm

from src.ai.extractor import MediaPipeExtractor
from src.ai.fall_model import POSE_VALUES
from src.paths import FALL_PROCESSED_DIR, FALL_VIDEOS_DIR

logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)
logging.getLogger("src.ai.extractor").setLevel(logging.WARNING)   # no start/stop lines for every video

LABELS = {"ADL": 0, "Fall": 1}                           # folder of the videos -> label
MODES = {"high_risk_30fps": 30, "low_risk_15fps": 15}    # output folder -> frame rate (= window length)
DEFAULT_FPS = 30.0                                       # when a video does not say its frame rate
_SUBJECT = re.compile(r"SBJ_(\d+)")                      # the dataset's folders are SBJ_<subject>_LOC<location>


def subject_of(video_file: Path) -> int:
    """The number of the person recorded in a video, from its SBJ_xx folder."""
    match = _SUBJECT.search(str(video_file))
    if match is None:
        raise ValueError(f"No SBJ_xx folder in the path of {video_file}")
    return int(match.group(1))


def video_poses(video_file: Path) -> tuple[np.ndarray, float]:
    """The pose of every frame of a video, and its frame rate.

    Each video gets a new extractor: MediaPipe's VIDEO mode looks for the person where they were in
    the previous frame, and a shared one would look where the previous video ended. As in the
    application, frames before the first person are skipped and a later frame without a person
    repeats the last pose.
    """
    extractor = MediaPipeExtractor()
    cap = cv2.VideoCapture(str(video_file))
    fps = cap.get(cv2.CAP_PROP_FPS)
    poses, last = [], None
    try:
        while True:
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            skeleton = extractor.extract_pose(frame_bgr=frame)
            if skeleton is not None:
                last = skeleton.pose.flatten()
            if last is not None:
                poses.append(last)
    finally:
        cap.release()
        extractor.release()
    return np.array(poses, dtype=np.float32).reshape(-1, POSE_VALUES), fps if fps > 1 else DEFAULT_FPS


def window_step(target_fps: int) -> int:
    """Frames between the starts of two windows: half a second (15 at 30 FPS, 8 at 15 FPS)."""
    return (target_fps + 1) // 2


def windows(poses: np.ndarray, video_fps: float, target_fps: int) -> list[np.ndarray]:
    """One-second windows of the poses at `target_fps`, in time order.

    Every n-th frame is kept counting back from the last one, and the windows are taken from the end
    of the video back, every half second: what does not fill a window is the beginning.
    """
    every = max(1, round(video_fps / target_fps))
    frames = poses[(len(poses) - 1) % every::every] if len(poses) else poses
    starts = range(len(frames) - target_fps, -1, -window_step(target_fps))
    return [frames[start:start + target_fps] for start in reversed(starts)]


def main() -> None:
    """Extracts the windows of every video for both modes and saves them as NumPy arrays."""
    videos = [(path, label) for folder, label in LABELS.items() for path in (FALL_VIDEOS_DIR / folder).glob("**/*.mp4")]
    if not videos:
        logger.error("No .mp4 videos in '%s' (see data/README.md).", FALL_VIDEOS_DIR)
        return

    data = {mode: {"X": [], "y": [], "subject": [], "video": []} for mode in MODES}
    for index, (path, label) in enumerate(tqdm(videos, desc="Extracting poses", unit="vid", ncols=90)):
        poses, fps = video_poses(path)
        for mode, target_fps in MODES.items():
            for window in windows(poses, fps, target_fps):
                arrays = data[mode]
                arrays["X"].append(window)
                arrays["y"].append(label)
                arrays["subject"].append(subject_of(path))
                arrays["video"].append(index)

    dtypes = {"X": np.float32, "y": np.float32, "subject": np.int32, "video": np.int32}
    for mode, arrays in data.items():
        if not arrays["y"]:
            logger.warning("No windows for %s: every video is shorter than one second.", mode)
            continue
        out_dir = FALL_PROCESSED_DIR / mode
        out_dir.mkdir(parents=True, exist_ok=True)
        for name, values in arrays.items():
            np.save(out_dir / f"{name}_data.npy", np.array(values, dtype=dtypes[name]))
        logger.info("Saved %d windows to '%s'.", len(arrays["y"]), out_dir)


if __name__ == "__main__":
    main()
