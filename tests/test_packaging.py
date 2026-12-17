import importlib.util
import tempfile
import unittest
from pathlib import Path, PurePosixPath
from unittest.mock import patch
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "collect_licenses",
    ROOT / "packaging/collect_licenses.py",
)
collect_licenses_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(collect_licenses_module)
WINDOWS_SPEC = importlib.util.spec_from_file_location(
    "build_windows_exe",
    ROOT / "packaging/build_windows_exe.py",
)
windows_builder = importlib.util.module_from_spec(WINDOWS_SPEC)
WINDOWS_SPEC.loader.exec_module(windows_builder)


class LicenseCollectionTests(unittest.TestCase):
    def test_dependency_discovery_uses_metadata_without_packaging_library(self):
        packages = [
            type(
                "DistributionStub",
                (),
                {
                    "metadata": {"Name": name},
                    "version": "1.0",
                    "files": [],
                    "requires": requires,
                },
            )()
            for name, requires in (
                ("PyQt6", ["installed-dep>=1"]),
                ("PyQt6-Qt6", []),
                ("PyQt6-sip", []),
                ("yt-dlp", ["missing-extra; python_version < '3'"]),
                ("PyInstaller", ["not-needed-at-runtime>=1"]),
                ("installed-dep", []),
            )
        ]

        with patch.object(
            collect_licenses_module,
            "distributions",
            return_value=packages,
        ):
            included = collect_licenses_module._bundled_distributions()

        self.assertEqual(
            {package.metadata["Name"] for package in included},
            {
                "PyQt6",
                "PyQt6-Qt6",
                "PyQt6-sip",
                "yt-dlp",
                "PyInstaller",
                "installed-dep",
            },
        )

    def test_collector_copies_project_notices_and_each_dependency_license(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            temporary_root = Path(temporary_dir)
            packages = []
            package_names = (
                collect_licenses_module.REQUIRED_DISTRIBUTIONS
                + ("PyInstaller",)
            )
            for package_name in package_names:
                license_file = temporary_root / package_name / "LICENSE"
                license_file.parent.mkdir()
                license_file.write_text(
                    f"{package_name} license",
                    encoding="utf-8",
                )
                package = type(
                    "DistributionStub",
                    (),
                    {
                        "metadata": {"Name": package_name},
                        "version": "1.2.3",
                        "files": [PurePosixPath("dist-info/licenses/LICENSE")],
                        "locate_file": lambda self, item, path=license_file: path,
                    },
                )()
                packages.append(package)

            output = temporary_root / "output"
            with patch.object(
                collect_licenses_module,
                "_bundled_distributions",
                return_value=packages,
            ):
                collect_licenses_module.collect_licenses(output)

            self.assertTrue((output / "LICENSE").is_file())
            self.assertTrue((output / "THIRD_PARTY_NOTICES.md").is_file())
            python_licenses = list((output / "licenses").glob("python-*"))
            self.assertEqual(len(python_licenses), 1)
            python_license = python_licenses[0] / "LICENSE.txt"
            self.assertIn(
                "Python Software Foundation",
                python_license.read_text(encoding="utf-8"),
            )
            for package_name in package_names:
                copied_license = (
                    output
                    / "licenses"
                    / f"{package_name.lower()}-1.2.3"
                    / "LICENSE"
                )
                self.assertEqual(
                    copied_license.read_text(encoding="utf-8"),
                    f"{package_name} license",
                )

    def test_windows_archive_keeps_executable_and_replaceable_dlls_together(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            app_dir = root / "YouToDow"
            (app_dir / "_internal").mkdir(parents=True)
            (app_dir / "YouToDow.exe").write_bytes(b"exe")
            (app_dir / "_internal" / "Qt6Core.dll").write_bytes(b"dll")
            (app_dir / "THIRD_PARTY_NOTICES.md").write_text(
                "Notices",
                encoding="utf-8",
            )
            archive_path = root / "windows.zip"

            windows_builder.archive_package(
                app_dir,
                archive_path,
                "YouToDow-0.1.0-windows-x64",
            )

            with ZipFile(archive_path) as archive:
                self.assertEqual(
                    set(archive.namelist()),
                    {
                        "YouToDow-0.1.0-windows-x64/YouToDow.exe",
                        "YouToDow-0.1.0-windows-x64/_internal/Qt6Core.dll",
                        "YouToDow-0.1.0-windows-x64/THIRD_PARTY_NOTICES.md",
                    },
                )


if __name__ == "__main__":
    unittest.main()
