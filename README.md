# YT Downloader

A small desktop app for downloading a single YouTube video as MP4 or its audio as MP3. Choose from the available video resolutions or audio bitrates before downloading.

## Requirements

- Python 3.10 or newer
- FFmpeg on your `PATH` for combining high-resolution video/audio streams and converting to MP3. MP4 downloads that already include audio do not need FFmpeg.

## Install and run

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

On Windows, activate the environment with `.venv\Scripts\activate` instead.

Paste a video URL, fetch its available formats, choose MP4 or MP3 and a quality, select a destination folder, and download. The highest available option appears first. Audio bitrate describes the source stream; MP3 conversion cannot restore quality that was not present in the source.

FFmpeg is an optional system dependency: install it using your operating system's package manager and ensure the `ffmpeg` executable is on `PATH`. If it is unavailable, the app reports an error when a selected format needs merging or conversion.

Use the app only for content you are authorized to download, and follow the applicable platform terms and copyright laws.
