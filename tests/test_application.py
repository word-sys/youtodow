import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from main import configure_application


class ApplicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_application_uses_project_name_and_icon(self):
        configure_application(self.app)

        self.assertEqual(self.app.applicationName(), "YouToDow")
        self.assertEqual(self.app.applicationDisplayName(), "YouToDow")
        version = (Path(__file__).resolve().parents[1] / "VERSION").read_text(
            encoding="utf-8"
        ).strip()
        self.assertEqual(self.app.applicationVersion(), version)
        self.assertEqual(self.app.desktopFileName(), "youtodow")
        self.assertFalse(self.app.windowIcon().isNull())


if __name__ == "__main__":
    unittest.main()
