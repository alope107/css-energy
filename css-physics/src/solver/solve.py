"""The Gauss–Seidel solve: one element per batch (levels LB, LB + 1, …).

Batch 0 is every body against its planes; then come the round-robin rounds, in which each body meets at most one other
(rigid3d.schedule: planes first, or a stack's floor push never reaches the bodies above it in one step). A body in an
edge or a corner of the tray meets its planes one after the other too (Totals.partway). A group's solve sits at its
batch's level, under its touch flag: a split impulse along the normal, Coulomb friction along the sliding direction,
torsional friction, rolling resistance (with a ball involved), shock propagation, and for a box on a plane or on a box
a tipping torque: its contact is a support patch, not a point, so the push acts wherever in the patch it stops the box
from tipping (box_tip; a box on a box is boxpair.py). Each batch adds what it did to its bodies' running totals
(Totals).
"""
from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace

from cssgraph import ANY, NUMBER, Expr, Vec3, ZERO3, abs_, clamp, cross, dot, max_, min_, norm, pow_, sign, sum_, var_or
from cssgraph.expr import ONE, ZERO, lift

from .bodies import Body, bodies
from .boxpair import solve_pair
from .bridge import Bridge
from .narrowphase import Contact, Face, Groups, PlanePatch

FIELDS = ('x', 'y', 'z', 'vx', 'vy', 'vz', 'wx', 'wy', 'wz')
EPS, EPS_Q = 0.000001, 0.000000001
# support patches (docs/ARCHITECTURE.md §2; what was tried around these values: docs/HISTORY.md "Stability")
LEVEL = 0.3          # the share of a resting face's tilt the tipping torque takes out per step
INTO = 4             # a push more than 1/4 (15 degrees) into a plane doesn't move the body that way at all
# ... nor along the plane, if it is within 26 degrees of straight onto it (the friction cone: the cosine at least SLIDES
# + 1 / STICKS); from 45 degrees on it does (SLIDES). Without this a crumb under a sleeping crate, pushed all but straight
# down, had next to no way to give, the push grew without limit and it left at the registers' end, 5000 px/s
SLIDES, STICKS = 0.7, 5
TORQUE_CONE = 2      # a body pushed within 60° of straight onto what holds it takes none of the push's torque (1 / 2)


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
    stands: bool             # a contact counts on the support its lower body is about to get (Solve.standing)

    @property
    def rate(self) -> float:
        return round(1 / self.step, 9)

    @staticmethod
    def of(M) -> 'Constants':
        return Constants(round(M.STEP, 9), round(0.5 * M.STEP, 9), M.MU, round(M.E, 9), M.BOUNCE_THR, M.SLOP, M.MAXCORR,
                         M.SHOCK, M.ROLL, M.ROLLB, M.STANDS)


class Totals:
    """Each body's running totals through the batches: its position (x), its velocity (v) and its spin (w), each starting
    at the predicted one. The position also takes the push out of overlap, which must not become velocity.

    They are inherited '*' properties K<i><field>. A batch that touches a body declares its new totals J (named by
    the batch's parity), and the next element aliases K = J. Reading the latest total is then one var() with a
    fallback (the starting value, before any batch touched the body), not a chain over every group the body could
    have been in. The last batch writes JP, left as tokens for the final state to evaluate."""

    def __init__(self, br: Bridge, bs: list[Body]):
        self.br, self.bodies = br, bs
        self.touched: set[int] = set()   # bodies an earlier batch updated: their K may be declared
        # the velocity and the spin of a body that an earlier contact of the batch being solved pushed (its planes)
        self.partway: dict[int, tuple[Vec3, Vec3]] = {}
        self.K, self.JP, self.J = {}, {}, {}
        for b in bs:   # registered up front, as rigid3d did
            for c in FIELDS:
                self.K[b.index, c] = br.reserve(f'K{b.index}{c}', ANY)
                self.JP[b.index, c] = br.reserve(f'JP{b.index}{c}', ANY)
                for parity in (0, 1):
                    self.J[parity, b.index, c] = br.reserve(f'J{parity}{b.index}{c}')

    def start(self, i: int, c: str) -> Expr:
        b = self.bodies[i]
        return (b.p if len(c) == 1 else b.v if c[0] == 'v' else b.w)['xyz'.index(c[-1])]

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
    def velocity(self, i: int) -> Vec3:
        return self.partway[i][0] if i in self.partway else Vec3(*(self.read(i, 'v' + a) for a in 'xyz'))

    def spin(self, i: int) -> Vec3:
        """(a sphere's predicted one: its rotation never enters a contact)"""
        if i in self.partway:
            return self.partway[i][1]
        return Vec3(*(self.read(i, 'w' + a) for a in 'xyz')) if self.bodies[i].is_box else self.bodies[i].w


