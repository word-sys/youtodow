import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QMimeData, QPointF, QSettings, Qt, QUrl
from PyQt6.QtGui import QColor, QDropEvent, QPalette
from PyQt6.QtWidgets import QApplication, QListWidgetItem, QMessageBox

from ytdownloader.ui.main_window import MainWindow, UrlLineEdit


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
            "embed_thumbnail": False,
            "embed_metadata": False,
            "item": QListWidgetItem(),
        }

    def test_queue_and_failed_jobs_survive_restart(self):
        first_window = self.make_window()
        queued_job = self.make_job()
        failed_job = self.make_job("Failed")
        failed_job["download_subtitles"] = True
        failed_job["subtitle_language"] = "fr"
        failed_job["embed_thumbnail"] = True
        failed_job["embed_metadata"] = True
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
        self.assertFalse(restored_window.download_queue[0]["embed_thumbnail"])
        self.assertTrue(restored_window.download_queue[1]["download_subtitles"])
        self.assertEqual(restored_window.download_queue[1]["subtitle_language"], "fr")
        self.assertTrue(restored_window.download_queue[1]["embed_thumbnail"])
        self.assertTrue(restored_window.download_queue[1]["embed_metadata"])
        self.assertTrue(restored_window.retry_failed_button.isEnabled())
        restored_window.close()

    def test_legacy_thumbnail_queue_setting_migrates_to_embedding(self):
        window = self.make_window()
        saved_job = window._serialize_queue_job(self.make_job())
        saved_job.pop("embed_thumbnail")
        saved_job["download_thumbnail"] = True
        self.settings.setValue("download_queue", [saved_job])
        self.settings.sync()
        window.close()

        restored_window = self.make_window()
        self.assertTrue(restored_window.download_queue[0]["embed_thumbnail"])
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

    def test_queue_empty_state_and_action_availability(self):
        window = self.make_window()
        self.assertIs(window.queue_stack.currentWidget(), window.queue_empty_label)
        self.assertIn("Add a video above", window.queue_empty_label.text())
        self.assertEqual(window.queue_summary_label.text(), "Nothing queued yet")
        self.assertFalse(window.start_queue_button.isEnabled())
        self.assertFalse(window.retry_failed_button.isEnabled())
        self.assertFalse(window.open_file_button.isEnabled())

        queued_job = self.make_job()
        window.download_queue.append(queued_job)
        window.queue_list.addItem(queued_job["item"])
        window._update_queue_item(queued_job)
        window._update_queue_controls()
        self.assertIs(window.queue_stack.currentWidget(), window.queue_list)
        self.assertIn("1 download", window.queue_summary_label.text())
        self.assertTrue(window.start_queue_button.isEnabled())
        self.assertFalse(window.retry_failed_button.isEnabled())
        self.assertFalse(window.open_file_button.isEnabled())

        queued_job["status"] = "Failed"
        queued_job["error"] = "Connection interrupted while retrieving the video."
        window._update_queue_item(queued_job)
        window._update_queue_controls()
        self.assertIn("Connection interrupted", queued_job["item"].text())
        self.assertIn(queued_job["error"], queued_job["item"].toolTip())
        self.assertTrue(window.retry_failed_button.isEnabled())
        queued_job["error"] = "Connection interrupted. " * 8
        window._update_queue_item(queued_job)
        self.assertTrue(queued_job["item"].text().endswith("..."))
        self.assertIn(queued_job["error"], queued_job["item"].toolTip())
        queued_job["item"].setSelected(True)
        window._update_queue_controls()
        self.assertTrue(window.retry_selected_button.isEnabled())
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

        window.on_download_status("Embedding media metadata with FFmpeg...")
        self.assertEqual(job["status"], "Finalizing")
        self.assertEqual(window.progress_bar.maximum(), 0)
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

    def test_thumbnail_embedding_is_disabled_for_unsupported_formats(self):
        window = self.make_window()
        window.quality_combobox.clear()
        window.quality_combobox.addItem(
            "High quality",
            {"format": "video", "extension": "mp4"},
        )
        window._update_thumbnail_option()
        self.assertTrue(window.thumbnail_checkbox.isEnabled())

        window.thumbnail_checkbox.setChecked(True)
        window.quality_combobox.clear()
        window.quality_combobox.addItem(
            "Best quality",
            {"format": "video", "extension": "webm"},
        )
        window._update_thumbnail_option()
        self.assertFalse(window.thumbnail_checkbox.isChecked())
        self.assertFalse(window.thumbnail_checkbox.isEnabled())
        self.assertIn("not supported", window.thumbnail_checkbox.toolTip())
        window.close()

    def test_metadata_embedding_is_opt_in_and_warns_when_ffmpeg_is_missing(self):
        window = self.make_window()
        self.assertFalse(window.metadata_checkbox.isChecked())
        self.assertFalse(window.metadata_checkbox.isEnabled())
        window.quality_combobox.clear()
        window.quality_combobox.addItem(
            "Original audio",
            {"format": "audio", "extension": "m4a"},
        )
        self.assertTrue(window.metadata_checkbox.isEnabled())

        with patch(
            "ytdownloader.ui.main_window.ffmpeg_available",
            return_value=False,
        ):
            window.metadata_checkbox.setChecked(True)
            self.assertIn("embedding metadata", window.ffmpeg_status_label.text())
        window.close()

    def test_advanced_options_expand_and_collapse(self):
        window = self.make_window()
        self.assertTrue(window.advanced_options_widget.isHidden())

        window.advanced_options_button.click()
        self.assertFalse(window.advanced_options_widget.isHidden())
        self.assertEqual(
            window.advanced_options_button.arrowType(),
            Qt.ArrowType.DownArrow,
        )

        window.advanced_options_button.click()
        self.assertTrue(window.advanced_options_widget.isHidden())
        self.assertEqual(
            window.advanced_options_button.arrowType(),
            Qt.ArrowType.RightArrow,
        )
        window.close()

    def test_content_scrolls_on_small_windows_without_horizontal_overflow(self):
        window = self.make_window()
        window.resize(650, 560)
        window.show()
        self.app.processEvents()

        self.assertGreater(
            window.content_scroll_area.verticalScrollBar().maximum(),
            0,
        )
        self.assertEqual(
            window.content_scroll_area.horizontalScrollBarPolicy(),
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff,
        )
        window.close()

    def test_theme_defaults_to_system(self):
        window = self.make_window()

        self.assertEqual(window.theme_combobox.currentData(), "system")
        window.close()

    def test_theme_can_switch_between_light_and_dark_immediately(self):
        window = self.make_window()
        app = QApplication.instance()

        window.theme_combobox.setCurrentIndex(
            window.theme_combobox.findData("light")
        )
        self.assertIn("background: #f1f1f1", app.styleSheet())
        self.assertEqual(self.settings.value("theme"), "light")

        window.theme_combobox.setCurrentIndex(
            window.theme_combobox.findData("dark")
        )
        self.assertIn("background: #191919", app.styleSheet())
        self.assertIn("color: #ef817f", app.styleSheet())
        self.assertIn("QMenu::item:selected", app.styleSheet())
        self.assertEqual(self.settings.value("theme"), "dark")
        window.close()

    def test_system_theme_uses_the_current_application_palette(self):
        window = self.make_window()
        app = QApplication.instance()
        original_palette = app.palette()
        dark_palette = QPalette(original_palette)
        dark_palette.setColor(QPalette.ColorRole.Window, QColor("#191919"))
        window.theme_combobox.setCurrentIndex(window.theme_combobox.findData("system"))

        try:
            app.setPalette(dark_palette)
            app.processEvents()
            self.assertIn("background: #191919", app.styleSheet())
            app.setPalette(original_palette)
            app.processEvents()
            system_is_dark = (
                original_palette.color(QPalette.ColorRole.Window).lightness() < 128
            )
            expected_page = "#191919" if system_is_dark else "#f1f1f1"
            self.assertIn(f"background: {expected_page}", app.styleSheet())
        finally:
            app.setPalette(original_palette)
        window.close()

    def test_theme_preference_is_restored_from_settings(self):
        window = self.make_window()
        window.theme_combobox.setCurrentIndex(
            window.theme_combobox.findData("dark")
        )
        window.close()

        restored_window = self.make_window()

        self.assertEqual(restored_window.theme_combobox.currentData(), "dark")
        self.assertIn(
            "background: #191919",
            QApplication.instance().styleSheet(),
        )
        restored_window.close()

    def test_theme_can_change_without_interrupting_active_queue(self):
        window = self.make_window()
        job = self.make_job("Downloading")
        window.download_queue.append(job)
        window.queue_list.addItem(job["item"])
        window.current_queue_item = job
        window.queue_running = True
        window._update_queue_item(job, persist=False)

        window.theme_combobox.setCurrentIndex(
            window.theme_combobox.findData("dark")
        )

        self.assertTrue(window.queue_running)
        self.assertIs(window.current_queue_item, job)
        self.assertEqual(job["status"], "Downloading")
        self.assertIn("background: #191919", QApplication.instance().styleSheet())
        window.close()

    def test_custom_stream_selection_uses_exact_stream_ids_and_mkv_for_merge(self):
        window = self.make_window()
        window.last_fetched_video_info = {
            "custom_video_options": [
                {
                    "label": "1080p 60 fps · VP9 · WEBM · video only",
                    "format": "video-1080",
                    "extension": "webm",
                    "has_audio": False,
                    "video_codec": "vp9",
                    "audio_codec": None,
                    "estimated_size": 1000,
                }
            ],
            "custom_audio_options": [
                {
                    "label": "160 kbps · OPUS · WEBM",
                    "format": "audio-160",
                    "extension": "webm",
                    "audio_codec": "opus",
                    "estimated_size": 100,
                },
                {
                    "label": "128 kbps · AAC · M4A",
                    "format": "audio-128",
                    "extension": "m4a",
                    "audio_codec": "aac",
                    "estimated_size": 80,
                },
            ],
        }
        window.format_combobox.setCurrentIndex(
            window.format_combobox.findData("custom")
        )

        window._save_quality_preference(window.quality_combobox.currentIndex())
        self.assertTrue(window.custom_audio_combobox.isEnabled())
        self.assertEqual(self.settings.value("quality/custom", ""), "")
        self.assertEqual(
            window._selected_download_option()["format"],
            "video-1080+audio-160",
        )
        self.assertEqual(window._selected_download_option()["extension"], "mkv")

        window.custom_audio_combobox.setCurrentIndex(1)
        option = window._selected_download_option()
        self.assertEqual(option["format"], "video-1080+audio-128")
        self.assertEqual(option["merge_output_format"], "mkv")
        self.assertEqual(option["source_extensions"], ["webm", "m4a"])
        self.assertEqual(option["estimated_size"], 1080)
        self.assertIn("MKV (streams copied)", option["label"])
        window.close()

    def test_adding_custom_streams_persists_exact_selection_in_queue(self):
        window = self.make_window()
        window.path_input.setText(tempfile.gettempdir())
        window.url_input.setText("https://example.test/video")
        window.current_url = "https://example.test/video"
        window.current_video_id = "video-id"
        window.video_title_label.setText("Example video")
        window.last_fetched_video_info = {
            "custom_video_options": [
                {
                    "label": "1080p · VP9 · WEBM · video only",
                    "format": "video-1080",
                    "extension": "webm",
                    "has_audio": False,
                    "video_codec": "vp9",
                    "audio_codec": None,
                    "estimated_size": 1000,
                }
            ],
            "custom_audio_options": [
                {
                    "label": "160 kbps · OPUS · WEBM",
                    "format": "audio-160",
                    "extension": "webm",
                    "audio_codec": "opus",
                    "estimated_size": 100,
                }
            ],
        }
        window.format_combobox.setCurrentIndex(
            window.format_combobox.findData("custom")
        )

        self.assertTrue(window._can_download())
        window.on_add_to_queue_clicked()

        job = window.download_queue[0]
        self.assertEqual(job["option"]["format"], "video-1080+audio-160")
        self.assertEqual(job["option"]["merge_output_format"], "mkv")
        self.assertEqual(job["quality"], job["option"]["label"])
        self.assertEqual(job["item"].toolTip(), job["quality"])
        restored = window._serialize_queue_job(job)
        self.assertEqual(restored["option"]["format"], "video-1080+audio-160")
        self.assertEqual(restored["option"]["extension"], "mkv")
        window.close()

    def test_custom_muxed_video_uses_exact_format_without_audio_merge(self):
        window = self.make_window()
        window.last_fetched_video_info = {
            "custom_video_options": [
                {
                    "label": "720p · H.264 · MP4 · audio: AAC",
                    "format": "muxed-720",
                    "extension": "mp4",
                    "has_audio": True,
                    "video_codec": "h264",
                    "audio_codec": "aac",
                    "estimated_size": 1000,
                }
            ],
            "custom_audio_options": [],
        }
        window.format_combobox.setCurrentIndex(
            window.format_combobox.findData("custom")
        )

        option = window._selected_download_option()
        self.assertEqual(option["format"], "muxed-720")
        self.assertEqual(option["extension"], "mp4")
        self.assertIsNone(option["merge_output_format"])
        self.assertFalse(window.custom_audio_combobox.isEnabled())
        window.close()

    def test_custom_video_only_stream_requires_an_available_audio_stream(self):
        window = self.make_window()
        window.last_fetched_video_info = {
            "custom_video_options": [
                {
                    "label": "1080p · VP9 · WEBM · video only",
                    "format": "video-only",
                    "extension": "webm",
                    "has_audio": False,
                    "video_codec": "vp9",
                    "audio_codec": None,
                    "estimated_size": 1000,
                }
            ],
            "custom_audio_options": [],
        }
        window.format_combobox.setCurrentIndex(
            window.format_combobox.findData("custom")
        )

        self.assertFalse(window.custom_audio_combobox.isEnabled())
        self.assertIsNone(window._selected_download_option())
        window.close()

    def test_changing_url_discards_stale_custom_stream_selection(self):
        window = self.make_window()
        window.current_url = "https://example.test/first"
        window.url_input.setText(window.current_url)
        window.last_fetched_video_info = {
            "custom_video_options": [
                {
                    "label": "720p · H.264 · MP4 · audio: AAC",
                    "format": "first-video",
                    "extension": "mp4",
                    "has_audio": True,
                    "video_codec": "h264",
                    "audio_codec": "aac",
                    "estimated_size": 1000,
                }
            ],
            "custom_audio_options": [],
        }
        window.format_combobox.setCurrentIndex(
            window.format_combobox.findData("custom")
        )
        self.assertEqual(
            window._selected_download_option()["format"],
            "first-video",
        )

        window.url_input.setText("https://example.test/second")

        self.assertFalse(window.quality_combobox.isEnabled())
        self.assertIsNone(window._selected_download_option())
        window.close()

    def test_url_field_accepts_dragged_web_links(self):
        url_input = UrlLineEdit()
        mime_data = QMimeData()
        mime_data.setUrls([QUrl("https://www.youtube.com/watch?v=abc")])
        event = QDropEvent(
            QPointF(0, 0),
            Qt.DropAction.CopyAction,
            mime_data,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )

        url_input.dropEvent(event)

        self.assertEqual(
            url_input.text(),
            "https://www.youtube.com/watch?v=abc",
        )
        self.assertTrue(event.isAccepted())

    def test_paste_button_reads_clipboard_text(self):
        window = self.make_window()
        clipboard = QApplication.clipboard()
        previous_text = clipboard.text()
        try:
            clipboard.setText("https://youtu.be/abc")
            window.on_paste_url_clicked()
            self.assertEqual(window.url_input.text(), "https://youtu.be/abc")
        finally:
            clipboard.setText(previous_text)
            window.close()

    def test_completed_download_can_open_file_and_folder(self):
        window = self.make_window()
        with tempfile.TemporaryDirectory() as directory:
            filepath = os.path.join(directory, "video.mp4")
            with open(filepath, "w") as downloaded_file:
                downloaded_file.write("media")
            job = self.make_job("Downloading")
            window.download_queue.append(job)
            window.queue_list.addItem(job["item"])
            window.current_queue_item = job

            window.on_download_complete(filepath, "video")
            job["item"].setSelected(True)
            window._update_queue_controls()
            self.assertTrue(window.open_file_button.isEnabled())
            self.assertTrue(window.open_folder_button.isEnabled())

            with patch(
                "ytdownloader.ui.main_window.QDesktopServices.openUrl",
                return_value=True,
            ) as open_url:
                window.on_open_file_clicked()
                self.assertEqual(open_url.call_args.args[0].toLocalFile(), filepath)
                window.on_open_folder_clicked()
                self.assertEqual(
                    open_url.call_args.args[0].toLocalFile(),
                    directory,
                )
        window.close()


if __name__ == "__main__":
    unittest.main()
