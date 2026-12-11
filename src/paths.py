"""Where everything lives in the project.

Every path is built from the project root, so the application and the training scripts work
no matter which directory they are launched from. Import the path from here instead of writing it
as text in the code.

In the executable built with PyInstaller (`Vigia.exe`) there are two places: the files shipped with
the application (models, stylesheet) are read from its bundle folder (`_internal`), and the files it
writes (database, log) and the `.env` live next to `Vigia.exe`, so they are kept between runs.
"""

import sys
from pathlib import Path

# True when running as Vigia.exe (PyInstaller), False with `python -m src.main`.
FROZEN = getattr(sys, "frozen", False)

# Files shipped with the application: the project root or, in the executable, its bundle folder
# (`_internal`), where PyInstaller places every module.
ROOT = Path(__file__).resolve().parent.parent

# Files the application writes, and the .env: the project root, or the folder of Vigia.exe.
APP_DIR = Path(sys.executable).parent if FROZEN else ROOT

# Models
MODELS_DIR = ROOT / "models"
FALL_MODELS_DIR = MODELS_DIR / "fall_detection"
RISK_MODEL_DIR = MODELS_DIR / "risk_model"
RISK_MODEL = RISK_MODEL_DIR / "risk_random_forest.joblib"
POSE_MODEL = MODELS_DIR / "pose" / "pose_landmarker_full.task"

# Datasets (ignored by Git, see data/README.md)
DATA_DIR = ROOT / "data"
FALL_VIDEOS_DIR = DATA_DIR / "fall_detection" / "raw" / "VideoDataset"
FALL_PROCESSED_DIR = DATA_DIR / "fall_detection" / "processed"
RISK_RAW_DIR = DATA_DIR / "risk_assessment" / "raw"
RISK_PROCESSED_DIR = DATA_DIR / "risk_assessment" / "processed"
ESDE_ZIP = RISK_RAW_DIR / "ESdEadulto_2025.zip"

# Others
DOCS_DIR = ROOT / "docs"
DATABASE_FILE = APP_DIR / "app.db"
LOG_FILE = APP_DIR / "app.log"
ENV_FILE = APP_DIR / ".env"   # only the Gmail account that sends the alerts
