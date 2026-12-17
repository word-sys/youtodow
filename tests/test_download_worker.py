import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from ytdownloader.core.download_worker import DownloadWorkerThread


class DownloadWorkerTests(unittest.TestCase):
    def test_missing_ffmpeg_fails_before_download_with_install_guidance(self):
        worker = DownloadWorkerThread(
            "https://example.test/video",
            {"format": "audio-format", "extension": "m4a"},
            "/tmp",
            "MP3",
            "example",
        )
        errors = []
        worker.error_occurred.connect(errors.append)

        with patch(
            "ytdownloader.core.download_worker.ffmpeg_available",
            return_value=False,
        ), patch(
            "ytdownloader.core.download_worker.yt_dlp.YoutubeDL"
        ) as youtube_dl:
            worker.run()

        self.assertEqual(len(errors), 1)
        self.assertIn("required for MP3 conversion", errors[0])
        self.assertIn("`ffmpeg` executable is on your PATH", errors[0])
        youtube_dl.assert_not_called()

    def test_postprocessor_status_distinguishes_merge_and_conversion(self):
        cases = (
            (
                "VIDEO",
                {
                    "format": "video+bestaudio",
                    "extension": "mkv",
                    "merge_output_format": "mkv",
                },
                "FFmpegMerger",
                "Merging video and audio with FFmpeg...",
            ),
            (
                "MP3",
                {"format": "audio-format", "extension": "m4a"},
                "FFmpegExtractAudio",
                "Converting audio to MP3 with FFmpeg...",
            ),
        )

        for output_format, option, postprocessor, expected_status in cases:
            with self.subTest(output_format=output_format):
                downloader = MagicMock()
                downloader.__enter__.return_value = downloader
                statuses = []
                with tempfile.TemporaryDirectory() as output_directory:
                    worker = DownloadWorkerThread(
                        "https://example.test/video",
                        option,
                        output_directory,
                        output_format,
                        "example",
                    )
                    worker.status_updated.connect(statuses.append)

                    with patch(
                        "ytdownloader.core.download_worker.ffmpeg_available",
                        return_value=True,
                    ), patch(
                        "ytdownloader.core.download_worker.yt_dlp.YoutubeDL",
                        return_value=downloader,
                    ) as youtube_dl:
                        def run_postprocessor(urls):
                            hook = youtube_dl.call_args.args[0][
                                "postprocessor_hooks"
                            ][0]
                            hook(
                                {
                                    "status": "started",
                                    "postprocessor": postprocessor,
                                }
                            )
                            hook(
                                {
                                    "status": "finished",
                                    "postprocessor": postprocessor,
                                }
                            )

                        downloader.download.side_effect = run_postprocessor
                        worker.run()

                self.assertIn(expected_status, statuses)

    def test_video_output_uses_selected_container_and_merge_format(self):
        option = {
            "format": "video+bestaudio[ext=webm]",
            "extension": "webm",
            "merge_output_format": "webm",
        }
        downloader = MagicMock()
        downloader.__enter__.return_value = downloader

        with tempfile.TemporaryDirectory() as output_directory:
            worker = DownloadWorkerThread(
                "https://example.test/video",
                option,
                output_directory,
                "VIDEO",
                "example",
            )
            completed = []
            worker.download_finished.connect(
                lambda path, title: completed.append((path, title))
            )

            with patch(
                "ytdownloader.core.download_worker.yt_dlp.YoutubeDL",
                return_value=downloader,
            ) as youtube_dl:
                worker.run()

            options = youtube_dl.call_args.args[0]
            self.assertEqual(options["format"], option["format"])
            self.assertFalse(options["overwrites"])
            self.assertNotIn("cookiesfrombrowser", options)
            self.assertEqual(options["merge_output_format"], "webm")
            self.assertEqual(
                completed,
                [(os.path.join(output_directory, "example.webm"), "example")],
            )

    def test_original_audio_keeps_source_extension_without_postprocessing(self):
        option = {
            "format": "audio-format",
            "extension": "m4a",
        }
        downloader = MagicMock()
        downloader.__enter__.return_value = downloader

        with tempfile.TemporaryDirectory() as output_directory:
            worker = DownloadWorkerThread(
                "https://example.test/video",
                option,
                output_directory,
                "AUDIO",
                "example",
                cookies_browser="firefox",
            )
            completed = []
            worker.download_finished.connect(
                lambda path, title: completed.append((path, title))
            )

            with patch(
                "ytdownloader.core.download_worker.yt_dlp.YoutubeDL",
                return_value=downloader,
            ) as youtube_dl:
                worker.run()

            options = youtube_dl.call_args.args[0]
            self.assertEqual(options["format"], "audio-format")
            self.assertEqual(options["cookiesfrombrowser"], ("firefox",))
            self.assertNotIn("postprocessors", options)
            self.assertNotIn("merge_output_format", options)
            self.assertEqual(
                completed,
                [(os.path.join(output_directory, "example.m4a"), "example")],
            )

    def test_cancel_stops_download_and_reports_progress_metrics(self):
        option = {"format": "audio-format", "extension": "m4a"}
        downloader = MagicMock()
        downloader.__enter__.return_value = downloader

        with tempfile.TemporaryDirectory() as output_directory:
            worker = DownloadWorkerThread(
                "https://example.test/video",
                option,
                output_directory,
                "AUDIO",
                "example",
            )
            progress = []
            cancelled = []
            errors = []
            worker.progress_updated.connect(
                lambda percentage, speed, eta: progress.append((percentage, speed, eta))
            )
            worker.download_cancelled.connect(lambda: cancelled.append(True))
            worker.error_occurred.connect(errors.append)

            def cancel_from_progress(urls):
                progress_hook = youtube_dl.call_args.args[0]["progress_hooks"][0]
                progress_hook(
                    {
                        "status": "downloading",
                        "downloaded_bytes": 50,
                        "total_bytes": 100,
                        "speed": 1024,
                        "eta": 5,
                    }
                )
                worker.stop()
                progress_hook({"status": "downloading"})

            downloader.download.side_effect = cancel_from_progress
            with patch(
                "ytdownloader.core.download_worker.yt_dlp.YoutubeDL",
                return_value=downloader,
            ) as youtube_dl:
                worker.run()

            self.assertEqual(progress, [(47, "1.0 KiB/s", "00:05")])
            self.assertEqual(cancelled, [True])
            self.assertEqual(errors, [])

    def test_cancel_before_worker_starts_is_reported(self):
        worker = DownloadWorkerThread(
            "https://example.test/video",
            {"format": "audio-format", "extension": "m4a"},
            "/tmp",
            "AUDIO",
            "example",
        )
        cancelled = []
        worker.download_cancelled.connect(lambda: cancelled.append(True))

        worker.stop()
        worker.run()

        self.assertEqual(cancelled, [True])


if __name__ == "__main__":
    unittest.main()
