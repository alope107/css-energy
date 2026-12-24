"""The narrowphase (level 1 and each group's batch level): the contacts of each group the broadphase found near.

A contact is a depth (> 0: overlapping), a normal, and where it acts. Each shape pair has its own function:

  custom         the contacts the generator's M.CUSTOM gives (css-fps: a portal's rim), each with its point
  plane-sphere   one contact at the sphere's lowest point along the normal
  plane-box      one contact at a soft support patch
  sphere-sphere  one contact along the line between the centres (the broadphase flag is already exact)
  sphere-box     one contact at the box's point closest to the sphere's centre (or, for a centre inside the box,
                 out through the nearest face)
  box-box        the face axis that separates the boxes least picks one box's face as the reference (Face; no Contact:
                 boxpair.py works the patch out in the face's frame), unless an edge of one and an edge of the other
                 part them

Values a contact's solve needs only if the group is touching are declared at the group's batch level, under its
touch flag, next to the solve (one rule instead of two). Then each group gets that touch flag: the broadphase flag for
planes and sphere pairs, the closest-point test for sphere-box, and for box-box the face in use (the solve is
declared under each face's flag).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from cssgraph import FLAG, NUMBER, Expr, Vec3, abs_, clamp, dot, max_, min_, norm, sign, sum_
from cssgraph.expr import lift

from .bodies import Body, bodies
from .bridge import Bridge

EPS = 0.000001
# box pairs this close (px) at the predicted positions get a contact block: the floor, solved first, can push a body
# into a partner it was a hair clear of (a box leaning on another's edge skipped its contact for a step, sank in, and
# was shoved out)
NEAR = 0.3


@dataclass
class Face:
    """A box/box pair's reference face (on box `ref`) and both boxes in its frame."""
    ref: int
    incident: int
    prefix: str             # its properties' names start with this
    centre: list[Expr]      # the incident box's centre along the reference box's axes
    overlaps: list[Expr]    # the boxes' overlap along each of the reference box's axes
    overlap: Expr           # the least of them (< 0: separated)
    use: Expr | None = None  # the flag: this face is the pair's reference
    gate: str = ''           # use's name
    # its frame, right-handed: the normal (out of the reference box, to the incident one) and the face's two axes
    frame: tuple[Vec3, Vec3, Vec3] | None = None
    half: Expr | None = None              # the reference box's half extents along them
    lateral_half: tuple[Expr, Expr] | None = None
    inv_inertia: tuple[Expr, Expr, Expr] | None = None   # its inverse inertia about them
    along: Expr | None = None             # the incident box's centre along them
    lateral: tuple[Expr, Expr] | None = None
    cosines: tuple[tuple[Expr, ...], ...] = ()     # [d][m]: the frame's axis d . the incident box's axis m

    @property
    def normal(self) -> Vec3:
        return self.frame[0]


@dataclass
class Contact:
    body: int                     # the body whose side the normal points out of
    other: int | None             # the body it touches (None: a plane)
    depth: Expr
    normal: Vec3
    point: Vec3 | None            # where it acts, if the solve takes it from here
    active: Expr                  # 1 while the contact counts
    name: str
    offset: Vec3 | None = None    # the point relative to `body`'s centre
    patch: 'PlanePatch | None' = None            # a box on a plane: where in its support patch the push may act


@dataclass
class PlanePatch:
    """A box's support patch on a plane, in the box's own frame: the plane's normal, the patch's centre, and how far
    it reaches either side of the centre along each axis (0 along the normal, and across an edge or a corner)."""
    normal: Vec3
    centre: Vec3
    reach: Vec3


@dataclass
class Groups:
    """The narrowphase's results, per group id."""
    contacts: dict[str, list[Contact]] = field(default_factory=dict)
    touch: dict[str, Expr] = field(default_factory=dict)
    faces: dict[str, tuple[Face, Face]] = field(default_factory=dict)
    apart: dict[str, Expr] = field(default_factory=dict)   # box-box: 1 if an edge pair separates them


