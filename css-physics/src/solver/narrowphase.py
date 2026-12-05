"""The narrowphase (level 1 and each group's batch level): the contacts of each group the broadphase found near.

A contact is a depth (> 0: overlapping), a normal, and where it acts. Each shape pair has its own function:

  plane-sphere   one contact at the sphere's lowest point along the normal
  plane-box      PATCHW 'soft': one contact at a soft support patch; else one contact per corner
  sphere-sphere  one contact along the line between the centres (the broadphase flag is already exact)
  sphere-box     one contact at the box's point closest to the sphere's centre (or, for a centre inside the box,
                 out through the nearest face)
  box-box        the face axis that separates the boxes least picks one box's face as the reference: its
                 incident box's corners, clipped to the face (PATCHB 'corners'), or one soft patch (PATCHB 'soft')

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

CORNERS = [(sx, sy, sz) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
EPS = 0.000001


@dataclass
class Face:
    """A box/box pair's reference face (on box `ref`) and what its incident box's corners need."""
    ref: int
    incident: int
    prefix: str             # its properties' names start with this
    centre: list[Expr]      # the incident box's centre along the reference box's axes
    overlaps: list[Expr]    # the boxes' overlap along each of the reference box's axes
    overlap: Expr           # the least of them (< 0: separated)
    use: Expr | None = None  # the flag: this face is the pair's reference
    gate: str = ''           # use's name
    normal: Vec3 | None = None
    half: Expr | None = None              # the reference box's half extent along the normal
    lateral_half: tuple[Expr, Expr] | None = None
    along: Expr | None = None             # the incident box's centre along the normal, and laterally
    lateral: tuple[Expr, Expr] | None = None
    # per incident axis m: how far flipping a corner's sign along m moves the corner along the normal / laterally
    corner_along: tuple[Expr, ...] = ()
    corner_lateral: tuple[tuple[Expr, ...], tuple[Expr, ...]] = ((), ())
    axes: tuple[Vec3, Vec3] | None = None  # the face's lateral axes in world space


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
    corner: tuple[int, int, int] | None = None   # a box corner on a plane: its signs
    face: Face | None = None
    clipped: tuple[Expr, Expr] | None = None     # a box/box corner's position on the face, clipped to it


@dataclass
class Groups:
    """The narrowphase's results, per group id."""
    contacts: dict[str, list[Contact]] = field(default_factory=dict)
    touch: dict[str, Expr] = field(default_factory=dict)
    faces: dict[str, tuple[Face, Face]] = field(default_factory=dict)


