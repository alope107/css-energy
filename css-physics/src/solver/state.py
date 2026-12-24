"""Each body's state at both ends of the step: the predicted orientation (L0), the final state after the solve (LF), and
the registers' next values (writeback, LF).

Orientations are quaternions (w, v), kept unnormalized through the step: the predicted one only feeds a box's
rotation matrix, which divides by |q|² instead, and the final one is normalized once, with w >= 0, and stored in the
registers' encoding (solver/orient.py: quat drops w and rederives it). The current orientation is rebuilt from the
registers where it's read, under that reader's gate (orient.quat_lets), so an asleep body pays nothing for it.
"""
from __future__ import annotations

from cssgraph import ANY, FLAG, INTEGER, NUMBER, Expr, Vec3, abs_, clamp, cross, dot, hypot, max_, min_, norm, sign, sum_, var_or
from cssgraph.expr import ONE, ZERO, greater

from . import orient
from .bridge import Bridge

Quat = tuple[Expr, Vec3]   # (w, v)


def turned(q: Quat, theta: Vec3, half=0.5) -> Quat:
    """q turned by the small rotation vector theta, to first order: q + ½ (0, theta) q (half: ½, or ½ times a step
    when theta is an angular velocity)."""
    w, v = q
    return w - half * dot(theta, v), v + half * (w * theta + cross(theta, v))


def held(br: Bridge, i: int) -> Expr:
    """1 while a pointer holds body i (br.holds: GIr, the held body's index + 1, or 0; with several pointers, theirs)."""
    off = ONE
    for name in br.holds:
        off = off * (br.prop(name) - (i + 1))
    return ONE - min_(1, abs_(off))


# ---- the predicted orientation (L0) --------------------------------------------------------------------------------

def predict_orientation(M, i: int, c: dict, om) -> tuple[tuple[Expr, ...] | None, tuple[Vec3, Vec3, Vec3] | None]:
    """Body i's predicted orientation and its axes in world space, for a box; (None, None) for a sphere, whose
    orientation never enters a contact (it turns once, in the final state). c: its current state, om: its
    predicted angular velocity (the generator's values)."""
    if M.BODIES[i]['k'] != 'box':
        return None, None
    br = Bridge.of(M)
    p = br.program
    simulated = br.prop(f'ac{i}')
    with br.level(M.L0):
        with p.when(simulated):
            # (the current orientation rebuilt from the registers here, not on #LS: a body asleep pays nothing for it)
            now = orient.quat_lets(br, i, 'c')
            w, v = turned((now[0], Vec3(*now[1:])), br.read3(om), half=round(0.5 * M.STEP, 9))
            q = (p.let(f'q{i}w', w),) + tuple(p.let(f'q{i}{a}', e) for a, e in zip('xyz', v))
            il = p.let(f'il{i}', 2 / sum_(e * e for e in q))
            R = [[p.let(f'R{i}{r}{col}', e) for col, e in enumerate(row)] for r, row in enumerate(rotation(q, il))]
    # an asleep body near an awake one (nb) has its matrix for the broadphase's neighbours on L1: its orientation as
    # the registers hold it
    with br.level(M.L1), p.when(p.prop(f'nb{i}', FLAG)):
        now = orient.quat_lets(br, i, 'n')
        il_now = p.let(f'il{i}', 2 / sum_(e * e for e in now))
        for r, row in enumerate(rotation(now, il_now)):
            for col, e in enumerate(row):
                p.let(f'R{i}{r}{col}', e)
    return q, tuple(Vec3(*(R[r][k] for r in range(3))) for k in range(3))


def rotation(q: tuple[Expr, ...], il: Expr) -> list[list[Expr]]:
    """The rotation matrix of the unnormalized quaternion q, with il = 2 / |q|²."""
    w, x, y, z = q
    return [[1 - il * (y * y + z * z), il * (x * y - z * w), il * (x * z + y * w)],
            [il * (x * y + z * w), 1 - il * (x * x + z * z), il * (y * z - x * w)],
            [il * (x * z - y * w), il * (y * z + x * w), 1 - il * (x * x + y * y)]]


# ---- the final state (LF) ------------------------------------------------------------------------------------------

