from __future__ import unicode_literals

import os
import re
import sys
import unicodedata
import uuid

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.files.storage import default_storage
from django.db import models
from django.utils.translation import gettext_lazy as _
from six import python_2_unicode_compatible


FILENAME_SCHEMES = ("original", "safe", "ascii", "uuid")


def _to_ascii(value):
    folded = unicodedata.normalize("NFKD", value)
    return folded.encode("ascii", "ignore").decode("ascii")


def _filesystem_safe_filename(filename):
    """
    Return a filename that can be stored by the local filesystem.

    With a UTF-8 filesystem encoding the name is returned unchanged. On
    hosts whose filesystem encoding cannot represent some of the
    characters (for example an ASCII locale), non-ASCII characters make
    ``os.stat()``/``os.open()`` raise ``UnicodeEncodeError``. In that case
    accents are folded to ASCII and any remaining non-ASCII characters are
    replaced with an underscore. The original extension is kept.
    """
    encoding = sys.getfilesystemencoding() or "utf-8"
    try:
        filename.encode(encoding)
        return filename
    except UnicodeEncodeError:
        pass
    return _ascii_filename(filename)


def _ascii_filename(filename):
    """Fold a filename to ASCII unconditionally."""
    root, ext = os.path.splitext(filename)
    root = re.sub(
        r"[^A-Za-z0-9._ -]+", "_", _to_ascii(root)
    ).strip(" ._")
    ext = re.sub(
        r"[^A-Za-z0-9.]+", "", _to_ascii(ext)
    ).strip(".")
    root = root or "attachment"
    if ext:
        return "{0}.{1}".format(root, ext)
    return root


def _uuid_filename(filename):
    """Return a random name that keeps the original extension."""
    _, ext = os.path.splitext(filename)
    # Keep the extension as uploaded when the filesystem can store it; only an
    # extension the filesystem encoding cannot represent is folded to ASCII.
    encoding = sys.getfilesystemencoding() or "utf-8"
    try:
        ext.encode(encoding)
    except UnicodeEncodeError:
        ext = re.sub(r"[^A-Za-z0-9.]+", "", _to_ascii(ext))
    return uuid.uuid4().hex + ext


def _collision_safe_name(storage, path):
    """Append a counter before the extension until ``path`` is free."""
    if not storage.exists(path):
        return path
    root, ext = os.path.splitext(path)
    counter = 1
    while storage.exists("{0}_{1}{2}".format(root, counter, ext)):
        counter += 1
    return "{0}_{1}{2}".format(root, counter, ext)


def _uploaded_filename(filename):
    scheme = getattr(settings, "ATTACHMENTS_FILENAME_SCHEME", "original")
    if scheme == "original":
        return filename
    if scheme == "ascii":
        return _ascii_filename(filename)
    if scheme == "uuid":
        return _uuid_filename(filename)
    if scheme == "safe":
        return _filesystem_safe_filename(filename)
    raise ValueError(
        "ATTACHMENTS_FILENAME_SCHEME must be one of {0!r}, got {1!r}".format(
            FILENAME_SCHEMES, scheme
        )
    )


def attachment_upload(instance, filename):
    """Stores the attachment in a "per module/appname/primary key" folder"""
    filename = _uploaded_filename(filename)
    path = "attachments/{app}_{model}/{pk}/{filename}".format(
        app=instance.content_object._meta.app_label,
        model=instance.content_object._meta.object_name.lower(),
        pk=instance.content_object.pk,
        filename=filename,
    )
    return _collision_safe_name(default_storage, path)


class AttachmentManager(models.Manager):
    def attachments_for_object(self, obj):
        object_type = ContentType.objects.get_for_model(obj)
        return self.filter(content_type__pk=object_type.id, object_id=obj.pk)


@python_2_unicode_compatible
class Attachment(models.Model):
    objects = AttachmentManager()

    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.CharField(db_index=True, max_length=64)
    content_object = GenericForeignKey("content_type", "object_id")
    creator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="created_attachments",
        verbose_name=_("creator"),
        on_delete=models.CASCADE,
    )
    attachment_file = models.FileField(
        _("attachment"), upload_to=attachment_upload
    )
    created = models.DateTimeField(_("created"), auto_now_add=True, db_index=True)
    modified = models.DateTimeField(_("modified"), auto_now=True, db_index=True)

    class Meta:
        verbose_name = _("attachment")
        verbose_name_plural = _("attachments")
        ordering = ["-created"]
        permissions = (
            ("delete_foreign_attachments", _("Can delete foreign attachments")),
        )

    def __str__(self):
        return _("{username} attached {filename}").format(
            username=self.creator.get_username(),
            filename=self.attachment_file.name,
        )

    @property
    def filename(self):
        return os.path.split(self.attachment_file.name)[1]

    def attach_to(self, new_object, update_path=False):
        """
            Attach to a new object and possibly move the actual file on disk!

            .. important::

                As long as path names are valid you can continue serving
                the files from their original path and not change it!
        """
        self.object_id = new_object.pk
        self.content_type = ContentType.objects.get_for_model(new_object)
        self.save()

        if update_path:
            old_path = self.attachment_file.path
            self.attachment_file.name = attachment_upload(self, self.filename)
            self.attachment_file.save()

            os.makedirs(
                os.path.dirname(self.attachment_file.path), exist_ok=True)
            os.rename(old_path, self.attachment_file.path)