class Narrowphase:
    def __init__(self, M):
        self.M, self.br = M, Bridge.of(M)
        self.p = self.br.program
        self.bodies = bodies(M)
        self.dynamic = getattr(M, 'DYN', None) or {}
        self.out = Groups()

    def let(self, name: str, value, flag: bool = False) -> Expr:
        """Declare a value: an <integer> where rigid3d declared one, else a <number>."""
        return self.p.let(name, value, kind=FLAG if flag else NUMBER)

    def let3(self, name: str, v: Vec3) -> Vec3:
        return Vec3(*(self.let(name + c, x) for c, x in zip('xyz', v)))

    def let_unless_alias(self, name: str, value) -> Expr:
        """let(), unless the value is a constant or a (negated) property, which rigid3d's PE declares nowhere."""
        value = lift(value)
        single = value.op == 'sum' and value.value == 0 and len(value.args) == 1 and value.args[0][0] == -1
        if value.op == 'prop' or (single and value.args[0][1].op == 'prop'):
            return value
        return self.let(name, value)

    # ---- groups --------------------------------------------------------------------------------------------------

    def run(self, groups: list[dict]) -> Groups:
        for gr in groups:
            a = self.bodies[gr['a']]
            flag = self.br.prop(gr['flag'])
            if gr['plane']:
                level = self.M.sched.PLANE_LEV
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
            normal, depth = self.dynamic[pl](a.index)
            return self.br.read3(normal), self.br.read(depth)
        if pl in self.M.WALLS:
            axis = self.M.WALLS[pl]
            away = self.let(f"{gr['id']}sg", -sign(a.p[axis]))   # from the nearer of the two walls
            n = Vec3(*(away if k == axis else 0 for k in range(3)))
            return n, abs_(a.p[axis]) - (self.M.WX if pl == 'X' else self.M.WZ)
        normal, point = self.M.PLANES[pl]
        n = Vec3(*normal)
        return n, dot(n, Vec3(*point) - a.p)

    def plane_sphere(self, gr, a: Body, flag: Expr, level: int) -> list[Contact]:
        with self.br.level(level), self.p.when(flag):
            n, d0 = self.plane(gr, a)
        offset = n * -a.radius
        return [Contact(a.index, None, a.radius + d0, n, a.p + offset, lift(1), f"{gr['id']}c0a", offset=offset)]

    def plane_box(self, gr, a: Body, flag: Expr, level: int) -> list[Contact]:
        gid, M = gr['id'], self.M
        with self.br.level(level), self.p.when(flag):
            n, d0e = self.plane(gr, a)
            d0 = self.let_unless_alias(f'{gid}d0', d0e)
            # e_k: half the depth difference between the box's two faces across axis k
            e = [self.let(f'{gid}e{k}', h * dot(n, axis)) for k, (h, axis) in enumerate(zip(a.half, a.axes))]
            if M.PATCHW == 'soft':
                # one contact at a soft support patch: the deepest corner is d0 + sum |e_k|, and the patch centre
                # sits -sign(e_k) h_k w_k along each axis, w_k = |e_k| / (PATCHC + depth - |e_k|): the even centroid
                # of the penetrating corners of a box resting (nearly) flat, the corner itself once it stands on it
                deepest = self.let(f'{gid}dm', d0 + sum_(abs_(ek) for ek in e))
                weight = [min_(1, abs_(ek) / max_(M.PATCHC + deepest - abs_(ek), EPS)) for ek in e]
                along = [self.let(f'{gid}o{k}', -sign(ek) * h * wk)
                         for k, (h, ek, wk) in enumerate(zip(a.half, e, weight))]
                offset = sum_vec(w * axis for w, axis in zip(along, a.axes))
                return [Contact(a.index, None, deepest, n, None, lift(1), f'{gid}c0a', offset=offset)]
        # one contact per corner: corner j's depth is affine in its signs, d0 - sum_k s_jk e_k
        contacts = []
        for j, signs in enumerate(CORNERS):
            depth = d0 + sum_(-s * ek for s, ek in zip(signs, e))
            contacts.append(Contact(a.index, None, depth, n, None, depth > 0, f'{gid}c{j}a', corner=signs))
        return contacts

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
                self.face_frame(face, ref, inc, rc)
            faces.append(face)
        fa, fb = faces
        with self.br.level(1), p.when(flag):
            # face-axis separation test, then exactly one reference face (ties go to a): with lateral clipping
            # either face gives the right patch, so testing both would only double the work
            overlapping = self.let(f'{gid}ov', min_(fa.overlap, fb.overlap) > 0, flag=True)
            self.let(f'{gid}uA', overlapping * (1 - (fa.overlap - fb.overlap > 0)), flag=True)
            self.let(f'{gid}uB', overlapping - fa.use, flag=True)
        self.out.faces[gid] = (fa, fb)
        contacts = []
        for face in faces:
            with self.br.level(level), p.when(face.use):
                contacts += self.soft_patch(face) if self.M.PATCHB == 'soft' else self.clipped_corners(face)
        return contacts

    def face_overlap(self, gid: str, ref: Body, inc: Body, C) -> Face:
        """(level 1) How far the boxes overlap along each of ref's face axes; C[k][m] = ref's axis k . inc's m."""
        prefix = f'{gid}r{ref.index}'
        centre = [self.let(f'{prefix}o{k}', dot(axis, inc.p - ref.p)) for k, axis in enumerate(ref.axes)]
        overlap = [self.let(f'{prefix}v{k}', ref.half[k] + sum_(inc.half[m] * abs_(C[k][m]) for m in range(3))
                            - abs_(centre[k])) for k in range(3)]
        return Face(ref.index, inc.index, prefix, centre, overlap, self.let(f'{prefix}om', min_(*overlap)))

    def face_frame(self, face: Face, ref: Body, inc: Body, C) -> None:
        """(the batch level, under the face's flag) The face's axes and the incident box in its frame."""
        pre, ov, centre = face.prefix, face.overlaps, face.centre
        fx = self.let(f'{pre}fx', min_(ov[1], ov[2]) - ov[0] > 0)
        fy = self.let(f'{pre}fy', (1 - fx) * (ov[2] - ov[1] > 0))
        fz = self.let(f'{pre}fz', 1 - fx - fy)
        f = (fx, fy, fz)   # which of ref's axes is the face normal
        s = [sign(c) for c in centre]
        face.normal = self.let3(f'{pre}n', sum_vec(f[k] * s[k] * ref.axes[k] for k in range(3)))

        def pick(vals):   # vals[k] for the normal's axis k; fx + fy + fz = 1 (constant for a cube)
            return vals[2] + fx * (vals[0] - vals[2]) + fy * (vals[1] - vals[2])

        rot = lambda k, d: (k + d) % 3
        face.half = self.let_unless_alias(f'{pre}hn', pick(ref.half))
        face.lateral_half = tuple(self.let_unless_alias(f'{pre}h{d}', pick([ref.half[rot(k, d)] for k in range(3)]))
                                  for d in (1, 2))
        # the incident corners' coordinates along (normal, lateral 1, lateral 2) are affine in the corner signs
        face.along = self.let(f'{pre}oa', sum_(f[k] * s[k] * centre[k] for k in range(3)))
        face.lateral = (self.let(f'{pre}m1', sum_(f[k] * centre[rot(k, 1)] for k in range(3))),
                        self.let(f'{pre}m2', sum_(f[k] * centre[rot(k, 2)] for k in range(3))))
        face.corner_along = tuple(self.let(f'{pre}A{m}', sum_(f[k] * s[k] * C[k][m] for k in range(3)) * inc.half[m])
                                  for m in range(3))
        face.corner_lateral = tuple(
            tuple(self.let(f'{pre}{letter}{m}', sum_(f[k] * C[rot(k, d)][m] for k in range(3)) * inc.half[m])
                  for m in range(3))
            for d, letter in ((1, 'P'), (2, 'Q')))
        face.axes = tuple(self.let3(f'{pre}{letter}', sum_vec(f[k] * ref.axes[rot(k, d)] for k in range(3)))
                          for d, letter in ((1, 'e'), (2, 'g')))

    def clip(self, name: str, x: Expr, half: Expr) -> Expr:
        return self.let(name, clamp(-1 * half, x, half))

    def clipped_corners(self, face: Face) -> list[Contact]:
        """Each incident corner, clipped laterally to the face: for crossed or overhanging boxes the clipped points
        are the corners of the real overlap patch."""
        contacts = []
        for j, signs in enumerate(CORNERS):
            cp = f'{face.prefix}c{j}'
            along = self.let(cp + 'al', face.along + sum_(sm * am for sm, am in zip(signs, face.corner_along)))
            lateral = [face.lateral[d] + sum_(sm * bm for sm, bm in zip(signs, face.corner_lateral[d])) for d in (0, 1)]
            depth = face.half - along
            clipped = (self.clip(cp + 'u', lateral[0], face.lateral_half[0]),
                       self.clip(cp + 'w', lateral[1], face.lateral_half[1]))
            active = self.let(cp + 'a', min_(depth, along + face.half) > 0, flag=True)
            contacts.append(Contact(face.incident, face.ref, depth, face.normal, None, active, cp + 'a', face=face,
                                    clipped=clipped))
        return contacts

    def soft_patch(self, face: Face) -> list[Contact]:
        """(experimental: leaning box piles jitter and never sleep with it) One contact at the incident box's soft
        support patch, as for the planes, its centre clamped to the face: the deepest incident corner is
        hn - oa + sum |A_m| deep, and each incident axis m moves the patch -sign(A_m) w_m of the way."""
        cp = f'{face.prefix}c0'
        reach = [abs_(am) for am in face.corner_along]
        deepest = self.let(cp + 'dm', face.half - face.along + sum_(reach))
        w = [self.let(cp + f'k{m}', -sign(am) * min_(1, reach[m] / max_(self.M.PATCHC + deepest - reach[m], EPS)))
             for m, am in enumerate(face.corner_along)]
        lateral = [face.lateral[d] + sum_(wm * bm for wm, bm in zip(w, face.corner_lateral[d])) for d in (0, 1)]
        clipped = (self.clip(cp + 'u', lateral[0], face.lateral_half[0]),
                   self.clip(cp + 'w', lateral[1], face.lateral_half[1]))
        return [Contact(face.incident, face.ref, deepest, face.normal, None, lift(1), cp + 'a', face=face,
                        clipped=clipped)]


