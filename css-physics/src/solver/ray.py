"""The pick ray against every body: how far along it each one is hit (L0, under the generator's pick gate).

It reads the current state, not the predicted one: the prediction depends on the grab's pull, which depends on what
the ray hit, and that would make a dependency cycle.
"""
from __future__ import annotations

from cssgraph import Expr, Vec3, abs_, dot, hypot, max_, min_, sign, sqrt
from cssgraph.expr import ONE

from .bridge import Bridge

MISS = 1000000000   # the distance of a miss
BESIDE = 10         # ... and of a body the ray passes close to (pad): this, plus how close. (A hit body's is near 1)


def hit_or_miss(hit: Expr, t: Expr, gap: Expr | None = None, pad: Expr | None = None) -> Expr:
    if pad is None:
        return hit * t + (ONE - hit) * MISS
    close = pad - gap > 0
    return hit * t + (ONE - hit) * (close * (BESIDE + gap) + (1 - close) * MISS)


def ray_cast(M, origin, direction, gate: tuple[str, int], skip=(), prefix='g', axes=None, pad=None):
    """The ray origin + t direction against each body but those in skip: ({body: t}, a box's current axes {body:
    (x, y, z)}), t = MISS where the ray misses. axes: the axes an earlier cast returned (a second ray reuses them).
    pad: a finger's half width (world units): a body the ray misses by less has BESIDE + the gap, so it comes after
    every body that is hit, the closest first."""
    br = Bridge.of(M)
    p = br.program
    origin, direction = br.read3(origin), br.read3(direction)
    pad = None if pad is None else br.read(pad)
    flag, value = gate
    axes = {i: tuple(br.read3(a) for a in col) for i, col in (axes or {}).items()}
    out = {}
    with br.level(0), p.when(br.prop(flag), value):
        for i, b in enumerate(M.BODIES):
            if b['k'] == 'box' and i not in skip and i not in axes:
                c = M.cur[i]
                R = rotation(*(br.read(c['q' + k]) for k in 'wxyz'))
                R = [[p.let(f'{prefix}R{i}{r}{col}', e) for col, e in enumerate(row)] for r, row in enumerate(R)]
                axes[i] = tuple(Vec3(*(R[r][k] for r in range(3))) for k in range(3))
        for i, b in enumerate(M.BODIES):
            if i in skip:
                continue
            rel = origin - br.read3(M.cur[i][a] for a in 'xyz')
            if b['k'] == 'sph':
                # |rel + t d| = r: t² d·d + 2 t (rel·d) + rel·rel - r² = 0, the nearer root
                half_b = p.let(f'{prefix}b{i}', dot(rel, direction))
                dd = dot(direction, direction)
                disc = p.let(f'{prefix}d{i}', half_b * half_b - dd * (dot(rel, rel) - round(b['r'] ** 2, 9)))
                t = (-half_b - sqrt(max_(disc, 0))) / dd
                hit = sign(max_(0, disc)) * sign(max_(0, t))
                gap = None if pad is None else sqrt(max_(0, dot(rel, rel) - half_b * half_b / dd)) - b['r']
                out[i] = p.let(f'{prefix}t{i}', hit_or_miss(hit, t, gap, pad))
            else:
                # slabs: in the box's frame, entering every pair of faces before leaving any
                col = axes[i]
                o = [p.let(f'{prefix}o{i}{k}', dot(col[k], rel)) for k in range(3)]
                d = [p.let(f'{prefix}q{i}{k}', dot(col[k], direction)) for k in range(3)]
                enter, leave = [], []
                for k in range(3):
                    h = b['h'][k]
                    # d, kept away from 0 with its sign (0 counts as positive)
                    safe = max_(abs_(d[k]), 0.000000001) * (sign(d[k]) + 1 - abs_(sign(d[k])))
                    t1 = p.let(f'{prefix}s{i}{k}', (-h - o[k]) / safe)
                    t2 = p.let(f'{prefix}e{i}{k}', (h - o[k]) / safe)
                    enter.append(min_(t1, t2))
                    leave.append(max_(t1, t2))
                near = p.let(f'{prefix}n{i}', max_(*enter))
                far = p.let(f'{prefix}f{i}', min_(*leave))
                # the gap: how far outside the box's outline (its edges, seen along the ray: one direction per axis) it passes
                beyond = lambda j, k: ((abs_(o[j] * d[k] - o[k] * d[j]) - b['h'][j] * abs_(d[k]) - b['h'][k] * abs_(d[j]))
                                       / max_(hypot(d[j], d[k]), 0.000001))
                gap = None if pad is None else max_(beyond(1, 2), beyond(2, 0), beyond(0, 1))
                out[i] = p.let(f'{prefix}t{i}', hit_or_miss(sign(max_(0, far - near)) * sign(max_(0, near)), near, gap, pad))
    return out, axes


def rotation(w: Expr, x: Expr, y: Expr, z: Expr) -> list[list[Expr]]:
    """The rotation matrix of the unit quaternion (w, x, y, z)."""
    return [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
