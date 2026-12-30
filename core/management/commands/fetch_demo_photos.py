"""Download the Unsplash demo photos (run on the server, which has internet).

    manage.py fetch_demo_photos            # download what is missing
    manage.py fetch_demo_photos --review   # also make a contact sheet at MEDIA_ROOT/demo-photos-review.jpg
"""
import time
import urllib.request
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from PIL import Image, ImageDraw

from .demo_photo_sources import HERO, PHOTOS, U


def folder():
    return Path(getattr(settings, "DEMO_PHOTOS_DIR", "") or Path(settings.BASE_DIR) / "demo_photos_real")


class Command(BaseCommand):
    help = "Download the free Unsplash photos used by the demo data."

    def add_arguments(self, parser):
        parser.add_argument("--review", action="store_true")

    def handle(self, *args, **opts):
        out = folder()
        out.mkdir(parents=True, exist_ok=True)
        got = skipped = failed = 0
        todo = {g: list(ids) for g, ids in PHOTOS.items()}
        for g, pid in HERO.values():
            if pid not in todo.setdefault(g, []):
                todo[g].append(pid)
        for group, ids in todo.items():
            for pid in ids:
                path = out / f"{group}_{pid}.jpg"
                if path.exists() and path.stat().st_size > 20000:
                    skipped += 1
                    continue
                try:
                    req = urllib.request.Request(U.format(pid), headers={"User-Agent": "Jolshiri demo seeder"})
                    data = urllib.request.urlopen(req, timeout=30).read()
                    im = Image.open(BytesIO(data)).convert("RGB")
                    if im.width < 800:
                        raise ValueError("too small")
                    im.thumbnail((1600, 1000))
                    im.save(path, "JPEG", quality=80, progressive=True)
                    got += 1
                    time.sleep(0.2)  # be polite to the image server
                except Exception as e:
                    failed += 1
                    self.stdout.write(f"  skipped {group} {pid}: {str(e)[:60]}")
        self.stdout.write(self.style.SUCCESS(f"Demo photos: {got} downloaded, {skipped} already there, {failed} failed -> {out}"))
        self.hero(out)
        if opts["review"]:
            self.sheet(out)

    def hero(self, out):
        """Copy the hero photos where the landing page looks for them (MEDIA_ROOT/site/hero-*.jpg)."""
        dest = Path(settings.MEDIA_ROOT) / "site"
        dest.mkdir(parents=True, exist_ok=True)
        for slot, (group, pid) in HERO.items():
            src = out / f"{group}_{pid}.jpg"
            if src.exists():
                im = Image.open(src).convert("RGB")
                im.thumbnail((1600, 1100) if slot == "main" else (900, 700))
                im.save(dest / f"hero-{slot}.jpg", "JPEG", quality=84, progressive=True)
        self.stdout.write("Hero photos ready" if (dest / "hero-main.jpg").exists() else "Hero photos missing: illustrations stay")

    def sheet(self, out):
        files = sorted(out.glob("*.jpg"))
        cols, w, h = 8, 240, 150
        rows = (len(files) + cols - 1) // cols
        img = Image.new("RGB", (cols * w, rows * (h + 18)), "white")
        d = ImageDraw.Draw(img)
        for i, f in enumerate(files):
            t = Image.open(f)
            t.thumbnail((w - 4, h))
            x, y = (i % cols) * w, (i // cols) * (h + 18)
            img.paste(t, (x + 2, y))
            d.text((x + 3, y + h + 2), f.stem[:38], fill=(0, 0, 0))
        dest = Path(settings.MEDIA_ROOT) / "demo-photos-review.jpg"
        img.save(dest, quality=70)
        self.stdout.write(f"Contact sheet: {settings.MEDIA_URL}demo-photos-review.jpg")
