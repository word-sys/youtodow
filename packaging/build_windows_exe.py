import argparse
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def create_ico(destination):
    png = (ROOT / "assets/youtodow.png").read_bytes()
    directory = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(png), 22)
    destination.write_bytes(directory + entry + png)


def archive_package(app_dir, output, package_name):
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in app_dir.rglob("*"):
            if path.is_file():
                archive.write(
                    path,
                    (Path(package_name) / path.relative_to(app_dir)).as_posix(),
                )


def build_executable():
    if sys.platform != "win32":
        raise RuntimeError("The Windows executable must be built on Windows.")

    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    output_dir = ROOT / "dist"
    output_dir.mkdir(exist_ok=True)
    package_name = f"YouToDow-{version}-windows-x64"
    output = output_dir / f"{package_name}.zip"

    with tempfile.TemporaryDirectory(prefix="youtodow-windows-") as temporary_dir:
        build_root = Path(temporary_dir)
        icon_path = build_root / "youtodow.ico"
        pyinstaller_dist = build_root / "pyinstaller-dist"
        create_ico(icon_path)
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
                "--icon",
                str(icon_path),
                "--add-data",
                f"{ROOT / 'VERSION'};.",
                "--add-data",
                f"{ROOT / 'assets'};assets",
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
        app_dir = pyinstaller_dist / "YouToDow"
        subprocess.run(
            [
                sys.executable,
                str(ROOT / "packaging/collect_licenses.py"),
                "--output-dir",
                str(app_dir),
            ],
            cwd=ROOT,
            check=True,
        )
        archive_package(app_dir, output, package_name)

    print(output)


def main():
    parser = argparse.ArgumentParser(description="Build the YouToDow Windows executable.")
    parser.parse_args()
    build_executable()


if __name__ == "__main__":
    main()
