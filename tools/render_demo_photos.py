"""Render the demo photos used by seed_demo (dev-only tool; needs `pip install cairocffi`).

    python3 tools/render_demo_photos.py

Writes JPEGs into core/management/commands/demo_photos/. The server never runs this: the
pictures are committed, so seed_demo needs only Pillow.
"""
import math
import random
from io import BytesIO
from pathlib import Path

import cairocffi as cairo
from PIL import Image, ImageFilter

W, H = 1600, 1000
OUT = Path(__file__).resolve().parent.parent / "core" / "management" / "commands" / "demo_photos"


def hexc(h, a=1.0):
    h = h.lstrip("#")
    return (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255, a)


def mix(c1, c2, t):
    return tuple(c1[i] * (1 - t) + c2[i] * t for i in range(4))


def shade(c, f):
    return (min(1, c[0] * f), min(1, c[1] * f), min(1, c[2] * f), c[3])


SKIES = {
    "day": ["#5E9BCF", "#A9CDE6", "#E4EFF2"],
    "golden": ["#47709F", "#E9B98A", "#F8DDB6"],
    "dusk": ["#1B2544", "#5B4E7E", "#EE9C74"],
    "morning": ["#8DB7D3", "#CFE2EA", "#F1F2EA"],
}


def lin(ctx, x0, y0, x1, y1, stops):
    g = cairo.LinearGradient(x0, y0, x1, y1)
    for off, col in stops:
        g.add_color_stop_rgba(off, *col)
    return g


def rect(ctx, x, y, w, h, col):
    ctx.rectangle(x, y, w, h)
    ctx.set_source_rgba(*col) if isinstance(col, tuple) else ctx.set_source(col)
    ctx.fill()


