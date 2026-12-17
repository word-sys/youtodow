import unittest
from unittest.mock import MagicMock, patch

from ytdownloader.core.youtube_handler import (
    _format_error,
    _get_custom_stream_options,
    _get_stream_options,
    get_video_info,
)


class StreamOptionTests(unittest.TestCase):
    def test_best_mode_offers_highest_resolution_and_keeps_source_codec(self):
        info = {
            "duration": 120,
            "formats": [
                {
                    "format_id": "mp4-1080",
                    "ext": "mp4",
                    "height": 1080,
                    "fps": 30,
                    "vcodec": "avc1.64002a",
                    "acodec": "none",
                    "filesize": 400 * 1024**2,
                },
                {
                    "format_id": "webm-2160",
                    "ext": "webm",
                    "height": 2160,
                    "fps": 60,
                    "vcodec": "vp09.00.51.08",
                    "acodec": "none",
                    "filesize": 1200 * 1024**2,
                },
                {
                    "format_id": "m4a-audio",
                    "ext": "m4a",
                    "vcodec": "none",
                    "acodec": "mp4a.40.2",
                    "abr": 128,
                    "filesize": 20 * 1024**2,
                },
                {
                    "format_id": "webm-audio",
                    "ext": "webm",
                    "vcodec": "none",
                    "acodec": "opus",
                    "abr": 160,
                    "filesize": 30 * 1024**2,
                },
            ],
        }

        best_options, mp4_options, _ = _get_stream_options(info)

        self.assertIn("2160p (60 fps)", best_options[0]["label"])
        self.assertIn("VP9 / WEBM", best_options[0]["label"])
        self.assertIn("~1.2 GiB", best_options[0]["label"])
        self.assertEqual(best_options[0]["format"], "webm-2160+bestaudio[ext=webm]")
        self.assertEqual(best_options[0]["extension"], "webm")
        self.assertEqual(best_options[0]["merge_output_format"], "webm")
        self.assertEqual(best_options[0]["estimated_size"], 1230 * 1024**2)
        self.assertEqual(len(mp4_options), 1)
        self.assertIn("1080p", mp4_options[0]["label"])
        self.assertEqual(mp4_options[0]["extension"], "mp4")
        self.assertEqual(mp4_options[0]["merge_output_format"], "mp4")
        self.assertEqual(mp4_options[0]["format"], "mp4-1080+m4a-audio")
        self.assertEqual(mp4_options[0]["estimated_size"], 420 * 1024**2)

    def test_mp4_compatibility_excludes_non_h264_video(self):
        info = {
            "formats": [
                {
                    "format_id": "vp9-video",
                    "ext": "webm",
                    "height": 2160,
                    "vcodec": "vp9",
                    "acodec": "none",
                },
                {
                    "format_id": "av1-mp4",
                    "ext": "mp4",
                    "height": 1080,
                    "vcodec": "av01.0.08M.08",
                    "acodec": "none",
                },
                {
                    "format_id": "audio",
                    "ext": "webm",
                    "vcodec": "none",
                    "acodec": "opus",
                    "abr": 160,
                },
            ]
        }

        best_options, mp4_options, _ = _get_stream_options(info)

        self.assertEqual(len(best_options), 2)
        self.assertEqual(mp4_options, [])

    def test_audio_options_are_sorted_by_source_bitrate(self):
        info = {
            "formats": [
                {
                    "format_id": "low-audio",
                    "ext": "m4a",
                    "vcodec": "none",
                    "acodec": "mp4a.40.2",
                    "abr": 128,
                },
                {
                    "format_id": "high-audio",
                    "ext": "webm",
                    "vcodec": "none",
                    "acodec": "opus",
                    "abr": 160,
                    "language": "en",
                    "audio_channels": 2,
                },
            ]
        }

        _, _, audio_options = _get_stream_options(info)

        self.assertEqual(audio_options[0]["format"], "high-audio")
        self.assertEqual(audio_options[1]["format"], "low-audio")
        self.assertIn("160 kbps", audio_options[0]["label"])
        self.assertIn("en · 2 ch · ID high-audio", audio_options[0]["label"])
        self.assertEqual(audio_options[0]["extension"], "webm")

    def test_custom_stream_options_preserve_available_format_ids_and_details(self):
        info = {
            "duration": 60,
            "formats": [
                {
                    "format_id": "video-low",
                    "ext": "mp4",
                    "height": 720,
                    "fps": 30,
                    "vcodec": "avc1.64001f",
                    "acodec": "none",
                    "tbr": 1500,
                    "filesize": 10 * 1024**2,
                },
                {
                    "format_id": "audio-low",
                    "ext": "m4a",
                    "vcodec": "none",
                    "acodec": "mp4a.40.2",
                    "abr": 128,
                    "filesize": 2 * 1024**2,
                },
                {
                    "format_id": "video-high",
                    "ext": "webm",
                    "height": 1080,
                    "fps": 60,
                    "vcodec": "vp09.00.40.08",
                    "acodec": "none",
                    "tbr": 4000,
                },
                {
                    "format_id": "audio-high",
                    "ext": "webm",
                    "vcodec": "none",
                    "acodec": "opus",
                    "abr": 160,
                },
                {
                    "format_id": "audio-high-alt",
                    "ext": "webm",
                    "vcodec": "none",
                    "acodec": "opus",
                    "abr": 160,
                    "language": "en",
                    "audio_channels": 2,
                },
            ],
        }

        video_options, audio_options = _get_custom_stream_options(info)

        self.assertEqual(
            [option["format"] for option in video_options],
            ["video-high", "video-low"],
        )
        self.assertIn(
            "1080p 60 fps · VP9 · WEBM · ID video-high · video only",
            video_options[0]["label"],
        )
        self.assertEqual(
            {option["format"] for option in audio_options},
            {"audio-high", "audio-high-alt", "audio-low"},
        )
        self.assertIn(
            "160 kbps · OPUS · WEBM · en · 2 ch · ID audio-high-alt",
            audio_options[0]["label"],
        )
        self.assertIn("en · 2 ch", audio_options[0]["label"])
        self.assertEqual(video_options[1]["estimated_size"], 10 * 1024**2)


