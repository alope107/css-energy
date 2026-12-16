#!/usr/bin/env python3
"""Which block faces can be seen from where: riftlab.css draws only those (gen.py "Face culling").

visible(plats, WX, WZ, CEIL, drawn, cache) -> (C, NX, NZ, sets): the floor cut into C x C cells (NX across x, NZ along
z; cell index cx + NX * cz), and sets[cell] the drawn platform faces ((k, face), level.drawn's) that may be seen from
somewhere in that cell's column, at any eye height.

Seen from above (2D): only the blocks that reach from the floor to the ceiling (walls) hide anything, and a wall hides
at every height, so the test is exact in height: a face is seen from the cell if a line from some point over the cell,
grown by MARGIN on each side (so the set also holds for a portal's window, whose view starts anywhere on the portal's
ellipse around the cell its centre is in), to some point of the face's footprint passes no wall (and, for a side, from
its outside). Lower blocks, lintels and floating ones hide nothing here (conservative: they're drawn), nor do the bodies.
The room's own surfaces (one element each, spanning every room) and the bodies aren't culled.

Sampled: eye points every EYE_D units over the grown cell, face points every FACE_D: a face seen only through a gap
narrower than that can be missed. tools/facecull.js compares pictures with and without the culling from many viewpoints.
(A first version tested in 3D, every block an occluder, at six eye heights, points 95 apart: a floating slab seen through
a doorway from a block's top was culled while in view.)

Pure Python over processes (like bake.py); cached in levels/<name>.cull.txt beside the level (a line per cell: its index,
then its faces, block number and face letter: `12: 0l 3t`), keyed by the inputs and this file's source.
"""
import hashlib, math, os, re, sys
from multiprocessing import Pool

C = 200.0           # cell size
MARGIN = 90.0       # each cell's eye points reach this far past it (a portal's half height, and more)
EYE_D = 16.0        # eye points this far apart along the grown cell's edge, EYE_IN inside it
EYE_IN = 32.0
FACE_D = 8.0        # face points at most this far apart (a top's or bottom's along its outline)
PARAMS = (C, MARGIN, EYE_D, EYE_IN, FACE_D, 4)

def boxes_of(plats):
    return [((p['x'] - p['hx'], p['x'] + p['hx']), (-p['top'], -p['bot']), (p['z'] - p['hz'], p['z'] + p['hz'])) for p in plats]


SHRINK = 1.5        # walls taken this much thinner on each side: a line grazing a doorway's jamb counts as open


def walls_of(plats, CEIL):
    """the blocks from the floor to the ceiling, as (x0, x1, z0, z1), SHRINK thinner each side"""
    return [(p['x'] - p['hx'] + SHRINK, p['x'] + p['hx'] - SHRINK, p['z'] - p['hz'] + SHRINK, p['z'] + p['hz'] - SHRINK) for p in plats
            if p['bot'] <= 0.5 and p['top'] >= CEIL - 0.5]


def face_points(p, fc):
    """the face's footprint seen from above, points FACE_D apart (just outside a side), and for a side its outward
    (axis, plane, sign) in the floor's (x, z)"""
    x0, x1, z0, z1 = p['x'] - p['hx'], p['x'] + p['hx'], p['z'] - p['hz'], p['z'] + p['hz']
    lin = lambda a, b: [a + 0.5 + (b - a - 1) * i / (max(2, math.ceil((b - a) / FACE_D) + 1) - 1) for i in range(max(2, math.ceil((b - a) / FACE_D) + 1))]
    if fc in ('t', 'u'):      # (its outline: a line to a point inside it crosses the outline first, unblocked there too)
        return sorted(set([(x, z) for x in lin(x0, x1) for z in (z0 + 0.5, z1 - 0.5)] + [(x, z) for z in lin(z0, z1) for x in (x0 + 0.5, x1 - 0.5)])), None
    if fc in ('l', 'r'):
        xf = x0 - 0.5 if fc == 'l' else x1 + 0.5
        return [(xf, z) for z in lin(z0, z1)], (0, x0 if fc == 'l' else x1, -1 if fc == 'l' else 1)
    zf = z0 - 0.5 if fc == 'b' else z1 + 0.5
    return [(x, zf) for x in lin(x0, x1)], (1, z0 if fc == 'b' else z1, -1 if fc == 'b' else 1)


def blocked(p, q, walls):
    """does the segment p -> q (in x, z) pass through a wall's open interior?"""
    for w in walls:
        t0, t1 = 0.0, 1.0
        for a, (lo, hi) in ((0, (w[0] + 0.01, w[1] - 0.01)), (1, (w[2] + 0.01, w[3] - 0.01))):
            d = q[a] - p[a]
            if abs(d) < 1e-9:
                if p[a] <= lo or p[a] >= hi:
                    break
                continue
            u0, u1 = (lo - p[a]) / d, (hi - p[a]) / d
            if u0 > u1:
                u0, u1 = u1, u0
            t0, t1 = max(t0, u0), min(t1, u1)
            if t0 >= t1:
                break
        else:
            return True
    return False


