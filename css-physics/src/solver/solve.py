"""The Gauss–Seidel solve: one element per batch (levels LB, LB + 1, …).

Batch 0 is every body against its planes; then come the round-robin rounds, in which each body meets at most one
other (rigid3d.schedule: planes first, or a stack's floor push never reaches the bodies above it in one step). A
group's solve sits at its batch's level, under its touch flag: a split impulse along the normal, Coulomb friction
along the sliding direction, torsional friction, rolling resistance (with a ball involved), shock propagation, and
for a box on a plane or on a box a tipping torque: its contact is a support patch, not a point, so the push acts
wherever in the patch it stops the box from tipping (box_tip, pair_tip). Each batch adds what it did to its bodies' running totals (Totals).
"""
from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace

from cssgraph import ANY, NUMBER, Expr, Vec3, ZERO3, abs_, clamp, cross, dot, max_, min_, norm, pow_, sign, sum_, var_or
from cssgraph.expr import ONE, ZERO, lift

from .bodies import Body, bodies
from .bridge import Bridge
from .narrowphase import Contact, Groups, PlanePatch

FIELDS = ('x', 'y', 'z', 'tx', 'ty', 'tz', 'ex', 'ey', 'ez')
EPS, EPS_Q = 0.000001, 0.000000001
# support patches (docs/ARCHITECTURE.md §2; what was tried around these values: docs/HISTORY.md "Stability")
PATCH_TOL = 1.0      # a box corner this close (px) to the other box's face is part of the patch
LEVEL = 0.3          # the share of a resting face's tilt the tipping torque takes out per step
TORQUE_CONE = 2      # the lower body of a contact takes none of the upper one's torque within 60° of vertical (1 / 2)


@dataclass(frozen=True)
class Constants:
    step: float              # the solver's step, to rigid3d's 9 decimals (rigid3d.f), as everywhere in the solver
    half_step: float
    mu: float                # friction
    restitution: float       # (to 9 decimals, as rigid3d wrote it; mu, slop and the rest raw, as it did)
    bounce_threshold: float  # approach speed below which nothing bounces
    slop: float              # overlap left alone
    max_correction: float    # overlap pushed out per step at most
    shock: float             # the lower body of a stacked pair's share of an impulse's effect on it
    roll: float              # rolling resistance arm, a fraction of a ball's radius
    roll_box: float          # the same for boxes (0: none)

    @staticmethod
    def of(M) -> 'Constants':
        return Constants(round(M.STEP, 9), round(0.5 * M.STEP, 9), M.MU, round(M.E, 9), M.BOUNCE_THR, M.SLOP, M.MAXCORR,
                         M.SHOCK, M.ROLL, M.ROLLB)


class Totals:
    """Each body's running totals through the batches: where the solve has moved it (x), how far it turned it (t), and
    the position-only "pseudo" share of the move (e), which pushed it out of overlap and must not become velocity.

    They are inherited '*' properties K<i><field>. A batch that touches a body declares its new totals J (named by
    the batch's parity), and the next element aliases K = J. Reading the latest total is then one var() with a
    fallback (the starting value, before any batch touched the body), not a chain over every group the body could
    have been in. The last batch writes JP, left as tokens for the final state to evaluate."""

    def __init__(self, br: Bridge, bs: list[Body]):
        self.br, self.bodies = br, bs
        self.touched: set[int] = set()   # bodies an earlier batch updated: their K may be declared
        self.K, self.JP, self.J = {}, {}, {}
        for b in bs:   # registered up front, as rigid3d did
            for c in FIELDS:
                self.K[b.index, c] = br.reserve(f'K{b.index}{c}', ANY)
                self.JP[b.index, c] = br.reserve(f'JP{b.index}{c}', ANY)
                for parity in (0, 1):
                    self.J[parity, b.index, c] = br.reserve(f'J{parity}{b.index}{c}')

    def start(self, i: int, c: str) -> Expr:
        return self.bodies[i].p['xyz'.index(c)] if c in 'xyz' else ZERO

    def read(self, i: int, c: str) -> Expr:
        return var_or(self.K[i, c], self.start(i, c)) if i in self.touched else self.start(i, c)

    def final(self, i: int, c: str) -> Expr:
        """The total after every batch: the last batch's (it is the plane batch's or a round's), else K."""
        return var_or(self.JP[i, c], self.read(i, c))

    def moved(self, i: int) -> Vec3:
        if i not in self.touched:
            return ZERO3
        return Vec3(*(self.read(i, a) - self.bodies[i].p[k] for k, a in enumerate('xyz')))

    # Contacts read velocities as they read positions, after the step's earlier batches. With the predicted ones a
    # stack's upper body still saw the lower one falling after the floor had stopped it, kept that speed itself
    # (~20 px/s at rest), and was pushed out again every step.
    def velocity(self, i: int, step: float) -> Vec3:
        """Body i's velocity so far: the predicted one, and what the batches moved it less the position-only share."""
        if i not in self.touched:
            return self.bodies[i].v
        moved = self.moved(i)
        return Vec3(*(v + (m - self.read(i, 'e' + a)) * _per(step) for v, m, a in zip(self.bodies[i].v, moved, 'xyz')))

    def spin(self, i: int, step: float) -> Vec3:
        """Body i's angular velocity so far (a sphere's predicted one: its rotation never enters a contact)."""
        if i not in self.touched or not self.bodies[i].is_box:
            return self.bodies[i].w
        return Vec3(*(w + self.read(i, 't' + a) * _per(step) for w, a in zip(self.bodies[i].w, 'xyz')))

    def turned(self, i: int, step: float) -> Vec3:
        """How far body i turns this step so far: by its predicted spin and by the batches."""
        return Vec3(*(w * step + (self.read(i, 't' + a) if i in self.touched else ZERO)
                      for w, a in zip(self.bodies[i].w, 'xyz')))