def sum_vec(vs) -> Vec3:
    vs = list(vs)
    return Vec3(*(sum_(v[c] for v in vs) for c in range(3)))


def transpose(C):
    return [[C[m][k] for m in range(3)] for k in range(3)]


# ---- the unported solve's view ---------------------------------------------------------------------------------------

def narrowphase(M, groups: list[dict]) -> None:
    """Run the narrowphase and give each group dict the keys rigid3d.py's unported solve reads: cd (its contacts),
    tflag, and touch (sphere-box), refsel and dup (box-box)."""
    br = Bridge.of(M)
    out = Narrowphase(M).run(groups)
    for gr in groups:
        gid = gr['id']
        gr['cd'] = [_legacy_contact(br, c) for c in out.contacts[gid]]
        if gid in out.faces:
            gr['refsel'] = tuple(_legacy_face(br, f) for f in out.faces[gid])
            for c, d in zip(out.contacts[gid], gr['cd']):
                d['ref'] = gr['refsel'][0] if c.face is out.faces[gid][0] else gr['refsel'][1]
        if gid in out.touch:
            gr['touch'] = br.text(out.touch[gid])
        if gr['l0touch']:
            gr['tflag'] = gr['flag']
        else:
            gr['tflag'] = f'tc{gid}'
            if gid in out.faces:   # box-box: its solve is declared under each face's flag (3 rules instead of 6)
                gr['dup'] = (f'{gid}uA', f'{gid}uB')


