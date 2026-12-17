import re

import yt_dlp


_ANSI_ESCAPE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


def _format_error(error):
    details = _ANSI_ESCAPE.sub("", str(error)).strip()
    if "confirm you're not a bot" in details.lower():
        return (
            "YouTube requires browser verification. Enable 'Use browser cookies' and "
            "select a browser where you are signed in to YouTube. If needed, open YouTube "
            "in that browser, complete any verification, then try again.\n\n"
            f"Details: {details}"
        )
    return f"Could not fetch video information: {details}"


def _codec_name(codec):
    codec = codec or ""
    if codec.startswith("avc1"):
        return "H.264"
    if codec.startswith(("av01", "av1")):
        return "AV1"
    if codec.startswith(("hev1", "hvc1", "hevc")):
        return "HEVC"
    if codec.startswith(("vp09", "vp9")):
        return "VP9"
    return codec.split(".")[0].upper() if codec else "Unknown codec"


def _estimated_size(media_format, duration):
    size = media_format.get("filesize") or media_format.get("filesize_approx")
    if size:
        return size

    bitrate = media_format.get("tbr") or media_format.get("abr")
    if bitrate and duration:
        return bitrate * 1000 * duration / 8
    return None


def _format_size(size):
    if size >= 1024**3:
        return f"~{size / 1024**3:.1f} GiB"
    if size >= 1024**2:
        return f"~{size / 1024**2:.0f} MiB"
    return f"~{size / 1024:.0f} KiB"


def _format_label(video_format, output_extension, size):
    height = video_format.get("height")
    resolution = f"{height}p" if height else video_format.get("format_note", "Unknown resolution")
    fps = video_format.get("fps")
    if fps:
        resolution += f" ({fps:g} fps)"

    source_extension = (video_format.get("ext") or "unknown").upper()
    label = (
        f"{resolution} - {_codec_name(video_format.get('vcodec'))} / {source_extension}"
    )
    if output_extension != video_format.get("ext"):
        label += f" -> {output_extension.upper()}"
    if size:
        label += f" ({_format_size(size)})"
    return label


