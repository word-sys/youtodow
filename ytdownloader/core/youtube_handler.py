import yt_dlp


def _format_label(video_format):
    height = video_format.get("height")
    resolution = f"{height}p" if height else video_format.get("format_note", "Unknown resolution")
    fps = video_format.get("fps")
    if fps and fps > 30:
        resolution += f" ({fps:g} fps)"

    codec = video_format.get("vcodec", "")
    if codec.startswith("avc1"):
        codec_name = "H.264"
    elif codec.startswith("av01"):
        codec_name = "AV1"
    elif codec.startswith(("hev1", "hvc1")):
        codec_name = "HEVC"
    else:
        codec_name = "MP4"

    return f"{resolution} - {codec_name}"


def _get_stream_options(info):
    video_formats = {}
    audio_formats = {}

    for media_format in info.get("formats", []):
        format_id = media_format.get("format_id")
        if not format_id:
            continue

        extension = media_format.get("ext")
        video_codec = media_format.get("vcodec")
        audio_codec = media_format.get("acodec")

        if extension == "mp4" and video_codec not in (None, "none"):
            height = media_format.get("height") or 0
            fps = media_format.get("fps") or 0
            key = (height, fps)
            option = {
                "label": _format_label(media_format),
                "format": (
                    format_id
                    if audio_codec not in (None, "none")
                    else f"{format_id}+bestaudio[ext=m4a]/{format_id}+bestaudio"
                ),
                "sort": (height, fps, media_format.get("tbr") or 0),
            }
            if key not in video_formats or option["sort"] > video_formats[key]["sort"]:
                video_formats[key] = option

        if video_codec in (None, "none") and audio_codec not in (None, "none"):
            bitrate = media_format.get("abr") or media_format.get("tbr")
            if bitrate:
                container = "M4A/AAC" if extension in ("m4a", "mp4") else "WebM/Opus"
                key = (bitrate, container)
                audio_formats[key] = {
                    "label": f"{bitrate:g} kbps - {container}",
                    "format": format_id,
                    "sort": (bitrate, container),
                }

    videos = sorted(video_formats.values(), key=lambda option: option["sort"], reverse=True)
    audios = sorted(audio_formats.values(), key=lambda option: option["sort"], reverse=True)
    return (
        [{"label": item["label"], "format": item["format"]} for item in videos],
        [{"label": item["label"], "format": item["format"]} for item in audios],
    )


def get_video_info(url):
    try:
        with yt_dlp.YoutubeDL(
            {"quiet": True, "no_warnings": True, "noplaylist": True}
        ) as downloader:
            info = downloader.extract_info(url, download=False)

        video_options, audio_options = _get_stream_options(info)
        if not video_options and not audio_options:
            return {"success": False, "error": "No downloadable video or audio formats were found."}

        return {
            "success": True,
            "title": info.get("title") or "Untitled video",
            "thumbnail_url": info.get("thumbnail"),
            "video_options": video_options,
            "audio_options": audio_options,
        }
    except Exception as error:
        return {"success": False, "error": f"Could not fetch video information: {error}"}
