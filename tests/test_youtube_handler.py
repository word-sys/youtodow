import unittest

from ytdownloader.core.youtube_handler import _get_stream_options


class StreamOptionTests(unittest.TestCase):
    def test_video_options_are_highest_first_and_include_audio_for_adaptive_video(self):
        info = {
            "formats": [
                {
                    "format_id": "low",
                    "ext": "mp4",
                    "height": 360,
                    "fps": 30,
                    "vcodec": "avc1.42001e",
                    "acodec": "none",
                    "tbr": 500,
                },
                {
                    "format_id": "high",
                    "ext": "mp4",
                    "height": 1080,
                    "fps": 60,
                    "vcodec": "avc1.64002a",
                    "acodec": "none",
                    "tbr": 4000,
                },
            ]
        }

        video_options, _ = _get_stream_options(info)

        self.assertIn("1080p (60 fps)", video_options[0]["label"])
        self.assertEqual(
            video_options[0]["format"],
            "high+bestaudio[ext=m4a]/high+bestaudio",
        )
        self.assertIn("360p", video_options[1]["label"])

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
                },
            ]
        }

        _, audio_options = _get_stream_options(info)

        self.assertEqual(audio_options[0]["format"], "high-audio")
        self.assertEqual(audio_options[1]["format"], "low-audio")
        self.assertIn("160 kbps", audio_options[0]["label"])

    def test_non_mp4_video_formats_are_not_offered_as_mp4(self):
        info = {
            "formats": [
                {
                    "format_id": "webm-video",
                    "ext": "webm",
                    "height": 2160,
                    "vcodec": "vp9",
                    "acodec": "none",
                }
            ]
        }

        video_options, _ = _get_stream_options(info)

        self.assertEqual(video_options, [])


if __name__ == "__main__":
    unittest.main()
