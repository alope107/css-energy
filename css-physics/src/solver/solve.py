"""The Gauss–Seidel solve: one element per batch (levels LB, LB + 1, …).

Batch 0 is every body against its planes; then come the round-robin rounds, in which each body meets at most one
other (rigid3d.schedule: planes first, or a stack's floor push never reaches the bodies above it in one step). A
group's solve sits at its batch's level, under its touch flag: a split impulse along the normal, Coulomb friction
along the sliding direction, torsional friction, rolling resistance (with a ball involved), shock propagation.
Each batch adds what it did to its bodies' running totals (Totals).
"""
from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace

from cssgraph import ANY, NUMBER, Expr, Vec3, ZERO3, abs_, clamp, cross, dot, max_, min_, norm, pow_, sign, sum_, var_or
from cssgraph.expr import ONE, ZERO, lift

from .bodies import Body, bodies
from .bridge import Bridge
from .narrowphase import Contact, Groups

FIELDS = ('x', 'y', 'z', 'tx', 'ty', 'tz', 'ex', 'ey', 'ez', 'gx', 'gy', 'gz')
EPS, EPS_Q = 0.000001, 0.000000001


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
    patch_plane: str         # rigid3d's PATCHW
    patch_c: float           # rigid3d's PATCHC
    pseudo_rotation: bool    # keep a pseudo share of rotation too (boxes)

    @staticmethod
    def of(M, pseudo_rotation: bool) -> 'Constants':
        return Constants(round(M.STEP, 9), round(0.5 * M.STEP, 9), M.MU, round(M.E, 9), M.BOUNCE_THR, M.SLOP, M.MAXCORR,
                         M.SHOCK, M.ROLL, M.ROLLB, M.PATCHW, M.PATCHC, pseudo_rotation)


class Totals:
    """Each body's running totals through the batches: how far the solve has moved it (x), turned it (t), and the
    position-only "pseudo" shares of both (e, g), which pushed it out of overlap and must not become velocity.

    They are inherited '*' properties K<i><field>. A batch that touches a body declares its new totals J (named by
    the batch's parity), and the next element aliases K = J. Reading the latest total is then one var() with a
    fallback (the starting value, before any batch touched the body), not a chain over every group the body could
    have been in. The last batch writes JP, left as tokens for the final state to evaluate."""

    def __init__(self, br: Bridge, bs: list[Body], pseudo_rotation: bool):
        self.br, self.bodies = br, bs
        # a sphere's rotation never enters a contact, so it keeps no pseudo share of rotation
        self.fields = {b.index: FIELDS if b.is_box and pseudo_rotation else FIELDS[:9] for b in bs}
        self.touched: set[int] = set()   # bodies an earlier batch updated: their K may be declared
        self.K, self.JP, self.J = {}, {}, {}
        for b in bs:   # registered up front, as rigid3d did
            for c in self.fields[b.index]:
                self.K[b.index, c] = br.reserve(f'K{b.index}{c}', ANY)
                self.JP[b.index, c] = br.reserve(f'JP{b.index}{c}', ANY)
                for parity in (0, 1):
                    self.J[parity, b.index, c] = br.reserve(f'J{parity}{b.index}{c}')

    def start(self, i: int, c: str) -> Expr:
        return self.bodies[i].p['xyz'.index(c)] if c in 'xyz' else ZERO

    def read(self, i: int, c: str) -> Expr:
        if c not in self.fields[i]:
            return ZERO
        return var_or(self.K[i, c], self.start(i, c)) if i in self.touched else self.start(i, c)

    def final(self, i: int, c: str) -> Expr:
        """The total after every batch: the last batch's (it is the plane batch's or a round's), else K."""
        return var_or(self.JP[i, c], self.read(i, c)) if c in self.fields[i] else ZERO

    def moved(self, i: int) -> Vec3:
        if i not in self.touched:
            return ZERO3
        return Vec3(*(self.read(i, a) - self.bodies[i].p[k] for k, a in enumerate('xyz')))


@dataclass
class Push:
    """One group's effect on one body: a move, a turn, and the pseudo share of both."""
    dx: Vec3
    dtheta: Vec3
    pseudo: Expr


@dataclass
class Group:
    """A group as the solve sees it: its bodies, contacts, and how it is gated."""
    id: str
    a: Body
    b: Body | None
    contacts: list[Contact]
    gates: tuple[Expr, ...]   # its touch flag, or for box-box its two faces' flags
    overlap: Expr | None      # box-box: the face-overlap flag, which covers both faces