def _get_stream_options(info):
    duration = info.get("duration")
    formats = info.get("formats", [])
    audio_formats = [
        media_format
        for media_format in formats
        if media_format.get("vcodec") in (None, "none")
        and media_format.get("acodec") not in (None, "none")
    ]

    def audio_sort_key(media_format):
        return (
            media_format.get("abr") or media_format.get("tbr") or 0,
            media_format.get("tbr") or 0,
        )

    best_audio = max(audio_formats, key=audio_sort_key, default=None)
    mp4_audio = max(
        (
            media_format
            for media_format in audio_formats
            if media_format.get("ext") in ("m4a", "mp4")
        ),
        key=audio_sort_key,
        default=None,
    )

    best_video_formats = {}
    mp4_video_formats = {}

    for media_format in formats:
        format_id = media_format.get("format_id")
        video_codec = media_format.get("vcodec")
        if not format_id or video_codec in (None, "none"):
            continue

        extension = media_format.get("ext") or "unknown"
        audio_codec = media_format.get("acodec")
        has_audio = audio_codec not in (None, "none")
        height = media_format.get("height") or 0
        fps = media_format.get("fps") or 0
        bitrate = media_format.get("tbr") or 0

        if has_audio:
            best_selector = format_id
            best_output_extension = extension
            best_merge_extension = None
            best_size = _estimated_size(media_format, duration)
            best_source_extensions = [extension]
        else:
            matching_audio = max(
                (
                    audio_format
                    for audio_format in audio_formats
                    if audio_format.get("ext") == ("m4a" if extension == "mp4" else extension)
                ),
                key=audio_sort_key,
                default=None,
            )
            if matching_audio and audio_sort_key(matching_audio) < audio_sort_key(best_audio):
                matching_audio = None
            audio_format = matching_audio or best_audio
            if not audio_format:
                continue

            if matching_audio:
                best_output_extension = extension
                best_merge_extension = extension
                audio_selector = f"bestaudio[ext={matching_audio['ext']}]"
            else:
                best_output_extension = "mkv"
                best_merge_extension = "mkv"
                audio_selector = "bestaudio"
            best_selector = f"{format_id}+{audio_selector}"
            best_source_extensions = [
                extension,
                audio_format.get("ext") or extension,
            ]
            video_size = _estimated_size(media_format, duration)
            audio_size = _estimated_size(audio_format, duration)
            best_size = (
                video_size + audio_size
                if video_size is not None and audio_size is not None
                else None
            )

        best_option = {
            "label": _format_label(media_format, best_output_extension, best_size),
            "format": best_selector,
            "extension": best_output_extension,
            "merge_output_format": best_merge_extension,
            "source_extensions": best_source_extensions,
            "estimated_size": best_size,
            "sort": (height, fps, bitrate),
        }
        best_key = (height, fps, extension, video_codec)
        if best_key not in best_video_formats or best_option["sort"] > best_video_formats[best_key]["sort"]:
            best_video_formats[best_key] = best_option

        is_h264_mp4 = extension == "mp4" and video_codec.startswith("avc1")
        if not is_h264_mp4:
            continue

        if has_audio:
            if not audio_codec.startswith("mp4a"):
                continue
            mp4_selector = format_id
            mp4_size = _estimated_size(media_format, duration)
            mp4_source_extensions = [extension]
        else:
            if not mp4_audio:
                continue
            mp4_selector = f"{format_id}+{mp4_audio['format_id']}"
            mp4_source_extensions = [extension, mp4_audio.get("ext") or "m4a"]
            video_size = _estimated_size(media_format, duration)
            audio_size = _estimated_size(mp4_audio, duration)
            mp4_size = (
                video_size + audio_size
                if video_size is not None and audio_size is not None
                else None
            )

        mp4_option = {
            "label": _format_label(media_format, "mp4", mp4_size),
            "format": mp4_selector,
            "extension": "mp4",
            "merge_output_format": "mp4" if not has_audio else None,
            "source_extensions": mp4_source_extensions,
            "estimated_size": mp4_size,
            "sort": (height, fps, bitrate),
        }
        mp4_key = (height, fps, video_codec)
        if mp4_key not in mp4_video_formats or mp4_option["sort"] > mp4_video_formats[mp4_key]["sort"]:
            mp4_video_formats[mp4_key] = mp4_option

    def public_options(options):
        return [
            {key: value for key, value in option.items() if key != "sort"}
            for option in sorted(
                options.values(),
                key=lambda option: option["sort"],
                reverse=True,
            )
        ]

    audio_options = []
    seen_audio = set()
    for media_format in sorted(audio_formats, key=audio_sort_key, reverse=True):
        format_id = media_format.get("format_id")
        bitrate = media_format.get("abr") or media_format.get("tbr")
        extension = media_format.get("ext") or "unknown"
        if not isinstance(format_id, str) or not format_id or format_id in seen_audio:
            continue
        seen_audio.add(format_id)
        codec = _codec_name(media_format.get("acodec"))
        audio_size = _estimated_size(media_format, duration)
        details = []
        language = media_format.get("language")
        channels = media_format.get("audio_channels")
        if language:
            details.append(str(language))
        if channels:
            details.append(f"{channels:g} ch")
        details.append(f"ID {format_id}")
        audio_options.append(
            {
                "label": (
                    f"{bitrate:g} kbps - {codec} / {extension.upper()}"
                    if bitrate
                    else f"{codec} / {extension.upper()}"
                )
                + f" · {' · '.join(details)}",
                "format": format_id,
                "extension": extension,
                "source_extensions": [extension],
                "estimated_size": audio_size,
            }
        )

    return (
        public_options(best_video_formats),
        public_options(mp4_video_formats),
        audio_options,
    )


