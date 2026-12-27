"""Message text is encrypted at rest (SRS MSG-10) with a key derived from settings."""
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


def _fernet():
    key = getattr(settings, "MESSAGE_KEY", None) or settings.SECRET_KEY
    digest = hashlib.sha256(f"jolshiri-messages:{key}".encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt(text):
    return _fernet().encrypt((text or "").encode()).decode() if text else ""


def decrypt(token):
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode()).decode()
    except (InvalidToken, ValueError):
        return "[message cannot be read]"