class Solve:
    def __init__(self, M, groups: list[dict], found: Groups, k: Constants):
        self.M, self.k = M, k
        self.br = Bridge.of(M)
        self.p = self.br.program
        self.bodies = bodies(M)
        self.totals = Totals(self.br, self.bodies, k.pseudo_rotation)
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
        return Group(gid, self.bodies[gr['a']], b, found.contacts[gid], gates, overlap)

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
        text = self.br.text
        return SimpleNamespace(NBT=len(batches), LF=LF, LFIN=LF, has_acc=t.touched, totals=t,
                               Kr=lambda i, c: text(t.read(i, c)), Kfin=lambda i, c: text(t.final(i, c)),
                               moved=lambda i: self.br.text3(t.moved(i)))

    def update_totals(self, body: int, pushes: list[Push], unit: list[Group], level: int, parity: int, last: bool):
        """Body's new totals J (the last batch: JP) under the unit's gate, and K = J on the next element."""
        t, p = self.totals, self.p
        gates = unit[0].gates if len(unit) == 1 else (self.br.prop(f'tw{body}'),)   # (a plane batch: any plane)
        new = {}
        for k, a in enumerate('xyz'):
            new[a] = t.read(body, a) + sum_(ps.dx[k] for ps in pushes)
            new['t' + a] = t.read(body, 't' + a) + sum_(ps.dtheta[k] for ps in pushes)
            new['e' + a] = t.read(body, 'e' + a) + sum_(ps.pseudo * ps.dx[k] for ps in pushes)
            new['g' + a] = t.read(body, 'g' + a) + sum_(ps.pseudo * ps.dtheta[k] for ps in pushes)
        with self.br.level(level), self.when(gates):
            for c in t.fields[body]:
                p.let(f'JP{body}{c}' if last else f'J{parity}{body}{c}', new[c], kind=ANY if last else NUMBER)
        if not last:
            # box-box has no single touch flag (its solve is declared under each face's flag); its face-overlap
            # flag covers both
            alias = (unit[0].overlap,) if unit[0].overlap is not None else gates
            with self.br.level(level + 1), self.when(alias):
                for c in t.fields[body]:
                    p.let(f'K{body}{c}', t.J[parity, body, c], kind=ANY)

    # ---- one group -----------------------------------------------------------------------------------------------

    def solve_group(self, g: Group) -> list[tuple[int, Push]]:
        """(at the group's batch level) Box-box declares its face parts under each face's flag, then the rest under
        both; every other group declares everything under its touch flag."""
        A, B, br, k = g.a, g.b, self.br, self.k
        # displacement of each body from earlier batches, read once per group (each read is a var() with a
        # fallback, and every token is re-parsed every pass); a single contact, or a box pair (once per face),
        # reads it inline
        moved_a = self.totals.moved(A.index)
        moved_b = self.totals.moved(B.index) if B is not None else ZERO3
        inline = len(g.contacts) == 1 or g.contacts[0].face is not None
        apart = moved_a - moved_b   # (box-box reads them inline, once per face)
        if g.contacts[0].face is not None:
            depth, n, rA, rB = self.box_faces(g, apart)
            with self.when(g.gates):
                return self.impulse(g, depth, depth.touching, n, rA, rB, None)
        with self.when(g.gates):
            dA = moved_a if inline or _zero(moved_a) else br.pe3('mA', moved_a)
            dB = moved_b if inline or _zero(moved_b) else br.pe3('mB', moved_b)
            depth, n, offset, point = self.depths(g, dA - dB)
            rA, rB = self.levers(g, offset, point)
            return self.impulse(g, depth, depth.touching, n, rA, rB, offset)

    def depths(self, g: Group, apart: Vec3):
        """The contacts' current depths q (the narrowphase's, less how far the bodies have moved apart since), their
        sum Q, the mean depth, the contact point (or offset), and the normal."""
        A, br, k = g.a, self.br, self.k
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
        if offset is None and qs[0][1].corner is not None:
            offset = self.corner_patch(g, qs, inv_q)
        elif offset is None:
            point = br.pe3('p', sum_vec(q * c.point for q, c, _ in qs) * inv_q)
        normals = {(tuple(x.id for x in c.normal), side) for _, c, side in qs}
        if single or len(normals) == 1:   # one contact, or all share one normal (a plane): no averaging
            n = qs[0][1].normal if qs[0][2] > 0 else -qs[0][1].normal
        else:
            summed = sum_vec(side * q * c.normal for q, c, side in qs)
            length = br.pe('nl', max_(norm(summed), EPS_Q))
            n = br.pe3('n', summed / length)
        return depth, n, offset, point

    def corner_patch(self, g: Group, qs, inv_q: Expr) -> Vec3:
        """A box on a plane, by corners: the patch point is p + sum_k h_k axis_k (sum_j w_j s_jk) / sum_j w_j, so
        the lever arm is the second term alone."""
        A, br, k = g.a, self.br, self.k
        if k.patch_plane == 'depth':
            S = [br.pe(f'S{m}', sum_(c.corner[m] * q for q, c, _ in qs)) for m in range(3)]
            inv_w = inv_q
        else:
            # weight the penetrating corners more evenly than by depth: depth weighting puts the push next to
            # the deepest corner, which over-levels a slightly tilted box and leaves it rocking every other step
            w = [br.pe(f'k{j}', sign(q) * (k.patch_c + q)) for j, (q, _, _) in enumerate(qs)]
            S = [br.pe(f'S{m}', sum_(c.corner[m] * wj for wj, (q, c, _) in zip(w, qs))) for m in range(3)]
            inv_w = 1 / max_(br.pe('K', sum_(w)), EPS_Q)
        return sum_vec(round(h, 9) * Sm * axis for h, Sm, axis in zip(A.half, S, A.axes)) * inv_w

    def box_faces(self, g: Group, apart: Vec3):
        """Box-box: everything that depends on the reference face is declared under that face's flag, as two
        declarations of the same names; the rest of the solve then reads Q, H, D, n, ra, rb without caring which."""
        A, B, p, br = g.a, g.b, self.p, self.br
        ra = Vec3(*(p.prop(f'ra{c}') for c in 'xyz'))
        rb = Vec3(*(p.prop(f'rb{c}') for c in 'xyz'))
        Qp, Hp, Dp = p.prop('Q'), p.prop('H'), p.prop('D')
        for face_gate, ref in zip(g.gates, (A, B)):
            mine = [(ci, c) for ci, c in enumerate(g.contacts) if c.face.ref == ref.index]
            face = mine[0][1].face
            with p.when(face_gate):
                side = 1 if mine[0][1].body == A.index else -1
                e = dot(apart, face.normal)
                mv = ZERO if _const0(e) else p.let(f'M{ref.index}', e if side > 0 else -e)
                ql = [(p.let(f'q{ci}', c.active * max_(0, c.depth if _const0(mv) else c.depth - mv)), c)
                      for ci, c in mine]
                p.let('Q', sum_(q for q, _ in ql))
                inv_q = 1 / max_(Qp, EPS_Q)
                p.let('H', sign(Qp))
                p.let('D', sum_(q * q for q, _ in ql) * inv_q)
                S1 = p.let(f'U{ref.index}', sum_(q * c.clipped[0] for q, c in ql))
                S2 = p.let(f'W{ref.index}', sum_(q * c.clipped[1] for q, c in ql))
                # the patch point relative to the reference body's centre, and to the other's
                on_ref = face.half * face.normal + (S1 * face.axes[0] + S2 * face.axes[1]) * inv_q
                other = B if ref is A else A
                to_other = ref.p + (ra if ref is A else rb) - other.p
                r_a, r_b = (on_ref, to_other) if ref is A else (to_other, on_ref)
                for c in range(3):
                    p.let('ra' + 'xyz'[c], r_a[c])
                    p.let('rb' + 'xyz'[c], r_b[c])
                    p.let('n' + 'xyz'[c], -face.normal[c] if ref is A else face.normal[c])
        depth = SimpleNamespace(total=Qp, touching=Hp, mean=Dp)
        return depth, Vec3(*(p.prop(f'n{c}') for c in 'xyz')), ra, rb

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

    def impulse(self, g: Group, depth, has: Expr, n: Vec3, rA: Vec3, rB: Vec3 | None, offset) -> list:
        A, B, br, k = g.a, g.b, self.br, self.k
        boxes = g.contacts[0].face is not None
        # a sphere's lever arm to its own surface point along n is parallel to n: no normal torque, and its
        # tangential rotational inverse mass is the constant ii * r^2
        ballA = offset is not None and not A.is_box
        ballB = offset is not None and B is not None and not B.is_box
        cA = ZERO3 if ballA else br.pe3('ca', cross(rA, n))
        vA = A.v + cross(A.w, rA)
        wA = inv_mass(A) + rot_w(A, cA)
        if B is not None:
            rB = rB if boxes else br.pe3('rb', rB)
            cB = ZERO3 if ballB else br.pe3('cb', cross(rB, n))
            vB = B.v + cross(B.w, rB)
            vrel = br.pe3('vr', vA - vB)
            gy = br.prop('gy')
            up = -1 * (n.y * gy) / max_(abs_(gy), 1)
            # shock propagation: the lower body of a stacked pair counts as heavier; a sleeping partner is frozen
            # this pass, so it acts as immovable (inverse mass 0)
            sA = br.pe('sa', (1 - round(1 - k.shock, 9) * max_(0, -1 * up)) * A.awake)
            sB = br.pe('sb', (1 - round(1 - k.shock, 9) * max_(0, up)) * B.awake)
            wn = wA * sA + (inv_mass(B) + rot_w(B, cB)) * sB
        else:
            vrel = br.pe3('vr', vA)
            sA = sB = None
            wn = wA
        wn = br.pe('wn', wn)
        vn = br.pe('vn', dot(vrel, n))
        vt = br.pe3('vt', vrel - vn * n)
        slide = br.pe('tl', max_(norm(vt), EPS))
        # split impulse: lvel cancels this step's approach whenever there is any overlap and carries velocity; the
        # rest pushes out older overlap (beyond the slop, capped) and is removed again from the velocity the final
        # state rederives, so pushing bodies apart never launches them
        approach = max_(0, -1 * vn) * k.step
        lvel = br.pe('lv', max_(0, min_(depth.mean, approach)) / wn)
        lam = br.pe('l', max_(lvel, max_(0, min_(depth.mean - k.slop, approach + k.max_correction)) / wn))
        pseudo = br.pe('le', lam - lvel)
        bounce = has * sign(max_(0, -1 * vn - k.bounce_threshold))
        pn = br.pe('pn', lam + bounce * k.restitution * -1 * vn / wn * k.step)
        # friction, with the sliding direction's own inverse mass (at a box's bottom patch the lever arm is
        # perpendicular to it: about 2.5x more compliant than along the normal)
        if not (ballA and (B is None or ballB)):
            t = br.pe3('td', vt / slide)
        wt = _ball_inv_mass(A) if ballA else inv_mass(A) + rot_iso(A, rA, t)
        if B is not None:
            wt = wt * sA + (_ball_inv_mass(B) if ballB else inv_mass(B) + rot_iso(B, rB, t)) * sB
        wt = br.pe('wt', wt)
        lt = br.pe('lt', has * min_(k.mu * pn, slide * k.step / wt) / slide)
        P = br.pe3('P', pn * n - lt * vt)
        # torsional friction: one reduced contact point can't resist spin about the normal, so cancel relative
        # spin about n directly, limited by mu * normal impulse * patch radius
        patch = min(min(b.half) if b.is_box else 2.0 for b in (A, B) if b is not None) * 0.6
        spin = dot(A.w - B.w if B is not None else A.w, n)
        mean_ii = lambda b: round(sum(b.inv_inertia) / 3, 9)
        w_twist = mean_ii(A) if B is None else mean_ii(A) * sA + mean_ii(B) * sB
        twist = br.pe('to', clamp(-1 * k.mu * pn * round(patch, 9), -1 * spin * k.step / max_(w_twist, EPS_Q),
                                  k.mu * pn * round(patch, 9)))
        roll = self.rolling(A, B, n, spin, pn, w_twist)
        torque_a = cross(rA, P) + twist * n + roll
        # a sphere uses its torque once (isotropic inertia), a box three times
        tA = torque_a if not A.is_box else br.pe3('ta', torque_a)
        dthA = world_inv_inertia(br, A, tA, 'ia')
        scaleA = (lambda e: e * sA) if sA is not None else (lambda e: e)
        # the position change is used twice (total and pseudo share): cheaper inline than as properties
        dxA = Vec3(*(scaleA(P[c] * inv_mass(A)) for c in range(3)))
        dtA = br.pe3('qa', Vec3(*(scaleA(e) for e in dthA)))
        # split impulse, cheaply: the pseudo share of this group's correction is the fraction lex / pn of what it
        # applied (exact for the normal part); the same share of the turn must not become spin either
        share = br.pe('fr', pseudo / max_(pn, EPS_Q))
        out = [(A.index, Push(dxA, dtA, share))]
        if B is not None:
            torque_b = cross(rB, P) + twist * n + roll
            tB = torque_b if not B.is_box else br.pe3('tb', torque_b)
            dthB = world_inv_inertia(br, B, tB, 'ib')
            dxB = Vec3(*(-1 * P[c] * inv_mass(B) * sB for c in range(3)))
            dtB = br.pe3('qb', Vec3(*(-1 * e * sB for e in dthB)))
            out.append((B.index, Push(dxB, dtB, share)))
        return out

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


def _ball_inv_mass(b: Body) -> float:
    return round(b.inv_mass + b.inv_inertia[0] * b.radius ** 2, 9)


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


def solve(M, groups: list[dict], found: Groups, pseudo_rotation: bool) -> SimpleNamespace:
    return Solve(M, groups, found, Constants.of(M, pseudo_rotation)).run()
