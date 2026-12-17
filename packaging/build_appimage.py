import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def build_appimage(appimagetool):
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    appimagetool = shutil.which(appimagetool)
    if not appimagetool:
        raise FileNotFoundError(
            "appimagetool was not found; pass its path with --appimagetool."
        )

    output_dir = ROOT / "dist"
    output_dir.mkdir(exist_ok=True)
    output = output_dir / f"YouToDow-{version}-x86_64.AppImage"

    with tempfile.TemporaryDirectory(prefix="youtodow-appimage-") as temporary_dir:
        build_root = Path(temporary_dir)
        pyinstaller_dist = build_root / "pyinstaller-dist"
        appdir = build_root / "YouToDow.AppDir"
        appdir_bin = appdir / "usr/bin"
        appdir_bin.mkdir(parents=True)

        subprocess.run(
            [
                sys.executable,
                "-m",
                "PyInstaller",
                "--noconfirm",
                "--clean",
                "--onedir",
                "--windowed",
                "--name",
                "YouToDow",
                "--add-data",
                f"{ROOT / 'VERSION'}:.",
                "--add-data",
                f"{ROOT / 'assets'}:assets",
                "--distpath",
                str(pyinstaller_dist),
                "--workpath",
                str(build_root / "pyinstaller-work"),
                "--specpath",
                str(build_root),
                str(ROOT / "main.py"),
            ],
            cwd=ROOT,
            check=True,
        )
        shutil.copytree(
            pyinstaller_dist / "YouToDow",
            appdir_bin / "YouToDow",
        )
        shutil.copy2(ROOT / "assets/youtodow.png", appdir / "youtodow.png")
        shutil.copy2(ROOT / "assets/youtodow.png", appdir / ".DirIcon")
        documentation_dir = appdir / "usr/share/doc/youtodow"
        subprocess.run(
            [
                sys.executable,
                str(ROOT / "packaging/collect_licenses.py"),
                "--output-dir",
                str(documentation_dir),
            ],
            cwd=ROOT,
            check=True,
        )

        desktop_entry = (ROOT / "packaging/youtodow.desktop").read_text(
            encoding="utf-8"
        )
        if "Exec=youtodow\n" not in desktop_entry:
            raise ValueError("Desktop entry must include the expected Exec line.")
        (appdir / "youtodow.desktop").write_text(
            desktop_entry.replace("Exec=youtodow\n", "Exec=AppRun\n"),
            encoding="utf-8",
        )
        app_run = appdir / "AppRun"
        app_run.write_text(
            '#!/bin/sh\n'
            'HERE="$(dirname "$(readlink -f "$0")")"\n'
            'exec "$HERE/usr/bin/YouToDow/YouToDow" "$@"\n',
            encoding="utf-8",
        )
        app_run.chmod(0o755)

        environment = os.environ.copy()
        environment["ARCH"] = "x86_64"
        subprocess.run(
            [appimagetool, str(appdir), str(output)],
            check=True,
            env=environment,
        )

    print(output)


def main():
    parser = argparse.ArgumentParser(description="Build a YouToDow AppImage.")
    parser.add_argument(
        "--appimagetool",
        default=os.environ.get("APPIMAGETOOL", "appimagetool"),
        help="Path to AppImageKit appimagetool.",
    )
    args = parser.parse_args()
    build_appimage(args.appimagetool)


if __name__ == "__main__":
    main()
