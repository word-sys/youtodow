import argparse
import re
import shutil
import sys
import sysconfig
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

from packaging.requirements import Requirement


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
    pending = list(REQUIRED_DISTRIBUTIONS) + ["PyInstaller"]
    included = {}
    optional_names = {
        name.lower().replace("_", "-")
        for name in OPTIONAL_YTDLP_DISTRIBUTIONS
    }

    while pending:
        package_name = pending.pop()
        normalized_name = package_name.lower().replace("_", "-")
        if normalized_name in included:
            continue
        try:
            package = distribution(package_name)
        except PackageNotFoundError:
            if normalized_name in optional_names:
                continue
            raise RuntimeError(
                f"Cannot collect licenses: {package_name} is not installed."
            )

        included[normalized_name] = package
        if normalized_name == "pyinstaller":
            continue
        for requirement_text in package.requires or ():
            requirement = Requirement(requirement_text)
            if requirement.marker is None or requirement.marker.evaluate(
                {"extra": ""}
            ):
                pending.append(requirement.name)

    for package_name in OPTIONAL_YTDLP_DISTRIBUTIONS:
        normalized_name = package_name.lower().replace("_", "-")
        if normalized_name in included:
            continue
        try:
            package = distribution(package_name)
        except PackageNotFoundError:
            continue
        included[normalized_name] = package
        for requirement_text in package.requires or ():
            requirement = Requirement(requirement_text)
            if requirement.marker is None or requirement.marker.evaluate(
                {"extra": ""}
            ):
                pending.append(requirement.name)

    while pending:
        package_name = pending.pop()
        normalized_name = package_name.lower().replace("_", "-")
        if normalized_name in included:
            continue
        try:
            package = distribution(package_name)
        except PackageNotFoundError:
            continue
        included[normalized_name] = package
        for requirement_text in package.requires or ():
            requirement = Requirement(requirement_text)
            if requirement.marker is None or requirement.marker.evaluate(
                {"extra": ""}
            ):
                pending.append(requirement.name)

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
