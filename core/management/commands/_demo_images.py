"""Demo pictures for listings, stays and projects.

Real photos (free Unsplash photos downloaded by `manage.py fetch_demo_photos`) are used when they are on disk;
otherwise the architectural illustrations in demo_photos/ (rendered by tools/render_demo_photos.py).
"""
from io import BytesIO
from pathlib import Path

PHOTOS = Path(__file__).resolve().parent / "demo_photos"
SETS = {
    "plot": ["plot"], "building": ["exterior"], "exterior": ["exterior"], "construction": ["construction"],
    "living": ["living"], "bedroom": ["bedroom"], "kitchen": ["kitchen"],
    "bathroom": ["bathroom"], "dining": ["dining"],
    "flat": ["living", "bedroom", "kitchen", "exterior"], "stay": ["living", "bedroom", "kitchen"],
}
FALLBACK = {"bathroom": "bedroom", "dining": "living"}  # the illustrations have no bathroom or dining room
_cache = {}


def _real_dir():
    try:
        from django.conf import settings
        from .fetch_demo_photos import folder
        if not settings.configured:
            return None
        d = folder()
        return d if d.is_dir() else None
    except Exception:
        return None


def _files(group):
    if group in _cache:
        return _cache[group]
    real = _real_dir()
    files = sorted(real.glob(f"{group}_*.jpg")) if real else []
    if not files:
        g = FALLBACK.get(group, group)
        files = sorted(PHOTOS.glob(f"{g}_*.jpg"), key=lambda p: int(p.stem.split("_")[1]))
    _cache[group] = files
    return files


def picture(kind, seed, w=None, h=None):
    """A JPEG as a file-like object; the same (kind, seed) always gives the same picture."""
    groups = SETS.get(kind, ["exterior"])
    group = groups[seed % len(groups)] if len(groups) > 1 else groups[0]
    files = _files(group)
    idx = (seed // len(groups) if len(groups) > 1 else seed) % len(files)
    buf = BytesIO(files[idx].read_bytes())
    buf.name = "photo.jpg"
    return buf


def photo_set(kind, n):
    """A believable set of photos for one property."""
    if kind == "plot":
        return [picture("plot", n), picture("plot", n + 7), picture("exterior", n + 3)]
    if kind == "building":
        return [picture("exterior", n), picture("exterior", n + 11), picture("living", n), picture("kitchen", n),
                picture("bathroom", n)]
    order = [["living", "bedroom", "kitchen", "bathroom", "dining", "exterior"],
             ["exterior", "living", "dining", "bedroom", "kitchen", "bathroom"],
             ["bedroom", "living", "kitchen", "bathroom", "exterior"],
             ["kitchen", "dining", "living", "bedroom", "bathroom"]][n % 4]
    return [picture(k, n * 3 + j) for j, k in enumerate(order)]
