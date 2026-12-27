"""Simple drawn pictures for demo listings, so no stock photos are needed."""
import random
from io import BytesIO

from PIL import Image, ImageDraw, ImageFilter


def _sky(d, w, h, top, bottom):
    for y in range(h):
        t = y / h
        c = tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3))
        d.line([(0, y), (w, y)], fill=c)


def picture(kind, seed, w=1280, h=720):
    r = random.Random(seed)
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    _sky(d, w, h, (150, 196, 222), (222, 236, 240))
    ground = int(h * (0.62 if kind != "flat" else 0.8))
    d.rectangle([0, ground, w, h], fill=(124, 160, 104))
    if kind == "plot":
        # lake, trees and a marked plot
        d.ellipse([w * .55, ground - 20, w * 1.2, ground + 60], fill=(120, 170, 190))
        for i in range(14):
            x = r.randint(0, w)
            s = r.randint(26, 46)
            d.rectangle([x - 3, ground - s, x + 3, ground], fill=(92, 70, 50))
            d.ellipse([x - s * .7, ground - s * 2, x + s * .7, ground - s * .7], fill=(70 + r.randint(0, 30), 120, 76))
        d.polygon([(w * .18, h * .95), (w * .34, ground + 30), (w * .7, ground + 30), (w * .84, h * .95)],
                  fill=(200, 184, 140), outline=(255, 255, 255))
        for x in range(int(w * .18), int(w * .84), 26):
            d.line([(x, h * .95), (x + 12, h * .95)], fill=(255, 255, 255), width=4)
    elif kind == "building":
        x = 60
        while x < w - 60:
            bw = r.randint(170, 280)
            floors = r.randint(6, 10)
            fh = int((ground - 80) / 11)
            top = ground - floors * fh
            col = r.choice([(240, 236, 226), (214, 206, 190), (196, 210, 206), (230, 222, 206)])
            d.rectangle([x, top, x + bw, ground], fill=col)
            for f in range(floors):
                for c in range(3):
                    wx = x + 18 + c * (bw - 36) / 3
                    d.rectangle([wx, top + f * fh + 10, wx + (bw - 36) / 3 - 14, top + f * fh + fh - 8],
                                fill=(88, 128, 146))
            x += bw + r.randint(20, 50)
    else:
        _sky(d, w, h, (242, 236, 224), (230, 222, 206))
        d.rectangle([0, ground, w, h], fill=(196, 160, 116))
        d.rectangle([w * .6, h * .12, w * .9, h * .55], fill=(168, 208, 222), outline=(255, 255, 255), width=10)
        d.line([(w * .75, h * .12), (w * .75, h * .55)], fill=(255, 255, 255), width=8)
        d.rounded_rectangle([w * .08, h * .5, w * .52, h * .66], 18, fill=(63, 111, 98))
        d.rounded_rectangle([w * .06, h * .6, w * .54, h * .8], 18, fill=(47, 90, 78))
        d.rectangle([w * .2, h * .14, w * .38, h * .38], fill=(217, 142, 95))
        d.ellipse([w * .62, h * .66, w * .76, h * .76], fill=(120, 90, 60))
    img = img.filter(ImageFilter.SMOOTH)
    out = BytesIO()
    img.save(out, "JPEG", quality=82)
    out.seek(0)
    out.name = "demo.jpg"
    return out
