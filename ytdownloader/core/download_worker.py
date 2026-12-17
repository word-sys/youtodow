import os

import yt_dlp
from PyQt6.QtCore import QThread, pyqtSignal


class InfoFetcherThread(QThread):
    info_ready = pyqtSignal(dict)
    error_occurred = pyqtSignal(str)

    def __init__(self, url, parent=None):
        super().__init__(parent)
        self.url = url
        self._is_running = True

    def run(self):
        if not self._is_running:
            return

        from .youtube_handler import get_video_info

        video_data = get_video_info(self.url)
        if not self._is_running:
            return
        if video_data.get("success"):
            self.info_ready.emit(video_data)
        else:
            self.error_occurred.emit(video_data.get("error", "Unknown error fetching info."))

    def stop(self):
        self._is_running = False


class DownloadWorkerThread(QThread):
    progress_updated = pyqtSignal(int)
    status_updated = pyqtSignal(str)
    download_finished = pyqtSignal(str, str)
    error_occurred = pyqtSignal(str)

    def __init__(
        self,
        url,
        format_option,
        download_path,
        output_format,
        filename_base,
        parent=None,
    ):
        super().__init__(parent)
        self.url = url
        self.format_option = format_option
        self.download_path = download_path
        self.output_format = output_format.upper()
        self.filename_base = filename_base
        self._is_running = True

    def run(self):
        if not self._is_running:
            return

        output_template = os.path.join(
            self.download_path,
            f"{self.filename_base}.%(ext)s",
        )
        final_extension = (
            "mp3"
            if self.output_format == "MP3"
            else self.format_option["extension"]
        )
        final_filepath = os.path.join(
            self.download_path,
            f"{self.filename_base}.{final_extension}",
        )

        def progress_hook(progress):
            if not self._is_running:
                raise InterruptedError("Download cancelled by user.")

            if progress.get("status") == "downloading":
                total = progress.get("total_bytes") or progress.get("total_bytes_estimate")
                if total:
                    downloaded = progress.get("downloaded_bytes", 0)
                    self.progress_updated.emit(min(95, int(downloaded * 95 / total)))
            elif progress.get("status") == "finished":
                self.status_updated.emit("Download finished; processing output...")
                self.progress_updated.emit(95)

        options = {
            "format": self.format_option["format"],
            "outtmpl": output_template,
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "progress_hooks": [progress_hook],
        }
        if self.output_format == "MP3":
            options["postprocessors"] = [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "0",
                }
            ]
        elif self.format_option.get("merge_output_format"):
            options["merge_output_format"] = self.format_option["merge_output_format"]

        try:
            os.makedirs(self.download_path, exist_ok=True)
            self.status_updated.emit(f"Downloading {self.filename_base}...")
            with yt_dlp.YoutubeDL(options) as downloader:
                downloader.download([self.url])
            if not self._is_running:
                self.status_updated.emit("Download cancelled.")
                return

            self.progress_updated.emit(100)
            self.download_finished.emit(final_filepath, self.filename_base)
        except InterruptedError:
            self.status_updated.emit("Download cancelled.")
        except Exception as error:
            self.error_occurred.emit(f"Download failed: {error}")

    def stop(self):
        self.status_updated.emit("Cancelling download...")
        self._is_running = False