def cell_eyes(cx, cz, WX, WZ, walls):
    """points over the grown cell: EYE_D apart along its edge (a line from inside a wall-free cell to a face extends back
    to the edge, unblocked), EYE_IN apart inside (where walls cross it); none inside a wall"""
    x0, z0 = -WX + cx * C - MARGIN, -WZ + cz * C - MARGIN
    span = C + 2 * MARGIN
    ne, ni = math.ceil(span / EYE_D) + 1, math.ceil(span / EYE_IN) + 1
    raw = [(x0 + span * i / (ni - 1), z0 + span * j / (ni - 1)) for i in range(ni) for j in range(ni)]
    for i in range(ne):
        u = span * i / (ne - 1)
        raw += [(x0 + u, z0), (x0 + u, z0 + span), (x0, z0 + u), (x0 + span, z0 + u)]
    pts = set()
    for x, z in raw:
        x, z = min(WX - 1, max(-WX + 1, x)), min(WZ - 1, max(-WZ + 1, z))
        if not any(w[0] < x < w[1] and w[2] < z < w[3] for w in walls):
            pts.add((round(x, 2), round(z, 2)))
    return sorted(pts)


def cell_job(job):
    cx, cz, WX, WZ, walls, faces = job
    eyes = cell_eyes(cx, cz, WX, WZ, walls)
    seen = []
    for k, fc, pts, side in faces:
        front = eyes if side is None else [e for e in eyes if side[2] * (e[side[0]] - side[1]) > 0.5]
        if not front:
            continue
        # the middle points first: most faces that are seen are seen from there
        hit = False
        for q in pts:
            for e in front:
                ws = [w for w in walls if w[0] < max(e[0], q[0]) and w[1] > min(e[0], q[0]) and w[2] < max(e[1], q[1]) and w[3] > min(e[1], q[1])]
                if not ws or not blocked(e, q, ws):
                    hit = True
                    break
            if hit:
                break
        if hit:
            seen.append((k, fc))
    return seen


def visible(plats, WX, WZ, CEIL, drawn, cache, procs=None):
    drawn = [tuple(d) for d in drawn]
    NX, NZ = math.ceil(2 * WX / C), math.ceil(2 * WZ / C)
    key = hashlib.sha256(repr([plats, WX, WZ, CEIL, PARAMS, sorted(drawn)]).encode() + open(__file__, 'rb').read()).hexdigest()[:16]
    try:
        lines = open(cache).read().splitlines()
        if lines and lines[0].startswith(f'# cull.py {key}'):
            sets = {}
            for ln in lines[1:]:
                cell, _, faces = ln.partition(':')
                sets[int(cell)] = [(int(m[0]), m[1]) for m in re.findall(r'(\d+)([a-z])', faces)]
            return C, NX, NZ, sets
    except OSError:
        pass
    sys.stderr.write(f'cull.py: which faces each cell sees, into {os.path.relpath(cache)} (the level changed) ...\n')
    walls = walls_of(plats, CEIL)
    faces = []
    for k, fc in drawn:
        pts, side = face_points(plats[k], fc)
        mid = (sum(q[0] for q in pts) / len(pts), sum(q[1] for q in pts) / len(pts))
        pts.sort(key=lambda q: (q[0] - mid[0]) ** 2 + (q[1] - mid[1]) ** 2)
        faces.append((k, fc, pts, side))
    jobs = [(cx, cz, WX, WZ, walls, faces) for cz in range(NZ) for cx in range(NX)]
    with Pool(procs or min(16, os.cpu_count() or 1)) as pool:
        res = pool.map(cell_job, jobs, chunksize=1)
    sets = {cx + NX * cz: res[i] for i, (cx, cz, *_) in enumerate(jobs)}
    with open(cache, 'w') as fh:
        fh.write(f'# cull.py {key}: which block faces each floor cell sees (src/cull.py), written by the build when the level changes\n')
        fh.writelines(f'{k}:' + ''.join(f' {b}{f}' for b, f in v) + '\n' for k, v in sorted(sets.items()))
    return C, NX, NZ, sets


def cache_for(level_path):
    return os.path.splitext(level_path)[0] + '.cull.txt'


if __name__ == '__main__':
    import time
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import level
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), '..', 'levels', 'rooms.css')
    lv = level.load(path)
    dr = level.drawn(lv.PLATS, lv.WX, lv.WZ, lv.CEIL)
    cache = cache_for(path)
    if os.path.exists(cache):
        os.remove(cache)
    t0 = time.time()
    C_, NX, NZ, sets = visible(lv.PLATS, lv.WX, lv.WZ, lv.CEIL, dr, cache)
    n = len(dr)
    sizes = sorted(len(v) for v in sets.values())
    allseen = set(f for v in sets.values() for f in v)
    print(f'{NX}x{NZ} cells, {n} faces: seen per cell min {sizes[0]} median {sizes[len(sizes) // 2]} max {sizes[-1]}; '
          f'never seen {n - len(allseen)}; {time.time() - t0:.1f} s')