def final_state(M) -> dict[tuple[int, str], Expr]:
    """Each body's position, orientation and velocities after the solve, {(i, field): value}, and its moving flag
    mv<i>."""
    br, t = Bridge.of(M), M.solve.totals
    p = br.program
    h = round(M.STEP, 9)
    new = {}
    with br.level(M.solve.LFIN):
        for b in t.bodies:
            i = b.index
            start = br.read3(M.cur[i][a] for a in 'xyz')     # the registers' position, before the step
            velocity = br.read3(M.cur[i]['v' + a] for a in 'xyz')
            total = lambda c: Vec3(*(t.final(i, c + a) for a in 'xyz'))
            with p.when(b.simulated):
                pos = p.let3(f's{i}', total(''))
                # a sphere has no predicted orientation: this is its whole turn this step
                spin = total('w')
                theta = p.let3(f'th{i}', h * (spin - b.w) if b.is_box else h * spin)
                moved = pos - start
                # A body held by two contacts that face each other keeps the push of the one solved last as speed: a cube
                # leaning on a ledge and a wall kept 8 px/s into them, taken back by the push-out every step, and friction,
                # spent on that, let it creep along them for good. With M.KEEPS (css-fps) what the body didn't move by isn't
                # speed: it keeps KEEPS times the share of it that it moved by, at most all. (Free, bouncing or sliding it
                # moves by all of it; over 1, because positions have 6 digits.)
                kept, keeps = ONE, getattr(M, 'KEEPS', None)
                if keeps:
                    v = total('v')
                    kept = p.let(f'kv{i}', clamp(0, keeps * dot(moved, v) / (h * max_(dot(v, v), 0.000001)), 1))
                # still this step: it moved and turned less than the thresholds, or just undid the last step's motion
                # (a resting box rocks back and forth by a hair every other step). Not velocity: a resting box carries
                # a bounded phantom velocity from the split impulse.
                turn = h * spin if b.is_box else theta
                lin = min_(norm(moved), norm(moved + velocity * h))
                ang = min_(norm(turn), norm(turn + b.w * h))
                p.let(f'mv{i}', sign(max_(0, lin - M.SLEEP_DX, ang - M.SLEEP_DA)) + held(br, i), kind=INTEGER)
                q0 = tuple(br.read(c) for c in M.B[i]['q']) if b.is_box else orient.quat_lets(br, i, 'c')
                w, v = turned((q0[0], Vec3(*q0[1:])), theta)
                q = (p.let(f'sq{i}w', w),) + tuple(p.let(f'sq{i}{a}', e) for a, e in zip('xyz', v))
                length = p.let(f'sl{i}', max_(hypot(*q), 0.000001))
                for fl, e in zip(orient.FIELDS, orient.from_quat(p, f'oq{i}', q, length)):    # (as the registers hold it)
                    new[i, fl] = e
            canonical = 1 - 2 * greater(ZERO, q[0])     # -1 where w < 0
            for k, e in zip('wxyz', q):
                new[i, 'q' + k] = canonical * e / length
            for k, a in enumerate('xyz'):
                new[i, a] = pos[k]
                new[i, 'v' + a] = kept * t.final(i, 'v' + a)
                new[i, 'w' + a] = t.final(i, 'w' + a)
    return new


# ---- the registers' next values (LF) -------------------------------------------------------------------------------

def writeback(M, new: dict[tuple[int, str], Expr | str], level: int, fields, sleep_k: int, wake: str | None = None) -> None:
    """Each body's next register values N<field><i> and its sleep counter NSC<i>.

    Only the simulated case is declared (and reset's, which wins): elsewhere a register's '*' property is
    undeclared, so it keeps its value. A body about to fall asleep stores zero velocity, so it also
    wakes from rest. wake: a flag whose 1 wakes every body (css-fps: a rift shot)."""
    br = Bridge.of(M)
    p = br.program
    reset = br.flag('rst')
    with br.level(level):
        for i in range(M.N):
            simulated, dozing = br.prop(f'ac{i}'), br.prop(f'as{i}')
            stays_awake = p.prop(f'zs{i}')
            for fl in fields:
                value = br.read(new[i, fl])   # (css-fps's portal step hands them back as CSS text)
                if fl[0] in 'vw':
                    value = stays_awake * value
                with p.when(simulated):   # (declared even when constant: undeclared would keep the old value)
                    p.let(f'N{fl}{i}', value, kind=ANY, keep=True)
                with p.when(reset, overrides=True):
                    p.let(f'N{fl}{i}', br.prop(f'i{fl}{i}'), kind=ANY)
            # The counter comes back from its register off by ~1e-6 (46 as 45.999999): Chrome's var() rounds that
            # away (6 significant digits), WebKit's keeps it (6 decimal places), so it is tested against
            # half-integers, here and on #LS; an exact test woke every sleeping body on every pass.
            count, still = br.prop(f'SC{i}'), p.prop(f'NSC{i}', ANY)
            with p.when(simulated):
                p.let(f'zs{i}', 1 - greater(still, sleep_k + 0.5), kind=NUMBER)
                # still passes counted up to K (ready); a ready body that isn't blocked (bk) goes to K + 1: asleep
                ready = greater(count, sleep_k - 0.5)
                p.let(f'NSC{i}', (1 - reset) * (1 - min_(1, p.prop(f'mv{i}', INTEGER))) *
                      (min_(sleep_k, count + 1) + ready * (1 - br.prop(f'bk{i}'))), kind=ANY)
            with p.when(dozing):   # asleep: woken (count 0) by a moving neighbour (pk) or the pointer
                p.let(f'NSC{i}', (1 - min_(1, br.prop(f'pk{i}') + held(br, i))) * count, kind=ANY)
            if wake:
                with p.when(br.flag(wake), overrides=True):
                    p.let(f'NSC{i}', ZERO, kind=ANY, keep=True)
            with p.when(reset, overrides=True):
                p.let(f'NSC{i}', var_or(br.prop(f'isc{i}'), 0), kind=ANY)