class Narrowphase:
    def __init__(self, M):
        self.M, self.br = M, Bridge.of(M)
        self.p = self.br.program
        self.bodies = bodies(M)
        self.dynamic = getattr(M, 'DYN', None) or {}
        self.custom = getattr(M, 'CUSTOM', None) or {}
        self.out = Groups()

    def let(self, name: str, value, flag: bool = False) -> Expr:
        """Declare a value: an <integer> where rigid3d declared one, else a <number>."""
        return self.p.let(name, value, kind=FLAG if flag else NUMBER)

    def let3(self, name: str, v: Vec3) -> Vec3:
        return Vec3(*(self.let(name + c, x) for c, x in zip('xyz', v)))

    # ---- groups --------------------------------------------------------------------------------------------------

    def run(self, groups: list[dict]) -> Groups:
        for gr in groups:
            a = self.bodies[gr['a']]
            flag = self.br.prop(gr['flag'])
            if gr['plane']:
                level = self.M.sched.PLANE_LEV
                if gr['plane'] in self.custom:
                    cs = self.custom_contacts(gr, a, level)
                else:
                    cs = self.plane_box(gr, a, flag, level) if a.is_box else self.plane_sphere(gr, a, flag, level)
            else:
                b = self.bodies[gr['b']]
                level = self.M.sched.PAIR_LEV[(gr['a'], gr['b'])]
                if not (a.is_box or b.is_box):
                    cs = self.sphere_sphere(gr, a, b, flag, level)
                elif a.is_box != b.is_box:
                    cs = self.sphere_box(gr, *((a, b) if b.is_box else (b, a)), flag, level)
                else:
                    cs = self.box_box(gr, a, b, flag, level)
            self.out.contacts[gr['id']] = cs
        self.touch_flags(groups)
        self.plane_touch_any(groups)
        return self.out

    def touch_flags(self, groups: list[dict]) -> None:
        """tc<id>: a sphere-box pair touches (planes and sphere pairs use their broadphase flag, box-box its faces')"""
        for gr in groups:
            if gr['id'] in self.out.touch:
                with self.br.level(1), self.p.when(self.br.prop(gr['flag'])):
                    self.let(f"tc{gr['id']}", self.out.touch[gr['id']], flag=True)

    # ---- planes --------------------------------------------------------------------------------------------------

    def plane(self, gr, a: Body) -> tuple[Vec3, Expr]:
        """The plane's normal (into the room) and the depth of body a's centre behind it (d0 = n . (P0 - p))."""
        pl = gr['plane']
        if pl in self.dynamic:
            normal, depth, *_ = self.dynamic[pl](a.index)
            return self.br.read3(normal), self.br.read(depth)
        if pl in self.M.WALLS:
            axis = self.M.WALLS[pl]
            away = self.let(f"{gr['id']}sg", -sign(a.p[axis]))   # from the nearer of the two walls
            n = Vec3(*(away if k == axis else 0 for k in range(3)))
            return n, abs_(a.p[axis]) - (self.M.WX if pl == 'X' else self.M.WZ)
        normal, point = self.M.PLANES[pl]
        n = Vec3(*normal)
        return n, dot(n, Vec3(*point) - a.p)

    def custom_contacts(self, gr, a: Body, level: int) -> list[Contact]:
        """The generator's own contacts, [(depth, normal, offset from a's centre)], always active (their depths
        say whether they push); one alone acts at its offset, several at their depth-weighted mean point."""
        found = self.custom[gr['plane']][1](a.index, level, gr['flag'])
        contacts = []
        for j, (depth, normal, offset) in enumerate(found):
            offset = self.br.read3(offset)
            contacts.append(Contact(a.index, None, self.br.read(depth), self.br.read3(normal), a.p + offset, lift(1),
                                    f"{gr['id']}c{j}a", offset=offset if len(found) == 1 else None))
        return contacts

    def plane_sphere(self, gr, a: Body, flag: Expr, level: int) -> list[Contact]:
        with self.br.level(level), self.p.when(flag):
            n, d0 = self.plane(gr, a)
        offset = n * -a.radius
        return [Contact(a.index, None, a.radius + d0, n, a.p + offset, lift(1), f"{gr['id']}c0a", offset=offset)]

    def plane_box(self, gr, a: Body, flag: Expr, level: int) -> list[Contact]:
        gid, M = gr['id'], self.M
        with self.br.level(level), self.p.when(flag):
            n, d0e = self.plane(gr, a)
            d0 = self.br.pe(f'{gid}d0', d0e)
            # e_k: half the depth difference between the box's two faces across axis k
            local = Vec3(*(self.br.pe(f'{gid}k{k}', dot(n, axis)) for k, axis in enumerate(a.axes)))
            e = [self.let(f'{gid}e{k}', h * nk) for k, (h, nk) in enumerate(zip(a.half, local))]
            # one contact at a soft support patch: the deepest corner is d0 + sum |e_k|, and the patch centre
            # sits -sign(e_k) h_k w_k along each axis, w_k = |e_k| / (PATCHC + depth - |e_k|): the even centroid
            # of the penetrating corners of a box resting (nearly) flat, the corner itself once it stands on it
            deepest = self.let(f'{gid}dm', d0 + sum_(abs_(ek) for ek in e))
            weight = [self.let(f'{gid}y{k}', min_(1, abs_(ek) / max_(M.PATCHC + deepest - abs_(ek), EPS)))
                      for k, ek in enumerate(e)]
            along = [self.let(f'{gid}o{k}', -sign(ek) * h * wk)
                     for k, (h, ek, wk) in enumerate(zip(a.half, e, weight))]
            # (the patch narrows to its corner as smoothly as its centre moves there)
            reach = [self.let(f'{gid}h{k}', h * (1 - wk)) for k, (h, wk) in enumerate(zip(a.half, weight))]
            here = lift(1)
            if gr['plane'] in self.dynamic:
                place, size, gap = self.dynamic[gr['plane']](a.index)[2:]
                along, reach = self.within(gid, a, along, reach, place, size)
                here = self.let(f'{gid}in', 1 - (self.br.read(gap) > 0))
                deepest = here * deepest
            offset, reach = sum_vec(w * axis for w, axis in zip(along, a.axes)), Vec3(*reach)
            return [Contact(a.index, None, deepest, n, None, here, f'{gid}c0a', offset=offset,
                            patch=PlanePatch(local, Vec3(*along), reach))]

    def within(self, gid: str, a: Body, along: list[Expr], reach: list[Expr], place: Vec3, size: Vec3):
        """A box's support patch cut to the part of the plane there is (css-fps: a block's face, edge or corner, its centre
        from the body's and its half sizes): both as boxes along the world's axes, then brought back to the body's own."""
        middle, wide = [], []
        for u, (c, q, h) in enumerate(zip('xyz', self.br.read3(place), self.br.read3(size))):
            centre = self.let(f'{gid}cc{c}', sum_(o * axis[u] for o, axis in zip(along, a.axes)))
            ext = self.let(f'{gid}ce{c}', sum_(r * abs_(axis[u]) for r, axis in zip(reach, a.axes)))
            lo, hi = self.let(f'{gid}cl{c}', max_(centre - ext, q - h)), self.let(f'{gid}ch{c}', min_(centre + ext, q + h))
            middle.append(0.5 * (lo + hi))
            wide.append(self.let(f'{gid}cw{c}', max_(0, 0.5 * (hi - lo))))
        middle = Vec3(*(self.let(f'{gid}cm{c}', m) for c, m in zip('xyz', middle)))
        return ([self.let(f'{gid}co{k}', clamp(-1 * h, dot(axis, middle), h)) for k, (h, axis) in enumerate(zip(a.half, a.axes))],
                [self.let(f'{gid}ci{k}', min_(h, sum_(w * abs_(c) for w, c in zip(wide, axis)))) for k, (h, axis) in enumerate(zip(a.half, a.axes))])

    def plane_touch_any(self, groups: list[dict]) -> None:
        """tw<i>: body i touches some plane (the plane batch updates its totals under it)."""
        with self.br.level(0):
            for a in self.bodies:
                flags = [self.br.prop(gr['flag']) for gr in groups if gr['plane'] and gr['a'] == a.index]
                with self.p.when(a.simulated):
                    self.let(f'tw{a.index}', sign(sum_(flags)), flag=True)

    # ---- spheres -------------------------------------------------------------------------------------------------

    def sphere_sphere(self, gr, a: Body, b: Body, flag: Expr, level: int) -> list[Contact]:
        gid = gr['id']
        with self.br.level(level), self.p.when(flag):   # (the broadphase flag is already the touch test)
            apart = a.p - b.p
            dist = self.let(f'{gid}di', max_(norm(apart), EPS))
            n = self.let3(f'{gid}n', apart / dist)
        offset = n * -a.radius
        return [Contact(a.index, b.index, a.radius + b.radius - dist, n, a.p - n * a.radius, lift(1), f'{gid}c0a',
                        offset=offset)]

    def sphere_box(self, gr, s: Body, box: Body, flag: Expr, level: int) -> list[Contact]:
        gid, r = gr['id'], s.radius
        with self.br.level(1), self.p.when(flag):
            # the sphere's centre in the box's frame, and how far it is outside the box along each axis
            local = [self.let(f'{gid}l{k}', dot(axis, s.p - box.p)) for k, axis in enumerate(box.axes)]
            out = [self.let(f'{gid}e{k}', lk - clamp(-h, lk, h)) for k, (h, lk) in enumerate(zip(box.half, local))]
            dist = self.let(f'{gid}di', norm(Vec3(*out)))
        # touching iff the closest point is within r (a centre inside the box has dist 0); declared with the other
        # touch flags, after every group (touch_flags)
        touching = self.p.prop(f'tc{gid}', FLAG)
        self.out.touch[gid] = r - dist > 0
        with self.br.level(level), self.p.when(touching):
            outside = self.let(f'{gid}o', sign(dist))
            # inside: out through the face it is least deep behind
            pen = [h - abs_(lk) for h, lk in zip(box.half, local)]
            fx = self.let(f'{gid}fx', min_(pen[1], pen[2]) - pen[0] > 0)
            fy = self.let(f'{gid}fy', (1 - fx) * (pen[2] - pen[1] > 0))
            face = (fx, fy, 1 - fx - fy)
            n_local = [outside * ek / max_(dist, EPS) + (1 - outside) * fk * sign(lk)
                       for ek, fk, lk in zip(out, face, local)]
            depth = self.let(f'{gid}d', outside * (r - dist) + (1 - outside) * (r + min_(*pen)))
            n = self.let3(f'{gid}n', sum_vec(nk * axis for nk, axis in zip(n_local, box.axes)))
        offset = n * -r
        return [Contact(s.index, box.index, depth, n, s.p - n * r, lift(1), f'{gid}c0a', offset=offset)]

    # ---- boxes ---------------------------------------------------------------------------------------------------

    def box_box(self, gr, a: Body, b: Body, flag: Expr, level: int) -> list[Contact]:
        gid, p = gr['id'], self.p
        uses = (p.prop(f'{gid}uA', FLAG), p.prop(f'{gid}uB', FLAG))   # (declared below, after both faces)
        with self.br.level(1), p.when(flag):
            # C[k][m]: a's axis k . b's axis m
            C = [[self.let(f'{gid}C{k}{m}', dot(ak, bm)) for m, bm in enumerate(b.axes)] for k, ak in enumerate(a.axes)]
        faces = []
        for (ref, inc), use, gate in zip(((a, b), (b, a)), uses, (f'{gid}uA', f'{gid}uB')):
            rc = C if ref is a else transpose(C)
            with self.br.level(1), p.when(flag):
                face = self.face_overlap(gid, ref, inc, rc)
            face.use, face.gate = use, gate
            with self.br.level(level), p.when(use):
                self.face_frame(gid, face, ref, inc, rc)
            faces.append(face)
        fa, fb = faces
        with self.br.level(1), p.when(flag):
            # face-axis separation test, then exactly one reference face (ties go to a): clipped to the face, either
            # gives the right patch, so testing both would only double the work
            overlapping = self.let(f'{gid}ov', min_(fa.overlap, fb.overlap) + NEAR > 0, flag=True)
            self.let(f'{gid}uA', overlapping * (1 - (fa.overlap - fb.overlap > 0)), flag=True)
            self.let(f'{gid}uB', overlapping - fa.use, flag=True)
        self.out.faces[gid] = (fa, fb)
        with self.br.level(level), p.when_any(*uses):
            self.out.apart[gid] = self.let(f'{gid}x', self.edge_gap(a, b, C, fa.centre) - NEAR > 0)
        return []   # (the pair's contact is its face: boxpair.py)

    @staticmethod
    def edge_gap(a: Body, b: Body, C, centre: list[Expr]) -> Expr:
        """The boxes' largest separation along the nine cross products of an edge of each (a's axis k x b's axis m),
        which the face axes miss: two boxes passing edge to edge had a contact 12 px apart. Not normalized (a cross
        product is at most 1 long), so it never overstates the gap, and it is 0 for parallel edges. centre: b's
        centre along a's axes."""
        gaps = []
        for k in range(3):
            k1, k2 = (k + 1) % 3, (k + 2) % 3
            for m in range(3):
                m1, m2 = (m + 1) % 3, (m + 2) % 3
                gaps.append(abs_(centre[k2] * C[k1][m] - centre[k1] * C[k2][m])
                            - a.half[k1] * abs_(C[k2][m]) - a.half[k2] * abs_(C[k1][m])
                            - b.half[m1] * abs_(C[k][m2]) - b.half[m2] * abs_(C[k][m1]))
        return max_(*gaps)

    def face_overlap(self, gid: str, ref: Body, inc: Body, C) -> Face:
        """(level 1) How far the boxes overlap along each of ref's face axes; C[k][m] = ref's axis k . inc's m."""
        prefix = f'{gid}r{ref.index}'
        centre = [self.let(f'{prefix}o{k}', dot(axis, inc.p - ref.p)) for k, axis in enumerate(ref.axes)]
        overlap = [self.let(f'{prefix}v{k}', ref.half[k] + sum_(inc.half[m] * abs_(C[k][m]) for m in range(3))
                            - abs_(centre[k])) for k in range(3)]
        return Face(ref.index, inc.index, prefix, centre, overlap, self.let(f'{prefix}om', min_(*overlap)))

    def face_frame(self, gid: str, face: Face, ref: Body, inc: Body, C) -> None:
        """(the batch level, under the face's flag) The face's frame, and both boxes in it."""
        pre, ov, centre = face.prefix, face.overlaps, face.centre
        fx = self.let(f'{pre}fx', min_(ov[1], ov[2]) - ov[0] > 0)
        fy = self.let(f'{pre}fy', (1 - fx) * (ov[2] - ov[1] > 0))
        fz = self.let(f'{pre}fz', 1 - fx - fy)
        f = (fx, fy, fz)   # which of ref's axes is the face normal, and with its sign
        g = [self.let(f'{pre}g{k}', fk * sign(c)) for k, (fk, c) in enumerate(zip(f, centre))]
        # the frame is ref's axes k, k + 1, k + 2 (cyclic: right-handed), the first and the last times the sign
        rows = ((g, 0), (f, 1), (g, 2))
        rot = lambda k, d: (k + d) % 3

        def pick(vals):   # vals[k] for the normal's axis k; fx + fy + fz = 1 (constant for a cube)
            return vals[2] + fx * (vals[0] - vals[2]) + fy * (vals[1] - vals[2])

        def across(name, of):   # sum over k of the row's flag times ref's axis k + d's value
            return tuple(self.let(f'{pre}{name}{d}', sum_(w[k] * of(rot(k, d)) for k in range(3))) for w, d in rows)

        face.frame = tuple(self.let3(f'{pre}n{d}', sum_vec(w[k] * ref.axes[rot(k, d)] for k in range(3))) for w, d in rows)
        ii = [round(v, 9) for v in ref.inv_inertia]
        half = [self.br.pe(f'{pre}h{d}', pick([ref.half[rot(k, d)] for k in range(3)])) for d in range(3)]
        face.half, face.lateral_half = half[0], tuple(half[1:])
        face.inv_inertia = tuple(self.br.pe(f'{pre}j{d}', pick([ii[rot(k, d)] for k in range(3)])) for d in range(3))
        face.along, *lateral = across('m', lambda k: centre[k])
        face.lateral = tuple(lateral)
        columns = [across(f'c{m}', lambda k: C[k][m]) for m in range(3)]
        face.cosines = tuple(tuple(col[d] for col in columns) for d in range(3))


def sum_vec(vs) -> Vec3:
    vs = list(vs)
    return Vec3(*(sum_(v[c] for v in vs) for c in range(3)))


def transpose(C):
    return [[C[m][k] for m in range(3)] for k in range(3)]
