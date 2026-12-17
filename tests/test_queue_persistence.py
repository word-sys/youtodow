import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication, QListWidgetItem, QMessageBox

from ytdownloader.ui.main_window import MainWindow


class QueuePersistenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.settings_directory = tempfile.TemporaryDirectory()
        QSettings.setPath(
            QSettings.Format.NativeFormat,
            QSettings.Scope.UserScope,
            cls.settings_directory.name,
        )

    @classmethod
    def tearDownClass(cls):
        cls.settings_directory.cleanup()

    def setUp(self):
        self.settings = QSettings("word-sys", "YTDownloader")
        self.settings.clear()
        self.settings.sync()

    def make_window(self):
        return MainWindow()

    def make_job(self, status="Queued"):
        return {
            "url": "https://example.test/video",
            "option": {
                "label": "1080p - H.264 / MP4",
                "format": "video-format",
                "extension": "mp4",
                "merge_output_format": None,
                "source_extensions": ["mp4"],
                "estimated_size": 1024,
            },
            "download_path": tempfile.gettempdir(),
            "output_format": "VIDEO",
            "cookies_browser": None,
            "filename": "example",
            "quality": "1080p - H.264 / MP4",
            "status": status,
            "progress": 0,
            "speed": "",
            "eta": "",
            "error": "",
            "overwrite": False,
            "download_subtitles": False,
            "subtitle_language": None,
            "download_thumbnail": False,
            "item": QListWidgetItem(),
        }

    def test_queue_and_failed_jobs_survive_restart(self):
        first_window = self.make_window()
        queued_job = self.make_job()
        failed_job = self.make_job("Failed")
        failed_job["download_subtitles"] = True
        failed_job["subtitle_language"] = "fr"
        failed_job["download_thumbnail"] = True
        first_window.download_queue.extend([queued_job, failed_job])
        for job in first_window.download_queue:
            first_window.queue_list.addItem(job["item"])
            first_window._update_queue_item(job)
        first_window.close()

        restored_window = self.make_window()
        self.assertEqual(
            [job["status"] for job in restored_window.download_queue],
            ["Queued", "Failed"],
        )
        self.assertEqual(restored_window.queue_list.count(), 2)
        self.assertEqual(
            restored_window.download_queue[0]["option"]["estimated_size"],
            1024,
        )
        self.assertFalse(restored_window.download_queue[0]["download_subtitles"])
        self.assertFalse(restored_window.download_queue[0]["download_thumbnail"])
        self.assertTrue(restored_window.download_queue[1]["download_subtitles"])
        self.assertEqual(restored_window.download_queue[1]["subtitle_language"], "fr")
        self.assertTrue(restored_window.download_queue[1]["download_thumbnail"])
        self.assertTrue(restored_window.retry_failed_button.isEnabled())
        restored_window.close()

    def test_active_job_is_restored_as_retryable_failure(self):
        first_window = self.make_window()
        active_job = self.make_job("Merging")
        active_job["progress"] = 96
        first_window.download_queue.append(active_job)
        first_window.queue_list.addItem(active_job["item"])
        first_window._update_queue_item(active_job)
        first_window.close()

        restored_window = self.make_window()
        restored_job = restored_window.download_queue[0]
        self.assertEqual(restored_job["status"], "Failed")
        self.assertEqual(restored_job["progress"], 0)
        self.assertIn("Interrupted when the app closed", restored_job["error"])
        self.assertTrue(restored_window.retry_failed_button.isEnabled())
        restored_window.close()

    def test_invalid_saved_entry_is_skipped(self):
        self.settings.setValue(
            "download_queue",
            [{"url": "https://example.test/video", "cookies_browser": []}],
        )
        self.settings.sync()

        window = self.make_window()

        self.assertEqual(window.download_queue, [])
        self.assertIn("invalid", window.statusBar().currentMessage())
        window.close()

    def test_selected_retry_targets_only_selected_failed_items(self):
        window = self.make_window()
        jobs = [self.make_job("Failed"), self.make_job("Failed")]
        for job in jobs:
            window.download_queue.append(job)
            window.queue_list.addItem(job["item"])
            window._update_queue_item(job)

        jobs[0]["item"].setSelected(True)
        window._update_queue_controls()
        self.assertTrue(window.retry_selected_button.isEnabled())
        self.assertTrue(window.retry_failed_button.isEnabled())

        window.on_retry_selected_clicked()
        self.assertEqual(
            [job["status"] for job in jobs],
            ["Queued", "Failed"],
        )

        window.on_retry_failed_clicked()
        self.assertEqual([job["status"] for job in jobs], ["Queued", "Queued"])
        window.close()

    def test_ffmpeg_stages_use_indeterminate_progress(self):
        window = self.make_window()
        job = self.make_job("Downloading")
        window.current_queue_item = job
        window.queue_list.addItem(job["item"])

        window.on_download_status("Merging video and audio with FFmpeg...")
        self.assertEqual(job["status"], "Merging")
        self.assertEqual(window.progress_bar.minimum(), 0)
        self.assertEqual(window.progress_bar.maximum(), 0)
        self.assertIn("Merging", job["item"].text())
        self.assertNotIn("%", job["item"].text())

        window.on_download_progress(96, "", "")
        self.assertEqual(window.progress_bar.maximum(), 0)

        window.on_download_status("Post-processing complete; finalizing output...")
        self.assertEqual(job["status"], "Finalizing")
        self.assertEqual(window.progress_bar.maximum(), 100)
        self.assertEqual(window.progress_bar.value(), 99)
        window.close()

    def test_destination_preflight_prompts_when_estimate_exceeds_free_space(self):
        window = self.make_window()
        job = self.make_job()
        job["option"]["estimated_size"] = 2048
        window.download_queue.append(job)
        window.queue_list.addItem(job["item"])

        with patch(
            "ytdownloader.ui.main_window.shutil.disk_usage",
            return_value=SimpleNamespace(free=1024),
        ), patch.object(
            QMessageBox,
            "question",
            return_value=QMessageBox.StandardButton.No,
        ) as question:
            self.assertFalse(window._validate_download_destination(job))

        question.assert_called_once()
        self.assertEqual(job["status"], "Failed")
        self.assertIn("exceeds free", job["error"])
        window.close()

    def test_destination_preflight_allows_user_override_of_low_space_warning(self):
        window = self.make_window()
        job = self.make_job()
        job["option"]["estimated_size"] = 2048

        with patch(
            "ytdownloader.ui.main_window.shutil.disk_usage",
            return_value=SimpleNamespace(free=1024),
        ), patch.object(
            QMessageBox,
            "question",
            return_value=QMessageBox.StandardButton.Yes,
        ):
            self.assertTrue(window._validate_download_destination(job))

        self.assertEqual(job["status"], "Queued")
        window.close()

    def test_destination_preflight_skips_space_warning_without_estimate(self):
        window = self.make_window()
        job = self.make_job()
        job["option"].pop("estimated_size")

        with patch(
            "ytdownloader.ui.main_window.shutil.disk_usage",
            return_value=SimpleNamespace(free=0),
        ), patch.object(QMessageBox, "question") as question:
            self.assertTrue(window._validate_download_destination(job))

        question.assert_not_called()
        window.close()

    def test_destination_preflight_fails_for_unwritable_directory(self):
        window = self.make_window()
        job = self.make_job()
        window.download_queue.append(job)
        window.queue_list.addItem(job["item"])

        with patch(
            "ytdownloader.ui.main_window.tempfile.TemporaryFile",
            side_effect=PermissionError("read-only"),
        ):
            self.assertFalse(window._validate_download_destination(job))

        self.assertEqual(job["status"], "Failed")
        self.assertIn("not writable", job["error"])
        window.close()

    def test_destination_preflight_creates_missing_directory(self):
        window = self.make_window()
        with tempfile.TemporaryDirectory() as parent:
            destination = os.path.join(parent, "new-download-folder")
            job = self.make_job()
            job["download_path"] = destination
            with patch(
                "ytdownloader.ui.main_window.shutil.disk_usage",
                return_value=SimpleNamespace(free=4096),
            ):
                self.assertTrue(window._validate_download_destination(job))

            self.assertTrue(os.path.isdir(destination))
        window.close()

    def test_subtitle_language_controls_follow_available_metadata(self):
        window = self.make_window()

        window._set_subtitle_languages(["fr", "en"])
        self.assertTrue(window.subtitles_checkbox.isEnabled())
        self.assertEqual(window.subtitle_language_combobox.currentData(), "en")
        self.assertFalse(window.subtitle_language_combobox.isEnabled())

        window.subtitles_checkbox.setChecked(True)
        self.assertTrue(window.subtitle_language_combobox.isEnabled())

        window._set_subtitle_languages([])
        self.assertFalse(window.subtitles_checkbox.isEnabled())
        self.assertFalse(window.subtitle_language_combobox.isEnabled())
        window.close()


if __name__ == "__main__":
    unittest.main()
