import argparse
import re
import shutil
import sys
import sysconfig
from importlib.metadata import distributions
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REQUIRED_DISTRIBUTIONS = (
    "PyQt6",
    "PyQt6-Qt6",
    "PyQt6-sip",
    "yt-dlp",
)
OPTIONAL_YTDLP_DISTRIBUTIONS = (
    "pycryptodomex",
    "websockets",
    "requests",
    "urllib3",
    "mutagen",
    "brotli",
    "certifi",
    "secretstorage",
    "curl-cffi",
    "yt-dlp-ejs",
)


def _bundled_distributions():
    installed = {
        re.sub(r"[-_.]+", "-", package.metadata["Name"]).lower(): package
        for package in distributions()
        if package.metadata.get("Name")
    }
    required = (*REQUIRED_DISTRIBUTIONS, "PyInstaller")
    pending = [
        re.sub(r"[-_.]+", "-", name).lower()
        for name in (*required, *OPTIONAL_YTDLP_DISTRIBUTIONS)
    ]
    included = {}

    while pending:
        normalized_name = pending.pop()
        if normalized_name in included:
            continue
        package = installed.get(normalized_name)
        if package is None:
            if normalized_name in {
                re.sub(r"[-_.]+", "-", name).lower()
                for name in required
            }:
                raise RuntimeError(
                    f"Cannot collect licenses: {normalized_name} is not installed."
                )
            continue

        included[normalized_name] = package
        if normalized_name == "pyinstaller":
            continue
        for requirement in package.requires or ():
            match = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", requirement)
            if match:
                pending.append(
                    re.sub(r"[-_.]+", "-", match.group(1)).lower()
                )

    return tuple(included.values())


def _copy_python_license(licenses_dir):
    candidates = (
        Path(sysconfig.get_paths()["stdlib"]) / "LICENSE.txt",
        Path(sys.base_prefix) / "LICENSE.txt",
    )
    source = next(
        (
            candidate
            for candidate in candidates
            if candidate.is_file()
            and "Python Software Foundation"
            in candidate.read_text(encoding="utf-8", errors="replace")
        ),
        None,
    )
    if source is None:
        raise RuntimeError("Cannot find the Python Software Foundation license.")
    destination = licenses_dir / (
        f"python-{sys.version_info.major}.{sys.version_info.minor}."
        f"{sys.version_info.micro}"
    )
    destination.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination / "LICENSE.txt")


def collect_licenses(output_dir):
    output_dir = Path(output_dir)
    licenses_dir = output_dir / "licenses"
    licenses_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "LICENSE", output_dir / "LICENSE")
    shutil.copy2(
        ROOT / "packaging/THIRD_PARTY_NOTICES.md",
        output_dir / "THIRD_PARTY_NOTICES.md",
    )
    _copy_python_license(licenses_dir)

    for package in _bundled_distributions():
        candidates = [
            item
            for item in package.files or ()
            if re.match(r"^(license|copying|notice)", Path(str(item)).name, re.I)
        ]
        if not candidates:
            raise RuntimeError(
                f"Cannot collect license files for "
                f"{package.metadata['Name']} {package.version}."
            )

        directory_name = re.sub(
            r"[^a-z0-9.-]+",
            "-",
            f"{package.metadata['Name']}-{package.version}".lower(),
        )
        destination = licenses_dir / directory_name
        destination.mkdir(parents=True, exist_ok=True)
        copied = []
        for item in candidates:
            source = package.locate_file(item)
            if not source.is_file():
                continue
            shutil.copy2(source, destination / source.name)
            copied.append(source.name)

        if not copied:
            raise RuntimeError(
                f"License files for {package.metadata['Name']} were not copied."
            )

    print(f"Collected licenses in {licenses_dir}.")


def main():
    parser = argparse.ArgumentParser(
        description="Collect licenses for frozen YouToDow distributions."
    )
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    collect_licenses(args.output_dir)


if __name__ == "__main__":
    main()
