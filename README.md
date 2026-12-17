# YouToDow

<p align="center">
  <img src="assets/ytdownloader-icon.svg" alt="YouToDow icon, with a T inside the D" width="128" height="128">
</p>

A small desktop app for downloading a single YouTube video or its audio. Choose best-available video formats, MP4-compatible video, original audio, or MP3 audio, then select a quality.

Choose **System**, **Light**, or **Dark** appearance from the theme selector; the choice is saved locally and can be changed while downloads continue.

## Requirements

- Python 3.10 or newer
- FFmpeg on your `PATH` for combining separate video/audio streams, converting to MP3, or embedding thumbnail artwork or metadata. Downloads that already include audio do not need FFmpeg unless one of the embedding options is selected.

## Install and run

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

On Windows, activate the environment with `.venv\Scripts\activate` instead.

If YouTube asks you to sign in or confirm that you're not a bot, sign in and complete any verification in your browser, then enable **Use browser cookies**, choose that browser, and fetch again. Cookies are read from the selected local browser only when this option is enabled and are not saved by the app. Close the browser first if its cookie database is locked.

If format fetching still returns no streams, update yt-dlp in the app's Python environment with `python -m pip install --upgrade yt-dlp`, then retry.

Paste a video URL with **Paste** or drag a web link into the URL field, then fetch its available formats. **Best available video** lists the available codecs and containers, keeps the source container when it supports the best audio stream, and uses MKV when a fallback container is needed. **MP4 compatible video** offers H.264 MP4 formats. **Custom streams (advanced)** lets you choose an exact available video stream and, for video-only streams, an exact audio stream. Separate streams are copied into an MKV container without re-encoding; FFmpeg is required for that merge. The custom list shows the source resolution, frame rate, codecs, container, and estimated size. It cannot create formats or codecs that are not available from the source. **Original audio** downloads the selected M4A or Opus stream without re-encoding. **MP3 audio** converts the selected source stream to MP3. Options are ordered highest-first and include an estimated file size when format metadata permits.

Optionally enable **Download subtitles** and choose a language to save available manual or auto-generated captions alongside the media; VTT is preferred, with yt-dlp's best available subtitle format as a fallback. **Embed metadata** writes available tags such as title, creator/artist, album/series, date, genre, description, and chapters into the media file; which fields are available depends on YouTube's metadata. **Embed thumbnail in media** adds the image as embedded artwork rather than leaving a separate image file. Both embedding options require FFmpeg and are off by default.

Add one or more selections to the download queue, then start the queue. During downloads, the active item shows progress, speed, and ETA. The progress bar switches to an indeterminate busy indicator during FFmpeg merging or MP3 conversion instead of implying a precise percentage. **Cancel Current** stops the active transfer and continues with the remaining queue. Select failed entries and choose **Retry Selected**, or use **Retry All Failed**. Select a completed queue item and use **Open File** or **Open Folder** to access it. Partial download files are cleaned up after an error or cancellation; FFmpeg post-processing runs to completion once started.

Before each job, the app checks that its destination folder can be written to. If a format has a size estimate and free space is below that estimate, it warns you and lets you continue or retry after freeing space; estimates are approximate and processing may need additional temporary space.

The app remembers the download folder, format, filename template, and last compatible quality on this computer. The queue is saved in local application settings between launches: queued and failed items are restored, and any item that was active when the app closed is marked failed so it can be retried. Browser cookie contents are never saved. The template supports `{title}` and `{id}`; the media extension is added automatically. If a target file already exists, choose **Overwrite**, **Rename**, or **Skip** before that item starts.

Audio bitrate describes the source stream; MP3 conversion cannot restore quality that was not present in the source.

FFmpeg is an optional system dependency. The app warns when a selected format needs merging, MP3 conversion, metadata embedding, or thumbnail embedding but FFmpeg is unavailable. Install FFmpeg using your operating system's package manager, ensure the `ffmpeg` executable is on `PATH`, then retry the download.

Use the app only for content you are authorized to download, and follow the applicable platform terms and copyright laws.
