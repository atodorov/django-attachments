import mock
import tempfile
from django.test import SimpleTestCase, override_settings

from ..models import attachment_upload


def fake_instance():
    fake_obj = mock.Mock()
    fake_obj.content_object._meta.app_label = "testapp"
    fake_obj.content_object._meta.object_name = "TestModel"
    fake_obj.content_object.pk = 1
    return fake_obj


class FilenameSchemeTestCase(SimpleTestCase):
    def setUp(self):
        self.media = tempfile.TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        override = override_settings(MEDIA_ROOT=self.media.name)
        override.enable()
        self.addCleanup(override.disable)

    def test_safe_is_default_and_keeps_utf8_names(self):
        with mock.patch(
            "attachments.models.sys.getfilesystemencoding",
            return_value="utf-8",
        ):
            self.assertEqual(
                attachment_upload(fake_instance(), "Ünicode Filename 🙂.jpg"),
                "attachments/testapp_testmodel/1/Ünicode Filename 🙂.jpg",
            )

    def test_safe_folds_accents_on_ascii_filesystem(self):
        with mock.patch(
            "attachments.models.sys.getfilesystemencoding",
            return_value="ascii",
        ):
            self.assertEqual(
                attachment_upload(fake_instance(), "Ünicode Filename 🙂.jpg"),
                "attachments/testapp_testmodel/1/Unicode Filename.jpg",
            )

    def test_safe_replaces_non_ascii_on_ascii_filesystem(self):
        with mock.patch(
            "attachments.models.sys.getfilesystemencoding",
            return_value="ascii",
        ):
            self.assertEqual(
                attachment_upload(
                    fake_instance(), "Screenshot_2021-12-07 Плащане.png"
                ),
                "attachments/testapp_testmodel/1/Screenshot_2021-12-07.png",
            )

    def test_safe_non_ascii_only_gets_fallback(self):
        with mock.patch(
            "attachments.models.sys.getfilesystemencoding",
            return_value="ascii",
        ):
            self.assertEqual(
                attachment_upload(fake_instance(), "файл.фото"),
                "attachments/testapp_testmodel/1/attachment",
            )

    def test_original_scheme_bypasses_folding(self):
        with override_settings(ATTACHMENTS_FILENAME_SCHEME="original"):
            with mock.patch(
                "attachments.models.sys.getfilesystemencoding",
                return_value="ascii",
            ):
                self.assertEqual(
                    attachment_upload(fake_instance(), "Ünicode 🙂.jpg"),
                    "attachments/testapp_testmodel/1/Ünicode 🙂.jpg",
                )

    def test_ascii_scheme_always_folds(self):
        with override_settings(ATTACHMENTS_FILENAME_SCHEME="ascii"):
            with mock.patch(
                "attachments.models.sys.getfilesystemencoding",
                return_value="utf-8",
            ):
                self.assertEqual(
                    attachment_upload(fake_instance(), "Ünicode 🙂.jpg"),
                    "attachments/testapp_testmodel/1/Unicode.jpg",
                )

    def test_uuid_scheme_keeps_extension_only(self):
        with override_settings(ATTACHMENTS_FILENAME_SCHEME="uuid"):
            name = attachment_upload(fake_instance(), "Ünicode 🙂.JPG")
            prefix = "attachments/testapp_testmodel/1/"
            self.assertTrue(name.startswith(prefix))
            tail = name[len(prefix):]
            self.assertRegex(tail, r"^[0-9a-f]{32}\.JPG$")

    def test_unknown_scheme_raises(self):
        with override_settings(ATTACHMENTS_FILENAME_SCHEME="bogus"):
            with self.assertRaises(ValueError):
                attachment_upload(fake_instance(), "a.txt")

    def test_collision_gets_counter_suffix(self):
        import os

        folder = os.path.join(
            self.media.name, "attachments", "testapp_testmodel", "1"
        )
        os.makedirs(folder)
        for existing in ("report.pdf", "report_1.pdf"):
            open(os.path.join(folder, existing), "w").close()
        with override_settings(ATTACHMENTS_FILENAME_SCHEME="original"):
            self.assertEqual(
                attachment_upload(fake_instance(), "report.pdf"),
                "attachments/testapp_testmodel/1/report_2.pdf",
            )

    def test_collision_after_folding_gets_counter_suffix(self):
        import os

        folder = os.path.join(
            self.media.name, "attachments", "testapp_testmodel", "1"
        )
        os.makedirs(folder)
        open(os.path.join(folder, "Unicode.jpg"), "w").close()
        with mock.patch(
            "attachments.models.sys.getfilesystemencoding",
            return_value="ascii",
        ):
            self.assertEqual(
                attachment_upload(fake_instance(), "Ünicode 🙂.jpg"),
                "attachments/testapp_testmodel/1/Unicode_1.jpg",
            )
