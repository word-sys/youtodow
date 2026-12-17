import os
import re
import shutil

import yt_dlp
from PyQt6.QtCore import QThread, pyqtSignal


def thumbnail_embedding_supported(output_format, format_option):
    extension = (
        "mp3"
        if output_format.upper() == "MP3"
        else format_option.get("extension", "").lower()
    )
    return extension in {"mp3", "mkv", "mp4", "m4a", "m4v", "mov"}


def ffmpeg_requirement(
    output_format,
    format_option,
    embed_thumbnail=False,
    embed_metadata=False,
):
    requirements = []
    if output_format.upper() == "MP3":
        requirements.append("MP3 conversion")
    elif format_option.get("merge_output_format"):
        requirements.append("merging separate video and audio streams")
    if embed_thumbnail:
        requirements.append("embedding the thumbnail")
    if embed_metadata:
        requirements.append("embedding metadata")
    return " and ".join(requirements) or None


def ffmpeg_available():
    return shutil.which("ffmpeg") is not None


def ffmpeg_missing_message(requirement):
    return (
        f"FFmpeg is required for {requirement}. Install FFmpeg, ensure the "
        "`ffmpeg` executable is on your PATH, then retry."
    )


def _format_speed(speed):
    if not speed:
        return ""
    value = float(speed)
    for unit in ("B/s", "KiB/s", "MiB/s", "GiB/s"):
        if value < 1024 or unit == "GiB/s":
            return f"{value:.1f} {unit}"
        value /= 1024
    return ""


def _format_eta(seconds):
    if seconds is None:
        return ""
    seconds = max(0, int(seconds))
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    if hours:
        return f"{hours:d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


class InfoFetcherThread(QThread):
    info_ready = pyqtSignal(dict)
    error_occurred = pyqtSignal(str)

    def __init__(self, url, cookies_browser=None, parent=None):
        super().__init__(parent)
        self.url = url
        self.cookies_browser = cookies_browser
        self._is_running = True

    def run(self):
        if not self._is_running:
            return

        from .youtube_handler import get_video_info

        video_data = get_video_info(self.url, self.cookies_browser)
        if not self._is_running:
            return
        if video_data.get("success"):
            self.info_ready.emit(video_data)
        else:
            self.error_occurred.emit(video_data.get("error", "Unknown error fetching info."))

    def stop(self):
        self._is_running = False


