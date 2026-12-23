"""A box on a box: one pair's contact, solved in its reference face's own frame.

The frame is right-handed: axis 0 is the face's normal, out of the reference box to the other (incident) one, axes 1
and 2 lie in the face. In it the reference box is axis-aligned, so its inertia is diagonal and its levers are the
contact point itself, and the incident box's axes are nine numbers the narrowphase has already (Face.cosines). Solved
in world space the same contact took over twice the arithmetic, all of it dot products that are 0, 1 or known here.

The contact is a support patch (docs/ARCHITECTURE.md §2 "Contact model"): the rectangle the incident box rests on,
from the same closed form as a box on a plane (narrowphase.plane_box), clipped to the face. The push acts where in it
it stops the two boxes from turning relative to each other.
"""
from __future__ import annotations

from cssgraph import Expr, Vec3, abs_, clamp, cross, dot, hypot, max_, min_, pow_, sign, sum_
from cssgraph.expr import ZERO, lift

from .bodies import Body
from .bridge import Bridge
from .narrowphase import Face

EPS, EPS_Q = 0.000001, 0.000000001


class Turn:
    """How one box of the pair answers a torque: its inverse inertia about the frame's axes, and back to world space."""

    def __init__(self, br: Bridge, name: str, body: Body, face: Face, share: Expr, rate: float):
        self.br, self.name, self.body, self.face = br, name, body, face
        self.share, self.rate = share, rate            # what the shock propagation leaves of a turn; 1 / step
        self.reference = body.index == face.ref
        ii = [round(v, 9) for v in body.inv_inertia]
        self.round = max(ii) - min(ii) < 1e-9            # a cube's inertia is a sphere's: a number
        self.ii = ii
        # about the frame's axes, where that is diagonal
        self.diagonal = (ii[0],) * 3 if self.round else face.inv_inertia if self.reference else None

    def about(self, u: Expr, v: Expr) -> Expr:
        """The inverse inertia along the vector (0, u, v)."""
        if self.diagonal:
            return self.diagonal[1] * u * u + self.diagonal[2] * v * v if not self.round else self.ii[0] * (u * u + v * v)
        _, b, c = self.face.cosines
        return sum_(ii * pow_(bm * u + cm * v, 2) for ii, bm, cm in zip(self.ii, b, c))

    def give(self) -> tuple[Expr, Expr, Expr]:
        """The 2 x 2 inverse inertia about the face's two axes: 11, 12, 22."""
        if self.diagonal:
            return lift(self.diagonal[1]), ZERO, lift(self.diagonal[2])
        _, b, c = self.face.cosines
        return tuple(sum_(ii * x * y for ii, x, y in zip(self.ii, p, q)) for p, q in ((b, b), (b, c), (c, c)))

    def push(self, torque: Vec3) -> tuple[Expr, Expr]:
        """The turn a torque gives about the face's two axes (kept for spin())."""
        self.torque = torque
        if self.diagonal:
            return self.diagonal[1] * torque[1], self.diagonal[2] * torque[2]
        a, b, c = self.face.cosines
        self.local = [self.br.pe(f'{self.name}i{m}', ii * (a[m] * torque[0] + b[m] * torque[1] + c[m] * torque[2]))
                      for m, ii in enumerate(self.ii)]
        return sum_(x * t for x, t in zip(b, self.local)), sum_(x * t for x, t in zip(c, self.local))

    def spin(self, t1: Expr, t2: Expr, way: int) -> Vec3:
        """The spin the pushed torque and (0, t1, t2) add to the body, in world space (way: +1 or -1)."""
        scale = way * self.rate
        if self.diagonal:
            whole = (self.torque[0], self.torque[1] + t1, self.torque[2] + t2)
            parts = [self.br.pe(f'{self.name}j{d}', scale * i * self.share * t) for d, (i, t) in enumerate(zip(self.diagonal, whole))]
            axes = self.face.frame
        else:
            _, b, c = self.face.cosines
            parts = [self.br.pe(f'{self.name}j{m}', scale * self.share * (self.local[m] + ii * (b[m] * t1 + c[m] * t2)))
                     for m, ii in enumerate(self.ii)]
            axes = self.body.axes
        return Vec3(*(sum_(t * axis[k] for t, axis in zip(parts, axes)) for k in range(3)))