def rrect(ctx, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    ctx.close_path()


def poly(ctx, pts, col):
    ctx.move_to(*pts[0])
    for p in pts[1:]:
        ctx.line_to(*p)
    ctx.close_path()
    ctx.set_source_rgba(*col) if isinstance(col, tuple) else ctx.set_source(col)
    ctx.fill()


def sky(ctx, mood, horizon):
    a, b, c = (hexc(x) for x in SKIES[mood])
    rect(ctx, 0, 0, W, horizon + 80, lin(ctx, 0, 0, 0, horizon, [(0, a), (0.62, b), (1, c)]))
    if mood in ("golden", "dusk"):
        sx = W * 0.78
        g = cairo.RadialGradient(sx, horizon - 40, 0, sx, horizon - 40, 520)
        g.add_color_stop_rgba(0, 1, 0.93, 0.78, 0.85)
        g.add_color_stop_rgba(0.12, 1, 0.84, 0.6, 0.45)
        g.add_color_stop_rgba(1, 1, 0.8, 0.6, 0)
        ctx.rectangle(0, 0, W, horizon)
        ctx.set_source(g)
        ctx.fill()
    r = random.Random(mood)
    for _ in range(7):  # soft clouds
        cx, cy, cw = r.uniform(0, W), r.uniform(60, horizon * 0.55), r.uniform(160, 380)
        alpha = 0.18 if mood != "dusk" else 0.1
        for k in range(5):
            ctx.save()
            ctx.translate(cx + k * cw * 0.18, cy + math.sin(k) * 8)
            ctx.scale(cw * 0.32, cw * 0.08)
            ctx.arc(0, 0, 1, 0, 2 * math.pi)
            ctx.restore()
            ctx.set_source_rgba(1, 1, 1, alpha)
            ctx.fill()


def skyline(ctx, horizon, col, r, density=26, hmax=150):
    x = -20
    while x < W:
        w = r.uniform(30, 90)
        h = r.uniform(30, hmax)
        rect(ctx, x, horizon - h, w, h + 2, col)
        x += w + r.uniform(4, 30)


def tree(ctx, x, base, s, dark, light, r):
    rect(ctx, x - s * 0.06, base - s * 0.9, s * 0.12, s * 0.9, hexc("#5B4636"))
    for k in range(6):
        ox, oy, rr = r.uniform(-0.45, 0.45) * s, -s * r.uniform(0.95, 1.6), s * r.uniform(0.32, 0.5)
        g = cairo.RadialGradient(x + ox - rr * 0.3, base + oy - rr * 0.4, rr * 0.1, x + ox, base + oy, rr)
        g.add_color_stop_rgba(0, *light)
        g.add_color_stop_rgba(1, *dark)
        ctx.arc(x + ox, base + oy, rr, 0, 2 * math.pi)
        ctx.set_source(g)
        ctx.fill()


def treeline(ctx, y, r, n, smin, smax, dark, light):
    xs = sorted(r.uniform(-40, W + 40) for _ in range(n))
    for x in xs:
        tree(ctx, x, y + r.uniform(-4, 4), r.uniform(smin, smax), dark, light, r)


def tower(ctx, x, base, w, floors, fh, mood, r, depth=None, facade="#EDE7DD"):
    """Modern residential tower in two-point-ish view: lit front face plus a darker side face."""
    depth = depth if depth is not None else w * 0.34
    top = base - floors * fh
    face = hexc(facade)
    side = shade(face, 0.72 if mood != "dusk" else 0.55)
    if mood == "dusk":
        face = shade(face, 0.62)
    skew = depth * 0.18
    poly(ctx, [(x + w, top), (x + w + depth, top - skew), (x + w + depth, base - skew), (x + w, base)], side)
    rect(ctx, x, top, w, base - top, lin(ctx, x, 0, x + w, 0, [(0, shade(face, 1.04)), (1, shade(face, 0.93))]))
    glass_top, glass_bot = {"day": ("#7FA8C4", "#3E6680"), "golden": ("#E8B98F", "#5F6E86"),
                            "dusk": ("#2B3350", "#1A2034"), "morning": ("#9DBFD1", "#4F7488")}[mood]
    cols = max(3, int(w // 46))
    pad = w * 0.06
    cw = (w - pad * 2) / cols
    for f in range(floors):
        fy = top + f * fh
        if f == 0:
            continue
        # glass band
        g = lin(ctx, 0, fy, 0, fy + fh, [(0, hexc(glass_top)), (1, hexc(glass_bot))])
        for c in range(cols):
            wx = x + pad + c * cw + 3
            lit = mood == "dusk" and r.random() < 0.55 or mood == "golden" and r.random() < 0.08
            col = lin(ctx, 0, fy, 0, fy + fh, [(0, hexc("#FFE3A8")), (1, hexc("#F3B867"))]) if lit else g
            rect(ctx, wx, fy + fh * 0.18, cw - 6, fh * 0.62, col)
            if not lit:  # sky reflection streak
                poly(ctx, [(wx + cw * 0.2, fy + fh * 0.18), (wx + cw * 0.42, fy + fh * 0.18),
                           (wx + cw * 0.24, fy + fh * 0.8), (wx + cw * 0.02, fy + fh * 0.8)], (1, 1, 1, 0.12))
        # balcony slab with shadow
        rect(ctx, x - 6, fy + fh * 0.8, w + 12, fh * 0.12, shade(face, 1.06))
        rect(ctx, x - 6, fy + fh * 0.92, w + 12, fh * 0.05, (0, 0, 0, 0.12))
        # glass rail
        rect(ctx, x - 4, fy + fh * 0.56, w + 8, fh * 0.24, (0.85, 0.93, 0.97, 0.16))
        # side windows
        for c in range(2):
            sx = x + w + depth * (0.18 + c * 0.42)
            sw = depth * 0.3
            poly(ctx, [(sx, fy + fh * 0.2 - skew * (sx - x - w) / depth),
                       (sx + sw, fy + fh * 0.2 - skew * (sx + sw - x - w) / depth),
                       (sx + sw, fy + fh * 0.78 - skew * (sx + sw - x - w) / depth),
                       (sx, fy + fh * 0.78 - skew * (sx - x - w) / depth)],
                 hexc("#FFD99A") if mood == "dusk" and r.random() < 0.4 else shade(hexc(glass_bot), 0.85))
    # vertical fins
    for c in range(cols + 1):
        rect(ctx, x + pad + c * cw - 3, top + fh, 6, base - top - fh, shade(face, 0.98))
    # lobby + crown
    rect(ctx, x, base - fh, w, fh, shade(face, 0.85))
    rect(ctx, x + w * 0.3, base - fh * 0.85, w * 0.4, fh * 0.85,
         hexc("#F5D49A") if mood in ("dusk", "golden") else hexc("#53718A"))
    rect(ctx, x - 8, top - fh * 0.35, w + 16, fh * 0.35, shade(face, 0.9))
    poly(ctx, [(x + w + 8, top - fh * 0.35), (x + w + depth + 8, top - fh * 0.35 - skew),
               (x + w + depth + 8, top - skew), (x + w + 8, top)], shade(side, 0.9))
    # warm sun edge
    if mood == "golden":
        rect(ctx, x, top, w, base - top, lin(ctx, x, 0, x + w, 0, [(0, (1, 0.8, 0.55, 0)), (1, (1, 0.78, 0.5, 0.22))]))


def water(ctx, y0, y1, mood):
    cols = {"day": ("#6E9FBC", "#2F5D74"), "golden": ("#B49A8E", "#355A70"),
            "dusk": ("#5F5278", "#1A2438"), "morning": ("#9DBCCB", "#4C7486")}[mood]
    rect(ctx, 0, y0, W, y1 - y0, lin(ctx, 0, y0, 0, y1, [(0, hexc(cols[0])), (1, hexc(cols[1]))]))


def reflect(surface, y0, y1, strength=0.55):
    """Mirror the band above y0 into the water below it, with ripple lines."""
    img = Image.frombuffer("RGBA", (W, H), bytes(surface.get_data()), "raw", "BGRA", 0, 1).convert("RGB")
    band = img.crop((0, max(0, y0 - (y1 - y0)), W, y0)).transpose(Image.FLIP_TOP_BOTTOM)
    band = band.resize((W, y1 - y0)).filter(ImageFilter.GaussianBlur(2.2))
    water = img.crop((0, y0, W, y1))
    mask = Image.linear_gradient("L").resize((W, y1 - y0)).point(lambda v: int((255 - v) * strength))
    water.paste(band, (0, 0), mask)
    img.paste(water, (0, y0))
    return img


def ripples(img, y0, y1, seed):
    r = random.Random(seed)
    from PIL import ImageDraw
    d = ImageDraw.Draw(img, "RGBA")
    for _ in range(260):
        y = r.uniform(y0 + 4, y1)
        t = (y - y0) / (y1 - y0)
        x = r.uniform(-50, W)
        ln = r.uniform(30, 160) * (0.4 + t)
        d.line([(x, y), (x + ln, y)], fill=(255, 255, 255, int(26 + 30 * t)), width=1 + int(t * 2))
    return img


def finish(img, grain=5, vignette=0.22, seed=0):
    img = img.convert("RGB")
    r = random.Random(seed)
    noise = Image.effect_noise((W, H), grain * 6).convert("RGB")
    img = Image.blend(img, noise, 0.025)
    v = Image.radial_gradient("L").resize((W, H))
    dark = Image.new("RGB", (W, H), (12, 18, 20))
    img = Image.composite(dark, img, v.point(lambda p: int(max(0, p - 130) * vignette * 2)))
    return img


def to_img(surface):
    return Image.frombuffer("RGBA", (W, H), bytes(surface.get_data()), "raw", "BGRA", 0, 1).convert("RGB")


# ---------------------------------------------------------------- exterior
def exterior(seed, mood):
    r = random.Random(seed)
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(s)
    horizon = int(H * 0.66)
    sky(ctx, mood, horizon)
    far = {"day": "#9DB6C6", "golden": "#B79E9B", "dusk": "#4B4565", "morning": "#B8CBD3"}[mood]
    skyline(ctx, horizon - 30, hexc(far, 0.9), r, hmax=120)
    treeline(ctx, horizon - 24, r, 46, 26, 46, hexc("#3E5B48"), hexc("#6F8F6A") if mood != "dusk" else hexc("#3A4A44"))
    facades = ["#EFE9DF", "#E6E1D8", "#F2EEE7", "#E3DCCF", "#DDE2E2"]
    n = r.choice([1, 2, 2, 3])
    xs = {1: [W * 0.34], 2: [W * 0.18, W * 0.56], 3: [W * 0.08, W * 0.4, W * 0.7]}[n]
    for i, x in enumerate(xs):
        floors = r.randint(13, 18)
        fh = r.uniform(32, 38)
        w = r.uniform(280, 360) if n < 3 else r.uniform(230, 280)
        tower(ctx, x, horizon + 18, w, floors, fh, mood, r, facade=r.choice(facades))
    # promenade + lawn
    rect(ctx, 0, horizon + 18, W, 26, lin(ctx, 0, horizon + 18, 0, horizon + 44,
                                       [(0, hexc("#7E9C6C")), (1, hexc("#5F7F55"))]) if mood != "dusk" else hexc("#2E3B36"))
    treeline(ctx, horizon + 40, r, 22, 34, 60, hexc("#2F4A39"), hexc("#5E8458") if mood != "dusk" else hexc("#33463C"))
    rect(ctx, 0, horizon + 40, W, 10, hexc("#CFC6B4") if mood != "dusk" else hexc("#4A4655"))
    y0 = horizon + 50
    water(ctx, y0, H, mood)
    s.flush()
    img = reflect(s, y0, H, 0.5 if mood != "dusk" else 0.62)
    img = ripples(img, y0, H, seed)
    return finish(img, seed=seed)


# ---------------------------------------------------------------- plot
def plot(seed, mood):
    r = random.Random(seed)
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(s)
    horizon = int(H * 0.34)
    sky(ctx, mood, horizon)
    skyline(ctx, horizon, hexc("#A6B7C0" if mood != "golden" else "#C4AEA2", 0.85), r, hmax=70)
    # far lake band
    rect(ctx, 0, horizon, W, 26, lin(ctx, 0, horizon, 0, horizon + 26, [(0, hexc("#8FB4C6")), (1, hexc("#5E8DA4"))]))
    treeline(ctx, horizon + 30, r, 60, 14, 26, hexc("#3F5E46"), hexc("#7A9A6C"))
    # fields in perspective
    rect(ctx, 0, horizon + 28, W, H, lin(ctx, 0, horizon + 28, 0, H, [(0, hexc("#8BA673")), (1, hexc("#5F8247"))]))
    vx, vy = W * 0.5, horizon - 40
    for k in range(-14, 15):  # field strips
        x = W * 0.5 + k * 160
        ctx.move_to(vx + (x - vx) * 0.08, horizon + 30)
        ctx.line_to(x, H)
        ctx.set_source_rgba(1, 1, 1, 0.05 if k % 2 else 0.0)
        ctx.set_line_width(40)
        ctx.stroke()
    # road
    poly(ctx, [(W * 0.47, horizon + 30), (W * 0.53, horizon + 30), (W * 1.05, H), (W * 0.55, H)],
         lin(ctx, 0, horizon, 0, H, [(0, hexc("#8D8A84")), (1, hexc("#57565A"))]))
    for t in [i / 14 for i in range(14)]:
        ya = horizon + 30 + (H - horizon - 30) * t ** 1.6
        yb = horizon + 30 + (H - horizon - 30) * (t + 0.03) ** 1.6
        xa = W * 0.5 + (W * 0.8 - W * 0.5) * (ya - horizon - 30) / (H - horizon - 30)
        xb = W * 0.5 + (W * 0.8 - W * 0.5) * (yb - horizon - 30) / (H - horizon - 30)
        poly(ctx, [(xa - 2 - t * 3, ya), (xa + 2 + t * 3, ya), (xb + 2 + t * 4, yb), (xb - 2 - t * 4, yb)],
             (1, 1, 1, 0.75))
    # the plot: sand parcel with white boundary pillars
    px0, px1, py0, py1 = W * 0.08, W * 0.46, horizon + 140, H * 0.92
    corners = [(px0 + 120, py0), (px1 - 30, py0), (px1 - 10, py1), (px0 - 40, py1)]
    poly(ctx, corners, lin(ctx, 0, py0, 0, py1, [(0, hexc("#D5C29A")), (1, hexc("#BFA678"))]))
    for i in range(4):
        a, b = corners[i], corners[(i + 1) % 4]
        for k in range(0, 21):
            t = k / 20
            x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            sc = 0.5 + (y - py0) / (py1 - py0)
            rect(ctx, x - 4 * sc, y - 22 * sc, 8 * sc, 22 * sc, hexc("#F6F4EE"))
            rect(ctx, x - 4 * sc, y - 22 * sc, 8 * sc, 5 * sc, hexc("#C0392B"))
    # signboard
    bx, by = px0 + 160, py0 + 120
    rect(ctx, bx, by, 6, 90, hexc("#4C4C4C"))
    rect(ctx, bx + 130, by, 6, 90, hexc("#4C4C4C"))
    rect(ctx, bx - 8, by - 4, 152, 64, hexc("#1B5E47"))
    rect(ctx, bx - 2, by + 2, 140, 52, hexc("#FFFFFF", 0.14))
    for k in range(3):
        rect(ctx, bx + 10, by + 12 + k * 14, 110 - k * 26, 6, (1, 1, 1, 0.85))
    treeline(ctx, H * 0.98, random.Random(seed + 1), 5, 70, 110, hexc("#2C4733"), hexc("#5D8350"))
    s.flush()
    return finish(to_img(s), seed=seed)


# ---------------------------------------------------------------- interiors
ROOMS = [
    dict(wall="#EAE4DA", floor="#B08A63", sofa="#3E5F55", accent="#C08A4A", rug="#D9D0C1"),
    dict(wall="#E7E9E6", floor="#9C7652", sofa="#B7AA97", accent="#2F5D63", rug="#CFC7B8"),
    dict(wall="#EFE8E0", floor="#C2A27E", sofa="#5A6B7C", accent="#B5643C", rug="#E4DCCD"),
    dict(wall="#E3E6E1", floor="#8C6B4E", sofa="#7A8A6B", accent="#D2A657", rug="#D6CCBB"),
]


def room_box(ctx, pal, vx, vy, bx0, by0, bx1, by1):
    wall = hexc(pal["wall"])
    # ceiling, side walls, floor
    poly(ctx, [(0, 0), (W, 0), (bx1, by0), (bx0, by0)], shade(wall, 1.04))
    poly(ctx, [(0, 0), (bx0, by0), (bx0, by1), (0, H)], lin(ctx, 0, 0, bx0, 0, [(0, shade(wall, 0.84)), (1, shade(wall, 0.95))]))
    poly(ctx, [(W, 0), (bx1, by0), (bx1, by1), (W, H)], lin(ctx, W, 0, bx1, 0, [(0, shade(wall, 0.8)), (1, shade(wall, 0.93))]))
    rect(ctx, bx0, by0, bx1 - bx0, by1 - by0, wall)
    fl = hexc(pal["floor"])
    poly(ctx, [(bx0, by1), (bx1, by1), (W, H), (0, H)], lin(ctx, 0, by1, 0, H, [(0, shade(fl, 0.92)), (1, shade(fl, 1.08))]))
    for k in range(-12, 13):  # planks converging to the vanishing point
        xb = W / 2 + k * 150
        xa = vx + (xb - vx) * (by1 - vy) / (H - vy)
        ctx.move_to(xa, by1)
        ctx.line_to(xb, H)
        ctx.set_source_rgba(0, 0, 0, 0.09)
        ctx.set_line_width(1.5)
        ctx.stroke()
    # skirting
    rect(ctx, bx0, by1 - 10, bx1 - bx0, 10, shade(wall, 0.9))


def window_view(ctx, x, y, w, h, mood, seed):
    r = random.Random(seed)
    a, b, c = (hexc(t) for t in SKIES[mood])
    rect(ctx, x, y, w, h, lin(ctx, 0, y, 0, y + h, [(0, a), (0.6, b), (1, c)]))
    hz = y + h * 0.62
    ctx.save()
    ctx.rectangle(x, y, w, h)
    ctx.clip()
    for _ in range(14):
        bw, bh = r.uniform(20, 60), r.uniform(30, h * 0.35)
        rect(ctx, x + r.uniform(0, w), hz - bh, bw, bh, hexc("#B9C6CC" if mood != "dusk" else "#4B4D66", 0.9))
    rect(ctx, x, hz, w, y + h - hz, lin(ctx, 0, hz, 0, y + h, [(0, hexc("#86A9BA")), (1, hexc("#5C8598"))]))
    for _ in range(18):
        tx = x + r.uniform(0, w)
        ctx.arc(tx, hz + 2, r.uniform(8, 18), 0, 2 * math.pi)
        ctx.set_source_rgba(*hexc("#4E6E55"))
        ctx.fill()
    ctx.restore()
    # frame + mullions
    ctx.set_source_rgba(*hexc("#F7F5F1"))
    ctx.set_line_width(12)
    ctx.rectangle(x, y, w, h)
    ctx.stroke()
    for k in range(1, 3):
        rect(ctx, x + w * k / 3 - 4, y, 8, h, hexc("#F7F5F1"))


def soft_shadow(ctx, cx, cy, rx, ry, a=0.22):
    g = cairo.RadialGradient(0, 0, 0, 0, 0, 1)
    g.add_color_stop_rgba(0, 0, 0, 0, a)
    g.add_color_stop_rgba(1, 0, 0, 0, 0)
    ctx.save()
    ctx.translate(cx, cy)
    ctx.scale(rx, ry)
    ctx.arc(0, 0, 1, 0, 2 * math.pi)
    ctx.set_source(g)
    ctx.fill()
    ctx.restore()


def plant(ctx, x, base, s, r):
    rrect(ctx, x - s * 0.22, base - s * 0.42, s * 0.44, s * 0.42, s * 0.06)
    ctx.set_source_rgba(*hexc("#D9D2C5"))
    ctx.fill()
    for _ in range(18):
        ang = r.uniform(-2.6, -0.5)
        ln = s * r.uniform(0.5, 1.1)
        ex, ey = x + math.cos(ang) * ln * 0.6, base - s * 0.42 + math.sin(ang) * ln
        ctx.save()
        ctx.translate((x + ex) / 2, (base - s * 0.42 + ey) / 2)
        ctx.rotate(ang + math.pi / 2)
        ctx.scale(s * 0.07, ln * 0.5)
        ctx.arc(0, 0, 1, 0, 2 * math.pi)
        ctx.restore()
        ctx.set_source_rgba(*mix(hexc("#2F5A3C"), hexc("#6C9A5A"), r.random()))
        ctx.fill()


def living(seed, mood):
    r = random.Random(seed)
    pal = ROOMS[seed % len(ROOMS)]
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(s)
    vx, vy = W * 0.5, H * 0.46
    bx0, by0, bx1, by1 = W * 0.2, H * 0.14, W * 0.8, H * 0.7
    room_box(ctx, pal, vx, vy, bx0, by0, bx1, by1)
    window_view(ctx, bx0 + 60, by0 + 40, (bx1 - bx0) * 0.56, (by1 - by0) * 0.62, mood, seed)
    # curtains
    for cx in (bx0 + 30, bx0 + 60 + (bx1 - bx0) * 0.56 + 6):
        rect(ctx, cx, by0 + 20, 34, (by1 - by0) * 0.74, lin(ctx, cx, 0, cx + 34, 0,
             [(0, hexc("#E9E2D6")), (0.5, hexc("#F6F1E9")), (1, hexc("#DCD3C4"))]))
    # wall art
    ax = bx1 - 190
    rect(ctx, ax, by0 + 70, 130, 170, hexc("#FBFAF7"))
    rect(ctx, ax + 12, by0 + 82, 106, 146, lin(ctx, 0, by0 + 82, 0, by0 + 228,
         [(0, hexc(pal["accent"])), (1, shade(hexc(pal["accent"]), 0.6))]))
    ctx.arc(ax + 65, by0 + 140, 26, 0, 2 * math.pi)
    ctx.set_source_rgba(1, 1, 1, 0.5)
    ctx.fill()
    # sunlight patch
    if mood in ("golden", "day", "morning"):
        poly(ctx, [(bx0 + 120, by1), (bx0 + 520, by1), (W * 0.62, H), (W * 0.06, H)], (1, 0.95, 0.82, 0.13))
    # rug
    poly(ctx, [(W * 0.3, by1 + 70), (W * 0.7, by1 + 70), (W * 0.84, H * 0.97), (W * 0.16, H * 0.97)], hexc(pal["rug"]))
    # sofa (front-facing, against back wall)
    sofa = hexc(pal["sofa"])
    sx0, sx1, sy = W * 0.29, W * 0.71, by1 + 26
    soft_shadow(ctx, W / 2, sy + 8, (sx1 - sx0) * 0.6, 26, 0.32)
    rrect(ctx, sx0, sy - 190, sx1 - sx0, 120, 22)
    ctx.set_source(lin(ctx, 0, sy - 190, 0, sy - 70, [(0, shade(sofa, 1.08)), (1, shade(sofa, 0.92))]))
    ctx.fill()
    rrect(ctx, sx0 - 10, sy - 92, sx1 - sx0 + 20, 82, 18)
    ctx.set_source(lin(ctx, 0, sy - 92, 0, sy - 10, [(0, shade(sofa, 1.15)), (1, shade(sofa, 0.85))]))
    ctx.fill()
    for side in (sx0 - 40, sx1 - 10):
        rrect(ctx, side, sy - 140, 50, 132, 18)
        ctx.set_source(lin(ctx, side, 0, side + 50, 0, [(0, shade(sofa, 1.0)), (1, shade(sofa, 0.8))]))
        ctx.fill()
    for k in range(3):
        cx = sx0 + 30 + k * (sx1 - sx0 - 60) / 3
        rrect(ctx, cx + 10, sy - 170, (sx1 - sx0 - 60) / 3 - 20, 90, 16)
        ctx.set_source_rgba(*shade(sofa, 1.18))
        ctx.fill()
    for k, col in enumerate([pal["accent"], "#EFE7D8"]):
        rrect(ctx, sx0 + 30 + k * 70, sy - 150, 80, 70, 14)
        ctx.set_source_rgba(*hexc(col))
        ctx.fill()
    for leg in (sx0 + 10, sx1 - 18):
        rect(ctx, leg, sy - 10, 8, 14, hexc("#3B2F27"))
    # coffee table
    tx0, tx1, ty = W * 0.38, W * 0.62, H * 0.86
    soft_shadow(ctx, W / 2, ty + 34, 220, 22, 0.3)
    poly(ctx, [(tx0 + 30, ty - 30), (tx1 - 30, ty - 30), (tx1, ty), (tx0, ty)], hexc("#6B4E37"))
    rect(ctx, tx0, ty, tx1 - tx0, 16, hexc("#4E3828"))
    for leg in (tx0 + 14, tx1 - 22):
        rect(ctx, leg, ty + 16, 8, 30, hexc("#3B2A1E"))
    rrect(ctx, W * 0.45, ty - 26, 60, 16, 6)
    ctx.set_source_rgba(*hexc("#E7E1D6"))
    ctx.fill()
    plant(ctx, W * 0.56, ty - 22, 60, r)
    # floor lamp
    lx = W * 0.84
    rect(ctx, lx, H * 0.36, 5, H * 0.5, hexc("#2B2B2B"))
    poly(ctx, [(lx - 46, H * 0.36), (lx + 50, H * 0.36), (lx + 34, H * 0.28), (lx - 30, H * 0.28)], hexc("#EFE6D3"))
    if mood in ("dusk", "golden"):
        g = cairo.RadialGradient(lx, H * 0.38, 0, lx, H * 0.38, 300)
        g.add_color_stop_rgba(0, 1, 0.86, 0.6, 0.35)
        g.add_color_stop_rgba(1, 1, 0.86, 0.6, 0)
        ctx.rectangle(0, 0, W, H)
        ctx.set_source(g)
        ctx.fill()
    plant(ctx, W * 0.12, H * 0.92, 170, r)
    # pendant
    rect(ctx, W * 0.5 - 1, 0, 2, H * 0.12, hexc("#333333"))
    ctx.arc(W * 0.5, H * 0.14, 34, math.pi, 2 * math.pi)
    ctx.set_source_rgba(*hexc("#2F3A3A"))
    ctx.fill()
    s.flush()
    return finish(to_img(s), seed=seed, vignette=0.3)


def bedroom(seed, mood):
    r = random.Random(seed)
    pal = ROOMS[(seed + 1) % len(ROOMS)]
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(s)
    vx, vy = W * 0.5, H * 0.45
    bx0, by0, bx1, by1 = W * 0.18, H * 0.12, W * 0.82, H * 0.66
    room_box(ctx, pal, vx, vy, bx0, by0, bx1, by1)
    window_view(ctx, bx1 - 330, by0 + 50, 260, (by1 - by0) * 0.58, mood, seed)
    # headboard panel
    hb = hexc(pal["sofa"])
    rrect(ctx, W * 0.33, by1 - 250, W * 0.34, 230, 18)
    ctx.set_source(lin(ctx, 0, by1 - 250, 0, by1 - 20, [(0, shade(hb, 1.1)), (1, shade(hb, 0.9))]))
    ctx.fill()
    for k in range(1, 6):
        rect(ctx, W * 0.33 + k * W * 0.34 / 6, by1 - 240, 2, 210, (0, 0, 0, 0.08))
    # bed in perspective
    soft_shadow(ctx, W / 2, H * 0.97, 420, 40, 0.3)
    poly(ctx, [(W * 0.34, by1 - 40), (W * 0.66, by1 - 40), (W * 0.8, H * 0.94), (W * 0.2, H * 0.94)],
         lin(ctx, 0, by1, 0, H, [(0, hexc("#F7F4EE")), (1, hexc("#E4DED3"))]))
    poly(ctx, [(W * 0.2, H * 0.94), (W * 0.8, H * 0.94), (W * 0.8, H * 1.0), (W * 0.2, H * 1.0)], hexc("#D6CFC2"))
    # duvet and throw
    poly(ctx, [(W * 0.3, H * 0.75), (W * 0.7, H * 0.75), (W * 0.8, H * 0.94), (W * 0.2, H * 0.94)],
         lin(ctx, 0, H * 0.75, 0, H, [(0, hexc("#ECE7DE")), (1, hexc("#DDD6CA"))]))
    poly(ctx, [(W * 0.25, H * 0.84), (W * 0.75, H * 0.84), (W * 0.78, H * 0.9), (W * 0.22, H * 0.9)], hexc(pal["accent"]))
    for k, px in enumerate([W * 0.37, W * 0.51]):
        rrect(ctx, px, by1 - 60, 130, 62, 24)
        ctx.set_source_rgba(*hexc("#FFFFFF"))
        ctx.fill()
        rrect(ctx, px + 20, by1 - 22, 90, 40, 14)
        ctx.set_source_rgba(*shade(hexc(pal["rug"]), 0.95))
        ctx.fill()
    # bedside tables and lamps
    for nx in (W * 0.24, W * 0.69):
        rect(ctx, nx, by1 - 40, 110, 70, hexc("#7A5A40"))
        rect(ctx, nx, by1 - 40, 110, 8, hexc("#916C4E"))
        rect(ctx, nx + 52, by1 - 100, 5, 60, hexc("#333333"))
        poly(ctx, [(nx + 25, by1 - 100), (nx + 85, by1 - 100), (nx + 74, by1 - 140), (nx + 36, by1 - 140)], hexc("#F3EBDA"))
        g = cairo.RadialGradient(nx + 55, by1 - 110, 0, nx + 55, by1 - 110, 200)
        g.add_color_stop_rgba(0, 1, 0.88, 0.62, 0.3 if mood in ("dusk", "golden") else 0.12)
        g.add_color_stop_rgba(1, 1, 0.88, 0.62, 0)
        ctx.rectangle(0, 0, W, H)
        ctx.set_source(g)
        ctx.fill()
    plant(ctx, W * 0.1, H * 0.95, 150, r)
    s.flush()
    return finish(to_img(s), seed=seed, vignette=0.3)


def kitchen(seed, mood):
    r = random.Random(seed)
    pal = ROOMS[(seed + 2) % len(ROOMS)]
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(s)
    vx, vy = W * 0.5, H * 0.44
    bx0, by0, bx1, by1 = W * 0.16, H * 0.12, W * 0.84, H * 0.64
    room_box(ctx, pal, vx, vy, bx0, by0, bx1, by1)
    cab = hexc(r.choice(["#2F4A44", "#E8E3DA", "#4A5A6A", "#C9B79C"]))
    # upper cabinets with a window gap
    for k in range(6):
        x = bx0 + 20 + k * ((bx1 - bx0 - 40) / 6)
        if k in (2, 3):
            continue
        rect(ctx, x + 3, by0 + 30, (bx1 - bx0 - 40) / 6 - 6, 150, lin(ctx, x, 0, x + 100, 0, [(0, shade(cab, 1.05)), (1, shade(cab, 0.92))]))
        rect(ctx, x + (bx1 - bx0 - 40) / 12 - 2, by0 + 150, 4, 20, hexc("#C9A45C"))
    window_view(ctx, bx0 + 20 + 2 * (bx1 - bx0 - 40) / 6 + 10, by0 + 40, 2 * (bx1 - bx0 - 40) / 6 - 20, 170, mood, seed)
    # backsplash tiles
    rect(ctx, bx0 + 20, by0 + 230, bx1 - bx0 - 40, 110, hexc("#F1EEE8"))
    for k in range(0, 40):
        rect(ctx, bx0 + 20 + k * (bx1 - bx0 - 40) / 40, by0 + 230, 1, 110, (0, 0, 0, 0.06))
    for k in range(0, 6):
        rect(ctx, bx0 + 20, by0 + 230 + k * 22, bx1 - bx0 - 40, 1, (0, 0, 0, 0.06))
    # counter + lower cabinets
    rect(ctx, bx0 + 10, by0 + 340, bx1 - bx0 - 20, 16, hexc("#DAD6CF"))
    rect(ctx, bx0 + 20, by0 + 356, bx1 - bx0 - 40, by1 - by0 - 356, shade(cab, 0.95))
    for k in range(1, 6):
        rect(ctx, bx0 + 20 + k * (bx1 - bx0 - 40) / 6, by0 + 360, 2, by1 - by0 - 366, (0, 0, 0, 0.15))
    # island
    soft_shadow(ctx, W / 2, H * 0.98, 460, 34, 0.32)
    poly(ctx, [(W * 0.26, H * 0.7), (W * 0.74, H * 0.7), (W * 0.8, H * 0.78), (W * 0.2, H * 0.78)],
         lin(ctx, 0, H * 0.7, 0, H * 0.78, [(0, hexc("#F4F2EE")), (1, hexc("#DCD8D1"))]))
    rect(ctx, W * 0.2, H * 0.78, W * 0.6, H * 0.2, lin(ctx, W * 0.2, 0, W * 0.8, 0, [(0, shade(cab, 0.85)), (0.5, shade(cab, 1.0)), (1, shade(cab, 0.82))]))
    # stools
    for k in range(3):
        sx = W * 0.3 + k * W * 0.2
        rect(ctx, sx - 3, H * 0.8, 6, H * 0.2, hexc("#2E2E2E"))
        rrect(ctx, sx - 46, H * 0.78, 92, 22, 10)
        ctx.set_source_rgba(*hexc(pal["accent"]))
        ctx.fill()
    # bowl + pendants
    ctx.arc(W * 0.6, H * 0.715, 40, 0, math.pi)
    ctx.set_source_rgba(*hexc("#FFFFFF"))
    ctx.fill()
    for k in range(3):
        px = W * 0.34 + k * W * 0.16
        rect(ctx, px - 1, 0, 2, H * 0.22, hexc("#333333"))
        ctx.arc(px, H * 0.25, 30, math.pi, 2 * math.pi)
        ctx.set_source_rgba(*hexc("#B98C3E"))
        ctx.fill()
        g = cairo.RadialGradient(px, H * 0.26, 0, px, H * 0.26, 160)
        g.add_color_stop_rgba(0, 1, 0.9, 0.7, 0.3)
        g.add_color_stop_rgba(1, 1, 0.9, 0.7, 0)
        ctx.rectangle(0, 0, W, H)
        ctx.set_source(g)
        ctx.fill()
    s.flush()
    return finish(to_img(s), seed=seed, vignette=0.3)


# ---------------------------------------------------------------- construction
def construction(seed, mood):
    r = random.Random(seed)
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(s)
    horizon = int(H * 0.7)
    sky(ctx, mood, horizon)
    skyline(ctx, horizon, hexc("#A7B5BE", 0.8), r, hmax=110)
    rect(ctx, 0, horizon + 4, W, H - horizon, lin(ctx, 0, horizon, 0, H, [(0, hexc("#B39A78")), (1, hexc("#8E7656"))]))
    treeline(ctx, horizon + 6, r, 30, 20, 34, hexc("#3E5B48"), hexc("#7A9A6C"))
    # concrete frame
    x0, floors, fh, bays, bw = W * 0.18, r.randint(7, 10), 46, 6, 88
    base = horizon + 40
    top = base - floors * fh
    conc = hexc("#B7B3AC")
    for f in range(floors + 1):
        rect(ctx, x0 - 10, base - f * fh - 10, bays * bw + 20, 12, shade(conc, 1.05))
        rect(ctx, x0 - 10, base - f * fh + 2, bays * bw + 20, 4, (0, 0, 0, 0.15))
    for b in range(bays + 1):
        rect(ctx, x0 + b * bw - 7, top, 14, base - top, conc)
    for f in range(1, floors - 2):  # brick infill on the lower floors
        for b in range(bays):
            if r.random() < 0.7:
                rect(ctx, x0 + b * bw + 7, base - f * fh + 2, bw - 14, fh - 12, hexc("#B5674A"))
    # scaffolding
    ctx.set_source_rgba(*hexc("#5F6B73"))
    ctx.set_line_width(3)
    for k in range(9):
        ctx.move_to(x0 + bays * bw + 30 + k * 12, base)
        ctx.line_to(x0 + bays * bw + 30 + k * 12, top + 40)
    for f in range(floors):
        ctx.move_to(x0 + bays * bw + 26, base - f * fh)
        ctx.line_to(x0 + bays * bw + 130, base - f * fh)
    ctx.stroke()
    # tower crane
    cx = x0 + bays * bw + 260
    ctop = top - 150
    ctx.set_source_rgba(*hexc("#E2B33C"))
    ctx.set_line_width(4)
    for k in range(2):
        ctx.move_to(cx + k * 30, base)
        ctx.line_to(cx + k * 30, ctop)
    y = base
    while y > ctop:
        ctx.move_to(cx, y)
        ctx.line_to(cx + 30, y - 30)
        y -= 30
    ctx.stroke()
    ctx.move_to(cx - 420, ctop)
    ctx.line_to(cx + 200, ctop)
    ctx.move_to(cx - 420, ctop + 22)
    ctx.line_to(cx + 200, ctop + 22)
    for k in range(-14, 7):
        ctx.move_to(cx + k * 30, ctop)
        ctx.line_to(cx + k * 30 + 15, ctop + 22)
    ctx.stroke()
    rect(ctx, cx + 150, ctop + 22, 50, 40, hexc("#6A6A6A"))
    rect(ctx, cx - 10, ctop - 60, 50, 60, hexc("#E2B33C"))
    ctx.move_to(cx - 300, ctop + 22)
    ctx.line_to(cx - 300, top + 60)
    ctx.set_source_rgba(0.2, 0.2, 0.2, 1)
    ctx.set_line_width(2)
    ctx.stroke()
    rect(ctx, cx - 330, top + 60, 60, 26, hexc("#7C8A95"))
    # ground + hoarding
    rect(ctx, 0, H * 0.82, W, H * 0.12, hexc("#1B5E47"))
    rect(ctx, 0, H * 0.82, W, 8, hexc("#A2782C"))
    for k in range(0, W, 200):
        rect(ctx, k, H * 0.82, 4, H * 0.12, (0, 0, 0, 0.2))
    rect(ctx, W * 0.06, H * 0.85, 360, 18, (1, 1, 1, 0.85))
    rect(ctx, W * 0.06, H * 0.885, 240, 12, (1, 1, 1, 0.55))
    rect(ctx, 0, H * 0.94, W, H * 0.06, hexc("#7D705F"))
    s.flush()
    return finish(to_img(s), seed=seed)


SET = (
    [("exterior", i, m) for i, m in enumerate(["golden", "day", "dusk", "morning", "golden", "day", "dusk", "golden", "day", "morning"])]
    + [("plot", i, m) for i, m in enumerate(["day", "golden", "morning", "day", "golden", "morning"])]
    + [("living", i, m) for i, m in enumerate(["golden", "day", "dusk", "morning", "golden", "day", "dusk", "day"])]
    + [("bedroom", i, m) for i, m in enumerate(["golden", "dusk", "day", "morning", "golden", "day"])]
    + [("kitchen", i, m) for i, m in enumerate(["day", "golden", "dusk", "morning"])]
    + [("construction", i, m) for i, m in enumerate(["day", "golden", "morning", "day"])]
)
FN = {"exterior": exterior, "plot": plot, "living": living, "bedroom": bedroom, "kitchen": kitchen,
      "construction": construction}

if __name__ == "__main__":
    import sys
    OUT.mkdir(parents=True, exist_ok=True)
    only = sys.argv[1:] or None
    for kind, i, mood in SET:
        name = f"{kind}_{i + 1}"
        if only and kind not in only and name not in only:
            continue
        img = FN[kind](i * 7 + 3, mood)
        if kind in ("plot", "exterior", "construction") and i % 2:
            img = img.transpose(Image.FLIP_LEFT_RIGHT)  # same scene from the other side, for variety
        img.save(OUT / f"{name}.jpg", quality=84, optimize=False, progressive=True)
        print(name, mood)
