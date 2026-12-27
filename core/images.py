"""Image helpers: resize, strip location data, and a small hash to spot repeated photos."""
from io import BytesIO

from django.core.files.base import ContentFile
from PIL import Image, ImageOps


def clean_image(uploaded, max_side=1600, quality=84):
    """Return (ContentFile, average_hash). Rotates by EXIF, drops all metadata (SRS SEC-06)."""
    img = Image.open(uploaded)
    img = ImageOps.exif_transpose(img)
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    img.thumbnail((max_side, max_side))
    out = BytesIO()
    img.save(out, "JPEG", quality=quality, optimize=False, progressive=True)
    return ContentFile(out.getvalue()), average_hash(img)


def average_hash(img, size=8):
    small = img.convert("L").resize((size, size))
    px = list(small.getdata())
    avg = sum(px) / len(px)
    bits = "".join("1" if p >= avg else "0" for p in px)
    return f"{int(bits, 2):016x}"


def hamming(a, b):
    try:
        return bin(int(a, 16) ^ int(b, 16)).count("1")
    except (TypeError, ValueError):
        return 64
