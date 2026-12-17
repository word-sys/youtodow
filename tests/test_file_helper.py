import unittest

from ytdownloader.utils.file_helper import format_filename


class FilenameTemplateTests(unittest.TestCase):
    def test_formats_supported_fields_and_sanitizes_result(self):
        filename = format_filename("{title} - {id}", " Video: / Demo ", "abc123")

        self.assertEqual(filename, "Video Demo - abc123")

    def test_rejects_unknown_template_fields(self):
        with self.assertRaisesRegex(ValueError, "Invalid filename template"):
            format_filename("{title} - {channel}", "Video", "abc123")

    def test_rejects_field_access_and_format_specifiers(self):
        for template in ("{title.__class__}", "{title!r}", "{title:>10}"):
            with self.subTest(template=template), self.assertRaisesRegex(
                ValueError,
                "Invalid filename template",
            ):
                format_filename(template, "Video", "abc123")


if __name__ == "__main__":
    unittest.main()