def _get_custom_stream_options(info):
    duration = info.get("duration")
    video_options = []
    audio_options = []
    seen_video_ids = set()
    seen_audio_ids = set()

    for media_format in info.get("formats", []):
        format_id = media_format.get("format_id")
        extension = media_format.get("ext") or "unknown"
        video_codec = media_format.get("vcodec")
        audio_codec = media_format.get("acodec")

        if not isinstance(format_id, str) or not format_id:
            continue

        if video_codec not in (None, "none") and format_id not in seen_video_ids:
            seen_video_ids.add(format_id)
            height = media_format.get("height")
            resolution = (
                f"{height}p"
                if height
                else media_format.get("format_note", "Unknown resolution")
            )
            fps = media_format.get("fps")
            if fps:
                resolution += f" {fps:g} fps"
            video_label = (
                f"{resolution} · {_codec_name(video_codec)} · "
                f"{extension.upper()} · ID {format_id}"
            )
            if audio_codec not in (None, "none"):
                video_label += f" · audio: {_codec_name(audio_codec)}"
            else:
                video_label += " · video only"
            size = _estimated_size(media_format, duration)
            if size:
                video_label += f" · {_format_size(size)}"
            video_options.append(
                {
                    "label": video_label,
                    "format": format_id,
                    "extension": extension,
                    "has_audio": audio_codec not in (None, "none"),
                    "video_codec": video_codec,
                    "audio_codec": audio_codec,
                    "estimated_size": size,
                    "sort": (
                        media_format.get("height") or 0,
                        media_format.get("fps") or 0,
                        media_format.get("tbr") or 0,
                        format_id,
                    ),
                }
            )

        if (
            audio_codec not in (None, "none")
            and video_codec in (None, "none")
            and format_id not in seen_audio_ids
        ):
            seen_audio_ids.add(format_id)
            bitrate = media_format.get("abr") or media_format.get("tbr")
            audio_details = []
            language = media_format.get("language")
            channels = media_format.get("audio_channels")
            if language:
                audio_details.append(str(language))
            if channels:
                audio_details.append(f"{channels:g} ch")
            audio_details.append(f"ID {format_id}")
            details_text = f" · {' · '.join(audio_details)}"
            audio_label = (
                f"{bitrate:g} kbps · {_codec_name(audio_codec)} · "
                f"{extension.upper()}{details_text}"
                if bitrate
                else f"{_codec_name(audio_codec)} · {extension.upper()}{details_text}"
            )
            size = _estimated_size(media_format, duration)
            if size:
                audio_label += f" · {_format_size(size)}"
            audio_options.append(
                {
                    "label": audio_label,
                    "format": format_id,
                    "extension": extension,
                    "audio_codec": audio_codec,
                    "estimated_size": size,
                    "bitrate": bitrate or 0,
                }
            )

    audio_options.sort(
        key=lambda option: (option["bitrate"], option["format"]),
        reverse=True,
    )
    for option in audio_options:
        del option["bitrate"]
    video_options.sort(key=lambda option: option["sort"], reverse=True)
    for option in video_options:
        del option["sort"]
    return video_options, audio_options


def get_video_info(url, cookies_browser=None):
    try:
        options = {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "ignore_no_formats_error": True,
        }
        if cookies_browser:
            options["cookiesfrombrowser"] = (cookies_browser,)
        with yt_dlp.YoutubeDL(
            options
        ) as downloader:
            info = downloader.extract_info(url, download=False)

        best_video_options, mp4_video_options, audio_options = _get_stream_options(info)
        custom_video_options, custom_audio_options = _get_custom_stream_options(info)
        if not custom_video_options and not audio_options:
            return {
                "success": False,
                "error": (
                    "No downloadable video or audio formats were returned. The video may "
                    "be unavailable, or YouTube may require verification. Complete any "
                    "verification in the selected browser and update yt-dlp before retrying."
                ),
            }

        subtitle_languages = set()
        for field in ("subtitles", "automatic_captions"):
            subtitle_data = info.get(field)
            if isinstance(subtitle_data, dict):
                subtitle_languages.update(
                    language
                    for language in subtitle_data
                    if isinstance(language, str)
                )

        return {
            "success": True,
            "title": info.get("title") or "Untitled video",
            "id": info.get("id") or "",
            "thumbnail_url": info.get("thumbnail"),
            "subtitle_languages": sorted(subtitle_languages),
            "video_options": {
                "best": best_video_options,
                "mp4": mp4_video_options,
            },
            "audio_options": audio_options,
            "custom_video_options": custom_video_options,
            "custom_audio_options": custom_audio_options,
        }
    except Exception as error:
        return {"success": False, "error": _format_error(error)}
