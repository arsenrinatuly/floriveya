from urllib.parse import quote

from django.core.files.base import ContentFile
from django.core.files.storage import Storage

from .models import MediaAsset


class DatabaseMediaStorage(Storage):
    def _open(self, name, mode="rb"):
        try:
            asset = MediaAsset.objects.get(pk=name)
        except MediaAsset.DoesNotExist as error:
            raise FileNotFoundError(name) from error
        return ContentFile(bytes(asset.content), name=name)

    def _save(self, name, content):
        MediaAsset.objects.create(name=name, content=content.read())
        return name

    def exists(self, name):
        return MediaAsset.objects.filter(pk=name).exists()

    def delete(self, name):
        MediaAsset.objects.filter(pk=name).delete()

    def size(self, name):
        return len(MediaAsset.objects.get(pk=name).content)

    def url(self, name):
        return "/media/" + quote(name)
