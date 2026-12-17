# YouToDow

<p align="center">
  <img src="assets/ytdownloader-icon.svg" alt="YouToDow icon" width="128" height="128">
</p>

YouToDow is a lightweight PyQt6 desktop downloader powered by yt-dlp. It lets
you inspect available streams, choose a format and quality, and manage
downloads in a persistent queue.

Current version: **v0.1.0**.

## Features

- Best available video, H.264/MP4-compatible video, exact custom video/audio
  streams, original audio, and MP3 conversion.
- Shows available codecs, resolution, frame rate, container, and estimated
  size; custom streams are not silently replaced with a different format.
- Persistent queue with progress, cancel, retry, and open-file/folder actions.
- Optional subtitle downloads, embedded metadata, and thumbnail artwork.
- System, light, and dark themes; browser cookies are used only when requested
  and are never saved by the app.
- Filename templates, overwrite/rename/skip handling, and disk-space checks.

## Requirements

- Python 3.10 or newer, PyQt6, and yt-dlp.
- FFmpeg is optional. It is needed for separate audio/video merging, MP3
  conversion, or embedding metadata/artwork.

## Install and run from source

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

On Windows, activate the environment with `.venv\Scripts\activate`.

## Debian package

The GitHub Actions workflow builds and tests on Ubuntu 22.04, and creates an
installable `.deb` package. Download the `youtodow-deb` artifact from a
successful workflow run, then install it with:

```bash
sudo apt install ./youtodow_*.deb
```

The package installs the app launcher, desktop entry, and project icon. Launch
**YouToDow** from your applications menu to get the matching taskbar icon and
project name. It depends on the distribution's Python 3.10+, PyQt6, and yt-dlp
packages; install FFmpeg separately if you need the optional features above.

To build the package locally on Debian or Ubuntu:

```bash
python packaging/build_deb.py
```

The version comes from `VERSION`; use `--version 0.1.1` to override it. The
resulting package is written to `dist/`.

## Use

Paste or drop a video URL, fetch its formats, choose the output and destination,
and add it to the queue. **Custom streams** exposes the exact streams reported
by yt-dlp; combining separate streams requires FFmpeg and does not re-encode.
**Original audio** preserves the selected source stream, while MP3 conversion
is lossy and cannot improve the source quality.

Enable subtitles, metadata, or thumbnail embedding only when wanted. The
application reports when FFmpeg is required. Estimates for file size and free
disk space are approximate. Cookies are read from the selected local browser
only when enabled; close that browser first if its cookie database is locked.

Use the app only for content you are authorized to download, and follow
applicable platform terms and copyright laws.

## Tests

Run the test suite locally with:

```bash
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests
```

GitHub Actions runs the tests on Python 3.10 and 3.13 and builds the Debian
package.