class DownloadWorkerThread(QThread):
    progress_updated = pyqtSignal(int, str, str)
    status_updated = pyqtSignal(str)
    download_finished = pyqtSignal(str, str)
    error_occurred = pyqtSignal(str)
    download_cancelled = pyqtSignal()

    def __init__(
        self,
        url,
        format_option,
        download_path,
        output_format,
        filename_base,
        cookies_browser=None,
        overwrite=False,
        download_subtitles=False,
        subtitle_language=None,
        embed_thumbnail=False,
        parent=None,
        embed_metadata=False,
    ):
        super().__init__(parent)
        self.url = url
        self.format_option = format_option
        self.download_path = download_path
        self.output_format = output_format.upper()
        self.filename_base = filename_base
        self.cookies_browser = cookies_browser
        self.overwrite = overwrite
        self.download_subtitles = download_subtitles
        self.subtitle_language = subtitle_language
        self.embed_thumbnail = embed_thumbnail
        self.embed_metadata = embed_metadata
        self._is_running = True
        self._cancel_observed = False

    def run(self):
        if not self._is_running:
            self.status_updated.emit("Download cancelled.")
            self.download_cancelled.emit()
            return

        if self.embed_thumbnail and not thumbnail_embedding_supported(
            self.output_format,
            self.format_option,
        ):
            self.error_occurred.emit(
                "Thumbnail embedding is not supported for the selected output format."
            )
            return

        requirement = ffmpeg_requirement(
            self.output_format,
            self.format_option,
            self.embed_thumbnail,
            self.embed_metadata,
        )
        if requirement and not ffmpeg_available():
            self.error_occurred.emit(ffmpeg_missing_message(requirement))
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
        temporary_paths = set()

        def cleanup_partial_files():
            download_directory = os.path.abspath(self.download_path)
            output_prefix = f"{self.filename_base}."
            failures = []
            for temporary_path in temporary_paths:
                temporary_path = os.path.abspath(temporary_path)
                if os.path.dirname(temporary_path) != download_directory:
                    continue
                basename = os.path.basename(temporary_path)
                if not basename.startswith(output_prefix) or not (
                    basename.endswith(".part")
                    or re.search(r"\.part-Frag\d+$", basename)
                ):
                    continue
                for path in (temporary_path, f"{temporary_path}.ytdl"):
                    try:
                        os.remove(path)
                    except FileNotFoundError:
                        continue
                    except OSError as error:
                        failures.append(f"{path}: {error}")
            return failures

        def emit_cancelled():
            failures = cleanup_partial_files()
            self.status_updated.emit("Download cancelled.")
            self.download_cancelled.emit()
            if failures:
                self.status_updated.emit(
                    "Download cancelled, but partial-file cleanup failed: "
                    + "; ".join(failures)
                )

        def emit_failed(message):
            failures = cleanup_partial_files()
            if failures:
                message += "\nCould not remove partial files: " + "; ".join(failures)
            self.error_occurred.emit(message)

        def progress_hook(progress):
            temporary_path = progress.get("tmpfilename")
            if isinstance(temporary_path, str):
                temporary_paths.add(temporary_path)

            if not self._is_running:
                self._cancel_observed = True
                raise InterruptedError("Download cancelled by user.")

            if progress.get("status") == "downloading":
                total = progress.get("total_bytes") or progress.get("total_bytes_estimate")
                if total:
                    downloaded = progress.get("downloaded_bytes", 0)
                    percentage = min(95, int(downloaded * 95 / total))
                else:
                    percentage = 0
                self.progress_updated.emit(
                    percentage,
                    _format_speed(progress.get("speed")),
                    _format_eta(progress.get("eta")),
                )
            elif progress.get("status") == "finished":
                self.progress_updated.emit(95, "", "")

        def postprocessor_hook(processor):
            name = processor.get("postprocessor", "").lower()
            status = processor.get("status")
            if status == "started":
                if "merger" in name:
                    self.status_updated.emit("Merging video and audio with FFmpeg...")
                elif "extractaudio" in name:
                    self.status_updated.emit("Converting audio to MP3 with FFmpeg...")
                elif "ffmpegmetadata" in name:
                    self.status_updated.emit("Embedding media metadata with FFmpeg...")
                else:
                    return
                self.progress_updated.emit(96, "", "")
            elif status == "finished" and (
                "merger" in name
                or "extractaudio" in name
                or "ffmpegmetadata" in name
            ):
                self.status_updated.emit(
                    "Post-processing complete; finalizing output..."
                )
                self.progress_updated.emit(99, "", "")

        options = {
            "format": self.format_option["format"],
            "outtmpl": output_template,
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "overwrites": self.overwrite,
            "progress_hooks": [progress_hook],
            "postprocessor_hooks": [postprocessor_hook],
        }
        if self.cookies_browser:
            options["cookiesfrombrowser"] = (self.cookies_browser,)
        if self.download_subtitles and self.subtitle_language:
            options["writesubtitles"] = True
            options["writeautomaticsub"] = True
            options["subtitleslangs"] = [self.subtitle_language]
            options["subtitlesformat"] = "vtt/best"
        postprocessors = []
        if self.output_format == "MP3":
            postprocessors.append(
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "0",
                }
            )
        if self.embed_metadata:
            postprocessors.append({"key": "FFmpegMetadata"})
        if self.embed_thumbnail:
            options["writethumbnail"] = True
            postprocessors.append({"key": "EmbedThumbnail"})
        if postprocessors:
            options["postprocessors"] = postprocessors
        if self.output_format != "MP3" and self.format_option.get("merge_output_format"):
            options["merge_output_format"] = self.format_option["merge_output_format"]

        try:
            os.makedirs(self.download_path, exist_ok=True)
            self.status_updated.emit(f"Downloading {self.filename_base}...")
            with yt_dlp.YoutubeDL(options) as downloader:
                return_code = downloader.download([self.url])
            if return_code != 0:
                raise RuntimeError(f"yt-dlp reported download failure (code {return_code}).")
            if self._cancel_observed:
                emit_cancelled()
                return

            self.progress_updated.emit(100, "", "")
            self.download_finished.emit(final_filepath, self.filename_base)
        except InterruptedError:
            emit_cancelled()
        except Exception as error:
            if self._cancel_observed:
                emit_cancelled()
            else:
                emit_failed(f"Download failed: {error}")

    def stop(self):
        self.status_updated.emit("Cancelling download...")
        self._is_running = False
