from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


@deconstructible
class PrivateStorage(FileSystemStorage):
    """Files that must never be reachable by a public URL."""

    def __init__(self, **kwargs):
        kwargs.setdefault("location", settings.PRIVATE_MEDIA_ROOT)
        kwargs.setdefault("base_url", None)
        super().__init__(**kwargs)


private_storage = PrivateStorage()

ALLOWED_DOC_EXT = ["pdf", "jpg", "jpeg", "png", "webp"]
MAX_DOC_MB = 10


from django.contrib.staticfiles.storage import ManifestStaticFilesStorage  # noqa: E402


class VersionedStaticStorage(ManifestStaticFilesStorage):
    """Static files get a content hash in their name (ui.3f9a1c0d.css), so phones never keep an old
    stylesheet after an update, while unchanged files stay cached for a long time."""

    manifest_strict = False  # a missing entry falls back to the plain name instead of a server error
