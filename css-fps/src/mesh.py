"""mesh.py: polygon meshes as CSS faces (props.py; experiments/visuals/).

World coordinates are the engine's: CSS px, y down (the floor at y 0, the ceiling at -CEIL). A mesh is a list of
convex planar polygons (each a list of 3 or 4 points, clockwise on the screen seen from the front, as an element's
corners go) with a
colour. Each polygon becomes one element:

- `homog` (the default): a SOLID-COLOUR square mapped onto the polygon by a matrix3d whose bottom row is a 2D
  homography in the polygon's plane. A square can be sent to any convex quad that way, and a triangle is a quad with a
  sub-pixel bulge on one edge. A layer whose paint is one solid rect is drawn by cc as a solid-colour quad: no raster
  tiles at all, whatever its scale on the screen, so walking around a mesh costs no raster.
- `border`: the classic CSS triangle (a zero box with two borders), mapped affinely: a painted layer, re-rastered
  whenever its scale on the screen changes (every frame of a walk).

Faces are lit at build time (flat shading: the engine's light, rigid3d.LIGHT, plus a sky/ground ambient), so nothing
about them changes at runtime and they never restyle.
"""
import math

def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def mul(a, s): return (a[0] * s, a[1] * s, a[2] * s)
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def norm(a):
    l = math.sqrt(dot(a, a)) or 1
    return (a[0] / l, a[1] / l, a[2] / l)
def lerp(a, b, t): return add(a, mul(sub(b, a), t))


def fmt(v):
    s = f'{v:.4f}'.rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


def normal(poly):
    """The polygon's outward unit normal (Newell's method: robust for near-degenerate quads)."""
    n = [0.0, 0.0, 0.0]
    for i, p in enumerate(poly):
        q = poly[(i + 1) % len(poly)]
        n[0] += (p[1] - q[1]) * (p[2] + q[2])
        n[1] += (p[2] - q[2]) * (p[0] + q[0])
        n[2] += (p[0] - q[0]) * (p[1] + q[1])
    # (the winding convention: a polygon's points go clockwise ON THE SCREEN (y down) seen from its front, the order
    # an element's corners go: top-left, top-right, bottom-right, bottom-left)
    return norm(n)


def grow(poly, e):
    """Push every edge out by e (world px) in the polygon's plane: neighbours overlap a little, so no seam lets the
    background through where two antialiased edges meet."""
    if e <= 0:
        return poly
    n = normal(poly)
    k = len(poly)
    # offset lines, intersected pairwise (a convex polygon's mitred offset)
    out = []
    for i in range(k):
        p0, p1, p2 = poly[i - 1], poly[i], poly[(i + 1) % k]
        d0, d1 = norm(sub(p1, p0)), norm(sub(p2, p1))
        o0, o1 = norm(cross(d0, n)), norm(cross(d1, n))   # outward in-plane normals of the two edges
        # the corner moves along the bisector of the two offsets, by e / cos(half the turn)
        b = norm(add(o0, o1))
        c = max(0.25, dot(b, o0))
        out.append(add(p1, mul(b, e / c)))
    # (if the winding made the offsets point inward, flip)
    cen = mul(poly[0], 0)
    for p in poly: cen = add(cen, mul(p, 1 / k))
    if dot(sub(out[0], poly[0]), sub(poly[0], cen)) < 0:
        out = [add(p, sub(p, q)) for p, q in zip(poly, out)]
    return out


def square_to_quad(q):
    """The 3x3 homography taking the unit square's corners (0,0),(1,0),(1,1),(0,1) to the 2D points q[0..3]
    (Heckbert 1989). Rows."""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = q
    dx1, dx2, dy1, dy2 = x1 - x2, x3 - x2, y1 - y2, y3 - y2
    sx, sy = x0 - x1 + x2 - x3, y0 - y1 + y2 - y3
    if abs(sx) < 1e-12 and abs(sy) < 1e-12:      # a parallelogram: affine
        return [[x1 - x0, x3 - x0, x0], [y1 - y0, y3 - y0, y0], [0, 0, 1]]
    den = dx1 * dy2 - dx2 * dy1
    g = (sx * dy2 - dx2 * sy) / den
    h = (dx1 * sy - sx * dy1) / den
    return [[x1 - x0 + g * x1, x3 - x0 + h * x3, x0], [y1 - y0 + g * y1, y3 - y0 + h * y3, y0], [g, h, 1]]


S = 100     # the element's side (px): the homography's input square


