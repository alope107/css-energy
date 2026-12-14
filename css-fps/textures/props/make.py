#!/usr/bin/env python3
"""make.py: the props' cutout and decal images (src/props.py), drawn with PIL at 3x and downsampled (antialiased
edges). Run once after changing it: python3 textures/props/make.py. Outputs beside it (committed).

robot.webp (the sprite atlas) comes from experiments/visuals/atlas.py + atlas.js; r110.* from ffmpeg's cellauto
(experiments/visuals/README.md has the commands)."""
import math, os, random
from PIL import Image, ImageDraw, ImageFilter, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__))
SS = 3
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
rnd = random.Random(11)


def canvas(w, h):
    im = Image.new('RGBA', (w * SS, h * SS), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def save(im, name, w, h):
    im = im.resize((w, h), Image.LANCZOS)
    p = os.path.join(HERE, name)
    if name.endswith('.webp'):
        im.save(p, quality=90, method=6)
    else:
        im.save(p)
    print(name, os.path.getsize(p))


def S(*v):
    return [x * SS for x in v]


def railing():
    """A ledge railing: posts, two rails, a kick plate with hazard stripes (1024 x 96 for 512 x 48 world px)."""
    W, H = 1024, 96
    im, d = canvas(W, H)
    steel, hi, sh = (150, 158, 168, 255), (205, 212, 220, 255), (70, 76, 84, 255)
    for x in range(16, W, 96):                         # posts
        d.rectangle(S(x - 4, 6, x + 4, H - 20), fill=sh); d.rectangle(S(x - 3, 6, x + 1, H - 20), fill=steel)
    for y in (6, 40):                                  # rails (tubes: a highlight band)
        d.rectangle(S(0, y - 4, W, y + 4), fill=sh); d.rectangle(S(0, y - 3, W, y + 1), fill=steel); d.rectangle(S(0, y - 2, W, y - 1), fill=hi)
    # kick plate: diagonal hazard stripes
    plate = Image.new('RGBA', (W * SS, 20 * SS), (233, 180, 40, 255))
    pd = ImageDraw.Draw(plate)
    for x in range(-40, W + 40, 28):
        pd.polygon(S(x, 0, x + 14, 0, x - 6, 20, x - 20, 20), fill=(28, 28, 30, 255))
    im.alpha_composite(plate, (0, (H - 20) * SS))
    d.rectangle(S(0, H - 20, W, H - 19), fill=(20, 20, 22, 255))
    save(im, 'railing.png', W, H)


def grille():
    """A fan guard: rim, concentric rings, spokes (256 x 256)."""
    N = 256
    im, d = canvas(N, N)
    c = N / 2
    col = (40, 44, 50, 255)
    for r, w in ((124, 7), (100, 3), (78, 3), (56, 3), (34, 3), (14, 9)):
        d.ellipse(S(c - r, c - r, c + r, c + r), outline=col, width=w * SS)
    for k in range(8):
        a = k * math.pi / 4
        d.line(S(c + 14 * math.cos(a), c + 14 * math.sin(a), c + 122 * math.cos(a), c + 122 * math.sin(a)), fill=col, width=3 * SS)
    # a highlight on the upper-left of the rim
    d.arc(S(c - 121, c - 121, c + 121, c + 121), 190, 280, fill=(120, 128, 138, 255), width=2 * SS)
    save(im, 'grille.png', N, N)


def foliage():
    """A leafy cluster: blade-like leaves fanning up from the bottom centre (512 x 512)."""
    N = 512
    im, d = canvas(N, N)
    leaves = []
    for k in range(90):
        a = math.radians(rnd.uniform(-78, 78) * (0.4 + 0.6 * rnd.random()))
        L = rnd.uniform(150, 250) * (1.0 - 0.35 * abs(a) / 1.4)
        leaves.append((rnd.random(), a, L))
    for depth, a, L in sorted(leaves):
        x0, y0 = N / 2 + rnd.uniform(-20, 20), N - 4
        bend = rnd.uniform(-0.5, 0.5)
        g = int(90 + 110 * depth)
        col = (int(52 + 48 * depth), int(78 + 84 * depth), int(38 + 30 * depth), 255)
        pts_l, pts_r = [], []
        for i in range(13):
            t = i / 12
            aa = a + bend * t * t
            x = x0 + math.sin(aa) * L * t
            y = y0 - math.cos(aa) * L * t
            w = 11 * math.sin(math.pi * min(1, t * 1.15)) * (0.6 + 0.4 * depth)
            nx, ny = math.cos(aa), math.sin(aa)
            pts_l.append((x - nx * w, y - ny * w)); pts_r.append((x + nx * w, y + ny * w))
        d.polygon([tuple(v * SS for v in p) for p in pts_l + pts_r[::-1]], fill=col)
        mid = [((pl[0] + pr[0]) / 2 * SS, (pl[1] + pr[1]) / 2 * SS) for pl, pr in zip(pts_l, pts_r)]
        d.line(mid, fill=(min(255, col[0] + 40), min(255, col[1] + 50), min(255, col[2] + 30), 200), width=SS)
    save(im, 'foliage.png', N, N)


def hazard():
    """A floor decal: worn hazard stripes (512 x 64)."""
    W, H = 512, 64
    im, d = canvas(W, H)
    for x in range(-64, W + 64, 48):
        d.polygon(S(x, 0, x + 24, 0, x + 24 - 30, H, x - 30, H), fill=(236, 186, 44, 235))
    im = im.resize((W, H), Image.LANCZOS)
    # wear: speckled alpha
    px = im.load()
    for y in range(H):
        for x in range(W):
            r, g, b, a = px[x, y]
            if a and rnd.random() < 0.18:
                px[x, y] = (r, g, b, int(a * rnd.uniform(0.2, 0.7)))
    im.save(os.path.join(HERE, 'hazard.png')); print('hazard.png', os.path.getsize(os.path.join(HERE, 'hazard.png')))


def stencil(text, name, W=512, H=160):
    """A stencilled wall marking (white, worn)."""
    im = Image.new('RGBA', (W * SS, H * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(FONT, 120 * SS)
    bb = d.textbbox((0, 0), text, font=f)
    d.text(((W * SS - (bb[2] - bb[0])) / 2 - bb[0], (H * SS - (bb[3] - bb[1])) / 2 - bb[1]), text, font=f, fill=(235, 236, 230, 215))
    # stencil bridges: thin horizontal gaps
    for y in (0.48,):
        d.rectangle((0, int(H * SS * y), W * SS, int(H * SS * y) + 5 * SS), fill=(0, 0, 0, 0))
    im = im.resize((W, H), Image.LANCZOS)
    px = im.load()
    for y in range(H):
        for x in range(W):
            r, g, b, a = px[x, y]
            if a:
                px[x, y] = (r, g, b, int(a * (0.55 + 0.45 * rnd.random() ** 0.5)))
    im.save(os.path.join(HERE, name)); print(name, os.path.getsize(os.path.join(HERE, name)))


def banner():
    """A hanging banner (256 x 640): dark cloth, the riftlab mark (two portal ellipses), lettering down it."""
    W, H = 256, 640
    im, d = canvas(W, H)
    d.rectangle(S(0, 0, W, H - 40), fill=(24, 30, 40, 255))
    d.polygon(S(0, H - 40, W, H - 40, W / 2, H), fill=(24, 30, 40, 255))           # the swallowtail point
    d.rectangle(S(10, 10, W - 10, 16), fill=(255, 209, 102, 255))
    d.ellipse(S(48, 60, 118, 200), outline=(25, 211, 197, 255), width=10 * SS, fill=(6, 42, 42, 255))
    d.ellipse(S(138, 60, 208, 200), outline=(255, 79, 163, 255), width=10 * SS, fill=(42, 6, 24, 255))
    f = ImageFont.truetype(FONT, 46 * SS)
    for i, ch in enumerate('RIFTLAB'):
        bb = d.textbbox((0, 0), ch, font=f)
        d.text(((W * SS - (bb[2] - bb[0])) / 2 - bb[0], (240 + i * 50) * SS), ch, font=f, fill=(232, 230, 225, 255))
    im = im.resize((W, H), Image.LANCZOS)
    # weave: faint horizontal threads
    px = im.load()
    for y in range(H):
        k = 0.9 + 0.1 * ((y % 3) == 0)
        for x in range(W):
            r, g, b, a = px[x, y]
            if a:
                px[x, y] = (int(r * k), int(g * k), int(b * k), a)
    im.save(os.path.join(HERE, 'banner.png')); print('banner.png', os.path.getsize(os.path.join(HERE, 'banner.png')))


def holo_slices(n=8, N=192):
    """Horizontal slices of a torus around a sphere (a hologram's volume): slice k at height h_k, glowing outlines
    and a faint fill, stacked in one image (N x n*N)."""
    R, r, rs = 0.52, 0.2, 0.26       # torus radii and the sphere's, in half-widths
    sheet = Image.new('RGBA', (N, N * n), (0, 0, 0, 0))
    for k in range(n):
        h = -0.38 + 0.76 * k / (n - 1)
        im = Image.new('RGBA', (N * SS, N * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        c = N * SS / 2
        sc = N * SS / 2
        rings = []
        if abs(h) < r:
            w = math.sqrt(r * r - h * h)
            rings += [R + w, R - w]
        if abs(h) < rs:
            rings.append(math.sqrt(rs * rs - h * h))
        for i, rr in enumerate(rings):
            col = (90, 255, 240) if i < 2 else (255, 140, 210)
            d.ellipse((c - rr * sc, c - rr * sc, c + rr * sc, c + rr * sc), outline=col + (230,), width=3 * SS)
        # asymmetric marks, so a turn shows: a bright arc on the torus's outer edge, and a moon orbiting at mid height
        if abs(h) < r:
            ro = rings[0]
            d.arc((c - ro * sc, c - ro * sc, c + ro * sc, c + ro * sc), 300, 345, fill=(235, 255, 252, 255), width=6 * SS)
        if abs(h) < 0.07:
            mx, my = c + 0.86 * sc * math.cos(2.2), c + 0.86 * sc * math.sin(2.2)
            d.ellipse((mx - 0.07 * sc, my - 0.07 * sc, mx + 0.07 * sc, my + 0.07 * sc), fill=(255, 209, 102, 255))
        if len(rings) >= 2:
            # a faint fill between the torus's two circles (a ring of glow)
            ring = Image.new('L', im.size, 0); rd = ImageDraw.Draw(ring)
            rd.ellipse((c - rings[0] * sc, c - rings[0] * sc, c + rings[0] * sc, c + rings[0] * sc), fill=60)
            rd.ellipse((c - rings[1] * sc, c - rings[1] * sc, c + rings[1] * sc, c + rings[1] * sc), fill=0)
            fill = Image.new('RGBA', im.size, (60, 230, 220, 0)); fill.putalpha(ring)
            im = Image.alpha_composite(fill, im)
        glow = im.filter(ImageFilter.GaussianBlur(6 * SS))
        im = Image.alpha_composite(glow, im)
        sheet.alpha_composite(im.resize((N, N), Image.LANCZOS), (0, k * N))
    sheet.save(os.path.join(HERE, 'holo.png')); print('holo.png', os.path.getsize(os.path.join(HERE, 'holo.png')))


if __name__ == '__main__':
    railing(); grille(); foliage(); hazard(); stencil('LAB 3', 'stencil.png'); banner(); holo_slices()
