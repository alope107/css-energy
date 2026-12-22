"""The registers' orientation: modified Rodrigues parameters, 3 numbers p = v / (1 + w) = tan(theta / 4) * axis of the
unit quaternion (w, v) with w >= 0, so |p| <= 1 (registers OA OB OC; css-physics and css-fps).

The solver works on quaternions. Where a body's current orientation is needed (its predicted one at L0 while it's
simulated, its matrix at L1 while it's asleep near an awake one, a sphere's final turn, the pick and the grab) the
quaternion is rebuilt from the 3 registers there, under that use's gate (quat_lets, register_quat), so a sleeping body
pays nothing for it. LF turns the step's new, unnormalized quaternion back into 3 numbers (from_quat), and the render
(rigid3d.css's .bd, fx3d.ROTATION) builds the rotation matrix from the pose's 3 values --Ri --Rj --Rk.

Why not the quaternion's own x, y, z: w = sqrt(1 - |v|²) turns var()'s 6-digit rounding into ~1e-3 rad of error near
w = 0, which is every box resting upside down: they jittered and never slept. This form stays at 1e-6, with no trig and
no sqrt. Euler angles and the rotation vector were built and measured too: branch orient-encodings (d941fe8), docs/HISTORY.md.
"""
from __future__ import annotations

import math

FIELDS = ('oa', 'ob', 'oc')   # the registers' field names
RANGES = {fl: (-1.001, 1.001) for fl in FIELDS}   # (a hair past 1: a value past a register's range is clamped to it)


# ---- Python: start states -----------------------------------------------------------------------------------------
def encode(q):
    """the 3 register values of the unit quaternion q = (w, x, y, z), w >= 0"""
    w, x, y, z = q
    return x / (1 + w), y / (1 + w), z / (1 + w)


def decode(e):
    """the unit quaternion (w, x, y, z) of 3 register values (the Python model of to_quat)"""
    d = 1 / (1 + sum(c * c for c in e))
    return (2 * d - 1,) + tuple(2 * c * d for c in e)


def register_state(st):
    """a canonical start state (x y z, qw qx qy qz, vx …: rigid3d.canon) as the registers hold it (x y z, FIELDS, vx …)"""
    return tuple(st[:3]) + encode(st[3:7]) + tuple(st[7:])


# ---- cssgraph -----------------------------------------------------------------------------------------------------
def to_quat(a, b, c, let=lambda name, e: e):
    """the quaternion (w, x, y, z) of the registers' 3 values (cssgraph expressions; unit length). let(name, e):
    declares a shared intermediate"""
    d = let('od', 1 / (1 + a * a + b * b + c * c))
    return 2 * d - 1, 2 * a * d, 2 * b * d, 2 * c * d


def register_quat(br, i):
    """body i's current quaternion as expressions of its registers (inlined where it's read: for the rare readers)"""
    return to_quat(*(br.prop(f'{fl.upper()}{i}') for fl in FIELDS))


def quat_lets(br, i, name):
    """body i's current quaternion, declared at the current level and gate as name{i}w … name{i}z"""
    p = br.program
    q = to_quat(*(br.prop(f'{fl.upper()}{i}') for fl in FIELDS), let=lambda n, e: p.let(f'{name}{i}{n}', e))
    return tuple(p.let(f'{name}{i}{k}', e) for k, e in zip('wxyz', q))


def from_quat(p, name, q, length):
    """LF: the 3 register values of the unnormalized quaternion q (cssgraph expressions; length: |q|), the same for q and
    -q. name: a prefix for the intermediate p.let declares."""
    from cssgraph import abs_
    from cssgraph.expr import ZERO, greater
    w, x, y, z = q
    k = p.let(f'{name}k', (1 - 2 * greater(ZERO, w)) / (length + abs_(w)))     # (-1 where w < 0)
    return x * k, y * k, z * k
