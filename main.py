import sys
from pathlib import Path

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

from ytdownloader.ui.main_window import MainWindow


def configure_application(app):
    app.setApplicationName("YouToDow")
    app.setApplicationDisplayName("YouToDow")
    app.setApplicationVersion(
        (Path(__file__).resolve().parent / "VERSION").read_text(
            encoding="utf-8"
        ).strip()
    )
    app.setDesktopFileName("youtodow")
    icon_path = Path(__file__).resolve().parent / "assets" / "youtodow.png"
    app.setWindowIcon(QIcon(str(icon_path)))


def run_app():
    app = QApplication(sys.argv)
    configure_application(app)
    main_win = MainWindow()
    main_win.show()
    sys.exit(app.exec())

if __name__ == '__main__':
    run_app()
