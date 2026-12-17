import argparse
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def build_package(version=None):
    if version is None:
        version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    version = version.removeprefix("v")
    if not re.fullmatch(r"[0-9][A-Za-z0-9.+~:-]*", version):
        raise ValueError(f"Invalid Debian package version: {version}")

    output_dir = ROOT / "dist"
    output_dir.mkdir(exist_ok=True)
    output = output_dir / f"youtodow_{version}_all.deb"

    with tempfile.TemporaryDirectory(prefix="youtodow-deb-") as temporary_dir:
        staging = Path(temporary_dir)
        package_root = staging / "package"
        app_dir = package_root / "usr/share/youtodow"
        debian_dir = package_root / "DEBIAN"
        icon_dir = package_root / "usr/share/icons/hicolor/256x256/apps"
        desktop_dir = package_root / "usr/share/applications"
        bin_dir = package_root / "usr/bin"
        doc_dir = package_root / "usr/share/doc/youtodow"

        for directory in (
            app_dir,
            debian_dir,
            icon_dir,
            desktop_dir,
            bin_dir,
            doc_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)

        shutil.copy2(ROOT / "main.py", app_dir / "main.py")
        shutil.copy2(ROOT / "VERSION", app_dir / "VERSION")
        shutil.copytree(
            ROOT / "ytdownloader",
            app_dir / "ytdownloader",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        shutil.copytree(ROOT / "assets", app_dir / "assets")
        shutil.copy2(ROOT / "assets/youtodow.png", icon_dir / "youtodow.png")
        shutil.copy2(
            ROOT / "packaging/youtodow.desktop",
            desktop_dir / "youtodow.desktop",
        )
        shutil.copy2(ROOT / "packaging/youtodow", bin_dir / "youtodow")
        shutil.copy2(ROOT / "LICENSE", doc_dir / "copyright")
        shutil.copy2(
            ROOT / "packaging/THIRD_PARTY_NOTICES.md",
            doc_dir / "THIRD_PARTY_NOTICES.md",
        )
        (bin_dir / "youtodow").chmod(0o755)
        (debian_dir / "control").write_text(
            f"""Package: youtodow
Version: {version}
Section: video
Priority: optional
Architecture: all
Depends: python3 (>= 3.10), python3-pyqt6, yt-dlp
Maintainer: YouToDow contributors
Description: desktop video and audio downloader
 YouToDow is a PyQt desktop application for selecting and downloading video
 and audio formats with yt-dlp.
""",
            encoding="utf-8",
        )

        for path in package_root.rglob("*"):
            if path.is_dir():
                path.chmod(0o755)
            elif path != bin_dir / "youtodow":
                path.chmod(0o644)
        package_root.chmod(0o755)

        subprocess.run(
            [
                "dpkg-deb",
                "--build",
                "--root-owner-group",
                str(package_root),
                str(output),
            ],
            check=True,
        )

    print(output)


def main():
    parser = argparse.ArgumentParser(description="Build a YouToDow Debian package.")
    parser.add_argument("--version", help="Override the version in the VERSION file.")
    args = parser.parse_args()
    build_package(args.version)


if __name__ == "__main__":
    main()
