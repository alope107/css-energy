#!/usr/bin/env python3
"""Baked lighting for { Cascade }'s static surfaces: the platforms' shadows and ambient occlusion.

lightmaps(plats, WX, WZ, CEIL, drawn, cache) -> {selector: data URI}. One lightmap per drawn static face: the floor
(.k1), the four walls (.k3-.k6) and the platforms' tops and sides that gen.py draws (.pq<k><face>; drawn: level.drawn()). Each is a PNG of one dark colour
whose alpha is how much light the texel loses (1 - L), drawn over the face by build.py with `border-image: … fill`:
painting black at alpha 1 - L is multiplying by L, with no blend mode and without touching the faces' background
layers. (The bodies move: their shadows aren't baked.)

The light, per texel at p with normal n (Monte Carlo, ray-traced against the platforms' boxes):
- direct: the ceiling, emitting in a lobe around straight down (cos^LOBE of the angle from vertical, cut at TMAX).
  S is the share of that light, weighted by n.w, that reaches p past the platforms: 1 in the open. A platform casts
  its shadow straight below, sharp near it and softer the higher it floats, which tells where it is in space.
- ambient occlusion: cosine-weighted rays over n's hemisphere, each occluded by a platform or a room surface nearer
  than AOR, weighted 1 - t / AOR. O is the mean: 0 in the open, ~0.5 in a corner.
- L = (AMB + (1 - AMB) S) (1 - KAO O): relative to the face's own look, so the faces keep their colours and only
  gain shadows.

Pure Python (no numpy here), split over processes: ~2 s on 16 cores for the lab. The result is cached in a file per level
(levels/<name>.baked.css, beside the level: the very rules build.py adds to the page, after a comment with the key), keyed
by a hash of the inputs and this file's source; it is committed, so a build only bakes again when the room, the blocks
or the baker changed. `python3 src/bake.py [level.css]` bakes a level (default levels/lab.css) and prints the timing.
"""
import base64, hashlib, math, os, random, re, sys
from multiprocessing import Pool
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'css-physics', 'src'))
import fx3d                 # css-physics's PNG writer

HERE = os.path.dirname(os.path.abspath(__file__))

LOBE = 40           # the ceiling's light: cos^LOBE around straight down (half power at ~11 deg)
TMAX = math.radians(35)
AOR = 90.0          # ambient occlusion reach (units)
AMB = 0.18          # the light a full shadow keeps
KAO = 0.75          # ambient occlusion strength
ND, NA = 144, 96    # rays per texel: direct, ambient
CELL = 8.0          # texel size (units) on the room's surfaces; platform faces get PCELL
PCELL = 5.0
SHADE = (8, 10, 20)  # the shadows' colour (slightly blue)
PARAMS = (LOBE, TMAX, AOR, AMB, KAO, ND, NA, CELL, PCELL, SHADE)

PSIDES = {'l': (0, -1), 'r': (0, 1), 'b': (2, -1), 'f': (2, 1)}


def STYLE(sel, fu, fv):
    """the faces' own large-scale shading, baked here since their look is one repeating tile (textures/tiles.js): a
    wall darkens over its lower 60% to 0.75 at the foot (it was a gradient over the face), the floor towards its edges,
    to 0.65 (a light pool in the middle). fu, fv: 0-1 across the face (v down)"""
    if sel == '.k1':
        return 1 - 0.35 * min(1.0, math.hypot((fu - 0.5) / 0.7, (fv - 0.5) / 0.7))
    if sel in ('.k3', '.k4', '.k5', '.k6'):
        return 1 - 0.25 * max(0.0, (fv - 0.4) / 0.6)
    return 1.0


