"""Demo pictures for listings, stays and projects.

The pictures in demo_photos/ are architectural illustrations rendered by tools/render_demo_photos.py,
so no stock photos (and no licences) are needed. Only Pillow-free file reads happen here.
"""
from io import BytesIO
from pathlib import Path

PHOTOS = Path(__file__).resolve().parent / "demo_photos"
SETS = {
    "plot": ["plot"],
    "building": ["exterior"],
    "flat": ["living", "bedroom", "kitchen", "exterior"],
    "stay": ["living", "bedroom", "kitchen"],
    "construction": ["construction"],
    "exterior": ["exterior"],
    "living": ["living"],
    "bedroom": ["bedroom"],
    "kitchen": ["kitchen"],
}


def _files(group):
    return sorted(PHOTOS.glob(f"{group}_*.jpg"), key=lambda p: int(p.stem.split("_")[1]))


def picture(kind, seed, w=None, h=None):
    """A JPEG as a file-like object; the same (kind, seed) always gives the same picture."""
    groups = SETS.get(kind, ["exterior"])
    group = groups[seed % len(groups)] if kind in ("flat", "stay") else groups[0]
    files = _files(group)
    data = files[(seed // max(1, len(groups)) if kind in ("flat", "stay") else seed) % len(files)].read_bytes()
    buf = BytesIO(data)
    buf.name = "photo.jpg"
    return buf


def photo_set(kind, n):
    """A believable set of photos for one property: outside first for buildings, the living room first for flats."""
    if kind == "plot":
        return [picture("plot", n), picture("exterior", n + 1), picture("plot", n + 3)]
    if kind == "building":
        return [picture("exterior", n), picture("exterior", n + 5), picture("living", n), picture("kitchen", n)]
    order = [["living", "bedroom", "kitchen", "exterior"], ["exterior", "living", "bedroom", "kitchen"],
             ["bedroom", "living", "kitchen", "exterior"], ["kitchen", "living", "bedroom", "exterior"]][n % 4]
    return [picture(k, n + j) for j, k in enumerate(order)]
