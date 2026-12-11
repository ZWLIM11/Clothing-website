from django.core.files.base import ContentFile
from django.core.files.storage import Storage

from .models import StoredUpload


class DatabaseFileStorage(Storage):
    """Keep pilot uploads durable on hosts with an ephemeral filesystem."""

    def _open(self, name, mode="rb"):
        try:
            record = StoredUpload.objects.get(name=name)
        except StoredUpload.DoesNotExist as exc:
            raise FileNotFoundError(name) from exc
        return ContentFile(bytes(record.content), name=name)

    def _save(self, name, content):
        StoredUpload.objects.create(name=name, content=b"".join(content.chunks()))
        return name

    def exists(self, name):
        return StoredUpload.objects.filter(name=name).exists()

    def delete(self, name):
        StoredUpload.objects.filter(name=name).delete()

    def size(self, name):
        return len(self._open(name))