def quad_matrix(pts):
    """matrix3d (16 numbers, column-major) placing an S x S element onto the convex planar quad pts (4 world points,
    counter-clockwise from outside), its front face out."""
    n = normal(pts)
    o = pts[0]
    u = norm(sub(pts[1], pts[0]))
    v = cross(n, u)          # (u, v, n) right-handed in CSS's sense: u x v = n
    q2 = [(dot(sub(p, o), u), dot(sub(p, o), v)) for p in pts]
    H = square_to_quad(q2)
    # element (x, y) -> square (x/S, y/S) -> plane (a, b, w) -> world o*w + a*u + b*v
    # 4x4 rows acting on (x, y, z, 1): plane = H . (x/S, y/S, 1); z passes as the normal (unused by a flat element)
    Hs = [[H[r][0] / S, H[r][1] / S, H[r][2]] for r in range(3)]
    # world_hom = [u v n o] . [a, b, z, w]^T with [a b z w] = rows (Hs0, Hs1, (0 0 1 0), Hs2)
    rows4 = [[Hs[0][0], Hs[0][1], 0, Hs[0][2]], [Hs[1][0], Hs[1][1], 0, Hs[1][2]], [0, 0, 1, 0], [Hs[2][0], Hs[2][1], 0, Hs[2][2]]]
    E = [[u[0], v[0], n[0], o[0]], [u[1], v[1], n[1], o[1]], [u[2], v[2], n[2], o[2]], [0, 0, 0, 1]]
    M = [[sum(E[r][k] * rows4[k][c] for k in range(4)) for c in range(4)] for r in range(4)]
    return [M[r][c] for c in range(4) for r in range(4)]


def tri_as_quad(t, bulge):
    """A triangle as a convex quad: a fourth point just outside the middle of its longest edge (the homography needs
    four points, no three on a line)."""
    n = normal(t)
    best = max(range(3), key=lambda i: dot(sub(t[(i + 1) % 3], t[i]), sub(t[(i + 1) % 3], t[i])))
    a, b = t[best], t[(best + 1) % 3]
    out = norm(cross(sub(b, a), n))
    m = add(lerp(a, b, 0.5), mul(out, bulge))
    # order: a, m, b, c (counter-clockwise, m between a and b)
    c = t[(best + 2) % 3]
    return [a, m, b, c]


def border_matrix(t):
    """matrix3d for the border triangle (S x S box, its top-left half drawn: (0,0),(S,0),(0,S)) onto triangle t,
    affinely. Front face out."""
    a, b, c = t
    n = normal(t)
    e1, e2 = mul(sub(b, a), 1 / S), mul(sub(c, a), 1 / S)
    # the element's +z must point out: (0,0)->(S,0)->(0,S) is clockwise on the screen (y down) = counter-clockwise from
    # +z in CSS's frame, so e1 x e2 should point along n; if not, swap
    if dot(cross(e1, e2), n) < 0:
        e1, e2 = e2, e1
    return [*e1, 0, *e2, 0, *n, 0, *a, 1]


LIGHT = (-0.35, -1.0, 0.5)
_l = math.sqrt(dot(LIGHT, LIGHT)); LIGHT = tuple(c / _l for c in LIGHT)