@dataclass
class Push:
    """One group's effect on one body: a move, a turn, and the position-only part of the move."""
    dx: Vec3
    dtheta: Vec3
    pseudo: Vec3


@dataclass
class Group:
    """A group as the solve sees it: its bodies, contacts, and how it is gated."""
    id: str
    a: Body
    b: Body | None
    contacts: list[Contact]
    gates: tuple[Expr, ...]   # its touch flag, or for box-box its two faces' flags
    overlap: Expr | None      # box-box: the face-overlap flag, which covers both faces
    apart: Expr | None = None  # box-box: 1 if an edge pair separates them

    @property
    def patch(self) -> PlanePatch | None:
        return self.contacts[0].patch


@dataclass
class PairPatch:
    """A box pair's support patch: a rectangle on the reference face, along its two axes."""
    axes: tuple[Vec3, Vec3]
    reach: tuple[Expr, Expr]   # how far it extends either side of its centre
    side: Expr                 # n . (axis 1 x axis 2): +1 or -1
    tilt: Vec3                 # the turn of A relative to B that would lay the faces flat on each other


class Solve:
    def __init__(self, M, groups: list[dict], found: Groups, k: Constants):
        self.M, self.k = M, k
        self.br = Bridge.of(M)
        self.p = self.br.program
        self.bodies = bodies(M)
        self.totals = Totals(self.br, self.bodies)
        self.groups = {gr['id']: self.group(gr, found) for gr in groups}
        self.legacy = groups

    def group(self, gr: dict, found: Groups) -> Group:
        gid, br = gr['id'], self.br
        b = self.bodies[gr['b']] if gr['b'] is not None else None
        if gid in found.faces:
            fa, fb = found.faces[gid]
            gates, overlap = (fa.use, fb.use), br.prop(f'{gid}ov')
        else:
            gates, overlap = (br.prop(gr['flag'] if gr['l0touch'] else f'tc{gid}'),), None
        return Group(gid, self.bodies[gr['a']], b, found.contacts[gid], gates, overlap, found.apart.get(gid))

    def when(self, gates: tuple[Expr, ...]):
        return self.p.when(gates[0]) if len(gates) == 1 else self.p.when_any(*gates)

    # ---- batches -------------------------------------------------------------------------------------------------

    def run(self) -> SimpleNamespace:
        M, groups = self.M, self.legacy
        pairs = {(gr['a'], gr['b']): self.groups[gr['id']] for gr in groups if not gr['plane']}
        planes = [[self.groups[gr['id']] for gr in groups if gr['plane'] and gr['a'] == b.index] for b in self.bodies]
        batches = [planes] + [[[pairs[pr]] for pr in rnd] for rnd in M.sched.SCHED]
        last = len(batches) - 1
        for bi, batch in enumerate(batches):
            level = M.sched.LB + bi
            touched = []
            for unit in batch:
                pushes: dict[int, list[Push]] = {}
                for g in unit:
                    with self.br.level(level), self.p.scope(f'b{bi}{g.id}'):
                        for body, push in self.solve_group(g):
                            pushes.setdefault(body, []).append(push)
                for body, ps in pushes.items():
                    self.update_totals(body, ps, unit, level, bi % 2, bi == last)
                    touched.append(body)
            self.totals.touched.update(touched)
        t = self.totals
        LF = M.sched.LB + len(batches)
        return SimpleNamespace(NBT=len(batches), LF=LF, LFIN=LF, totals=t)

    def update_totals(self, body: int, pushes: list[Push], unit: list[Group], level: int, parity: int, last: bool):
        """Body's new totals J (the last batch: JP) under the unit's gate, and K = J on the next element."""
        t, p = self.totals, self.p
        gates = unit[0].gates if len(unit) == 1 else (self.br.prop(f'tw{body}'),)   # (a plane batch: any plane)
        new = {}
        for k, a in enumerate('xyz'):
            new[a] = t.read(body, a) + sum_(ps.dx[k] for ps in pushes)
            new['t' + a] = t.read(body, 't' + a) + sum_(ps.dtheta[k] for ps in pushes)
            new['e' + a] = t.read(body, 'e' + a) + sum_(ps.pseudo[k] for ps in pushes)
        with self.br.level(level), self.when(gates):
            for c in FIELDS:
                # (kept if constant, which let() wouldn't declare: a floor pushes nothing out sideways)
                p.let(f'JP{body}{c}' if last else f'J{parity}{body}{c}', new[c], kind=ANY if last else NUMBER,
                      keep=lift(new[c]).is_const)
        if not last:
            # box-box has no single touch flag (its solve is declared under each face's flag); its face-overlap
            # flag covers both
            alias = (unit[0].overlap,) if unit[0].overlap is not None else gates
            with self.br.level(level + 1), self.when(alias):
                for c in FIELDS:
                    p.let(f'K{body}{c}', t.J[parity, body, c], kind=ANY)

    # ---- one group -----------------------------------------------------------------------------------------------

    def solve_group(self, g: Group) -> list[tuple[int, Push]]:
        """(at the group's batch level) Box-box declares its face parts under each face's flag, then the rest under
        both; every other group declares everything under its touch flag."""
        A, B, br = g.a, g.b, self.br
        # displacement of each body from earlier batches, read once per group (each read is a var() with a
        # fallback, and every token is re-parsed every pass); a single contact, or a box pair (once per face),
        # reads it inline
        moved_a = self.totals.moved(A.index)
        moved_b = self.totals.moved(B.index) if B is not None else ZERO3
        inline = len(g.contacts) == 1 or g.contacts[0].face is not None
        apart = moved_a - moved_b   # (box-box reads them inline, once per face)
        if g.contacts[0].face is not None:
            depth, n, rA, rB, patch = self.box_faces(g, apart)
            with self.when(g.gates):
                return self.impulse(g, depth, depth.touching, n, rA, rB, None, patch)
        with self.when(g.gates):
            dA = moved_a if inline or _zero(moved_a) else br.pe3('mA', moved_a)
            dB = moved_b if inline or _zero(moved_b) else br.pe3('mB', moved_b)
            depth, n, offset, point = self.depths(g, dA - dB)
            rA, rB = self.levers(g, offset, point)
            return self.impulse(g, depth, depth.touching, n, rA, rB, offset, g.patch)

    def depths(self, g: Group, apart: Vec3):
        """The contacts' current depths q (the narrowphase's, less how far the bodies have moved apart since), their
        sum Q, the mean depth, the contact point (or offset), and the normal."""
        A, br = g.a, self.br
        qs, moved_along = [], {}
        for ci, c in enumerate(g.contacts):
            side = 1 if c.body == A.index else -1
            key = (tuple(x.id for x in c.normal), side)
            if key not in moved_along:   # contacts sharing a normal (a box face) share this
                moved_along[key] = side * dot(apart, c.normal)
            mv = moved_along[key]
            if _const0(mv):        # nothing moved yet (the first batch): act * max(0, dd) is max(0, dd)
                qe = max_(0, c.depth)
            elif c.active is ONE:
                qe = max_(0, c.depth - mv)
            else:
                qe = c.active * max_(0, c.depth - mv)
            qs.append((br.pe(f'q{ci}', qe), c, side))
        single = len(qs) == 1
        Q = qs[0][0] if single else br.pe('Q', sum_(q for q, _, _ in qs))
        inv_q = 1 / max_(Q, EPS_Q)
        depth = SimpleNamespace(total=Q, touching=br.pe('H', sign(Q)),
                                mean=Q if single else br.pe('D', sum_(q * q for q, _, _ in qs) * inv_q))
        offset = qs[0][1].offset if single else None
        point = None
        if offset is None:
            point = br.pe3('p', sum_vec(q * c.point for q, c, _ in qs) * inv_q)
        normals = {(tuple(x.id for x in c.normal), side) for _, c, side in qs}
        if single or len(normals) == 1:   # one contact, or all share one normal (a plane): no averaging
            n = qs[0][1].normal if qs[0][2] > 0 else -qs[0][1].normal
        else:
            summed = sum_vec(side * q * c.normal for q, c, side in qs)
            length = br.pe('nl', max_(norm(summed), EPS_Q))
            n = br.pe3('n', summed / length)
        return depth, n, offset, point

    def box_faces(self, g: Group, apart: Vec3):
        """Box-box: everything that depends on the reference face is declared under that face's flag, as two
        declarations of the same names; the rest of the solve then reads them without caring which.

        The incident corners within PATCH_TOL of the face are the support patch. Being in it is a weight, 0 at
        PATCH_TOL off the face and 1 touching it, and a corner's place slides out from the members' mean as its
        weight grows: in or out, a box leaning turned across an edge had a corner hovering at the limit, and its
        patch jumped between one corner and two and shook it. The push goes through the middle of the rectangle the
        corners span on the face, at their mean depth."""
        A, B, p = g.a, g.b, self.p
        name3 = lambda name: Vec3(*(p.prop(name + c) for c in 'xyz'))
        let3 = lambda name, v: Vec3(*(p.let(name + c, e) for c, e in zip('xyz', v)))
        ra, rb = name3('ra'), name3('rb')
        for face_gate, ref in zip(g.gates, (A, B)):
            mine = [(ci, c) for ci, c in enumerate(g.contacts) if c.face.ref == ref.index]
            face = mine[0][1].face
            other = B if ref is A else A   # (the incident box)
            r = ref.index
            with p.when(face_gate):
                e = dot(apart, face.normal)   # the normal points out of the reference box, to the incident one
                mv = ZERO if _const0(e) else p.let(f'M{r}', e if face.incident == A.index else -e)
                near = [p.let(f'q{ci}', (1 - g.apart) * clamp(0, c.depth - mv + PATCH_TOL,
                                                              1000000 * (c.along + face.half))) for ci, c in mine]
                weight = [min_(1, q * round(1 / PATCH_TOL, 9)) for q in near]
                p.let('Q', sum_(max_(0, q - PATCH_TOL) for q in near))
                p.let('H', sign(p.prop('Q')))
                inv_n = 1 / max_(p.let(f'N{r}', sum_(weight)), EPS_Q)
                p.let('D', p.prop('Q') * inv_n)
                centre = []
                for d, half in enumerate(face.lateral_half):
                    mean = p.let(f'u{d}{r}', sum_(w * c.lateral[d] for w, (_, c) in zip(weight, mine)) * inv_n)
                    place = [mean + w * (c.lateral[d] - mean) for w, (_, c) in zip(weight, mine)]
                    lo = p.let(f'a{d}{r}', max_(-1 * half, min_(*place)))
                    hi = p.let(f'b{d}{r}', min_(half, max_(*place)))
                    centre.append(p.let(f'o{d}{r}', 0.5 * (lo + hi)))
                    p.let(f'k{d}', max_(0, 0.5 * (hi - lo)))
                # the patch point relative to the reference body's centre, and to the other's
                on_ref = face.half * face.normal + centre[0] * face.axes[0] + centre[1] * face.axes[1]
                to_other = ref.p + (ra if ref is A else rb) - other.p
                r_a, r_b = (on_ref, to_other) if ref is A else (to_other, on_ref)
                let3('ra', r_a)
                let3('rb', r_b)
                let3('n', -face.normal if ref is A else face.normal)
                p.let('hs', -face.side if ref is A else face.side)
                # the incident box's axis most along the normal (the cubes leave the other two next to nothing, and
                # an edge or a corner has no patch to act on), crossed with it: the turn that lays its face flat
                cos = [am * round(1 / h, 9) for am, h in zip(face.corner_along, other.half)]
                flat = p.let3(f'z{r}', sum_vec(cm * cm * cm * axis for cm, axis in zip(cos, other.axes)))
                let3('zt', cross(flat, face.normal) if other is A else -cross(flat, face.normal))
        depth = SimpleNamespace(total=p.prop('Q'), touching=p.prop('H'), mean=p.prop('D'))
        patch = PairPatch(face.axes, (p.prop('k0'), p.prop('k1')), p.prop('hs'), name3('zt'))
        return depth, name3('n'), ra, rb, patch

    def levers(self, g: Group, offset: Vec3 | None, point: Vec3 | None) -> tuple[Vec3, Vec3 | None]:
        """Each body's lever arm to the contact point (B's undeclared: the impulse declares it in its place)."""
        A, B, br = g.a, g.b, self.br
        if offset is not None:
            own = g.contacts[0].body
            if own == A.index:
                rA = br.pe3('ra', offset)
                rB = (A.p + offset) - B.p if B is not None else None
            else:
                rB = offset
                rA = br.pe3('ra', (B.p + offset) - A.p)
        else:
            rA = br.pe3('ra', point - A.p)
            rB = point - B.p if B is not None else None
        return rA, rB

    def lever(self, body: Body, r: Vec3, n: Vec3, patch, tag: str) -> tuple[Expr, Expr]:
        """The rotational inverse mass a push along n meets, and the speed the body's spin gives its point along n: at
        the point moved within the patch toward the body's centre of mass (box_tip and pair_tip will move it), so 0 for
        a box resting on a face, the whole lever on a corner. (Both at one point: with the speed read at the patch's
        centre instead, a push could add energy.)"""
        br, spin = self.br, self.totals.spin(body.index, self.k.step)
        if isinstance(patch, PlanePatch):   # (in the box's frame)
            at = Vec3(*(c + clamp(-reach, -c, reach) for c, reach in zip(patch.centre, patch.reach)))
            arm = br.pe3(f'c{tag}', cross(at, patch.normal))
            return (sum_(round(ii, 9) * pow_(c, 2) for ii, c in zip(body.inv_inertia, arm)),
                    sum_(c * dot(axis, spin) for c, axis in zip(arm, body.axes)))
        if isinstance(patch, PairPatch):
            for d, (axis, reach) in enumerate(zip(patch.axes, patch.reach)):
                r = r + br.pe(f'l{tag}{d}', clamp(-reach, -dot(r, axis), reach)) * axis
        arm = br.pe3(f'c{tag}', cross(r, n))
        return rot_w(body, arm), dot(spin, arm)

    def impulse(self, g: Group, depth, has: Expr, n: Vec3, rA: Vec3, rB: Vec3 | None, offset, patch) -> list:
        A, B, br, k = g.a, g.b, self.br, self.k
        boxes = g.contacts[0].face is not None
        # a sphere's lever arm to its own surface point along n is parallel to n: no normal torque, and its
        # tangential rotational inverse mass is the constant ii * r^2
        ballA = offset is not None and not A.is_box
        ballB = offset is not None and B is not None and not B.is_box
        (rotA, onA), (rotB, onB) = (ZERO, ZERO) if ballA else self.lever(A, rA, n, patch, 'a'), (ZERO, ZERO)
        moveA, moveB = self.totals.velocity(A.index, k.step), ZERO3
        vA = moveA + cross(self.totals.spin(A.index, k.step), rA)
        if B is not None:
            rB = rB if boxes else br.pe3('rb', rB)
            if not ballB:
                rotB, onB = self.lever(B, rB, n, patch, 'b')
            moveB = self.totals.velocity(B.index, k.step)
            vB = moveB + cross(self.totals.spin(B.index, k.step), rB)
            vrel = br.pe3('vr', vA - vB)
            gy = br.prop('gy')
            up = -1 * (n.y * gy) / max_(abs_(gy), 1)
            # shock propagation: the lower body of a stacked pair counts as heavier; a sleeping partner is frozen
            # this pass, so it acts as immovable (inverse mass 0)
            sA = br.pe('sa', (1 - round(1 - k.shock, 9) * max_(0, -1 * up)) * A.awake)
            sB = br.pe('sb', (1 - round(1 - k.shock, 9) * max_(0, up)) * B.awake)
            # ... and takes none of the upper one's torque: one pass can't balance the floor's and the load's on one
            # body, and with a tenth of it the lower box turned back and forth and dragged the load along
            tqA = br.pe('sc', (1 - min_(1, TORQUE_CONE * max_(0, -1 * up))) * A.awake)
            tqB = br.pe('sd', (1 - min_(1, TORQUE_CONE * max_(0, up))) * B.awake)
            wn = inv_mass(A) * sA + rotA * tqA + inv_mass(B) * sB + rotB * tqB
        else:
            vrel = br.pe3('vr', vA)
            sA = sB = tqA = tqB = None
            wn = inv_mass(A) + rotA
        wn = br.pe('wn', wn)
        vn = br.pe('vn', dot(vrel, n) if patch is None else dot(moveA - moveB, n) + onA - onB)
        vt = br.pe3('vt', vrel - (vn if patch is None else br.pe('vc', dot(vrel, n))) * n)
        slide = br.pe('tl', max_(norm(vt), EPS))
        # split impulse: `hit` cancels this step's approach whenever there is any overlap and carries velocity; the
        # push-out moves older overlap apart (beyond the slop, capped) and is removed again from the velocity the
        # final state rederives, so pushing bodies apart never launches them. It moves the bodies without turning
        # them, so it meets their linear mass alone: at a corner its turn would have become spin, energy from nothing
        approach = max_(0, -1 * vn) * k.step
        stop = br.pe('lv', max_(0, min_(depth.mean, approach)))
        linear = inv_mass(A) if B is None else inv_mass(A) * sA + inv_mass(B) * sB
        push_out = br.pe('le', max_(0, min_(depth.mean - k.slop, approach + k.max_correction) - stop) / linear)
        bounce = has * sign(max_(0, -1 * vn - k.bounce_threshold))
        hit = br.pe('l', (stop + bounce * k.restitution * -1 * vn * k.step) / wn)
        pn = br.pe('pn', hit + push_out)   # (what friction may lean on)
        # friction, with the sliding direction's own inverse mass (at a box's bottom patch the lever arm is
        # perpendicular to it: about 2.5x more compliant than along the normal)
        if not (ballA and (B is None or ballB)):
            t = br.pe3('td', vt / slide)
        turnA = _ball_rot(A) if ballA else rot_iso(A, rA, t)
        if B is None:
            wt = inv_mass(A) + turnA
        else:
            turnB = _ball_rot(B) if ballB else rot_iso(B, rB, t)
            wt = inv_mass(A) * sA + turnA * tqA + inv_mass(B) * sB + turnB * tqB
        wt = br.pe('wt', wt)
        lt = br.pe('lt', has * min_(k.mu * pn, slide * k.step / wt) / slide)
        P = br.pe3('P', hit * n - lt * vt)   # (what turns the bodies and carries velocity)
        # torsional friction: one reduced contact point can't resist spin about the normal, so cancel relative
        # spin about n directly, limited by mu * normal impulse * patch radius
        radius = min(min(b.half) if b.is_box else 2.0 for b in (A, B) if b is not None) * 0.6
        spin = dot(A.w - B.w if B is not None else A.w, n)
        mean_ii = lambda b: round(sum(b.inv_inertia) / 3, 9)
        w_twist = mean_ii(A) if B is None else mean_ii(A) * tqA + mean_ii(B) * tqB
        twist = br.pe('to', clamp(-1 * k.mu * pn * round(radius, 9), -k.step * spin / max_(w_twist, EPS_Q),
                                  k.mu * pn * round(radius, 9)))
        roll = self.rolling(A, B, n, spin, pn, w_twist)
        torque_a = cross(rA, P) + twist * n + roll
        # a sphere uses its torque once (isotropic inertia), a box three times
        tA = torque_a if not A.is_box else br.pe3('ta', torque_a)
        if B is not None:
            torque_b = cross(rB, P) + twist * n + roll
            tB = torque_b if not B.is_box else br.pe3('tb', torque_b)
        if isinstance(patch, PlanePatch):
            dthA, dthB = self.box_tip(A, patch, tA, hit), None
        elif isinstance(patch, PairPatch):
            dthA, dthB = self.pair_tip(A, B, patch, tA, tB, hit, tqA, tqB)
        else:
            dthA = world_inv_inertia(br, A, tA, 'ia')
            dthB = world_inv_inertia(br, B, tB, 'ib') if B is not None else None
        # the position-only part of the move is the push-out alone: friction counted in it let a box pushed out along a
        # slanted normal creep
        scaled = lambda e, s: e if s is None else e * s
        out = []
        for body, sign_, share, turn_share, dth, name in ((A, 1, sA, tqA, dthA, 'qa'), (B, -1, sB, tqB, dthB, 'qb')):
            if body is None:
                continue
            im = sign_ * inv_mass(body)
            pushed = Vec3(*(scaled(push_out * n[c] * im, share) for c in range(3)))
            out.append((body.index, Push(Vec3(*(scaled(P[c] * im, share) + pushed[c] for c in range(3))),
                                         br.pe3(name, Vec3(*(scaled(sign_ * e, turn_share) for e in dth))), pushed)))
        return out

    # ---- the tipping torque --------------------------------------------------------------------------------------
    # One push at a patch's centre can't hold a box whose centre of mass isn't above it: a box resting partly off
    # another tilted until its overhanging corners sank in, and the push-out along the tilted normal then walked it
    # off. A patch pushes anywhere within its reach, so the push moves to where it stops the tipping this step would
    # end with (and takes out LEVEL of the tilt that is left), as far as the patch goes: a box whose centre of mass is
    # past the edge still tips, and an edge or a corner has no reach.

    def box_tip(self, A: Body, patch: PlanePatch, torque: Vec3, hit: Expr) -> Vec3:
        """The turn of a box on a plane from its contact's torque and its tipping torque (in the box's own frame,
        where its inertia is diagonal and so is the plane's answer)."""
        br, h = self.br, self.k.step
        c = patch.normal
        inv = [round(ii, 9) for ii in A.inv_inertia]
        local = [br.pe(f'ia{k}', dot(axis, torque)) for k, axis in enumerate(A.axes)]
        turned = self.totals.turned(A.index, h)
        flat = br.pe3('z', Vec3(*(ck * ck * ck for ck in c)))   # the face nearest the plane (box_faces)
        tilt = cross(flat, c)
        want = br.pe3('y', Vec3(*((LEVEL * tilt[k] - dot(axis, turned)) * round(1 / A.inv_inertia[k], 9) - local[k]
                                  for k, axis in enumerate(A.axes))))
        shift = cross(c, want)      # (the torque of the push moved by d is d x hit n)
        d = br.pe3('dc', Vec3(*(clamp(-reach, s / max_(hit, EPS_Q), reach) for s, reach in zip(shift, patch.reach))))
        tip = cross(d, c)
        return sum_vec(br.pe(f'ja{k}', inv[k] * (local[k] + hit * tip[k])) * axis for k, axis in enumerate(A.axes))

    def pair_tip(self, A: Body, B: Body, patch: PairPatch, tA: Vec3, tB: Vec3, hit: Expr, tqA: Expr, tqB: Expr):
        """Both boxes' turns from a box pair's torque and tipping torque (which stops them turning relative to each
        other about the face's two axes)."""
        br, h = self.br, self.k.step
        inv = lambda body: [round(ii, 9) for ii in body.inv_inertia]
        local_a = [br.pe(f'ia{k}', ii * dot(axis, tA)) for k, (ii, axis) in enumerate(zip(inv(A), A.axes))]
        local_b = [br.pe(f'ib{k}', ii * dot(axis, tB)) for k, (ii, axis) in enumerate(zip(inv(B), B.axes))]
        relative = br.pe3('wr', self.totals.turned(A.index, h) - self.totals.turned(B.index, h))
        want, on_axis = [], []
        for d, axis in enumerate(patch.axes):
            # the face axis in each box's frame
            ea = [br.pe(f'ea{d}{k}', dot(axis, x)) for k, x in enumerate(A.axes)]
            eb = [br.pe(f'eb{d}{k}', dot(axis, x)) for k, x in enumerate(B.axes)]
            on_axis.append((ea, eb))
            turning = dot(relative, axis) + sum_(l * e for l, e in zip(local_a, ea)) * tqA \
                + sum_(l * e for l, e in zip(local_b, eb)) * tqB
            want.append(br.pe(f'y{d}', LEVEL * dot(patch.tilt, axis) - turning))
        # how far a torque about one axis turns them about it, and about the other (a box yawed on the face)
        give = lambda d, e: sum_(ii * x * y for ii, x, y in zip(inv(A), on_axis[d][0], on_axis[e][0])) * tqA \
            + sum_(ii * x * y for ii, x, y in zip(inv(B), on_axis[d][1], on_axis[e][1])) * tqB
        g11, g12, g22 = br.pe('g0', give(0, 0)), br.pe('g1', give(0, 1)), br.pe('g2', give(1, 1))
        det = max_(g11 * g22 - g12 * g12, 0.000000000001)
        torque = [(want[0] * g22 - want[1] * g12) / det, (want[1] * g11 - want[0] * g12) / det]
        # moving the push by d1 e1 + d2 e2 turns by hit hs (d2 e1 - d1 e2), hs = n . (e1 x e2)
        push = max_(hit, EPS_Q)   # (never the push-out's: it turns nothing, and with it a box past the edge hung there)
        r1, r2 = patch.reach
        d1 = br.pe('dc0', clamp(-r1, -1 * patch.side * torque[1] / push, r1))
        d2 = br.pe('dc1', clamp(-r2, patch.side * torque[0] / push, r2))
        t1, t2 = br.pe('t1', hit * patch.side * d2), br.pe('t2', -1 * hit * patch.side * d1)
        turn = lambda body, local, which: sum_vec(
            (local[k] + ii * (t1 * on_axis[0][which][k] + t2 * on_axis[1][which][k])) * axis
            for k, (ii, axis) in enumerate(zip(inv(body), body.axes)))
        return turn(A, local_a, 0), turn(B, local_b, 1)

    def rolling(self, A: Body, B: Body | None, n: Vec3, spin: Expr, pn: Expr, w_twist: Expr) -> Vec3:
        """Rolling resistance (a ball in the contact; boxes too with roll_box): cancel relative angular velocity
        across n, limited by an arm (a fraction of the radius) times the normal impulse, so balls come to rest. A
        box's smaller arm stands in for its support polygon damping the rocking a one-point patch keeps up."""
        k, br = self.k, self.br
        arms = [b.radius * k.roll if not b.is_box else min(b.half) * k.roll_box
                for b in (A, B) if b is not None and (not b.is_box or k.roll_box > 0)]
        if not arms or min(arms) <= 0:
            return ZERO3
        relative = A.w - B.w if B is not None else A.w
        across = br.pe3('rw', relative - spin * n)
        length = br.pe('rl', max_(norm(across), EPS))
        # cancel at most half the relative spin per contact: every contact reads the same predicted spin, so a
        # ball touching two things would otherwise flip it each step
        r = br.pe('rr', min_(round(min(arms), 9) * pn, length * k.half_step / max_(w_twist, EPS_Q)) / length)
        return Vec3(*(-1 * r * c for c in across))


