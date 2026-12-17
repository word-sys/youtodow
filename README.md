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

## Screenshots

<table>
  <tr>
    <th>Light theme</th>
    <th>Dark theme</th>
  </tr>
  <tr>
    <td><img src="assets/screenshots/light.png" alt="YouToDow in light theme"></td>
    <td><img src="assets/screenshots/dark.png" alt="YouToDow in dark theme"></td>
  </tr>
</table>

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

## Linux packages

The GitHub Actions workflow builds and tests on Ubuntu 22.04, and creates both
a Debian package and an x86_64 AppImage. Download the `youtodow-linux` artifact
from a successful workflow run. Publishing a GitHub Release whose tag matches
`VERSION` automatically attaches the `.deb`, AppImage, Windows ZIP, and
matching source archive to that release.

Install the `.deb` with:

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

The AppImage bundles the Python application and its Python dependencies.
FFmpeg remains an optional system dependency. To build it locally, install the
build requirements and AppImageKit's `appimagetool`, then run:

```bash
python -m pip install -r requirements.txt -r requirements-build.txt
python packaging/build_appimage.py --appimagetool /path/to/appimagetool
```

The generated AppImage is written to `dist/`. To run a downloaded AppImage:

```bash
chmod +x YouToDow-0.1.0-x86_64.AppImage
./YouToDow-0.1.0-x86_64.AppImage
```

If FUSE is unavailable, run it with
`APPIMAGE_EXTRACT_AND_RUN=1 ./YouToDow-0.1.0-x86_64.AppImage`.

## Windows executable

GitHub Actions builds a Windows onedir package. Download and extract the
`youtodow-windows` artifact from a successful workflow run, then launch
`YouToDow-0.1.0-windows-x64/YouToDow.exe`. Keep the extracted folder intact:
it contains Qt DLLs, license texts, and notices. FFmpeg is still required for
merging, MP3 conversion, or metadata/artwork embedding.

To build it locally on Windows, install the runtime and build requirements,
then run:

```powershell
python -m pip install -r requirements.txt -r requirements-build.txt
python packaging/build_windows_exe.py
```

The versioned ZIP package is written to `dist/`.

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

GitHub Actions runs the tests on Python 3.10 and 3.13 and builds Linux and
Windows packages.

## License

YouToDow is distributed under the GNU General Public License, version 3.
See [LICENSE](LICENSE) for the full text.

The AppImage and Windows package include third-party license texts in their
`licenses` directories and notices describing bundled components. Qt is
distributed under the LGPL; the Windows build keeps its Qt libraries separate
from the application executable. To access the AppImage's files for inspection
or to replace a compatible Qt library, extract it with:

```bash
./YouToDow-0.1.0-x86_64.AppImage --appimage-extract
```

The matching source and build scripts are available from the `youtodow-source`
artifact in the same workflow run, and from the corresponding source tag.