def surfaces(plats, WX, WZ, CEIL, drawn):
    """the drawn static faces as (selector, top-left corner, u axis, v axis, width, height, normal, cell), each axis a
    unit vector in world space matching the element's own x (u) and y (v) as ui.css / gen.py transform it"""
    S = [('.k1', (-WX, 0, -WZ), (1, 0, 0), (0, 0, 1), 2 * WX, 2 * WZ, (0, -1, 0), CELL),
         ('.k3', (-WX, -CEIL, WZ), (0, 0, -1), (0, 1, 0), 2 * WZ, CEIL, (1, 0, 0), CELL),
         ('.k4', (WX, -CEIL, -WZ), (0, 0, 1), (0, 1, 0), 2 * WZ, CEIL, (-1, 0, 0), CELL),
         ('.k5', (-WX, -CEIL, -WZ), (1, 0, 0), (0, 1, 0), 2 * WX, CEIL, (0, 0, 1), CELL),
         ('.k6', (WX, -CEIL, WZ), (-1, 0, 0), (0, 1, 0), 2 * WX, CEIL, (0, 0, -1), CELL)]
    for k, pt in enumerate(plats):
        x, z, hx, hz, top, bot = (pt[n] for n in ('x', 'z', 'hx', 'hz', 'top', 'bot'))
        if (k, 't') in drawn:
            S.append((f'.pq{k}t', (x - hx, -top, z - hz), (1, 0, 0), (0, 0, 1), 2 * hx, 2 * hz, (0, -1, 0), PCELL))
        sides = {'l': ((x - hx, -top, z - hz), (0, 0, 1), 2 * hz, (-1, 0, 0)),
                 'r': ((x + hx, -top, z + hz), (0, 0, -1), 2 * hz, (1, 0, 0)),
                 'b': ((x + hx, -top, z - hz), (-1, 0, 0), 2 * hx, (0, 0, -1)),
                 'f': ((x - hx, -top, z + hz), (1, 0, 0), 2 * hx, (0, 0, 1))}
        for sd in PSIDES:
            if (k, sd) in drawn:
                o, u, w, n = sides[sd]
                S.append((f'.pq{k}{sd}', o, u, (0, 1, 0), w, top - bot, n, PCELL))
    return S


def frame(n):
    """two unit vectors completing n to a basis"""
    a = (1, 0, 0) if abs(n[0]) < .9 else (0, 1, 0)
    t = (n[1] * a[2] - n[2] * a[1], n[2] * a[0] - n[0] * a[2], n[0] * a[1] - n[1] * a[0])
    l = math.sqrt(sum(c * c for c in t))
    t = tuple(c / l for c in t)
    b = (n[1] * t[2] - n[2] * t[1], n[2] * t[0] - n[0] * t[2], n[0] * t[1] - n[1] * t[0])
    return t, b


def strata(n, rng):
    """n jittered stratified points in the unit square"""
    m = int(math.sqrt(n))
    pts = [((i + rng.random()) / m, (j + rng.random()) / m) for i in range(m) for j in range(m)]
    pts += [(rng.random(), rng.random()) for _ in range(n - m * m)]
    return pts


def lobe_dirs(n, rng):
    """directions around straight up (-y) with density cos^LOBE, cut at TMAX: (sin t cos p, sin t sin p, cos t) in a
    frame where the last axis is up"""
    cmin = math.cos(TMAX)
    out = []
    for a, b in strata(n, rng):
        # inverse CDF of cos^LOBE restricted to [cmin, 1]
        c = (cmin ** (LOBE + 1) + a * (1 - cmin ** (LOBE + 1))) ** (1 / (LOBE + 1))
        s = math.sqrt(max(0, 1 - c * c))
        out.append((s, c, 2 * math.pi * b))
    return out


def cos_dirs(n, rng):
    """cosine-weighted hemisphere directions (sin t, cos t, phase)"""
    out = []
    for a, b in strata(n, rng):
        s = math.sqrt(a)
        out.append((s, math.sqrt(1 - a), 2 * math.pi * b))
    return out


