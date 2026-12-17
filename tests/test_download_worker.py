import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from ytdownloader.core.download_worker import DownloadWorkerThread


class DownloadWorkerTests(unittest.TestCase):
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
            self.assertEqual(options["merge_output_format"], "webm")
            self.assertEqual(
                completed,
                [(os.path.join(output_directory, "example.webm"), "example")],
            )


if __name__ == "__main__":
    unittest.main()