@dataclass
class Push:
    """One group's effect on one body: a move, and the velocity and the spin it adds."""
    move: Vec3
    velocity: Vec3
    spin: Vec3

    @staticmethod
    def of(P: Vec3, share, push_out: Expr, n: Vec3, rate: float, spin: Vec3, stuck: Expr = ZERO) -> 'Push':
        """The impulse P (as a move of a unit mass) and the push-out along n, on a body whose inverse mass is share (a
        number, or one per world axis). stuck: the part of the impulse along n that doesn't move it (Solve.pressed)."""
        share = share if isinstance(share, Vec3) else (share,) * 3
        if not _const0(stuck):
            P = P - stuck * n
        return Push(Vec3(*((p + push_out * c) * s for p, c, s in zip(P, n, share))),
                    Vec3(*(p * s * rate for p, s in zip(P, share))), spin)


@dataclass
class Pressed:
    """What a push of a pair finds of a body that lies under the other one or against a plane (Solve.pressed)."""
    light: Expr     # the share of its inverse mass left for friction along the plane
    free: Vec3      # ... and per world axis for what moves it
    gives: Expr     # ... and of that for the push itself (friction not counted)
    below: Expr     # how straight it is below the other body
    onto: Expr      # how straight the push points into its planes

    def along(self, n: Vec3) -> Expr:
        """The part of its inverse mass a push along n meets."""
        f = self.free
        return self.gives * (f.x if f.x is f.y and f.y is f.z else sum_(s * pow_(c, 2) for s, c in zip(f, n)))

    def stuck(self, push: Expr) -> Expr:
        """The part of a push along the normal that doesn't move it."""
        return ZERO if self.gives is ONE else (1 - self.gives) * push