def solve_pair(solve, face: Face, apart: Expr) -> list:
    """(at the batch level, under the face's gate) What the contact does to the incident and the reference box:
    [(body index, Push)]. apart: 1 if an edge pair separates them."""
    from .solve import LEVEL, Push, inv_mass, upward
    br, k, totals = solve.br, solve.k, solve.totals
    pe = br.pe
    I, R = solve.bodies[face.incident], solve.bodies[face.ref]
    n = face.normal
    a, b, c = face.cosines
    side = Vec3(1, 0, 0)

    # ---- the patch: how deep, where, how far it reaches along the face's axes
    hold, up = solve.held_up(I, R, n)
    deep = pe('dm', face.overlap - dot(totals.moved(I.index) - totals.moved(R.index) + hold * k.step, n))
    drop = [h * abs_(am) for h, am in zip(I.half, a)]     # (half the depth difference across each of its axes)
    weight = [pe(f'w{m}', min_(1, d / max_(solve.M.PATCHC + deep - d, EPS))) for m, d in enumerate(drop)]
    reach = [pe(f'h{m}', h * (1 - w)) for m, (h, w) in enumerate(zip(I.half, weight))]
    at = [pe(f'o{m}', -sign(am) * h * w) for m, (am, h, w) in enumerate(zip(a, I.half, weight))]
    middle, half_width = [], []
    for d, (row, centre, limit) in enumerate(zip((b, c), face.lateral, face.lateral_half)):
        mid = pe(f'c{d}', centre + sum_(o * x for o, x in zip(at, row)))
        ext = pe(f'x{d}', sum_(h * abs_(x) for h, x in zip(reach, row)))
        lo, hi = pe(f'a{d}', max_(-1 * limit, mid - ext)), pe(f'b{d}', min_(limit, mid + ext))
        middle.append(pe(f'q{d}', 0.5 * (lo + hi)))
        half_width.append(pe(f'k{d}', max_(0, 0.5 * (hi - lo))))
    # its depth: at its middle, but at least half the deepest corner's (two corners in, two out)
    depth = pe('D', (1 - apart) * max_(0, 0.5 * deep, deep - sum_(h * abs_(am) for h, am in zip(reach, a))))

    # ---- the bodies in the frame
    rI = Vec3(pe('r0', face.half - face.along), *(pe(f'r{d + 1}', q - m) for d, (q, m) in enumerate(zip(middle, face.lateral))))
    rR = Vec3(face.half, *middle)
    # the push will act as near below each centre of mass as the patch goes
    near = lambda name, r: [pe(f'{name}{d}', r[d + 1] - clamp(-1 * half_width[d], r[d + 1], half_width[d])) for d in (0, 1)]
    lI, lR = near('m', rI), near('n', rR)
    apart_v = br.pe3('v', totals.velocity(I.index) - totals.velocity(R.index) + hold)
    V = Vec3(*(pe(f'V{d}', dot(axis, apart_v)) for d, axis in enumerate(face.frame)))
    wI, wR = (Vec3(*(pe(f'{name}{d}', dot(axis, totals.spin(body.index))) for d, axis in enumerate(face.frame)))
              for name, body in (('S', I), ('T', R)))
    onI, onR = pe('vi', wI.y * lI[1] - wI.z * lI[0]), pe('vq', wR.z * lR[0] - wR.y * lR[1])
    vn = pe('vn', V.x + onI + onR)
    # shock propagation: the lower body, or one pushed against a wall, counts as heavier, and takes none of the other's
    # torque; a sleeping one is immovable
    up = up if up is not None else upward(br, n)
    slow = solve.slowness(vn)
    pressI, pressR = solve.pressed(I, -1 * up, n, vn), solve.pressed(R, up, -n, vn)
    turnI = Turn(br, 'i', I, face, pe('si', solve.torque_share(I, pressI, slow, onI, vn)), k.rate)
    turnR = Turn(br, 'r', R, face, pe('sr', solve.torque_share(R, pressR, slow, onR, vn)), k.rate)

    # ---- along the normal (solve.impulse has the reasons)
    linear = pe('ml', inv_mass(I) * pressI.along(n) + inv_mass(R) * pressR.along(n))
    wn = pe('wn', linear + turnI.about(lI[1], -1 * lI[0]) * turnI.share + turnR.about(lR[1], -1 * lR[0]) * turnR.share)
    approach = max_(0, -1 * vn) * k.step
    stop = pe('lv', min_(depth, approach))
    push_out = pe('le', max_(0, min_(depth - k.slop, approach + k.max_correction) - stop) / max_(linear, EPS_Q))
    bounce = sign(depth) * sign(max_(0, -1 * vn - k.bounce_threshold))
    hit = pe('l', (stop + bounce * k.restitution * -1 * vn * k.step) / wn)
    pn = pe('pn', hit + push_out)

    # ---- friction in the face, at the patch's middle
    # The spin the step began with, not the running one: what an earlier contact of this step turned the box by is often
    # undone by this one's push (a box on two others meets them one after the other, each off its centre). Friction that
    # braked that turn as well pushed the box sideways: it slid off its supports, away from the one solved first.
    began = lambda name, body, now: now if body.index not in totals.touched else Vec3(
        now.x, *(pe(f'{name}{d}', dot(face.frame[d], body.w)) for d in (1, 2)))
    slip = V + cross(began('G', I, wI), rI) - cross(began('H', R, wR), rR)
    u1, u2 = pe('u1', slip.y), pe('u2', slip.z)
    slide = pe('tl', max_(hypot(u1, u2), EPS))
    mean = lambda body: round(sum(body.inv_inertia) / 3, 9)
    across = lambda body, r: mean(body) * (r.x * r.x + pow_((r.y * u2 - r.z * u1) / slide, 2))
    wt = inv_mass(I) * pressI.light + inv_mass(R) * pressR.light + across(I, rI) * turnI.share + across(R, rR) * turnR.share
    lt = pe('lt', min_(k.mu * pn, slide * k.step / wt) / slide)
    P = Vec3(hit, pe('P1', -1 * lt * u1), pe('P2', -1 * lt * u2))
    radius = round(min(min(I.half), min(R.half)) * 0.6, 9)
    w_twist = max_(mean(I) * turnI.share + mean(R) * turnR.share, EPS_Q)
    twist = pe('to', clamp(-1 * k.mu * pn * radius, k.step * (wR.x - wI.x) / w_twist, k.mu * pn * radius)) * side
    if k.roll_box:   # rolling resistance (solve.rolling)
        s1, s2 = pe('e1', wI.y - wR.y), pe('e2', wI.z - wR.z)
        length = pe('rl', max_(hypot(s1, s2), EPS))
        arm = round(min(min(I.half), min(R.half)) * k.roll_box, 9)
        r = pe('rr', min_(arm * pn, length * k.half_step / w_twist) / length)
        twist = twist + Vec3(0, -1 * r * s1, -1 * r * s2)
    torqueI, torqueR = br.pe3('f', cross(rI, P) + twist), br.pe3('g', cross(rR, P) + twist)

    # ---- the tipping torque: about the face's two axes, stop the boxes turning relative to each other and lay the
    # incident box's nearest face flatter; as far as the patch lets the push move
    (i1, i2), (r1, r2) = turnI.push(torqueI), turnR.push(torqueR)
    cubes = [pe(f'z{m}', pow_(am, 3)) for m, am in enumerate(a)]    # (that face's normal: the others count next to nothing)
    tilt = [sum_(z * x for z, x in zip(cubes, row)) for row in (c, b)]
    y1 = pe('y1', LEVEL * tilt[0] - k.step * (wI.y - wR.y) - turnI.share * i1 - turnR.share * r1)
    y2 = pe('y2', -LEVEL * tilt[1] - k.step * (wI.z - wR.z) - turnI.share * i2 - turnR.share * r2)
    (gi, gi12, gi2), (gr, gr12, gr2) = turnI.give(), turnR.give()
    g11, g22 = pe('g1', gi * turnI.share + gr * turnR.share), pe('g2', gi2 * turnI.share + gr2 * turnR.share)
    g12 = gi12 * turnI.share + gr12 * turnR.share
    if g12.is_const:     # (both diagonal: two separate equations)
        want1, want2 = y1 / max_(g11, EPS_Q), y2 / max_(g22, EPS_Q)
    else:
        g12 = pe('g3', g12)
        det = pe('dt', 1 / max_(g11 * g22 - g12 * g12, 0.000000000001))
        want1, want2 = (y1 * g22 - y2 * g12) * det, (y2 * g11 - y1 * g12) * det
    # (moving the push by (0, d1, d2) turns by hit * (0, d2, -d1); never by the push-out, which turns nothing)
    limit = [hit * w for w in half_width]
    t1 = pe('t1', clamp(-1 * limit[1], want1, limit[1]))
    t2 = pe('t2', clamp(-1 * limit[0], want2, limit[0]))

    # ---- what it did
    world = br.pe3('P', Vec3(*(sum_(p * axis[x] for p, axis in zip(P, face.frame)) for x in range(3))))
    moved = lambda body, way, pressed, spin: (body.index, Push.of(
        world, pressed.free * (way * inv_mass(body)), push_out * pressed.gives, n, k.rate, spin, pressed.stuck(hit)))
    return [moved(I, 1, pressI, br.pe3('qi', turnI.spin(t1, t2, 1))), moved(R, -1, pressR, br.pe3('qr', turnR.spin(t1, t2, -1)))]
