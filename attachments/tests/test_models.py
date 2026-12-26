import os
import tempfile
from unittest import mock

from django.test import TestCase, override_settings

from ..models import Attachment, attachment_upload
from .testapp.models import TestModel


class FilenameSchemeTestCase(TestCase):
    def setUp(self):
        self.media = tempfile.TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        override = override_settings(MEDIA_ROOT=self.media.name)
        override.enable()
        self.addCleanup(override.disable)
        self.obj = TestModel.objects.create(pk=1, title="test")
        self.attachment = Attachment()
        self.attachment.content_object = self.obj

    def upload(self, filename):
        return attachment_upload(self.attachment, filename)

    def test_default_scheme_keeps_names(self):
        self.assertEqual(
            self.upload("Ünicode Filename 🙂.jpg"),
            "attachments/testapp_testmodel/1/Ünicode Filename 🙂.jpg",
        )

    def test_safe_scheme_keeps_utf8_names(self):
        with override_settings(ATTACHMENTS_FILENAME_SCHEME="safe"):
            with mock.patch(
                "attachments.models.sys.getfilesystemencoding",
                return_value="utf-8",
            ):
                self.assertEqual(
                    self.upload("Ünicode Filename 🙂.jpg"),
                    "attachments/testapp_testmodel/1/Ünicode Filename 🙂.jpg",
                )

    def test_safe_folds_accents_on_ascii_filesystem(self):
        with override_settings(ATTACHMENTS_FILENAME_SCHEME="safe"):
            with mock.patch(
                "attachments.models.sys.getfilesystemencoding",
                return_value="ascii",
            ):
                self.assertEqual(
                    self.upload("Ünicode Filename 🙂.jpg"),
                    "attachments/testapp_testmodel/1/Unicode Filename.jpg",
                )

    def test_safe_replaces_non_ascii_on_ascii_filesystem(self):
        with override_settings(ATTACHMENTS_FILENAME_SCHEME="safe"):
            with mock.patch(
                "attachments.models.sys.getfilesystemencoding",
                return_value="ascii",
            ):
                self.assertEqual(
                    self.upload("Screenshot_2021-12-07 Плащане.png"),
                    "attachments/testapp_testmodel/1/Screenshot_2021-12-07.png",
                )

    def test_safe_non_ascii_only_gets_fallback(self):
        with override_settings(ATTACHMENTS_FILENAME_SCHEME="safe"):
            with mock.patch(
                "attachments.models.sys.getfilesystemencoding",
                return_value="ascii",
            ):
                self.assertEqual(
                    self.upload("файл.фото"),
                    "attachments/testapp_testmodel/1/attachment",
                )

    def test_original_scheme_bypasses_folding(self):
        with override_settings(ATTACHMENTS_FILENAME_SCHEME="original"):
            self.assertEqual(
                self.upload("Ünicode 🙂.jpg"),
                "attachments/testapp_testmodel/1/Ünicode 🙂.jpg",
            )

    def test_ascii_scheme_always_folds(self):
        with override_settings(ATTACHMENTS_FILENAME_SCHEME="ascii"):
            self.assertEqual(
                self.upload("Ünicode 🙂.jpg"),
                "attachments/testapp_testmodel/1/Unicode.jpg",
            )

    def test_uuid_scheme_keeps_extension_only(self):
        with override_settings(ATTACHMENTS_FILENAME_SCHEME="uuid"):
            name = self.upload("Ünicode 🙂.JPG")
            prefix = "attachments/testapp_testmodel/1/"
            self.assertTrue(name.startswith(prefix))
            tail = name[len(prefix):]
            self.assertRegex(tail, r"^[0-9a-f]{32}\.JPG$")

    def test_unknown_scheme_raises(self):
        with override_settings(ATTACHMENTS_FILENAME_SCHEME="bogus"):
            with self.assertRaises(ValueError):
                self.upload("a.txt")

    def test_collision_gets_counter_suffix(self):
        folder = os.path.join(
            self.media.name, "attachments", "testapp_testmodel", "1"
        )
        os.makedirs(folder)
        for existing in ("report.pdf", "report_1.pdf"):
            open(os.path.join(folder, existing), "w").close()
        with override_settings(ATTACHMENTS_FILENAME_SCHEME="original"):
            self.assertEqual(
                self.upload("report.pdf"),
                "attachments/testapp_testmodel/1/report_2.pdf",
            )

    def test_collision_after_folding_gets_counter_suffix(self):
        folder = os.path.join(
            self.media.name, "attachments", "testapp_testmodel", "1"
        )
        os.makedirs(folder)
        open(os.path.join(folder, "Unicode.jpg"), "w").close()
        with override_settings(ATTACHMENTS_FILENAME_SCHEME="safe"):
            with mock.patch(
                "attachments.models.sys.getfilesystemencoding",
                return_value="ascii",
            ):
                self.assertEqual(
                    self.upload("Ünicode 🙂.jpg"),
                    "attachments/testapp_testmodel/1/Unicode_1.jpg",
                )