def blocked(o, d, boxes, tmax):
    """the nearest t < tmax at which the ray o + t d enters one of the boxes (0 if it starts inside), or None"""
    best = None
    for b in boxes:
        tn, tf = -1e30, 1e30
        for a in (0, 1, 2):
            if d[a] == 0:
                if o[a] < b[a] or o[a] > b[a + 3]:
                    tn = 1e30
                    break
                continue
            t1 = (b[a] - o[a]) / d[a]
            t2 = (b[a + 3] - o[a]) / d[a]
            if t1 > t2:
                t1, t2 = t2, t1
            if t1 > tn:
                tn = t1
            if t2 < tf:
                tf = t2
            if tn > tf:
                break
        if tn <= tf and tf > 0 and tn < tmax:
            t = max(tn, 0.0)
            if best is None or t < best:
                best = t
    return best


def bake_rows(job):
    """one surface's rows r0..r1: L per texel"""
    (sel, o, u, v, w, h, n, cell), (r0, r1), nx, ny, boxes, room = job
    WX, WZ, CEIL = room
    rng = random.Random(f'{sel}:{r0}')
    D, A = lobe_dirs(ND, rng), cos_dirs(NA, rng)
    t1, t2 = frame(n)
    cw, ch = w / nx, h / ny
    rows = []
    for j in range(r0, r1):
        row = []
        for i in range(nx):
            fu, fv = (i + .5) * cw, (j + .5) * ch
            p = tuple(o[k] + fu * u[k] + fv * v[k] + 0.5 * n[k] for k in range(3))
            ph = rng.random() * 2 * math.pi           # a per-texel turn of the sample sets: noise, not banding
            # direct: the boxes above p within the lobe's reach
            near = []
            for b in boxes:
                if p[1] <= b[1]:
                    continue
                reach = (p[1] - b[1]) * math.tan(TMAX)
                dx = max(b[0] - p[0], 0, p[0] - b[3])
                dz = max(b[2] - p[2], 0, p[2] - b[5])
                if dx * dx + dz * dz <= reach * reach:
                    near.append(b)
            S = 1.0
            if near:
                num = den = 0.0
                for s, c, q in D:
                    d = (s * math.cos(q + ph), -c, s * math.sin(q + ph))
                    wt = n[0] * d[0] + n[1] * d[1] + n[2] * d[2]
                    if wt <= 0:
                        continue
                    den += wt
                    if blocked(p, d, near, 1e9) is None:
                        num += wt
                S = num / den if den > 0 else 1.0
            # ambient occlusion: the boxes and room surfaces within AOR
            near = [b for b in boxes
                    if max(b[0] - p[0], 0, p[0] - b[3]) ** 2 + max(b[1] - p[1], 0, p[1] - b[4]) ** 2
                    + max(b[2] - p[2], 0, p[2] - b[5]) ** 2 < AOR * AOR]
            planes = [(a, lim) for a, lim in ((0, -WX), (0, WX), (1, -CEIL), (1, 0), (2, -WZ), (2, WZ))
                      if 0.6 < abs(p[a] - lim) < AOR]
            occ = 0.0
            if near or planes:
                for s, c, q in A:
                    cq, sq = math.cos(q + ph), math.sin(q + ph)
                    d = tuple(s * cq * t1[k] + s * sq * t2[k] + c * n[k] for k in range(3))
                    t = blocked(p, d, near, AOR) if near else None
                    for a, lim in planes:
                        if d[a] != 0:
                            tp = (lim - p[a]) / d[a]
                            if 0 < tp < AOR and (t is None or tp < t):
                                t = tp
                    if t is not None:
                        occ += 1 - t / AOR
                occ /= len(A)
            row.append((AMB + (1 - AMB) * S) * (1 - KAO * occ) * STYLE(sel, fu / w, fv / h))
        rows.append(row)
    return rows