# ---- mass and inertia (rigid3d wrote these to 9 decimals: so do these) -------------------------------------------

def inv_mass(b: Body) -> float:
    return round(b.inv_mass, 9)


def rot_w(b: Body, c: Vec3) -> Expr:
    """c . I^-1 c for a world vector c."""
    if not b.is_box:
        return round(b.inv_inertia[0], 9) * dot(c, c)
    return sum_(round(ii, 9) * pow_(dot(axis, c), 2) for ii, axis in zip(b.inv_inertia, b.axes))


def rot_iso(b: Body, r: Vec3, t: Vec3) -> Expr:
    """The rotational inverse mass along the unit vector t at lever r, approximately: mean(I^-1) * |r x t|^2."""
    return round(sum(b.inv_inertia) / 3, 9) * (dot(r, r) - pow_(dot(r, t), 2))


def _ball_rot(b: Body) -> float:
    return round(b.inv_inertia[0] * b.radius ** 2, 9)


def _per(step: float) -> float:
    return round(1 / step, 9)


def world_inv_inertia(br: Bridge, b: Body, v: Vec3, name: str) -> Vec3:
    """I^-1 v in world space."""
    if not b.is_box:
        return v * round(b.inv_inertia[0], 9)
    local = [br.program.let(f'{name}{k}', dot(axis, v)) for k, axis in enumerate(b.axes)]
    return sum_vec(round(ii, 9) * lk * axis for ii, lk, axis in zip(b.inv_inertia, local, b.axes))


def sum_vec(vs) -> Vec3:
    vs = list(vs)
    return Vec3(*(sum_(v[c] for v in vs) for c in range(3)))


def _const0(e: Expr) -> bool:
    return e.is_const and e.value == 0


def _zero(v: Vec3) -> bool:
    return all(_const0(c) for c in v)


def solve(M, groups: list[dict], found: Groups) -> SimpleNamespace:
    return Solve(M, groups, found, Constants.of(M)).run()