def _legacy_contact(br: Bridge, c: Contact) -> dict:
    d = dict(a=c.body, bb=c.other, dd=br.text(c.depth), n=br.text3(c.normal),
             pt=br.text3(c.point) if c.point is not None else None, act=br.text(c.active), sg=c.name)
    if c.offset is not None:
        d['roff'] = br.text3(c.offset)
    if c.corner is not None:
        d['cs'] = c.corner
    if c.face is not None:
        d.update(l1=br.text(c.clipped[0]), l2=br.text(c.clipped[1]), ug=c.face.gate)
    return d


def _legacy_face(br: Bridge, f: Face) -> dict:
    t, t3 = br.text, br.text3
    return dict(I=f.incident, R=f.ref, rp=f.prefix, ovm=t(f.overlap), n=t3(f.normal), hn=t(f.half),
                hl1=t(f.lateral_half[0]), hl2=t(f.lateral_half[1]), oa=t(f.along), o1=t(f.lateral[0]),
                o2=t(f.lateral[1]), A=tuple(t(x) for x in f.corner_along),
                B1=tuple(t(x) for x in f.corner_lateral[0]), B2=tuple(t(x) for x in f.corner_lateral[1]),
                ax1=t3(f.axes[0]), ax2=t3(f.axes[1]))