def blur(img):
    """a [1 2 1] blur each way (edges clamped): smooths the sampling noise"""
    ny, nx = len(img), len(img[0])
    g = lambda r, i: r[min(max(i, 0), len(r) - 1)]
    tmp = [[(g(r, i - 1) + 2 * r[i] + g(r, i + 1)) / 4 for i in range(nx)] for r in img]
    return [[(tmp[max(j - 1, 0)][i] + 2 * tmp[j][i] + tmp[min(j + 1, ny - 1)][i]) / 4 for i in range(nx)] for j in range(ny)]


def png(img):
    """SHADE at alpha 1 - L"""
    rows = b''.join(b'\0' + b''.join(bytes(SHADE) + bytes([max(0, min(255, round((1 - L) * 255)))]) for L in r) for r in img)
    return fx3d.png(len(img[0]), len(img), rows, 6)


def bake(plats, WX, WZ, CEIL, drawn, procs=None):
    """{selector: (width, height, rows of L)}"""
    boxes = [(p['x'] - p['hx'], -p['top'], p['z'] - p['hz'], p['x'] + p['hx'], -p['bot'], p['z'] + p['hz']) for p in plats]
    jobs, dims = [], {}
    for sf in surfaces(plats, WX, WZ, CEIL, drawn):
        sel, w, h, cell = sf[0], sf[4], sf[5], sf[7]
        nx, ny = max(2, round(w / cell)), max(2, round(h / cell))
        dims[sel] = (nx, ny)
        for r0 in range(0, ny, 4):
            jobs.append((sf, (r0, min(ny, r0 + 4)), nx, ny, boxes, (WX, WZ, CEIL)))
    with Pool(procs or min(16, os.cpu_count() or 1)) as pool:
        parts = pool.map(bake_rows, jobs, chunksize=1)
    out = {}
    for job, rows in zip(jobs, parts):
        out.setdefault(job[0][0], []).extend(rows)
    return {sel: (dims[sel][0], dims[sel][1], img) for sel, img in out.items()}


def lightmaps(plats, WX, WZ, CEIL, drawn, cache):
    """{selector: data URI}, from the cache file when the inputs and this file are unchanged"""
    drawn = [tuple(d) for d in drawn]
    key = hashlib.sha256(repr([plats, WX, WZ, CEIL, PARAMS, sorted(drawn)]).encode() + open(__file__, 'rb').read()).hexdigest()[:16]
    try:
        c = open(cache).read()
        if c.startswith(f'/* bake.py {key}'):
            return dict(re.findall(r'^(\S+)\{border-image-source:url\((data:[^)]*)\)\}$', c, re.M))
    except OSError:
        pass
    sys.stderr.write(f'bake.py: baking the lightmaps into {os.path.relpath(cache)} (the room or the blocks changed) ...\n')
    maps = {sel: 'data:image/png;base64,' + base64.b64encode(png(blur(img))).decode()
            for sel, (nx, ny, img) in bake(plats, WX, WZ, CEIL, drawn).items()}
    with open(cache, 'w') as fh:
        fh.write(f'/* bake.py {key}: the baked lightmaps (src/bake.py), written by the build when the level changes */\n')
        fh.writelines(f'{sel}{{border-image-source:url({u})}}\n' for sel, u in sorted(maps.items()))
    return maps


def cache_for(level_path):
    """a level's cache file: levels/<name>.baked.css beside levels/<name>.css"""
    return os.path.splitext(level_path)[0] + '.baked.css'


if __name__ == '__main__':
    import time
    import level
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', 'levels', 'lab.css')
    lv = level.load(path)
    cache = cache_for(path)
    if os.path.exists(cache):
        os.remove(cache)
    t0 = time.time()
    m = lightmaps(lv.PLATS, lv.WX, lv.WZ, lv.CEIL, level.drawn(lv.PLATS, lv.WX, lv.WZ, lv.CEIL), cache)
    print(f'{len(m)} lightmaps, {sum(len(u) for u in m.values()) / 1e3:.0f} KB, {time.time() - t0:.1f} s')
