import os

from PyQt6.QtCore import QSize
from PyQt6.QtWidgets import (
    QFileDialog,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from ..core.download_worker import DownloadWorkerThread, InfoFetcherThread
from ..utils.file_helper import sanitize_filename


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("YT Downloader")
        self.setMinimumSize(QSize(700, 500))

        self.info_fetch_thread = None
        self.download_worker_thread = None
        self.last_fetched_video_info = None
        self.current_url = ""

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        self.main_layout = QVBoxLayout(central_widget)
        self._create_ui_elements()
        self._arrange_ui_elements()
        self._connect_signals()
        self.statusBar().showMessage("Ready. Enter a YouTube video URL.")

    def _create_ui_elements(self):
        self.url_label = QLabel("YouTube URL:")
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("Enter a YouTube video URL")
        self.fetch_button = QPushButton("Fetch Video Info")

        self.title_label_header = QLabel("Video Title:")
        self.video_title_label = QLabel("N/A")
        self.video_title_label.setStyleSheet("font-weight: bold; font-size: 14px;")
        self.video_title_label.setWordWrap(True)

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

        self.path_label = QLabel("Download to:")
        self.path_input = QLineEdit()
        self.path_input.setPlaceholderText("Select a download directory")
        self.path_input.setReadOnly(True)
        self.browse_button = QPushButton("Browse...")

        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        self.download_button = QPushButton("Download")
        self.download_button.setEnabled(False)
        self.download_button.setFixedHeight(45)
        self.download_button.setStyleSheet(
            "font-size: 16px; padding: 8px 15px; background-color: #4CAF50; "
            "color: white; border-radius: 5px;"
        )
        self.setStatusBar(QStatusBar(self))

    def _arrange_ui_elements(self):
        url_layout = QHBoxLayout()
        url_layout.addWidget(self.url_label)
        url_layout.addWidget(self.url_input, 1)
        self.main_layout.addLayout(url_layout)
        self.main_layout.addWidget(self.fetch_button)
        self.main_layout.addSpacing(10)

        self.main_layout.addWidget(self.title_label_header)
        self.main_layout.addWidget(self.video_title_label)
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
        self.main_layout.addSpacing(15)

        path_layout = QHBoxLayout()
        path_layout.addWidget(self.path_label)
        path_layout.addWidget(self.path_input, 1)
        path_layout.addWidget(self.browse_button)
        self.main_layout.addLayout(path_layout)
        self.main_layout.addStretch(1)
        self.main_layout.addWidget(self.progress_bar)
        self.main_layout.addWidget(self.download_button)

    def _connect_signals(self):
        self.fetch_button.clicked.connect(self.on_fetch_info_clicked)
        self.browse_button.clicked.connect(self.on_browse_clicked)
        self.format_combobox.currentIndexChanged.connect(self.on_format_changed)
        self.download_button.clicked.connect(self.on_download_clicked)
        self.url_input.textChanged.connect(self.on_url_changed)
        self.url_input.returnPressed.connect(self.fetch_button.click)

    def on_url_changed(self, url):
        if self.current_url and url.strip() != self.current_url:
            self.current_url = ""
            self.last_fetched_video_info = None
            self.video_title_label.setText("N/A")
            self.quality_combobox.clear()
            self.quality_combobox.addItem("--- Fetch video first ---")
            self.quality_combobox.setEnabled(False)
            self.download_button.setEnabled(False)

    def _can_download(self):
        return (
            self.last_fetched_video_info is not None
            and self.info_fetch_thread is None
            and self.download_worker_thread is None
            and self.current_url == self.url_input.text().strip()
            and bool(self.path_input.text())
            and self.quality_combobox.isEnabled()
            and self.quality_combobox.currentData() is not None
        )

    def _set_ui_busy_state(self, busy):
        self.url_input.setEnabled(not busy)
        self.fetch_button.setEnabled(not busy)
        self.format_combobox.setEnabled(not busy)
        self.quality_combobox.setEnabled(not busy and self.quality_combobox.count() > 0
                                         and self.quality_combobox.currentData() is not None)
        self.browse_button.setEnabled(not busy)
        self.download_button.setEnabled(not busy and self._can_download())

    def on_fetch_info_clicked(self):
        url = self.url_input.text().strip()
        if not url:
            QMessageBox.warning(self, "Input Error", "Please enter a YouTube video URL.")
            return

        self.current_url = url
        self._set_ui_busy_state(True)
        self.statusBar().showMessage("Fetching video information...")
        self.video_title_label.setText("Fetching...")
        self.quality_combobox.clear()
        self.quality_combobox.addItem("--- Fetching ---")
        self.quality_combobox.setEnabled(False)
        self.last_fetched_video_info = None

        self.info_fetch_thread = InfoFetcherThread(url)
        self.info_fetch_thread.info_ready.connect(self.on_info_ready)
        self.info_fetch_thread.error_occurred.connect(self.on_fetch_error)
        self.info_fetch_thread.finished.connect(self.on_fetch_worker_finished)
        self.info_fetch_thread.start()

    def on_info_ready(self, video_data):
        self.last_fetched_video_info = video_data
        self.video_title_label.setText(video_data["title"])
        self.statusBar().showMessage("Video information loaded.")
        self.on_format_changed(self.format_combobox.currentIndex())

    def on_fetch_error(self, error_message):
        self.statusBar().showMessage(f"Error: {error_message}")
        QMessageBox.critical(self, "Fetch Error", error_message)
        self.video_title_label.setText("Error fetching info.")
        self.last_fetched_video_info = None
        self.quality_combobox.clear()
        self.quality_combobox.addItem("--- Error ---")
        self.quality_combobox.setEnabled(False)

    def on_fetch_worker_finished(self):
        self.info_fetch_thread = None
        self._set_ui_busy_state(False)

    def on_browse_clicked(self):
        current_path = self.path_input.text() or os.path.expanduser("~")
        directory = QFileDialog.getExistingDirectory(self, "Select Download Directory", current_path)
        if directory:
            self.path_input.setText(directory)
            self.statusBar().showMessage(f"Download path: {directory}")
            self.download_button.setEnabled(self._can_download())

    def on_format_changed(self, index):
        del index
        self.quality_combobox.clear()
        format_mode = self.format_combobox.currentData()
        is_audio = format_mode in ("audio", "mp3")
        self.quality_label.setText("Audio quality:" if is_audio else "Video quality:")

        if not self.last_fetched_video_info:
            self.quality_combobox.addItem("--- Fetch video first ---")
            self.quality_combobox.setEnabled(False)
            self.download_button.setEnabled(False)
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
        self.download_button.setEnabled(self._can_download())

    def on_download_clicked(self):
        selected_option = self.quality_combobox.currentData()
        if (
            self.current_url != self.url_input.text().strip()
            or not selected_option
            or not self.path_input.text()
        ):
            QMessageBox.warning(self, "Download Error", "Fetch a video, select a format, and choose a folder.")
            return

        format_mode = self.format_combobox.currentData()
        if format_mode == "mp3":
            output_format = "MP3"
        elif format_mode == "audio":
            output_format = "AUDIO"
        else:
            output_format = "VIDEO"
        filename_base = sanitize_filename(self.video_title_label.text())
        self.progress_bar.setValue(0)
        self._set_ui_busy_state(True)

        self.download_worker_thread = DownloadWorkerThread(
            self.current_url,
            selected_option,
            self.path_input.text(),
            output_format,
            filename_base,
        )
        self.download_worker_thread.progress_updated.connect(self.progress_bar.setValue)
        self.download_worker_thread.status_updated.connect(self.statusBar().showMessage)
        self.download_worker_thread.download_finished.connect(self.on_download_complete)
        self.download_worker_thread.error_occurred.connect(self.on_download_error)
        self.download_worker_thread.finished.connect(self.on_download_worker_finished)
        self.download_worker_thread.start()

    def on_download_complete(self, filepath, original_title):
        self.statusBar().showMessage(f"Saved to {filepath}")
        QMessageBox.information(
            self,
            "Download Complete",
            f"'{original_title}' downloaded successfully!\n\nLocation: {filepath}",
        )

    def on_download_error(self, error_message):
        self.statusBar().showMessage(f"Failed: {error_message}")
        QMessageBox.critical(self, "Download Error", error_message)
        self.progress_bar.setValue(0)

    def on_download_worker_finished(self):
        self.download_worker_thread = None
        self._set_ui_busy_state(False)

    def closeEvent(self, event):
        for thread in (self.info_fetch_thread, self.download_worker_thread):
            if thread and thread.isRunning():
                thread.stop()
                thread.wait(1000)
        super().closeEvent(event)
