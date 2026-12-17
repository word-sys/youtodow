import math
import os
import shutil
import tempfile
from urllib.parse import urlsplit

from PyQt6.QtCore import QEvent, QSettings, QSize, Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QPalette
from PyQt6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QFileDialog,
    QComboBox,
    QCheckBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QScrollArea,
    QStatusBar,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..core.download_worker import (
    DownloadWorkerThread,
    InfoFetcherThread,
    ffmpeg_available,
    ffmpeg_missing_message,
    ffmpeg_requirement,
    thumbnail_embedding_supported,
)
from ..utils.file_helper import format_filename, sanitize_filename


class UrlLineEdit(QLineEdit):
    @staticmethod
    def _dropped_url(mime_data):
        if mime_data.hasUrls():
            for url in mime_data.urls():
                if url.scheme().lower() in {"http", "https"}:
                    return url.toString()
        if mime_data.hasText():
            text = mime_data.text().strip()
            try:
                if urlsplit(text).scheme.lower() in {"http", "https"}:
                    return text
            except ValueError:
                return None
        return None

    def dragEnterEvent(self, event):
        if self._dropped_url(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if self._dropped_url(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        url = self._dropped_url(event.mimeData())
        if url:
            self.setText(url)
            event.acceptProposedAction()
        else:
            event.ignore()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("YT Downloader")
        self.setObjectName("mainWindow")
        self.setMinimumSize(QSize(650, 560))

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
        central_widget.setObjectName("windowBackground")
        self.setCentralWidget(central_widget)
        outer_layout = QVBoxLayout(central_widget)
        outer_layout.setContentsMargins(10, 10, 10, 10)
        self.content_scroll_area = QScrollArea()
        self.content_scroll_area.setWidgetResizable(True)
        self.content_scroll_area.setFrameShape(QScrollArea.Shape.NoFrame)
        self.content_scroll_area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        outer_layout.addWidget(self.content_scroll_area)
        content_panel = QWidget()
        content_panel.setObjectName("contentPanel")
        self.content_scroll_area.setWidget(content_panel)
        self.main_layout = QVBoxLayout(content_panel)
        self.main_layout.setContentsMargins(12, 12, 12, 12)
        self.main_layout.setSpacing(7)
        self._create_ui_elements()
        self._arrange_ui_elements()
        self._connect_signals()
        self._load_settings()
        self._apply_styles()
        self.statusBar().showMessage("Ready. Enter a YouTube video URL.")
        if self._restore_queue():
            self.statusBar().showMessage(
                "Some saved queue entries were invalid and could not be restored."
            )
        self._update_queue_controls()

    def _create_ui_elements(self):
        self.url_label = QLabel("YouTube URL:")
        self.url_label.setObjectName("fieldLabel")
        self.url_input = UrlLineEdit()
        self.url_input.setPlaceholderText("Enter a YouTube video URL")
        self.url_input.setToolTip("Paste a URL or drag a web link here.")
        self.url_input.setAcceptDrops(True)
        self.paste_url_button = QPushButton("Paste")
        self.fetch_button = QPushButton("Fetch Video Info")
        self.fetch_button.setObjectName("primaryButton")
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
        self.theme_label = QLabel("Theme:")
        self.theme_label.setObjectName("fieldLabel")
        self.theme_combobox = QComboBox()
        for label, theme in (
            ("System", "system"),
            ("Light", "light"),
            ("Dark", "dark"),
        ):
            self.theme_combobox.addItem(label, theme)
        self.theme_combobox.setToolTip(
            "Choose whether the app follows your system appearance or uses a fixed theme."
        )

        self.title_label_header = QLabel("Video Title:")
        self.title_label_header.setObjectName("sectionLabel")
        self.video_title_label = QLabel("N/A")
        self.video_title_label.setObjectName("videoTitle")
        self.video_title_label.setWordWrap(True)
        self.filename_template_label = QLabel("Filename template:")
        self.filename_template_label.setObjectName("fieldLabel")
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
        self.thumbnail_checkbox = QCheckBox("Embed thumbnail")
        self.thumbnail_checkbox.setToolTip(
            "Adds the thumbnail as embedded artwork; no separate image is kept. "
            "Requires FFmpeg and a supported output container."
        )
        self.thumbnail_checkbox.setEnabled(False)
        self.metadata_checkbox = QCheckBox("Embed metadata")
        self.metadata_checkbox.setToolTip(
            "Embeds yt-dlp's available title, creator/artist, album, date, tags, "
            "description, and chapter metadata. Requires FFmpeg."
        )
        self.metadata_checkbox.setEnabled(False)

        self.format_label = QLabel("Format:")
        self.format_label.setObjectName("fieldLabel")
        self.format_combobox = QComboBox()
        self.format_combobox.addItem("Best available video", "best")
        self.format_combobox.addItem("MP4 compatible video", "mp4")
        self.format_combobox.addItem("Custom streams (advanced)", "custom")
        self.format_combobox.addItem("Original audio", "audio")
        self.format_combobox.addItem("MP3 audio", "mp3")
        self.quality_label = QLabel("Video quality:")
        self.quality_label.setObjectName("fieldLabel")
        self.quality_combobox = QComboBox()
        self.quality_combobox.addItem("--- Fetch video first ---")
        self.quality_combobox.setEnabled(False)
        self.custom_audio_label = QLabel("Audio stream:")
        self.custom_audio_label.setObjectName("fieldLabel")
        self.custom_audio_combobox = QComboBox()
        self.custom_audio_combobox.addItem("--- Select video stream first ---")
        self.custom_audio_combobox.setEnabled(False)
        self.custom_audio_combobox.setToolTip(
            "Choose an exact audio stream. Separate audio and video streams are "
            "copied into MKV without re-encoding."
        )
        self.custom_audio_label.hide()
        self.custom_audio_combobox.hide()
        self.ffmpeg_status_label = QLabel()
        self.ffmpeg_status_label.setWordWrap(True)
        self.ffmpeg_status_label.hide()

        self.path_label = QLabel("Download to:")
        self.path_label.setObjectName("fieldLabel")
        self.path_input = QLineEdit()
        self.path_input.setPlaceholderText("Select a download directory")
        self.path_input.setReadOnly(True)
        self.browse_button = QPushButton("Browse...")

        self.queue_list = QListWidget()
        self.queue_list.setMinimumHeight(90)
        self.queue_list.setMaximumHeight(140)
        self.queue_list.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.queue_list.setAccessibleName("Download queue")
        self.queue_empty_label = QLabel(
            "Add a video above, then choose Add to Queue."
        )
        self.queue_empty_label.setObjectName("emptyQueue")
        self.queue_empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.queue_empty_label.setWordWrap(True)
        self.queue_empty_label.setAccessibleName("The download queue is empty")
        self.queue_stack = QStackedWidget()
        self.queue_stack.setMinimumHeight(90)
        self.queue_stack.setMaximumHeight(140)
        self.queue_stack.addWidget(self.queue_empty_label)
        self.queue_stack.addWidget(self.queue_list)
        self.queue_stack.setCurrentWidget(self.queue_empty_label)
        self.queue_summary_label = QLabel("Nothing queued yet")
        self.queue_summary_label.setObjectName("queueSummary")
        self.queue_summary_label.setAccessibleName("Queue summary")
        self.add_to_queue_button = QPushButton("Add to Queue")
        self.start_queue_button = QPushButton("Start Queue")
        self.start_queue_button.setObjectName("primaryButton")
        self.cancel_current_button = QPushButton("Cancel Current")
        self.cancel_current_button.setToolTip(
            "Stop the current transfer; the queue will continue with the next item."
        )
        self.retry_failed_button = QPushButton("Retry All Failed")
        self.retry_selected_button = QPushButton("Retry Selected")
        self.retry_selected_button.setToolTip("Retry only selected failed downloads.")
        self.retry_failed_button.setToolTip("Retry every failed download in the queue.")
        self.open_file_button = QPushButton("Open File")
        self.open_folder_button = QPushButton("Open Folder")
        self.open_file_button.setToolTip("Open the selected completed download.")
        self.open_folder_button.setToolTip(
            "Open the folder containing the selected completed download."
        )
        self.start_queue_button.setEnabled(False)
        self.cancel_current_button.setEnabled(False)
        self.retry_failed_button.setEnabled(False)
        self.retry_selected_button.setEnabled(False)
        self.open_file_button.setEnabled(False)
        self.open_folder_button.setEnabled(False)

        self.add_to_queue_button.setObjectName("queueAddButton")
        self.advanced_options_button = QToolButton()
        self.advanced_options_button.setText("Advanced options")
        self.advanced_options_button.setArrowType(Qt.ArrowType.RightArrow)
        self.advanced_options_button.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        self.advanced_options_button.setCheckable(True)
        self.advanced_options_widget = QWidget()

        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        self.setStatusBar(QStatusBar(self))

    def _apply_styles(self):
        selected_theme = self.theme_combobox.currentData()
        dark = selected_theme == "dark" or (
            selected_theme == "system"
            and QApplication.palette()
            .color(QPalette.ColorRole.Window)
            .lightness()
            < 128
        )
        colors = (
            {
                "page": "#191919",
                "surface": "#242424",
                "muted_surface": "#303030",
                "border": "#494949",
                "border_dark": "#666666",
                "text": "#eeeeee",
                "secondary": "#c7c7c7",
                "muted": "#b0b0b0",
                "accent": "#ac3231",
                "accent_text": "#ef817f",
                "accent_hover": "#c64a48",
                "hover": "#414141",
            }
            if dark
            else {
                "page": "#f1f1f1",
                "surface": "#ffffff",
                "muted_surface": "#f7f7f7",
                "border": "#c9c9c9",
                "border_dark": "#a9a9a9",
                "text": "#303030",
                "secondary": "#505050",
                "muted": "#696969",
                "accent": "#ac3231",
                "accent_text": "#ac3231",
                "accent_hover": "#8c2827",
                "hover": "#ebebeb",
            }
        )
        stylesheet = """
            QMainWindow#mainWindow { background: @page@; color: @text@; }
            QWidget#windowBackground { background: @page@; }
            QWidget#contentPanel { background: @surface@; border: 1px solid @border@; }
            QLabel { color: @secondary@; }
            QLabel#fieldLabel { color: @muted@; font-weight: 600; }
            QLabel#sectionLabel { color: @text@; font-size: 14px; font-weight: 700; }
            QLabel#videoTitle { color: @text@; font-size: 15px; font-weight: 700; }
            QLabel#queueSummary { color: @muted@; font-size: 12px; }
            QLabel#emptyQueue { min-height: 60px; padding: 12px; color: @muted@; background: @muted_surface@; }
            QLineEdit, QComboBox, QListWidget {
                min-height: 20px; padding: 6px 8px; color: @text@;
                background: @surface@; border: 1px solid @border_dark@;
                selection-background-color: @accent@; selection-color: #ffffff;
            }
            QLineEdit:focus, QComboBox:focus, QListWidget:focus { border: 1px solid #f0ad4e; }
            QLineEdit:disabled, QComboBox:disabled { color: @muted@; background: @muted_surface@; }
            QComboBox QAbstractItemView { color: @text@; background: @surface@; selection-background-color: @accent@; }
            QPushButton {
                min-height: 34px; padding: 6px 11px; color: @text@;
                background: @muted_surface@; border: 1px solid @border_dark@; font-weight: 600;
            }
            QPushButton:hover { background: @hover@; }
            QPushButton:focus { border: 1px solid #f0ad4e; }
            QPushButton:disabled { color: @muted@; background: @muted_surface@; border-color: @border@; }
            QPushButton#primaryButton { color: #ffffff; background: @accent@; border-color: @accent@; }
            QPushButton#primaryButton:hover { background: @accent_hover@; border-color: @accent_hover@; }
            QPushButton#primaryButton:disabled { color: @muted@; background: @muted_surface@; border-color: @border@; }
            QCheckBox { color: @secondary@; spacing: 7px; }
            QCheckBox::indicator { width: 15px; height: 15px; border: 1px solid @border_dark@; background: @surface@; }
            QCheckBox::indicator:checked { background: @accent@; border-color: @accent@; }
            QCheckBox::indicator:disabled { background: @muted_surface@; border-color: @border@; }
            QProgressBar { min-height: 16px; color: @text@; background: @muted_surface@; border: 1px solid @border@; text-align: center; }
            QProgressBar::chunk { background: @accent@; }
            QStatusBar { color: @muted@; background: @muted_surface@; border-top: 1px solid @border@; }
            QToolTip { color: @text@; background: @surface@; border: 1px solid @border_dark@; }
            QMenu, QMessageBox, QFileDialog {
                color: @text@; background: @surface@;
            }
            QMenu { border: 1px solid @border@; padding: 4px; }
            QMenu::item { padding: 5px 24px 5px 8px; }
            QMenu::item:selected { color: @text@; background: @hover@; }
            QScrollBar:vertical {
                width: 12px; margin: 0; background: @muted_surface@;
            }
            QScrollBar::handle:vertical {
                min-height: 24px; background: @border_dark@;
            }
            QScrollBar::handle:vertical:hover { background: @muted@; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0; border: 0;
            }
            QGroupBox#sectionCard {
                margin-top: 8px; padding: 14px 12px 12px;
                color: @text@; background: @surface@;
                border: 1px solid @border@; font-weight: 700;
            }
            QGroupBox#sectionCard::title {
                subcontrol-origin: margin; left: 10px; padding: 0 5px;
                color: @accent_text@; background: @surface@;
            }
            QToolButton {
                color: @accent_text@; background: transparent; border: 0;
                padding: 4px 0; font-weight: 700; text-align: left;
            }
            QToolButton:hover { color: @accent_text_hover@; }
            QPushButton#queueAddButton { min-height: 32px; }
        """
        for name, value in colors.items():
            stylesheet = stylesheet.replace(f"@{name}@", value)
        stylesheet = stylesheet.replace(
            "@accent_text_hover@",
            "#ff9a97" if dark else colors["accent_hover"],
        )
        app = QApplication.instance()
        if app.styleSheet() != stylesheet:
            app.setStyleSheet(stylesheet)

    def event(self, event):
        if (
            event.type() == QEvent.Type.ApplicationPaletteChange
            and hasattr(self, "theme_combobox")
            and self.theme_combobox.currentData() == "system"
        ):
            self._apply_styles()
        return super().event(event)

    def _arrange_ui_elements(self):
        source_group = QGroupBox("1. Video source")
        source_group.setObjectName("sectionCard")
        source_layout = QVBoxLayout(source_group)
        source_layout.setContentsMargins(8, 10, 8, 6)
        source_layout.setSpacing(8)

        url_layout = QHBoxLayout()
        url_layout.addWidget(self.url_label)
        url_layout.addWidget(self.url_input, 1)
        url_layout.addWidget(self.paste_url_button)
        url_layout.addWidget(self.fetch_button)
        source_layout.addLayout(url_layout)
        cookie_layout = QHBoxLayout()
        cookie_layout.addWidget(self.cookies_checkbox)
        cookie_layout.addWidget(QLabel("Browser:"))
        cookie_layout.addWidget(self.browser_combobox)
        cookie_layout.addStretch(1)
        cookie_layout.addWidget(self.theme_label)
        cookie_layout.addWidget(self.theme_combobox)
        source_layout.addLayout(cookie_layout)
        self.main_layout.addWidget(source_group)

        settings_group = QGroupBox("2. Download settings")
        settings_group.setObjectName("sectionCard")
        settings_layout = QVBoxLayout(settings_group)
        settings_layout.setContentsMargins(8, 10, 8, 6)
        settings_layout.setSpacing(8)

        title_layout = QHBoxLayout()
        title_layout.addWidget(self.title_label_header)
        title_layout.addWidget(self.video_title_label, 1)
        settings_layout.addLayout(title_layout)

        options_layout = QHBoxLayout()
        format_layout = QVBoxLayout()
        format_layout.addWidget(self.format_label)
        format_layout.addWidget(self.format_combobox)
        options_layout.addLayout(format_layout)
        quality_layout = QVBoxLayout()
        quality_layout.addWidget(self.quality_label)
        quality_layout.addWidget(self.quality_combobox)
        options_layout.addLayout(quality_layout)
        settings_layout.addLayout(options_layout)

        self.custom_audio_label.setVisible(False)
        self.custom_audio_combobox.setVisible(False)
        settings_layout.addWidget(self.custom_audio_label)
        settings_layout.addWidget(self.custom_audio_combobox)

        path_layout = QHBoxLayout()
        path_layout.addWidget(self.path_label)
        path_layout.addWidget(self.path_input, 1)
        path_layout.addWidget(self.browse_button)
        settings_layout.addLayout(path_layout)
        settings_layout.addWidget(self.ffmpeg_status_label)
        self.main_layout.addWidget(settings_group)

        advanced_layout = QVBoxLayout(self.advanced_options_widget)
        advanced_layout.setContentsMargins(8, 8, 8, 8)
        advanced_layout.setSpacing(8)
        filename_layout = QHBoxLayout()
        filename_layout.addWidget(self.filename_template_label)
        filename_layout.addWidget(self.filename_template_input, 1)
        advanced_layout.addLayout(filename_layout)
        subtitle_layout = QHBoxLayout()
        subtitle_layout.addWidget(self.subtitles_checkbox)
        subtitle_layout.addWidget(QLabel("Language:"))
        subtitle_layout.addWidget(self.subtitle_language_combobox, 1)
        advanced_layout.addLayout(subtitle_layout)
        media_extras_layout = QHBoxLayout()
        media_extras_layout.addWidget(self.thumbnail_checkbox)
        media_extras_layout.addWidget(self.metadata_checkbox)
        media_extras_layout.addStretch(1)
        advanced_layout.addLayout(media_extras_layout)
        self.advanced_options_widget.setVisible(False)
        self.main_layout.addWidget(self.advanced_options_button)
        self.main_layout.addWidget(self.advanced_options_widget)
        self.main_layout.addWidget(
            self.add_to_queue_button,
            alignment=Qt.AlignmentFlag.AlignRight,
        )

        queue_group = QGroupBox("3. Download queue")
        queue_group.setObjectName("sectionCard")
        queue_layout = QVBoxLayout(queue_group)
        queue_layout.setContentsMargins(8, 10, 8, 6)
        queue_layout.setSpacing(8)
        queue_layout.addWidget(self.queue_summary_label)
        queue_layout.addWidget(self.queue_stack, 1)

        queue_controls = QHBoxLayout()
        queue_controls.addWidget(self.start_queue_button)
        queue_controls.addWidget(self.cancel_current_button)
        queue_controls.addStretch(1)
        queue_layout.addLayout(queue_controls)

        item_actions = QHBoxLayout()
        item_actions.addWidget(self.retry_selected_button)
        item_actions.addWidget(self.retry_failed_button)
        item_actions.addStretch(1)
        item_actions.addWidget(self.open_file_button)
        item_actions.addWidget(self.open_folder_button)
        queue_layout.addLayout(item_actions)
        queue_layout.addWidget(self.progress_bar)
        self.main_layout.addWidget(queue_group, 1)

    def _connect_signals(self):
        self.advanced_options_button.toggled.connect(
            self._toggle_advanced_options
        )
        self.theme_combobox.currentIndexChanged.connect(self._on_theme_changed)
        self.fetch_button.clicked.connect(self.on_fetch_info_clicked)
        self.paste_url_button.clicked.connect(self.on_paste_url_clicked)
        self.browse_button.clicked.connect(self.on_browse_clicked)
        self.format_combobox.currentIndexChanged.connect(self.on_format_changed)
        self.quality_combobox.currentIndexChanged.connect(
            self._update_custom_audio_options
        )
        self.quality_combobox.currentIndexChanged.connect(self._update_ffmpeg_status)
        self.quality_combobox.currentIndexChanged.connect(self._update_thumbnail_option)
        self.quality_combobox.currentIndexChanged.connect(self._update_metadata_option)
        self.custom_audio_combobox.currentIndexChanged.connect(
            self._on_custom_audio_changed
        )
        self.thumbnail_checkbox.toggled.connect(self._update_ffmpeg_status)
        self.metadata_checkbox.toggled.connect(self._update_ffmpeg_status)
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
        self.open_file_button.clicked.connect(self.on_open_file_clicked)
        self.open_folder_button.clicked.connect(self.on_open_folder_clicked)
        self.queue_list.itemSelectionChanged.connect(self._update_queue_controls)
        self.url_input.textChanged.connect(self.on_url_changed)
        self.cookies_checkbox.toggled.connect(self.on_cookie_settings_changed)
        self.browser_combobox.currentIndexChanged.connect(self.on_cookie_settings_changed)
        self.url_input.returnPressed.connect(self.fetch_button.click)

    def _toggle_advanced_options(self, expanded):
        self.advanced_options_widget.setVisible(expanded)
        self.advanced_options_button.setArrowType(
            Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow
        )

    def _on_theme_changed(self, *_):
        theme = self.theme_combobox.currentData()
        if theme not in {"system", "light", "dark"}:
            return
        self.settings.setValue("theme", theme)
        self._apply_styles()

    def _on_custom_audio_changed(self, *_):
        audio_option = self.custom_audio_combobox.currentData()
        if isinstance(audio_option, dict):
            self.custom_audio_combobox.setToolTip(audio_option["label"])
        self._update_thumbnail_option()
        self._update_metadata_option()
        self._update_ffmpeg_status()
        self._update_queue_controls()

    def _load_settings(self):
        self.path_input.setText(self.settings.value("download_path", "", type=str))
        theme = self.settings.value("theme", "system", type=str)
        theme_index = self.theme_combobox.findData(theme)
        self.theme_combobox.setCurrentIndex(
            theme_index if theme_index >= 0 else self.theme_combobox.findData("system")
        )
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
            "embed_thumbnail": job.get(
                "embed_thumbnail",
                job.get("download_thumbnail", False),
            ),
            "embed_metadata": job.get("embed_metadata", False),
            "filepath": job.get("filepath", ""),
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
            embed_thumbnail = saved_job.get(
                "embed_thumbnail",
                saved_job.get("download_thumbnail", False),
            )
            embed_metadata = saved_job.get("embed_metadata", False)
            filepath = saved_job.get("filepath", "")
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
                or not isinstance(embed_thumbnail, bool)
                or not isinstance(embed_metadata, bool)
                or not isinstance(filepath, str)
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
                "embed_thumbnail": embed_thumbnail,
                "embed_metadata": embed_metadata,
                "filepath": filepath,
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
        if (
            isinstance(option, dict)
            and format_mode
            and format_mode != "custom"
        ):
            self.settings.setValue(
                f"quality/{format_mode}",
                self._quality_key(option),
            )

    def _restore_quality_preference(self, format_mode):
        if format_mode == "custom":
            return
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

    def on_paste_url_clicked(self):
        clipboard_text = QApplication.clipboard().text().strip()
        if not clipboard_text:
            QMessageBox.information(
                self,
                "Clipboard Empty",
                "There is no text URL in the clipboard to paste.",
            )
            return
        self.url_input.setText(clipboard_text)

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
        selected_option = self._selected_download_option()
        return (
            self.last_fetched_video_info is not None
            and self.info_fetch_thread is None
            and self.download_worker_thread is None
            and not self.queue_running
            and self.current_url == self.url_input.text().strip()
            and self.current_cookie_browser == self._selected_cookie_browser()
            and bool(self.path_input.text())
            and self.quality_combobox.isEnabled()
            and selected_option is not None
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
        self._update_custom_audio_options()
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
        self.quality_label.setText(
            "Audio quality:"
            if is_audio
            else "Video stream:"
            if format_mode == "custom"
            else "Video quality:"
        )
        is_custom = format_mode == "custom"
        self.custom_audio_label.setVisible(is_custom)
        self.custom_audio_combobox.setVisible(is_custom)

        if not self.last_fetched_video_info:
            self.quality_combobox.addItem("--- Fetch video first ---")
            self.quality_combobox.setEnabled(False)
            self._update_custom_audio_options()
            self._set_subtitle_languages([])
            self._update_queue_controls()
            return

        if is_custom:
            options = self.last_fetched_video_info.get("custom_video_options", [])
        elif is_audio:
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
        self._update_custom_audio_options()
        self._update_ffmpeg_status()
        self._update_queue_controls()

    def _selected_download_option(self):
        selected_option = self.quality_combobox.currentData()
        if not isinstance(selected_option, dict):
            return None
        if self.format_combobox.currentData() != "custom":
            return selected_option

        if selected_option.get("has_audio"):
            return {
                **selected_option,
                "source_extensions": [selected_option["extension"]],
                "merge_output_format": None,
            }

        audio_option = self.custom_audio_combobox.currentData()
        if not isinstance(audio_option, dict):
            return None

        estimated_size = selected_option.get("estimated_size")
        audio_size = audio_option.get("estimated_size")
        if estimated_size is not None and audio_size is not None:
            estimated_size += audio_size
        else:
            estimated_size = None

        return {
            "label": (
                f"{selected_option['label']} + {audio_option['label']} "
                "→ MKV (streams copied)"
            ),
            "format": f"{selected_option['format']}+{audio_option['format']}",
            "extension": "mkv",
            "merge_output_format": "mkv",
            "source_extensions": [
                selected_option["extension"],
                audio_option["extension"],
            ],
            "estimated_size": estimated_size,
        }

    def _update_custom_audio_options(self, *_):
        is_custom = self.format_combobox.currentData() == "custom"
        self.custom_audio_label.setVisible(is_custom)
        self.custom_audio_combobox.setVisible(is_custom)
        self.custom_audio_combobox.blockSignals(True)
        self.custom_audio_combobox.clear()

        video_option = self.quality_combobox.currentData()
        video_tooltip = ""
        if is_custom and isinstance(video_option, dict):
            video_tooltip = video_option.get("label", "")
        self.quality_combobox.setToolTip(video_tooltip)
        if not is_custom:
            self.custom_audio_combobox.addItem("--- Not used ---")
            self.custom_audio_combobox.setEnabled(False)
            self.custom_audio_combobox.setToolTip("")
        elif not isinstance(video_option, dict):
            self.custom_audio_combobox.addItem("--- Select video stream first ---")
            self.custom_audio_combobox.setEnabled(False)
            self.custom_audio_combobox.setToolTip("")
        elif video_option.get("has_audio"):
            self.custom_audio_combobox.addItem("Audio included in video stream")
            self.custom_audio_combobox.setEnabled(False)
            self.custom_audio_combobox.setToolTip(video_option["label"])
        else:
            audio_options = (
                self.last_fetched_video_info.get("custom_audio_options", [])
                if self.last_fetched_video_info
                else []
            )
            if audio_options:
                for option in audio_options:
                    self.custom_audio_combobox.addItem(option["label"], option)
                self.custom_audio_combobox.setCurrentIndex(0)
                self.custom_audio_combobox.setEnabled(
                    self.quality_combobox.isEnabled() and not self.queue_running
                )
                self.custom_audio_combobox.setToolTip(
                    self.custom_audio_combobox.currentData()["label"]
                )
            else:
                self.custom_audio_combobox.addItem("--- No separate audio streams ---")
                self.custom_audio_combobox.setEnabled(False)
                self.custom_audio_combobox.setToolTip("")

        self.custom_audio_combobox.blockSignals(False)

    def _update_ffmpeg_status(self, *_):
        option = self._selected_download_option()
        format_mode = self.format_combobox.currentData()
        output_format = "MP3" if format_mode == "mp3" else "VIDEO"
        requirement = (
            ffmpeg_requirement(
                output_format,
                option,
                self.thumbnail_checkbox.isChecked(),
                self.metadata_checkbox.isChecked(),
            )
            if isinstance(option, dict)
            else None
        )
        if requirement and not ffmpeg_available():
            self.ffmpeg_status_label.setText(ffmpeg_missing_message(requirement))
            self.ffmpeg_status_label.show()
        else:
            self.ffmpeg_status_label.clear()
            self.ffmpeg_status_label.hide()

    def _update_thumbnail_option(self, *_):
        option = self._selected_download_option()
        format_mode = self.format_combobox.currentData()
        output_format = "MP3" if format_mode == "mp3" else "VIDEO"
        supported = (
            isinstance(option, dict)
            and thumbnail_embedding_supported(output_format, option)
        )
        if not supported and self.thumbnail_checkbox.isChecked():
            self.thumbnail_checkbox.setChecked(False)
        self.thumbnail_checkbox.setEnabled(supported)
        if supported:
            self.thumbnail_checkbox.setToolTip(
                "Adds the thumbnail as embedded artwork; no separate image is kept. "
                "Requires FFmpeg."
            )
        elif isinstance(option, dict):
            self.thumbnail_checkbox.setToolTip(
                "Thumbnail embedding is not supported for this output format."
            )
        else:
            self.thumbnail_checkbox.setToolTip(
                "Fetch a video and select a compatible output format first."
            )

    def _update_metadata_option(self, *_):
        supported = self._selected_download_option() is not None
        if not supported and self.metadata_checkbox.isChecked():
            self.metadata_checkbox.setChecked(False)
        self.metadata_checkbox.setEnabled(supported)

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
        selected_option = self._selected_download_option()
        if not self._can_download() or selected_option is None:
            QMessageBox.warning(
                self,
                "Queue Error",
                "Fetch a video, choose a valid stream selection, and choose a folder first.",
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
            "quality": selected_option["label"],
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
            "embed_thumbnail": self.thumbnail_checkbox.isChecked(),
            "embed_metadata": self.metadata_checkbox.isChecked(),
            "filepath": "",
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
            embed_thumbnail=job["embed_thumbnail"],
            embed_metadata=job["embed_metadata"],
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

    def on_open_file_clicked(self):
        job = self._selected_completed_job()
        if job:
            self._open_local_path(job["filepath"])

    def on_open_folder_clicked(self):
        job = self._selected_completed_job()
        if job:
            self._open_local_path(
                os.path.dirname(os.path.abspath(job["filepath"]))
            )

    def _selected_completed_job(self):
        selected_items = self.queue_list.selectedItems()
        if len(selected_items) != 1:
            return None
        return next(
            (
                job
                for job in self.download_queue
                if job["status"] == "Completed"
                and job["item"] in selected_items
                and job.get("filepath")
            ),
            None,
        )

    def _open_local_path(self, path):
        if not os.path.exists(path):
            QMessageBox.warning(
                self,
                "File Not Found",
                f"The requested path does not exist:\n{path}",
            )
            return
        if not QDesktopServices.openUrl(
            QUrl.fromLocalFile(os.path.abspath(path))
        ):
            QMessageBox.warning(
                self,
                "Could Not Open",
                f"No application could open this path:\n{path}",
            )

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
        elif job["status"] == "Failed" and job["error"]:
            error_summary = " ".join(job["error"].split())
            if len(error_summary) > 90:
                error_summary = error_summary[:87].rstrip() + "..."
            details.append(error_summary)
        job["item"].setText(
            f"{job['filename']} | {job['quality']} | {' - '.join(details)}"
        )
        tooltip = job["quality"]
        if job["error"]:
            tooltip += f"\n\n{job['error']}"
        job["item"].setToolTip(tooltip)
        if persist:
            self._persist_queue()

    def _update_queue_controls(self):
        self._update_queue_presentation()
        self.add_to_queue_button.setEnabled(
            not self.queue_running and self._can_download()
        )
        has_queued = any(job["status"] == "Queued" for job in self.download_queue)
        has_failed = any(job["status"] == "Failed" for job in self.download_queue)
        has_selected_failed = any(
            job["status"] == "Failed" and job["item"] in self.queue_list.selectedItems()
            for job in self.download_queue
        )
        selected_completed = self._selected_completed_job() is not None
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
        self.open_file_button.setEnabled(not self.queue_running and selected_completed)
        self.open_folder_button.setEnabled(not self.queue_running and selected_completed)

    def _update_queue_presentation(self):
        if not self.download_queue:
            self.queue_stack.setCurrentWidget(self.queue_empty_label)
            self.queue_summary_label.setText("Nothing queued yet")
            return

        self.queue_stack.setCurrentWidget(self.queue_list)
        queued = sum(job["status"] == "Queued" for job in self.download_queue)
        failed = sum(job["status"] == "Failed" for job in self.download_queue)
        count = len(self.download_queue)
        noun = "download" if count == 1 else "downloads"
        self.queue_summary_label.setText(
            f"{count} {noun} · {queued} waiting · {failed} failed"
        )

    def on_download_progress(self, percentage, speed, eta):
        if self.current_queue_item and self.current_queue_item["status"] in (
            "Merging",
            "Converting",
            "Finalizing",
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
            elif "embedding media metadata" in lower_message:
                self.current_queue_item["status"] = "Finalizing"
                self.progress_bar.setRange(0, 0)
                self.progress_bar.setFormat("Embedding metadata...")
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
            self.current_queue_item["filepath"] = filepath
            self.current_queue_item["progress"] = 100
            self.current_queue_item["speed"] = ""
            self.current_queue_item["eta"] = ""
            self._update_queue_item(self.current_queue_item)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setFormat("%p%")
        self.progress_bar.setValue(100)
        self.statusBar().showMessage(f"Saved '{original_title}' to {filepath}")
        self._update_queue_controls()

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