@dataclass
class Group:
    """A group as the solve sees it: its bodies, contacts, and how it is gated."""
    id: str
    a: Body
    b: Body | None
    contacts: list[Contact]
    touch: Expr               # its touch flag (box-box: the face-overlap flag, which covers both faces')
    faces: tuple[Face, Face] | None = None   # box-box: the two reference faces, of which one is in use
    apart: Expr | None = None                # box-box: 1 if an edge pair separates them

    @property
    def patch(self) -> PlanePatch | None:
        return self.contacts[0].patch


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
        faces = found.faces.get(gid)
        touch = br.prop(f'{gid}ov' if faces else gr['flag'] if gr['l0touch'] else f'tc{gid}')
        return Group(gid, self.bodies[gr['a']], b, found.contacts[gid], touch, faces, found.apart.get(gid))

    # ---- batches -------------------------------------------------------------------------------------------------

    def run(self) -> SimpleNamespace:
        M, groups = self.M, self.legacy
        pairs = {(gr['a'], gr['b']): self.groups[gr['id']] for gr in groups if not gr['plane']}
        planes = [[self.groups[gr['id']] for gr in groups if gr['plane'] and gr['a'] == b.index] for b in self.bodies]
        batches = [planes] + [[[pairs[pr]] for pr in rnd] for rnd in M.sched.SCHED]
        # whether a body is near a plane
        self.grounded = {b.index: ZERO if not own else own[0].touch if len(own) == 1 else self.br.prop(f'tw{b.index}')
                         for b, own in zip(self.bodies, planes)}
        self.held = self.holds(planes, M.sched.LB)
        last = len(batches) - 1
        for bi, batch in enumerate(batches):
            level = M.sched.LB + bi
            touched = []
            for unit in batch:
                level_name = lambda g: self.p.scope(f'b{bi}{g.id}')
                bodies_ = {}   # (in the order the groups name them)
                if unit and unit[0].faces:   # a box pair: once per reference face, under that face's flag
                    (g,) = unit
                    for face in g.faces:
                        with self.br.level(level), self.p.when(face.use):
                            with level_name(g), self.p.scope(f'f{face.ref}'):
                                pushes = solve_pair(self, face, g.apart)
                        for body, push in pushes:
                            self.declare_totals(body, [push], face.use, level, bi % 2, bi == last)
                            bodies_[body] = g.touch
                else:
                    pushes: dict[int, list[Push]] = {}
                    for g in unit:
                        with self.br.level(level), level_name(g):
                            if g.a.index in pushes:
                                self.meet_next(g, pushes[g.a.index])
                            for body, push in self.solve_group(g):
                                pushes.setdefault(body, []).append(push)
                    self.totals.partway.clear()
                    for body, ps in pushes.items():
                        bodies_[body] = unit[0].touch if len(unit) == 1 else self.br.prop(f'tw{body}')   # (a plane batch: any plane)
                        self.declare_totals(body, ps, bodies_[body], level, bi % 2, bi == last)
                for body, touch in bodies_.items():
                    if bi != last:
                        self.alias_totals(body, touch, level + 1, bi % 2)
                    touched.append(body)
            self.totals.touched.update(touched)
        t = self.totals
        LF = M.sched.LB + len(batches)
        return SimpleNamespace(NBT=len(batches), LF=LF, LFIN=LF, totals=t)

    def meet_next(self, g: Group, pushes: list[Push]):
        """The body g.a's velocity and spin after its earlier contacts in this batch, for g. Solved from one start and
        added up, a floor's and a wall's pushes each stopped the same turn: one corner hit in ten gained energy, up to
        3.5 times what it had. (The same element, so no level more; the depths needn't follow: the planes are square to
        each other.)"""
        i, t = g.a.index, self.totals
        t.partway.pop(i, None)
        v, w = t.velocity(i), t.spin(i)
        with self.p.when(g.touch):
            t.partway[i] = (self.br.pe3('va', v + sum_vec(push.velocity for push in pushes)),
                            self.br.pe3('wa', w + sum_vec(push.spin for push in pushes)))

    def holds(self, planes: list[list[Group]], level: int) -> dict[int, Vec3]:
        """What holds each body: the sum of the normals of the planes it touches (0 in the air)."""
        custom = getattr(self.M, 'CUSTOM', None) or {}   # (css-fps's portal rims: a thin edge, not a wall)
        plane = {gr['id']: gr['plane'] for gr in self.legacy}
        out = {}
        for b, own in zip(self.bodies, planes):
            flat = [g for g in own if plane[g.id] not in custom]
            if not flat:
                out[b.index] = ZERO3
                continue
            with self.br.level(level), self.p.when(self.grounded[b.index]):
                out[b.index] = self.br.pe3(f'hn{b.index}', sum_vec(g.touch * g.contacts[0].active * g.contacts[0].normal for g in flat))
        return out

    def pressed(self, body: Body, up: Expr, push: Vec3, vn: Expr) -> 'Pressed':
        """Shock propagation, for a pair's push (its direction on this body).

        Straight below the other body (up: how far) it counts SHOCK times as light. And a push doesn't move it into a
        plane it touches at all: the planes are solved already, so what this push gave it there would stay until the next
        step, and a crate drove a crumb through the floor. Along the plane it is as free as ever, unless the push is
        within the friction cone (SLIDES). Away from the plane too, until the push has stopped it (vn: the pair's closing
        speed, below 0), and so for the cone: a body that came at the other one as if nothing could stop it was a
        piston, and gave it energy it didn't have."""
        br, i, held = self.br, body.index, self.held[body.index]
        light = br.pe(f'li{i}', (1 - round(1 - self.k.shock, 9) * max_(0, up)) * body.awake)
        if _zero(held):
            return Pressed(light, Vec3(light, light, light), ONE, max_(0, up), ZERO)
        into = [max_(0, -1 * d * h) for d, h in zip(push, held)]
        into = [x if _const0(x) else br.pe(f'in{i}{a}', x) for a, x in zip('xyz', into)]
        onto = br.pe(f'on{i}', sum_(into))
        v = self.totals.velocity(i)
        still = lambda name, coming: br.pe(f'{name}{i}', max_(0, 1 - max_(0, coming) / max_(-1 * vn, EPS)))
        stays = still('ho', dot(v, held))
        gives = br.pe(f'gi{i}', 1 - still('hs', -1 * dot(v, push)) * clamp(0, (onto - SLIDES) * STICKS, 1))
        # (over the first 1/INTO of a turn off the plane, or friction along it came and went with the sign of a normal's 0)
        free = Vec3(*(light if _const0(x) else br.pe(f'fr{i}{a}', light * (1 - stays * min_(1, INTO * x))) for a, x in zip('xyz', into)))
        return Pressed(light, free, gives, max_(0, up), onto)

    def declare_totals(self, body: int, pushes: list[Push], gate: Expr, level: int, parity: int, last: bool):
        """Body's new totals J (the last batch: JP) under the gate."""
        t, p = self.totals, self.p
        new = {}
        for k, a in enumerate('xyz'):
            for c, part in ((a, 'move'), ('v' + a, 'velocity'), ('w' + a, 'spin')):
                new[c] = t.read(body, c) + sum_(getattr(push, part)[k] for push in pushes)
        with self.br.level(level), p.when(gate):
            for c in FIELDS:
                # (kept if constant, which let() wouldn't declare)
                p.let(f'JP{body}{c}' if last else f'J{parity}{body}{c}', new[c], kind=ANY if last else NUMBER,
                      keep=lift(new[c]).is_const)

    def alias_totals(self, body: int, gate: Expr, level: int, parity: int):
        """K = J on the next element."""
        with self.br.level(level), self.p.when(gate):
            for c in FIELDS:
                self.p.let(f'K{body}{c}', self.totals.J[parity, body, c], kind=ANY)

    # The rounds run in the bodies' index order, not bottom up. Where a box's own support came later in the step than the
    # box on it, the upper one saw it still falling, as itself: no push. It kept the step's fall as speed, sank a step's
    # fall (g h²) deeper, and each such layer above added its own to that (docs/HISTORY.md "RATE 60"). But a body that
    # neither rises nor falls is held by something: its fall this step will be undone, and what lies on it can rest on
    # where it will be.

    def standing(self, body: Body, below: Expr) -> Expr:
        """The fall (its speed along y) that body's support will take back before the step ends; below: 1 if it is straight
        below the other body of the contact, 0 or less beside or above it."""
        br, i = self.br, body.index
        gy = br.prop('gy')
        # (at most the step's fall less the speed it had, so 0 for one that was falling; but a body that didn't move last
        # step, by its sleep count, is held whatever speed it kept)
        speed = abs_(br.read(self.M.cur[i]['vy']))
        still = max_(0, abs_(gy) * self.k.step + (2 * min_(1, br.prop(f'SC{i}')) - 1) * speed)
        falling = sign(gy) * self.totals.velocity(i).y
        return sign(gy) * max_(0, below) * clamp(0, falling, still) * body.awake

    def held_up(self, A: Body, B: Body, n: Vec3) -> tuple[Vec3, Expr | None]:
        """What standing() adds to A's velocity against B's (and, times the step, to its move), and upward() along the
        contact's normal n, which points from B to A. (Off: nothing, and upward() left to the caller.)"""
        if not self.k.stands:
            return ZERO3, None
        up = upward(self.br, n)
        return Vec3(0, self.br.pe('hu', self.standing(B, up) - self.standing(A, -1 * up)), 0), up

    # ---- one group -----------------------------------------------------------------------------------------------

    def solve_group(self, g: Group) -> list[tuple[int, Push]]:
        """(at the group's batch level) What a contact with a plane or a ball does to its bodies: [(body index, Push)]."""
        A, B, br = g.a, g.b, self.br
        # displacement of each body from earlier batches, read once per group (each read is a var() with a
        # fallback, and every token is re-parsed every pass); a single contact reads it inline
        moved_a = self.totals.moved(A.index)
        moved_b = self.totals.moved(B.index) if B is not None else ZERO3
        inline = len(g.contacts) == 1
        with self.p.when(g.touch):
            dA = moved_a if inline or _zero(moved_a) else br.pe3('mA', moved_a)
            dB = moved_b if inline or _zero(moved_b) else br.pe3('mB', moved_b)
            hold, up = ZERO3, None
            if inline and B is not None:   # (a contact with a ball: one point, its normal known)
                c = g.contacts[0]
                hold, up = self.held_up(A, B, c.normal if c.body == A.index else -c.normal)
            depth, n, offset, point = self.depths(g, dA - dB + hold * self.k.step)
            rA, rB = self.levers(g, offset, point)
            return self.impulse(g, depth, depth.touching, n, rA, rB, offset, g.patch, hold, up)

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

    def lever(self, body: Body, r: Vec3, n: Vec3, tag: str, patch=None, own_spin=None) -> tuple[Expr, Expr]:
        """The rotational inverse mass a push along n meets, and the speed the body's spin gives its point along n: for a
        box on a plane at the point moved within the patch toward the body's centre of mass (box_tip will move it), so
        0 resting on a face, the whole lever on a corner. (Both at one point: with the speed read at the patch's centre
        instead, a push could add energy.) own_spin: the box's spin about its own axes."""
        br = self.br
        if patch is not None:   # (in the box's frame)
            at = Vec3(*(c - clamp(-reach, c, reach) for c, reach in zip(patch.centre, patch.reach)))
            arm = br.pe3(f'c{tag}', cross(at, patch.normal))
            return sum_(round(ii, 9) * pow_(c, 2) for ii, c in zip(body.inv_inertia, arm)), dot(arm, own_spin)
        arm = br.pe3(f'c{tag}', cross(r, n))
        return rot_w(body, arm), dot(self.totals.spin(body.index), arm)

    def slowness(self, vn: Expr) -> Expr:
        """1 for bodies at rest on each other, 0 for a collision at the bounce threshold or faster."""
        return self.br.pe('sl', clamp(0, 1 + vn * round(1 / self.k.bounce_threshold, 9), 1))

    def torque_share(self, body: Body, pressed: 'Pressed', slow: Expr, spinning: Expr, vn: Expr) -> Expr:
        """What shock propagation leaves of a pair's torque on a body: none if the push is within 60 degrees of straight
        onto what holds it (TORQUE_CONE). Turned, its corner sinks in, the planes being solved already. But where it takes
        no torque a spinning body is a flywheel, and threw the other off with up to twice the energy both had. So in the
        air a fast collision turns it as it should, and against a wall it first gives up the spin that closes the contact
        (spinning: that part of the closing speed vn, both below 0 when closing). (Not on the floor: what lies on it is
        turned by its load each step, and with this one squeezed body in ten sank more than 1.5 px, not one in 200.)"""
        held = pressed.below * max_(self.grounded[body.index], slow)
        if not _const0(pressed.onto):
            held = max_(held, pressed.onto * (1 - clamp(0, spinning / min_(vn, -EPS), 1)))
        return (1 - min_(1, TORQUE_CONE * held)) * body.awake

    def spin_local(self, body: Body) -> Vec3:
        """A box's spin about its own axes."""
        spin = self.totals.spin(body.index)
        return Vec3(*(self.br.pe(f'wl{k}', dot(axis, spin)) for k, axis in enumerate(body.axes)))

    def impulse(self, g: Group, depth, has: Expr, n: Vec3, rA: Vec3, rB: Vec3 | None, offset, patch,
                hold: Vec3 = ZERO3, up: Expr | None = None) -> list:
        A, B, br, k = g.a, g.b, self.br, self.k
        # a sphere's lever arm to its own surface point along n is parallel to n: no normal torque, and its
        # tangential rotational inverse mass is the constant ii * r^2
        ballA = offset is not None and not A.is_box
        ballB = offset is not None and B is not None and not B.is_box
        own_spin = self.spin_local(A) if patch is not None else None
        (rotA, onA), (rotB, onB) = (ZERO, ZERO) if ballA else self.lever(A, rA, n, 'a', patch, own_spin), (ZERO, ZERO)
        moveA, moveB = self.totals.velocity(A.index), ZERO3
        vA = moveA + cross(self.totals.spin(A.index), rA)
        if B is not None:
            rB = br.pe3('rb', rB)
            if not ballB:
                rotB, onB = self.lever(B, rB, n, 'b')
            moveB = self.totals.velocity(B.index)
            vB = moveB + cross(self.totals.spin(B.index), rB)
            vrel = br.pe3('vr', vA - vB + hold)
            vn = br.pe('vn', dot(vrel, n))
            up = up if up is not None else upward(br, n)
            # shock propagation: the lower body of a stacked pair counts as heavier, and one pushed against a plane isn't
            # moved into it (it pushes back only in the next step: a light body was driven 8 px in, up to 38); a sleeping
            # partner is frozen this pass, so it acts as immovable (inverse mass 0)
            pressA, pressB = self.pressed(A, -1 * up, n, vn), self.pressed(B, up, -n, vn)
            # ... and takes none of the upper one's torque: one pass can't balance the floor's and the load's on one
            # body, and with a tenth of it the lower box turned back and forth and dragged the load along
            slow = self.slowness(vn)
            tqA = br.pe('sc', self.torque_share(A, pressA, slow, onA, vn))
            tqB = br.pe('sd', self.torque_share(B, pressB, slow, -1 * onB, vn))
            linear = br.pe('ml', inv_mass(A) * pressA.along(n) + inv_mass(B) * pressB.along(n))
            wn = linear + rotA * tqA + rotB * tqB
        else:
            vrel = br.pe3('vr', vA)
            vn = br.pe('vn', dot(vrel, n) if patch is None else dot(moveA, n) + onA)
            pressA = pressB = tqA = tqB = None
            linear = inv_mass(A)
            wn = linear + rotA
        wn = br.pe('wn', wn)
        vt = br.pe3('vt', vrel - (vn if patch is None else br.pe('vc', dot(vrel, n))) * n)
        slide = br.pe('tl', max_(norm(vt), EPS))
        # split impulse: `hit` cancels this step's approach whenever there is any overlap and carries velocity; the
        # push-out moves older overlap apart (beyond the slop, capped) and is removed again from the velocity the
        # final state rederives, so pushing bodies apart never launches them. It moves the bodies without turning
        # them, so it meets their linear mass alone: at a corner its turn would have become spin, energy from nothing
        approach = max_(0, -1 * vn) * k.step
        stop = br.pe('lv', max_(0, min_(depth.mean, approach)))
        push_out = br.pe('le', max_(0, min_(depth.mean - k.slop, approach + k.max_correction) - stop) / (linear if B is None else max_(linear, EPS_Q)))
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
            wt = inv_mass(A) * pressA.light + turnA * tqA + inv_mass(B) * pressB.light + turnB * tqB
        wt = br.pe('wt', wt)
        lt = br.pe('lt', has * min_(k.mu * pn, slide * k.step / wt) / slide)
        P = br.pe3('P', hit * n - lt * vt)   # (what turns the bodies and carries velocity)
        # torsional friction: one reduced contact point can't resist spin about the normal, so cancel relative
        # spin about n directly, limited by mu * normal impulse * patch radius
        radius = min(min(b.half) if b.is_box else 2.0 for b in (A, B) if b is not None) * 0.6
        relative = A.w - B.w if B is not None else self.totals.spin(A.index)
        spin = dot(relative, n)
        mean_ii = lambda b: round(sum(b.inv_inertia) / 3, 9)
        w_twist = mean_ii(A) if B is None else mean_ii(A) * tqA + mean_ii(B) * tqB
        twist = br.pe('to', clamp(-1 * k.mu * pn * round(radius, 9), -k.step * spin / max_(w_twist, EPS_Q),
                                  k.mu * pn * round(radius, 9)))
        roll = self.rolling(A, B, relative, n, spin, pn, w_twist)
        torque_a = cross(rA, P) + twist * n + roll
        # a sphere uses its torque once (isotropic inertia), a box three times
        tA = torque_a if not A.is_box else br.pe3('ta', torque_a)
        if B is not None:
            torque_b = cross(rB, P) + twist * n + roll
            tB = torque_b if not B.is_box else br.pe3('tb', torque_b)
        if patch is not None:
            dthA, dthB = self.box_tip(A, patch, tA, hit, own_spin), None
        else:
            dthA = world_inv_inertia(br, A, tA, 'ia')
            dthB = world_inv_inertia(br, B, tB, 'ib') if B is not None else None
        # the push-out moves but gives no velocity; friction counted with it let a box pushed out along a slanted normal
        # creep
        scaled = lambda e, s: e if s is None else e * s
        out = []
        for body, sign_, pressed, turn_share, dth, name in ((A, 1, pressA, tqA, dthA, 'qa'), (B, -1, pressB, tqB, dthB, 'qb')):
            if body is None:
                continue
            spin = br.pe3(name, Vec3(*(scaled(sign_ * k.rate * e, turn_share) for e in dth)))
            by = sign_ * inv_mass(body)
            if pressed is None:
                out.append((body.index, Push.of(P, by, push_out, n, k.rate, spin)))
            else:
                out.append((body.index, Push.of(P, pressed.free * by, push_out * pressed.gives, n, k.rate, spin, pressed.stuck(hit))))
        return out

    # ---- the tipping torque --------------------------------------------------------------------------------------
    # One push at a patch's centre can't hold a box whose centre of mass isn't above it: a box resting partly off
    # another tilted until its overhanging corners sank in, and the push-out along the tilted normal then walked it
    # off. A patch pushes anywhere within its reach, so the push moves to where it stops the tipping this step would
    # end with (and takes out LEVEL of the tilt that is left), as far as the patch goes: a box whose centre of mass is
    # past the edge still tips, and an edge or a corner has no reach.

    def box_tip(self, A: Body, patch: PlanePatch, torque: Vec3, hit: Expr, spin: Vec3) -> Vec3:
        """The turn of a box on a plane from its contact's torque and its tipping torque (in the box's own frame, as spin is,
        where its inertia is diagonal and so is the plane's answer)."""
        br, h = self.br, self.k.step
        c = patch.normal
        inv = [round(ii, 9) for ii in A.inv_inertia]
        local = [br.pe(f'ia{k}', dot(axis, torque)) for k, axis in enumerate(A.axes)]
        flat = br.pe3('z', Vec3(*(ck * ck * ck for ck in c)))   # the face nearest the plane: the other axes count next to nothing
        tilt = cross(flat, c)
        want = br.pe3('y', Vec3(*((LEVEL * tilt[k] - h * spin[k]) * round(1 / A.inv_inertia[k], 9) - local[k]
                                  for k, axis in enumerate(A.axes))))
        shift = cross(c, want)      # (the torque of the push moved by d is d x hit n)
        d = br.pe3('dc', Vec3(*(clamp(-reach, s / max_(hit, EPS_Q), reach) for s, reach in zip(shift, patch.reach))))
        tip = cross(d, c)
        return sum_vec(br.pe(f'ja{k}', inv[k] * (local[k] + hit * tip[k])) * axis for k, axis in enumerate(A.axes))

    def rolling(self, A: Body, B: Body | None, relative: Vec3, n: Vec3, spin: Expr, pn: Expr, w_twist: Expr) -> Vec3:
        """Rolling resistance (a ball in the contact; boxes too with roll_box): cancel relative angular velocity
        across n, limited by an arm (a fraction of the radius) times the normal impulse, so balls come to rest. A
        box's smaller arm stands in for its support polygon damping the rocking a one-point patch keeps up."""
        k, br = self.k, self.br
        arms = [b.radius * k.roll if not b.is_box else min(b.half) * k.roll_box
                for b in (A, B) if b is not None and (not b.is_box or k.roll_box > 0)]
        if not arms or min(arms) <= 0:
            return ZERO3
        across = br.pe3('rw', relative - spin * n)
        length = br.pe('rl', max_(norm(across), EPS))
        # cancel at most half the relative spin per contact: every contact reads the same predicted spin, so a
        # ball touching two things would otherwise flip it each step
        r = br.pe('rr', min_(round(min(arms), 9) * pn, length * k.half_step / max_(w_twist, EPS_Q)) / length)
        return Vec3(*(-1 * r * c for c in across))


def upward(br: Bridge, n: Vec3) -> Expr:
    """How far the first body of a pair is the upper one, for shock propagation: 1 straight above the other, -1 below."""
    gy = br.prop('gy')
    return br.pe('up', -1 * (n.y * gy) / max_(abs_(gy), 1))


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
