import sys
from pathlib import Path

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

from ytdownloader.ui.main_window import MainWindow


def get_application_version():
    return (
        Path(__file__).resolve().parent / "VERSION"
    ).read_text(encoding="utf-8").strip()


def configure_application(app):
    app.setApplicationName("YouToDow")
    app.setApplicationDisplayName("YouToDow")
    app.setApplicationVersion(get_application_version())
    app.setDesktopFileName("youtodow")
    icon_path = Path(__file__).resolve().parent / "assets" / "youtodow.png"
    app.setWindowIcon(QIcon(str(icon_path)))


def run_app():
    if sys.argv[1:] == ["--version"]:
        if sys.stdout is not None:
            print(f"YouToDow {get_application_version()}")
        return
    app = QApplication(sys.argv)
    configure_application(app)
    main_win = MainWindow()
    main_win.show()
    sys.exit(app.exec())

if __name__ == '__main__':
    run_app()
