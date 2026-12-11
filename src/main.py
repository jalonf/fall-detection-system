"""Starts the application: log, theme, database and main window."""

import logging
import os
import sys

from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
from PySide6.QtWidgets import QApplication, QMainWindow

from src.database.connection import init_tables
from src.database.models.fall_event import FallEvent
from src.database.models.patient import Patient
from src.database.models.user import User
from src.navigation.coordinator import AppCoordinator
from src.paths import LOG_FILE
from src.strings import APP_NAME
from src.views import icons
from src.views.theme import ThemeManager

os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    """Main window of the application. `AppCoordinator` decides which screen it shows."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(1120, 720)
        self.resize(1280, 820)
        logger.info("Initializing application main window...")
        self.coordinator = AppCoordinator(self)

    def start(self) -> None:
        """Shows the window and the first screen."""
        self.showMaximized()
        self.coordinator.start()

    def closeEvent(self, event):
        """Stops the monitoring threads and releases the camera before closing the window."""
        self.coordinator.shutdown()
        super().closeEvent(event)


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] [%(threadName)s] %(name)s: %(message)s",   # includes the thread name
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(LOG_FILE, encoding="utf-8")
        ]
    )

    logger.info("Starting application execution...")
    if sys.platform == "win32":
        # Without this, Windows shows the Python icon in the taskbar instead of the app's icon
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_NAME)
    app = QApplication(sys.argv)
    app.setOrganizationName(APP_NAME)        # used by QSettings() to save the preferences
    app.setApplicationName(APP_NAME)

    # Qt's own texts in Spanish (right-click menus, standard dialogs)
    QLocale.setDefault(QLocale(QLocale.Language.Spanish, QLocale.Country.Spain))
    translator = QTranslator(app)
    if translator.load("qtbase_es", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(translator)
    else:
        logger.warning("Qt's Spanish translation was not found: Qt's own texts stay in English")

    ThemeManager.setup_theme(app)
    app.setWindowIcon(icons.app_icon())      # icon of the window and the taskbar

    init_tables([User, Patient, FallEvent])

    window = MainWindow()
    window.start()

    logger.info("Application main event loop started.")
    exit_code = app.exec()
    logger.info("Application shutting down with exit code: %d", exit_code)
    sys.exit(exit_code)
