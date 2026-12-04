import mimetypes
from urllib.parse import quote

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible


@deconstructible
class DatabaseMediaStorage(Storage):
    """
    Custom Django Storage backend yang menyimpan file media langsung di
    database (Supabase PostgreSQL) melalui model app.models.MediaFile.

    Cocok untuk deployment serverless read-only seperti Vercel agar upload
    gambar/file tidak pernah gagal dengan OSError [Errno 30] Read-only file system
    dan tetap persisten di semua instance.
    """

    def _get_model(self):
        from app.models import MediaFile
        return MediaFile

    def _normalize_name(self, name):
        if not name:
            return ''
        return str(name).replace('\\', '/').lstrip('/')

    def _open(self, name, mode='rb'):
        normalized = self._normalize_name(name)
        MediaFile = self._get_model()
        obj = MediaFile.objects.filter(name=normalized).first()
        if obj is None:
            raise FileNotFoundError(f"Media file '{normalized}' not found in database.")
        return ContentFile(bytes(obj.data), name=normalized)

    def _save(self, name, content):
        normalized = self._normalize_name(name)

        # Pastikan pointer file berada di awal (ImageField validator sering membaca header lebih dulu)
        if hasattr(content, 'seek'):
            try:
                content.seek(0)
            except Exception:
                pass

        raw_bytes = content.read()
        if isinstance(raw_bytes, str):
            raw_bytes = raw_bytes.encode('utf-8')

        content_type = getattr(content, 'content_type', None)
        if not content_type:
            guessed_type, _ = mimetypes.guess_type(normalized)
            content_type = guessed_type or 'application/octet-stream'

        MediaFile = self._get_model()
        MediaFile.objects.update_or_create(
            name=normalized,
            defaults={
                'content_type': content_type,
                'data': raw_bytes,
                'size': len(raw_bytes),
            },
        )
        return normalized

    def delete(self, name):
        normalized = self._normalize_name(name)
        if not normalized:
            return
        MediaFile = self._get_model()
        MediaFile.objects.filter(name=normalized).delete()

    def exists(self, name):
        normalized = self._normalize_name(name)
        if not normalized:
            return False
        MediaFile = self._get_model()
        return MediaFile.objects.filter(name=normalized).exists()

    def size(self, name):
        normalized = self._normalize_name(name)
        MediaFile = self._get_model()
        obj = MediaFile.objects.filter(name=normalized).only('size').first()
        if obj is None:
            raise FileNotFoundError(f"Media file '{normalized}' not found in database.")
        return obj.size

    def url(self, name):
        normalized = self._normalize_name(name)
        media_url = getattr(settings, 'MEDIA_URL', '/media/')
        if not media_url.endswith('/'):
            media_url += '/'
        return f"{media_url}{quote(normalized, safe='/')}"

    def get_created_time(self, name):
        normalized = self._normalize_name(name)
        MediaFile = self._get_model()
        obj = MediaFile.objects.filter(name=normalized).only('created_at').first()
        if obj is None:
            raise FileNotFoundError(f"Media file '{normalized}' not found in database.")
        return obj.created_at

    def get_modified_time(self, name):
        normalized = self._normalize_name(name)
        MediaFile = self._get_model()
        obj = MediaFile.objects.filter(name=normalized).only('updated_at').first()
        if obj is None:
            raise FileNotFoundError(f"Media file '{normalized}' not found in database.")
        return obj.updated_at
