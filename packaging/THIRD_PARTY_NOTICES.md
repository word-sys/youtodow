# Third-party notices

YouToDow is licensed under GNU GPL version 3; see `LICENSE`.

The AppImage and Windows package bundle third-party components. Their
corresponding license texts are included in the adjacent `licenses/` directory:

- **PyQt6** — GNU GPL version 3.
- **Qt runtime libraries** — GNU LGPL version 3. Qt's third-party component
  notices and applicable licenses are documented at
  <https://doc.qt.io/qt-6/licenses-used-in-qt.html>.
- **PyQt6-sip** — BSD 2-Clause License.
- **yt-dlp** — Unlicense.
- **PyInstaller bootloader** — GNU GPL version 2 or later with the PyInstaller
  bootloader exception, permitting distribution of the generated application.

The bundled runtime library files are kept separate from the application
executable where supported so users can replace compatible LGPL libraries.
The Windows download is an onedir ZIP rather than a single-file executable.
Qt's own third-party components may carry additional terms; consult Qt's
linked notices for the components present in a given Qt build.

Matching application source and build scripts are available from the
[YouToDow source repository](https://github.com/word-sys/youtodow), using the
tag matching the packaged version. CI also publishes a source archive from the
same commit as each binary build.

The Debian package does not bundle PyQt6, Qt, or yt-dlp; those are installed
separately by the system package manager and retain their own package licenses.
