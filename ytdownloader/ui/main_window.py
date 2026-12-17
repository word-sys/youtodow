import math
import os
import shutil
import tempfile

from PyQt6.QtCore import QSettings, QSize
from PyQt6.QtWidgets import (
    QFileDialog,
    QComboBox,
    QCheckBox,
    QAbstractItemView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from ..core.download_worker import (
    DownloadWorkerThread,
    InfoFetcherThread,
    ffmpeg_available,
    ffmpeg_missing_message,
    ffmpeg_requirement,
)
from ..utils.file_helper import format_filename, sanitize_filename


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("YT Downloader")
        self.setMinimumSize(QSize(700, 650))

        self.info_fetch_thread = None
        self.download_worker_thread = None
        self.last_fetched_video_info = None
        self.current_url = ""
        self.current_video_id = ""
        self.current_cookie_browser = None
        self.download_queue = []
        self.current_queue_item = None
        self.queue_running = False
        self.settings = QSettings("word-sys", "YTDownloader")

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        self.main_layout = QVBoxLayout(central_widget)
        self._create_ui_elements()
        self._arrange_ui_elements()
        self._connect_signals()
        self._load_settings()
        self.statusBar().showMessage("Ready. Enter a YouTube video URL.")
        if self._restore_queue():
            self.statusBar().showMessage(
                "Some saved queue entries were invalid and could not be restored."
            )
        self._update_queue_controls()

    def _create_ui_elements(self):
        self.url_label = QLabel("YouTube URL:")
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("Enter a YouTube video URL")
        self.fetch_button = QPushButton("Fetch Video Info")
        self.cookies_checkbox = QCheckBox("Use browser cookies")
        self.cookies_checkbox.setToolTip(
            "Reads cookies from the selected local browser only when enabled. "
            "Close the browser first if its cookie database is locked."
        )
        self.browser_combobox = QComboBox()
        for label, browser in (
            ("Firefox", "firefox"),
            ("Chrome", "chrome"),
            ("Chromium", "chromium"),
            ("Edge", "edge"),
            ("Brave", "brave"),
            ("Opera", "opera"),
            ("Vivaldi", "vivaldi"),
            ("Safari", "safari"),
        ):
            self.browser_combobox.addItem(label, browser)
        self.browser_combobox.setEnabled(False)

        self.title_label_header = QLabel("Video Title:")
        self.video_title_label = QLabel("N/A")
        self.video_title_label.setStyleSheet("font-weight: bold; font-size: 14px;")
        self.video_title_label.setWordWrap(True)
        self.filename_template_label = QLabel("Filename template:")
        self.filename_template_input = QLineEdit("{title}")
        self.filename_template_input.setPlaceholderText("{title} or {title} - {id}")
        self.filename_template_input.setToolTip(
            "Available fields: {title} and {id}. The media extension is added automatically."
        )
        self.subtitles_checkbox = QCheckBox("Download subtitles")
        self.subtitles_checkbox.setToolTip(
            "Downloads subtitles in the selected language, including auto-generated "
            "captions when available. VTT is preferred."
        )
        self.subtitles_checkbox.setEnabled(False)
        self.subtitle_language_combobox = QComboBox()
        self.subtitle_language_combobox.addItem("--- Fetch video first ---")
        self.subtitle_language_combobox.setEnabled(False)
        self.thumbnail_checkbox = QCheckBox("Download thumbnail")

        self.format_label = QLabel("Format:")
        self.format_combobox = QComboBox()
        self.format_combobox.addItem("Best available video", "best")
        self.format_combobox.addItem("MP4 compatible video", "mp4")
        self.format_combobox.addItem("Original audio", "audio")
        self.format_combobox.addItem("MP3 audio", "mp3")
        self.quality_label = QLabel("Video quality:")
        self.quality_combobox = QComboBox()
        self.quality_combobox.addItem("--- Fetch video first ---")
        self.quality_combobox.setEnabled(False)
        self.ffmpeg_status_label = QLabel()
        self.ffmpeg_status_label.setWordWrap(True)
        self.ffmpeg_status_label.hide()

        self.path_label = QLabel("Download to:")
        self.path_input = QLineEdit()
        self.path_input.setPlaceholderText("Select a download directory")
        self.path_input.setReadOnly(True)
        self.browse_button = QPushButton("Browse...")

        self.queue_label = QLabel("Download queue:")
        self.queue_list = QListWidget()
        self.queue_list.setMinimumHeight(120)
        self.queue_list.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.add_to_queue_button = QPushButton("Add to Queue")
        self.start_queue_button = QPushButton("Start Queue")
        self.cancel_current_button = QPushButton("Cancel Current")
        self.retry_failed_button = QPushButton("Retry All Failed")
        self.retry_selected_button = QPushButton("Retry Selected")
        self.start_queue_button.setEnabled(False)
        self.cancel_current_button.setEnabled(False)
        self.retry_failed_button.setEnabled(False)
        self.retry_selected_button.setEnabled(False)

        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        self.setStatusBar(QStatusBar(self))

    def _arrange_ui_elements(self):
        url_layout = QHBoxLayout()
        url_layout.addWidget(self.url_label)
        url_layout.addWidget(self.url_input, 1)
        self.main_layout.addLayout(url_layout)
        self.main_layout.addWidget(self.fetch_button)
        cookie_layout = QHBoxLayout()
        cookie_layout.addWidget(self.cookies_checkbox)
        cookie_layout.addWidget(QLabel("Browser:"))
        cookie_layout.addWidget(self.browser_combobox)
        cookie_layout.addStretch(1)
        self.main_layout.addLayout(cookie_layout)
        self.main_layout.addSpacing(10)

        self.main_layout.addWidget(self.title_label_header)
        self.main_layout.addWidget(self.video_title_label)
        filename_layout = QHBoxLayout()
        filename_layout.addWidget(self.filename_template_label)
        filename_layout.addWidget(self.filename_template_input, 1)
        self.main_layout.addLayout(filename_layout)
        extras_layout = QHBoxLayout()
        extras_layout.addWidget(self.subtitles_checkbox)
        extras_layout.addWidget(QLabel("Language:"))
        extras_layout.addWidget(self.subtitle_language_combobox, 1)
        extras_layout.addWidget(self.thumbnail_checkbox)
        self.main_layout.addLayout(extras_layout)
        self.main_layout.addSpacing(15)

        options_layout = QHBoxLayout()
        format_layout = QVBoxLayout()
        format_layout.addWidget(self.format_label)
        format_layout.addWidget(self.format_combobox)
        options_layout.addLayout(format_layout)
        quality_layout = QVBoxLayout()
        quality_layout.addWidget(self.quality_label)
        quality_layout.addWidget(self.quality_combobox)
        options_layout.addLayout(quality_layout)
        self.main_layout.addLayout(options_layout)
        self.main_layout.addWidget(self.ffmpeg_status_label)
        self.main_layout.addSpacing(15)

        path_layout = QHBoxLayout()
        path_layout.addWidget(self.path_label)
        path_layout.addWidget(self.path_input, 1)
        path_layout.addWidget(self.browse_button)
        self.main_layout.addLayout(path_layout)

        self.main_layout.addWidget(self.queue_label)
        self.main_layout.addWidget(self.queue_list, 1)
        queue_controls = QHBoxLayout()
        queue_controls.addWidget(self.add_to_queue_button)
        queue_controls.addWidget(self.start_queue_button)
        queue_controls.addWidget(self.cancel_current_button)
        queue_controls.addWidget(self.retry_failed_button)
        queue_controls.addWidget(self.retry_selected_button)
        self.main_layout.addLayout(queue_controls)

        self.main_layout.addStretch(1)
        self.main_layout.addWidget(self.progress_bar)

    def _connect_signals(self):
        self.fetch_button.clicked.connect(self.on_fetch_info_clicked)
        self.browse_button.clicked.connect(self.on_browse_clicked)
        self.format_combobox.currentIndexChanged.connect(self.on_format_changed)
        self.quality_combobox.currentIndexChanged.connect(self._update_ffmpeg_status)
        self.subtitles_checkbox.toggled.connect(
            self._on_subtitles_toggled
        )
        self.format_combobox.activated.connect(self._save_format_preference)
        self.quality_combobox.activated.connect(self._save_quality_preference)
        self.filename_template_input.textChanged.connect(self._save_filename_template)
        self.add_to_queue_button.clicked.connect(self.on_add_to_queue_clicked)
        self.start_queue_button.clicked.connect(self.on_start_queue_clicked)
        self.cancel_current_button.clicked.connect(self.on_cancel_current_clicked)
        self.retry_failed_button.clicked.connect(self.on_retry_failed_clicked)
        self.retry_selected_button.clicked.connect(self.on_retry_selected_clicked)
        self.queue_list.itemSelectionChanged.connect(self._update_queue_controls)
        self.url_input.textChanged.connect(self.on_url_changed)
        self.cookies_checkbox.toggled.connect(self.on_cookie_settings_changed)
        self.browser_combobox.currentIndexChanged.connect(self.on_cookie_settings_changed)
        self.url_input.returnPressed.connect(self.fetch_button.click)

    def _load_settings(self):
        self.path_input.setText(self.settings.value("download_path", "", type=str))
        self.filename_template_input.setText(
            self.settings.value("filename_template", "{title}", type=str)
        )
        format_mode = self.settings.value("format_mode", "best", type=str)
        format_index = self.format_combobox.findData(format_mode)
        if format_index >= 0:
            self.format_combobox.setCurrentIndex(format_index)

    def _serialize_queue_job(self, job):
        option = job["option"]
        return {
            "url": job["url"],
            "option": {
                key: option[key]
                for key in (
                    "label",
                    "format",
                    "extension",
                    "merge_output_format",
                    "source_extensions",
                    "estimated_size",
                )
                if key in option
            },
            "download_path": job["download_path"],
            "output_format": job["output_format"],
            "cookies_browser": job["cookies_browser"],
            "filename": job["filename"],
            "quality": job["quality"],
            "status": job["status"],
            "progress": job["progress"],
            "speed": job["speed"],
            "eta": job["eta"],
            "error": job["error"],
            "overwrite": job["overwrite"],
            "download_subtitles": job.get("download_subtitles", False),
            "subtitle_language": job.get("subtitle_language"),
            "download_thumbnail": job.get("download_thumbnail", False),
        }

    def _persist_queue(self):
        self.settings.setValue(
            "download_queue",
            [self._serialize_queue_job(job) for job in self.download_queue],
        )
        self.settings.sync()
        if self.settings.status() != QSettings.Status.NoError:
            self.statusBar().showMessage(
                "Could not save the download queue to application settings."
            )

    def _restore_queue(self):
        saved_queue = self.settings.value("download_queue", [])
        if not isinstance(saved_queue, (list, tuple)):
            self.statusBar().showMessage(
                "Saved download queue is invalid and could not be restored."
            )
            return True

        invalid_entries = False
        interrupted = False
        valid_statuses = {
            "Queued",
            "Downloading",
            "Merging",
            "Converting",
            "Finalizing",
            "Cancelling",
            "Completed",
            "Failed",
            "Cancelled",
            "Skipped",
        }
        browsers = {
            "firefox",
            "chrome",
            "chromium",
            "edge",
            "brave",
            "opera",
            "vivaldi",
            "safari",
        }
        for saved_job in saved_queue:
            if not isinstance(saved_job, dict):
                invalid_entries = True
                continue
            option = saved_job.get("option")
            status = saved_job.get("status")
            browser = saved_job.get("cookies_browser")
            download_subtitles = saved_job.get("download_subtitles", False)
            subtitle_language = saved_job.get("subtitle_language")
            download_thumbnail = saved_job.get("download_thumbnail", False)
            if (
                not all(
                    isinstance(saved_job.get(key), str) and saved_job[key]
                    for key in (
                        "url",
                        "download_path",
                        "output_format",
                        "filename",
                        "quality",
                    )
                )
                or saved_job.get("output_format") not in {"VIDEO", "AUDIO", "MP3"}
                or not isinstance(option, dict)
                or not isinstance(option.get("format"), str)
                or not isinstance(option.get("extension"), str)
                or not isinstance(status, str)
                or status not in valid_statuses
                or (
                    browser is not None
                    and (not isinstance(browser, str) or browser not in browsers)
                )
                or not isinstance(saved_job.get("overwrite"), bool)
                or not isinstance(download_subtitles, bool)
                or not isinstance(download_thumbnail, bool)
                or (
                    subtitle_language is not None
                    and (
                        not isinstance(subtitle_language, str)
                        or not subtitle_language
                    )
                )
                or (download_subtitles and subtitle_language is None)
            ):
                invalid_entries = True
                continue

            source_extensions = option.get("source_extensions", [])
            if not isinstance(source_extensions, (list, tuple)) or not all(
                isinstance(extension, str) for extension in source_extensions
            ):
                invalid_entries = True
                continue

            estimated_size = option.get("estimated_size")
            if estimated_size is not None and (
                isinstance(estimated_size, bool)
                or not isinstance(estimated_size, (int, float))
                or (
                    isinstance(estimated_size, float)
                    and not math.isfinite(estimated_size)
                )
                or estimated_size < 0
            ):
                invalid_entries = True
                continue

            progress = saved_job.get("progress", 0)
            if not isinstance(progress, int) or not 0 <= progress <= 100:
                invalid_entries = True
                continue

            restored_status = status
            error = saved_job.get("error", "")
            if status in {
                "Downloading",
                "Merging",
                "Converting",
                "Finalizing",
                "Cancelling",
            }:
                restored_status = "Failed"
                error = "Interrupted when the app closed. Retry this download to continue."
                progress = 0
                interrupted = True

            restored_option = {
                key: option[key]
                for key in ("label", "format", "extension", "merge_output_format")
                if isinstance(option.get(key), str)
            }
            if "label" not in restored_option:
                restored_option["label"] = saved_job["quality"]
            restored_option["source_extensions"] = list(source_extensions)
            if estimated_size is not None:
                restored_option["estimated_size"] = estimated_size
            job = {
                "url": saved_job["url"],
                "option": restored_option,
                "download_path": saved_job["download_path"],
                "output_format": saved_job["output_format"],
                "cookies_browser": browser,
                "filename": saved_job["filename"],
                "quality": saved_job["quality"],
                "status": restored_status,
                "progress": progress,
                "speed": "",
                "eta": "",
                "error": error if isinstance(error, str) else "",
                "overwrite": saved_job["overwrite"],
                "download_subtitles": download_subtitles,
                "subtitle_language": subtitle_language,
                "download_thumbnail": download_thumbnail,
                "item": QListWidgetItem(),
            }
            self.download_queue.append(job)
            self.queue_list.addItem(job["item"])
            self._update_queue_item(job, persist=False)

        if interrupted:
            self._persist_queue()
        return invalid_entries

    def _save_format_preference(self, *_):
        format_mode = self.format_combobox.currentData()
        if format_mode:
            self.settings.setValue("format_mode", format_mode)

    def _quality_key(self, option):
        return option["label"].split(" (~", 1)[0]

    def _save_quality_preference(self, index):
        option = self.quality_combobox.itemData(index)
        format_mode = self.format_combobox.currentData()
        if isinstance(option, dict) and format_mode:
            self.settings.setValue(
                f"quality/{format_mode}",
                self._quality_key(option),
            )

    def _restore_quality_preference(self, format_mode):
        preferred = self.settings.value(f"quality/{format_mode}", "", type=str)
        if not preferred:
            return
        for index in range(self.quality_combobox.count()):
            option = self.quality_combobox.itemData(index)
            if isinstance(option, dict) and self._quality_key(option) == preferred:
                self.quality_combobox.setCurrentIndex(index)
                return

    def _save_filename_template(self, template):
        self.settings.setValue("filename_template", template)

    def _set_subtitle_languages(self, languages):
        preferred_language = self.subtitle_language_combobox.currentData()
        languages = sorted(
            {
                language
                for language in (languages or [])
                if isinstance(language, str) and language
            }
        )
        self.subtitle_language_combobox.clear()
        if not languages:
            self.subtitle_language_combobox.addItem(
                "--- No subtitles available ---",
                None,
            )
            self.subtitles_checkbox.setEnabled(False)
            self.subtitle_language_combobox.setEnabled(False)
            return

        for language in languages:
            self.subtitle_language_combobox.addItem(language, language)
        selected_language = preferred_language if preferred_language in languages else (
            "en" if "en" in languages else languages[0]
        )
        self.subtitle_language_combobox.setCurrentIndex(
            self.subtitle_language_combobox.findData(selected_language)
        )
        self.subtitles_checkbox.setEnabled(True)
        self.subtitle_language_combobox.setEnabled(
            self.subtitles_checkbox.isChecked()
        )

    def _on_subtitles_toggled(self, checked):
        self.subtitle_language_combobox.setEnabled(
            checked
            and self.subtitle_language_combobox.currentData() is not None
        )

    def on_url_changed(self, url):
        if self.current_url and url.strip() != self.current_url:
            self.current_url = ""
            self.current_video_id = ""
            self.last_fetched_video_info = None
            self.current_cookie_browser = None
            self.video_title_label.setText("N/A")
            self.quality_combobox.clear()
            self.quality_combobox.addItem("--- Fetch video first ---")
            self.quality_combobox.setEnabled(False)
            self._set_subtitle_languages([])
            self._update_queue_controls()

    def _can_download(self):
        return (
            self.last_fetched_video_info is not None
            and self.info_fetch_thread is None
            and self.download_worker_thread is None
            and not self.queue_running
            and self.current_url == self.url_input.text().strip()
            and self.current_cookie_browser == self._selected_cookie_browser()
            and bool(self.path_input.text())
            and self.quality_combobox.isEnabled()
            and self.quality_combobox.currentData() is not None
        )

    def _set_ui_busy_state(self, busy):
        self.url_input.setEnabled(not busy)
        self.fetch_button.setEnabled(not busy)
        self.cookies_checkbox.setEnabled(not busy)
        self.browser_combobox.setEnabled(not busy and self.cookies_checkbox.isChecked())
        self.format_combobox.setEnabled(not busy)
        self.quality_combobox.setEnabled(
            not busy
            and self.quality_combobox.count() > 0
            and self.quality_combobox.currentData() is not None
        )
        self.browse_button.setEnabled(not busy)
        self.add_to_queue_button.setEnabled(not busy and self._can_download())

    def on_fetch_info_clicked(self):
        url = self.url_input.text().strip()
        if not url:
            QMessageBox.warning(self, "Input Error", "Please enter a YouTube video URL.")
            return

        self.current_url = url
        self.current_video_id = ""
        self.current_cookie_browser = self._selected_cookie_browser()
        self._set_subtitle_languages([])
        self._set_ui_busy_state(True)
        if self.current_cookie_browser:
            self.statusBar().showMessage(
                f"Fetching video information using {self.browser_combobox.currentText()} cookies..."
            )
        else:
            self.statusBar().showMessage("Fetching video information...")
        self.video_title_label.setText("Fetching...")
        self.quality_combobox.clear()
        self.quality_combobox.addItem("--- Fetching ---")
        self.quality_combobox.setEnabled(False)
        self.last_fetched_video_info = None

        self.info_fetch_thread = InfoFetcherThread(url, self.current_cookie_browser)
        self.info_fetch_thread.info_ready.connect(self.on_info_ready)
        self.info_fetch_thread.error_occurred.connect(self.on_fetch_error)
        self.info_fetch_thread.finished.connect(self.on_fetch_worker_finished)
        self.info_fetch_thread.start()
        self._update_queue_controls()

    def on_info_ready(self, video_data):
        self.last_fetched_video_info = video_data
        self.current_video_id = video_data.get("id", "")
        self._set_subtitle_languages(video_data.get("subtitle_languages", []))
        self.video_title_label.setText(video_data["title"])
        self.statusBar().showMessage("Video information loaded.")
        self.on_format_changed(self.format_combobox.currentIndex())

    def on_fetch_error(self, error_message):
        self.statusBar().showMessage(f"Error: {error_message}")
        QMessageBox.critical(self, "Fetch Error", error_message)
        self.video_title_label.setText("Error fetching info.")
        self.last_fetched_video_info = None
        self.current_video_id = ""
        self._set_subtitle_languages([])
        self.quality_combobox.clear()
        self.quality_combobox.addItem("--- Error ---")
        self.quality_combobox.setEnabled(False)

    def on_fetch_worker_finished(self):
        self.info_fetch_thread = None
        self._set_ui_busy_state(False)
        self._update_queue_controls()

    def on_browse_clicked(self):
        current_path = self.path_input.text() or os.path.expanduser("~")
        directory = QFileDialog.getExistingDirectory(self, "Select Download Directory", current_path)
        if directory:
            self.path_input.setText(directory)
            self.settings.setValue("download_path", directory)
            self.statusBar().showMessage(f"Download path: {directory}")
            self._update_queue_controls()

    def on_format_changed(self, index):
        del index
        self.quality_combobox.clear()
        format_mode = self.format_combobox.currentData()
        is_audio = format_mode in ("audio", "mp3")
        self.quality_label.setText("Audio quality:" if is_audio else "Video quality:")

        if not self.last_fetched_video_info:
            self.quality_combobox.addItem("--- Fetch video first ---")
            self.quality_combobox.setEnabled(False)
            self._set_subtitle_languages([])
            self._update_queue_controls()
            return

        if is_audio:
            options = self.last_fetched_video_info["audio_options"]
        else:
            options = self.last_fetched_video_info["video_options"][format_mode]
        if not options:
            self.quality_combobox.addItem("--- No compatible formats found ---")
            self.quality_combobox.setEnabled(False)
        else:
            for option in options:
                self.quality_combobox.addItem(option["label"], option)
            self.quality_combobox.setEnabled(True)
            self._restore_quality_preference(format_mode)
        self._update_ffmpeg_status()
        self._update_queue_controls()

    def _update_ffmpeg_status(self, *_):
        option = self.quality_combobox.currentData()
        format_mode = self.format_combobox.currentData()
        output_format = "MP3" if format_mode == "mp3" else "VIDEO"
        requirement = (
            ffmpeg_requirement(output_format, option)
            if isinstance(option, dict)
            else None
        )
        if requirement and not ffmpeg_available():
            self.ffmpeg_status_label.setText(ffmpeg_missing_message(requirement))
            self.ffmpeg_status_label.show()
        else:
            self.ffmpeg_status_label.clear()
            self.ffmpeg_status_label.hide()

    def _selected_cookie_browser(self):
        if not self.cookies_checkbox.isChecked():
            return None
        return self.browser_combobox.currentData()

    def on_cookie_settings_changed(self, *_):
        self.browser_combobox.setEnabled(
            self.cookies_checkbox.isChecked()
            and self.info_fetch_thread is None
            and self.download_worker_thread is None
            and not self.queue_running
        )
        if (
            self.last_fetched_video_info is not None
            and self.current_cookie_browser != self._selected_cookie_browser()
        ):
            self.current_url = ""
            self.current_video_id = ""
            self.current_cookie_browser = None
            self.last_fetched_video_info = None
            self.video_title_label.setText("N/A")
            self.quality_combobox.clear()
            self.quality_combobox.addItem("--- Fetch video first ---")
            self.quality_combobox.setEnabled(False)
            self._set_subtitle_languages([])
        self._update_queue_controls()

    def on_add_to_queue_clicked(self):
        selected_option = self.quality_combobox.currentData()
        if not self._can_download() or not selected_option:
            QMessageBox.warning(
                self,
                "Queue Error",
                "Fetch a video, select a format, and choose a folder first.",
            )
            return

        format_mode = self.format_combobox.currentData()
        if format_mode == "mp3":
            output_format = "MP3"
        elif format_mode == "audio":
            output_format = "AUDIO"
        else:
            output_format = "VIDEO"

        try:
            filename_base = format_filename(
                self.filename_template_input.text(),
                self.video_title_label.text(),
                self.current_video_id,
            )
        except ValueError as error:
            QMessageBox.warning(self, "Filename Template Error", str(error))
            return

        self._save_quality_preference(self.quality_combobox.currentIndex())
        job = {
            "url": self.current_url,
            "option": selected_option,
            "download_path": self.path_input.text(),
            "output_format": output_format,
            "cookies_browser": self.current_cookie_browser,
            "filename": filename_base,
            "quality": self.quality_combobox.currentText(),
            "status": "Queued",
            "progress": 0,
            "speed": "",
            "eta": "",
            "error": "",
            "overwrite": False,
            "download_subtitles": (
                self.subtitles_checkbox.isChecked()
                and self.subtitle_language_combobox.currentData() is not None
            ),
            "subtitle_language": (
                self.subtitle_language_combobox.currentData()
                if self.subtitles_checkbox.isChecked()
                else None
            ),
            "download_thumbnail": self.thumbnail_checkbox.isChecked(),
        }
        queue_item = QListWidgetItem()
        job["item"] = queue_item
        self.download_queue.append(job)
        self.queue_list.addItem(queue_item)
        self._update_queue_item(job)
        self.statusBar().showMessage(f"Added '{job['filename']}' to the queue.")
        self._update_queue_controls()

    def on_start_queue_clicked(self):
        if self.queue_running or self.info_fetch_thread is not None:
            return
        if not any(job["status"] == "Queued" for job in self.download_queue):
            return

        self.queue_running = True
        self._set_ui_busy_state(True)
        self._update_queue_controls()
        self._start_next_queue_item()

    def _potential_output_paths(self, job):
        output_extension = (
            "mp3"
            if job["output_format"] == "MP3"
            else job["option"]["extension"]
        )
        extensions = [output_extension]
        if job["output_format"] == "MP3" or job["option"].get("merge_output_format"):
            for extension in job["option"].get("source_extensions", []):
                if extension not in extensions:
                    extensions.append(extension)
        return [
            os.path.join(job["download_path"], f"{job['filename']}.{extension}")
            for extension in extensions
        ]

    def _resolve_existing_output(self, job):
        existing_paths = [
            path for path in self._potential_output_paths(job) if os.path.exists(path)
        ]
        if not existing_paths:
            return True

        dialog = QMessageBox(self)
        dialog.setIcon(QMessageBox.Icon.Warning)
        dialog.setWindowTitle("File already exists")
        dialog.setText(
            "This download may replace:\n" + "\n".join(existing_paths)
        )
        dialog.setInformativeText(
            "Choose whether to overwrite these files, rename this download, or skip it."
        )
        overwrite_button = dialog.addButton(
            "Overwrite",
            QMessageBox.ButtonRole.DestructiveRole,
        )
        rename_button = dialog.addButton(
            "Rename",
            QMessageBox.ButtonRole.ActionRole,
        )
        dialog.addButton("Skip", QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(rename_button)
        dialog.exec()

        if dialog.clickedButton() is overwrite_button:
            job["overwrite"] = True
            return True
        if dialog.clickedButton() is rename_button:
            original_name = job["filename"]
            suffix = 1
            while True:
                suffix_text = f" ({suffix})"
                base_name = original_name[: 180 - len(suffix_text)].rstrip(". ")
                candidate = sanitize_filename(f"{base_name}{suffix_text}")
                job["filename"] = candidate
                if not any(
                    os.path.exists(path)
                    for path in self._potential_output_paths(job)
                ):
                    self._update_queue_item(job)
                    return True
                suffix += 1

        job["status"] = "Skipped"
        self._update_queue_item(job)
        return False

    @staticmethod
    def _format_bytes(size):
        value = float(size)
        for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
            if value < 1024 or unit == "TiB":
                return f"{value:.1f} {unit}"
            value /= 1024

    def _validate_download_destination(self, job):
        directory = job["download_path"]
        try:
            os.makedirs(directory, exist_ok=True)
            with tempfile.TemporaryFile(dir=directory):
                pass
            free_bytes = shutil.disk_usage(directory).free
        except OSError as error:
            job["status"] = "Failed"
            job["error"] = f"Download folder is unavailable or not writable: {error}"
            self._update_queue_item(job)
            self.statusBar().showMessage(job["error"])
            return False

        estimated_size = job["option"].get("estimated_size")
        if estimated_size is not None and free_bytes < estimated_size:
            answer = QMessageBox.question(
                self,
                "Low disk space",
                (
                    f"This download is estimated at "
                    f"{self._format_bytes(estimated_size)}, but the destination has "
                    f"{self._format_bytes(free_bytes)} free. Temporary processing "
                    "space may also be needed. Continue anyway?"
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                job["status"] = "Failed"
                job["error"] = (
                    "Download not started because estimated size exceeds free "
                    "destination space."
                )
                self._update_queue_item(job)
                return False
        return True

    def _start_next_queue_item(self):
        job = None
        while job is None:
            next_job = next(
                (item for item in self.download_queue if item["status"] == "Queued"),
                None,
            )
            if next_job is None:
                break
            if (
                self._resolve_existing_output(next_job)
                and self._validate_download_destination(next_job)
            ):
                job = next_job
        if job is None:
            self.current_queue_item = None
            self.queue_running = False
            self._set_ui_busy_state(False)
            self._update_queue_controls()
            self.statusBar().showMessage("Queue finished.")
            return

        self.current_queue_item = job
        job["status"] = "Downloading"
        job["progress"] = 0
        job["speed"] = ""
        job["eta"] = ""
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setFormat("%p%")
        self.progress_bar.setValue(0)
        self._update_queue_item(job)
        self._update_queue_controls()

        self.download_worker_thread = DownloadWorkerThread(
            job["url"],
            job["option"],
            job["download_path"],
            job["output_format"],
            job["filename"],
            cookies_browser=job["cookies_browser"],
            overwrite=job["overwrite"],
            download_subtitles=job["download_subtitles"],
            subtitle_language=job["subtitle_language"],
            download_thumbnail=job["download_thumbnail"],
        )
        self.download_worker_thread.progress_updated.connect(self.on_download_progress)
        self.download_worker_thread.status_updated.connect(self.on_download_status)
        self.download_worker_thread.download_finished.connect(self.on_download_complete)
        self.download_worker_thread.error_occurred.connect(self.on_download_error)
        self.download_worker_thread.download_cancelled.connect(self.on_download_cancelled)
        self.download_worker_thread.finished.connect(self.on_download_worker_finished)
        self.download_worker_thread.start()
        self._update_queue_controls()

    def on_cancel_current_clicked(self):
        if not self.download_worker_thread or not self.current_queue_item:
            return
        self.current_queue_item["status"] = "Cancelling"
        self.download_worker_thread.stop()
        self._update_queue_item(self.current_queue_item)
        self._update_queue_controls()

    def on_retry_failed_clicked(self):
        failed_jobs = [job for job in self.download_queue if job["status"] == "Failed"]
        self._queue_failed_jobs_for_retry(failed_jobs)

    def on_retry_selected_clicked(self):
        selected_items = self.queue_list.selectedItems()
        failed_jobs = [
            job
            for job in self.download_queue
            if job["status"] == "Failed" and job["item"] in selected_items
        ]
        self._queue_failed_jobs_for_retry(failed_jobs, selected=True)

    def _queue_failed_jobs_for_retry(self, jobs, selected=False):
        if not jobs:
            return
        for job in jobs:
            job["status"] = "Queued"
            job["error"] = ""
            job["progress"] = 0
            job["speed"] = ""
            job["eta"] = ""
            self._update_queue_item(job)
        if selected:
            self.statusBar().showMessage(
                f"Queued {len(jobs)} selected failed item(s) for retry."
            )
        else:
            self.statusBar().showMessage(
                f"Queued {len(jobs)} failed item(s) for retry."
            )
        self._update_queue_controls()

    def _update_queue_item(self, job, persist=True):
        details = [job["status"]]
        if job["status"] == "Downloading":
            details.append(f"{job['progress']}%")
            if job["speed"]:
                details.append(job["speed"])
            if job["eta"]:
                details.append(f"ETA {job['eta']}")
        job["item"].setText(
            f"{job['filename']} | {job['quality']} | {' - '.join(details)}"
        )
        job["item"].setToolTip(job["error"])
        if persist:
            self._persist_queue()

    def _update_queue_controls(self):
        self.add_to_queue_button.setEnabled(
            not self.queue_running and self._can_download()
        )
        has_queued = any(job["status"] == "Queued" for job in self.download_queue)
        has_failed = any(job["status"] == "Failed" for job in self.download_queue)
        has_selected_failed = any(
            job["status"] == "Failed" and job["item"] in self.queue_list.selectedItems()
            for job in self.download_queue
        )
        self.start_queue_button.setEnabled(
            not self.queue_running
            and self.info_fetch_thread is None
            and has_queued
        )
        self.cancel_current_button.setEnabled(
            self.queue_running
            and self.download_worker_thread is not None
            and self.current_queue_item is not None
            and self.current_queue_item["status"] == "Downloading"
        )
        self.retry_failed_button.setEnabled(not self.queue_running and has_failed)
        self.retry_selected_button.setEnabled(
            not self.queue_running and has_selected_failed
        )

    def on_download_progress(self, percentage, speed, eta):
        if self.current_queue_item and self.current_queue_item["status"] in (
            "Merging",
            "Converting",
        ):
            return
        self.progress_bar.setValue(percentage)
        if self.current_queue_item:
            self.current_queue_item["progress"] = percentage
            self.current_queue_item["speed"] = speed
            self.current_queue_item["eta"] = eta
            self._update_queue_item(self.current_queue_item, persist=False)

    def on_download_status(self, message):
        self.statusBar().showMessage(message)
        if self.current_queue_item:
            lower_message = message.lower()
            if "merging video and audio" in lower_message:
                self.current_queue_item["status"] = "Merging"
                self.progress_bar.setRange(0, 0)
                self.progress_bar.setFormat("Merging video and audio...")
            elif "converting audio to mp3" in lower_message:
                self.current_queue_item["status"] = "Converting"
                self.progress_bar.setRange(0, 0)
                self.progress_bar.setFormat("Converting audio to MP3...")
            elif "post-processing complete" in lower_message:
                self.current_queue_item["status"] = "Finalizing"
                self.progress_bar.setRange(0, 100)
                self.progress_bar.setFormat("%p%")
                self.progress_bar.setValue(99)
            else:
                return
            self.current_queue_item["speed"] = ""
            self.current_queue_item["eta"] = ""
            self._update_queue_item(self.current_queue_item)

    def on_download_complete(self, filepath, original_title):
        if self.current_queue_item:
            self.current_queue_item["status"] = "Completed"
            self.current_queue_item["progress"] = 100
            self.current_queue_item["speed"] = ""
            self.current_queue_item["eta"] = ""
            self._update_queue_item(self.current_queue_item)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setFormat("%p%")
        self.progress_bar.setValue(100)
        self.statusBar().showMessage(f"Saved '{original_title}' to {filepath}")

    def on_download_error(self, error_message):
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setFormat("%p%")
        self.progress_bar.setValue(0)
        if self.current_queue_item:
            self.current_queue_item["status"] = "Failed"
            self.current_queue_item["error"] = error_message
            self._update_queue_item(self.current_queue_item)
        self.statusBar().showMessage(error_message)
        self._update_queue_controls()

    def on_download_cancelled(self):
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setFormat("%p%")
        self.progress_bar.setValue(0)
        if self.current_queue_item:
            self.current_queue_item["status"] = "Cancelled"
            self._update_queue_item(self.current_queue_item)
        self.statusBar().showMessage("Current download cancelled; queue will continue.")
        self._update_queue_controls()

    def on_download_worker_finished(self):
        self.download_worker_thread = None
        if self.queue_running:
            self._start_next_queue_item()
        else:
            self._set_ui_busy_state(False)
            self._update_queue_controls()

    def closeEvent(self, event):
        for thread in (self.info_fetch_thread, self.download_worker_thread):
            if thread and thread.isRunning():
                thread.stop()
                thread.wait(1000)
        super().closeEvent(event)