class BrowserCookieTests(unittest.TestCase):
    def test_browser_cookies_are_forwarded_to_info_fetch(self):
        downloader = MagicMock()
        downloader.__enter__.return_value = downloader
        downloader.extract_info.return_value = {
            "title": "Audio",
            "subtitles": {"fr": [{"ext": "vtt"}]},
            "automatic_captions": {"en": [{"ext": "vtt"}]},
            "formats": [
                {
                    "format_id": "audio",
                    "ext": "m4a",
                    "vcodec": "none",
                    "acodec": "mp4a.40.2",
                    "abr": 128,
                }
            ],
        }

        with patch(
            "ytdownloader.core.youtube_handler.yt_dlp.YoutubeDL",
            return_value=downloader,
        ) as youtube_dl:
            result = get_video_info("https://example.test/video", "firefox")

        options = youtube_dl.call_args.args[0]
        self.assertEqual(options["cookiesfrombrowser"], ("firefox",))
        self.assertTrue(options["ignore_no_formats_error"])
        self.assertTrue(result["success"])
        self.assertEqual(result["subtitle_languages"], ["en", "fr"])
        self.assertEqual(result["custom_audio_options"][0]["format"], "audio")

    def test_bot_verification_message_is_readable(self):
        error = "\x1b[31mERROR: [youtube] Sign in to confirm you're not a bot\x1b[0m"

        message = _format_error(error)

        self.assertIn("Use browser cookies", message)
        self.assertNotIn("\x1b", message)

    def test_empty_formats_return_actionable_error(self):
        downloader = MagicMock()
        downloader.__enter__.return_value = downloader
        downloader.extract_info.return_value = {"title": "Unavailable", "formats": []}

        with patch(
            "ytdownloader.core.youtube_handler.yt_dlp.YoutubeDL",
            return_value=downloader,
        ):
            result = get_video_info("https://example.test/video")

        self.assertFalse(result["success"])
        self.assertIn("update yt-dlp", result["error"])


if __name__ == "__main__":
    unittest.main()