def hexrgb(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def shade(col, n, emit=0.0, light=LIGHT):
    """Flat shading at build: Lambert from the engine's light plus a sky (above) / ground (below) ambient."""
    r, g, b = hexrgb(col) if isinstance(col, str) else col
    lam = max(0.0, dot(n, light))
    sky = 0.5 - 0.5 * n[1]          # 1 facing up (y down), 0 facing down
    k = 0.46 + 0.16 * sky + 0.5 * lam
    k = k * (1 - emit) + emit
    c = lambda v: max(0, min(255, round(255 * (v * k) ** (1 / 1.0))))
    return f'#{c(r):02x}{c(g):02x}{c(b):02x}'


def faces(mesh, mode='homog', grow_by=0.6, bulge=0.6):
    """[(matrix3d numbers, colour, kind)] for a mesh: [(poly, colour or (colour, emit))].
    kind 'q' a solid quad (homog), 't' a border triangle."""
    out = []
    for poly, col in mesh:
        emit = 0.0
        if isinstance(col, tuple) and isinstance(col[0], str):
            col, emit = col
        n = normal(poly)
        c = shade(col, n, emit)
        if mode == 'border' and len(poly) == 3:
            out.append((border_matrix(grow(poly, grow_by)), c, 't'))
        elif len(poly) == 3:
            out.append((quad_matrix(tri_as_quad(grow(poly, grow_by), bulge)), c, 'q'))
        elif len(poly) == 4:
            if mode == 'border':
                g = grow(poly, grow_by)
                out += [(border_matrix([g[0], g[1], g[2]]), c, 't'), (border_matrix([g[0], g[2], g[3]]), c, 't')]
            else:
                out.append((quad_matrix(grow(poly, grow_by)), c, 'q'))
        else:
            raise ValueError('polygons are triangles or quads')
    return out


# ---- shapes (all y down; counter-clockwise seen from outside) ----

def lathe(profile, seg, centre=(0, 0, 0), phase=0.0):
    """A surface of revolution about the vertical axis: profile [(radius, y)] from the top down (y down, so increasing).
    Quads between rings (triangles where a radius is 0)."""
    cx, cy, cz = centre
    ring = lambda r, y: [(cx + r * math.cos(phase + 2 * math.pi * k / seg), cy + y, cz + r * math.sin(phase + 2 * math.pi * k / seg)) for k in range(seg)]
    rings = [ring(r, y) for r, y in profile]
    polys = []
    for j in range(len(profile) - 1):
        A, B = rings[j], rings[j + 1]
        for k in range(seg):
            k1 = (k + 1) % seg
            p = [A[k], A[k1], B[k1], B[k]]
            if profile[j][0] == 0:
                p = [A[k], B[k1], B[k]]
            elif profile[j + 1][0] == 0:
                p = [A[k], A[k1], B[k]]
            polys.append(list(reversed(p)))     # (outward: clockwise on the screen seen from outside)
    return polys


def flip(polys):
    return [list(reversed(p)) for p in polys]


def tube(curve, n, seg, radius, closed=True):
    """A tube of `seg` sides along curve(t), t in [0, 1), sampled n times (parallel-transport frames)."""
    pts = [curve(i / n) for i in range(n)]
    tang = [norm(sub(pts[(i + 1) % n], pts[i - 1])) for i in range(n)]
    # initial normal
    a = (0, 1, 0) if abs(tang[0][1]) < 0.9 else (1, 0, 0)
    nr = norm(cross(tang[0], a))
    frames = []
    for i in range(n):
        t = tang[i]
        nr = norm(sub(nr, mul(t, dot(nr, t))))
        frames.append((nr, cross(t, nr)))
    # close the twist
    rings = []
    for i in range(n):
        nr, bn = frames[i]
        rings.append([add(pts[i], add(mul(nr, radius * math.cos(2 * math.pi * k / seg)), mul(bn, radius * math.sin(2 * math.pi * k / seg)))) for k in range(seg)])
    polys = []
    for i in range(n if closed else n - 1):
        A, B = rings[i], rings[(i + 1) % n]
        # match the closing ring's rotation (twist) by nearest start
        off = 0
        if i == n - 1:
            off = min(range(seg), key=lambda s: dot(sub(B[s], A[0]), sub(B[s], A[0])))
        for k in range(seg):
            k1 = (k + 1) % seg
            polys.append([A[k], B[(k + off) % seg], B[(k1 + off) % seg], A[k1]])
    return polys


def torus_knot(p=2, q=3, R=60, r=22, centre=(0, 0, 0)):
    cx, cy, cz = centre
    def c(t):
        a = 2 * math.pi * t
        rr = R + r * math.cos(q * a)
        return (cx + rr * math.cos(p * a), cy - r * math.sin(q * a), cz + rr * math.sin(p * a))
    return c


def box(lo, hi):
    """An axis-aligned box's six faces, counter-clockwise from outside (y down)."""
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    P = lambda x, y, z: (x, y, z)
    return [
        [P(x0, y0, z1), P(x1, y0, z1), P(x1, y1, z1), P(x0, y1, z1)],   # +z (front)
        [P(x1, y0, z0), P(x0, y0, z0), P(x0, y1, z0), P(x1, y1, z0)],   # -z
        [P(x1, y0, z1), P(x1, y0, z0), P(x1, y1, z0), P(x1, y1, z1)],   # +x
        [P(x0, y0, z0), P(x0, y0, z1), P(x0, y1, z1), P(x0, y1, z0)],   # -x
        [P(x0, y0, z0), P(x1, y0, z0), P(x1, y0, z1), P(x0, y0, z1)],   # top (-y)
        [P(x0, y1, z1), P(x1, y1, z1), P(x1, y1, z0), P(x0, y1, z0)],   # bottom (+y)
    ]


def icosahedron(r, centre=(0, 0, 0)):
    """A regular icosahedron (20 triangles, convex: it never splits itself in the 3D sort)."""
    t = (1 + 5 ** 0.5) / 2
    v = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    k = r / math.sqrt(1 + t * t)
    v = [add(centre, mul(p, k)) for p in v]
    F = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
         (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    out = []
    c = centre
    for a, b, d in F:
        tri = [v[a], v[b], v[d]]
        # outward: the normal points away from the centre
        m = mul(add(add(tri[0], tri[1]), tri[2]), 1 / 3)
        if dot(normal(tri), sub(m, c)) < 0:
            tri = tri[::-1]
        out.append(tri)
    return out
