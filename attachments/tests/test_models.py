import mock
from django.test import SimpleTestCase

from ..models import _filesystem_safe_filename, attachment_upload


class FilesystemSafeFilenameTestCase(SimpleTestCase):
    def test_utf8_filesystem_keeps_name(self):
        with mock.patch(
            "attachments.models.sys.getfilesystemencoding",
            return_value="utf-8",
        ):
            self.assertEqual(
                _filesystem_safe_filename("Ünicode Filename 🙂.jpg"),
                "Ünicode Filename 🙂.jpg",
            )

    def test_ascii_filesystem_folds_accents(self):
        with mock.patch(
            "attachments.models.sys.getfilesystemencoding",
            return_value="ascii",
        ):
            self.assertEqual(
                _filesystem_safe_filename("Ünicode Filename 🙂.jpg"),
                "Unicode Filename.jpg",
            )

    def test_ascii_filesystem_replaces_non_ascii(self):
        with mock.patch(
            "attachments.models.sys.getfilesystemencoding",
            return_value="ascii",
        ):
            self.assertEqual(
                _filesystem_safe_filename(
                    "Screenshot_2021-12-07 Плащане.png"
                ),
                "Screenshot_2021-12-07.png",
            )

    def test_ascii_filesystem_non_ascii_only_gets_fallback(self):
        with mock.patch(
            "attachments.models.sys.getfilesystemencoding",
            return_value="ascii",
        ):
            self.assertEqual(
                _filesystem_safe_filename("файл.фото"), "attachment"
            )

    def test_attachment_upload_uses_safe_name(self):
        fake_obj = mock.Mock()
        fake_obj.content_object._meta.app_label = "testapp"
        fake_obj.content_object._meta.object_name = "TestModel"
        fake_obj.content_object.pk = 1
        with mock.patch(
            "attachments.models.sys.getfilesystemencoding",
            return_value="ascii",
        ):
            self.assertEqual(
                attachment_upload(fake_obj, "Ünicode Filename 🙂.jpg"),
                "attachments/testapp_testmodel/1/Unicode Filename.jpg",
            )
