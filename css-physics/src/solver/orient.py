"""The registers' orientation encoding, chosen at build time: ORIENT=quat|euler|rotvec|mrp (css-physics and css-fps).

Every encoding stores 3 numbers per body (a general 3D orientation needs 3). The solver works on quaternions: where a
body's current orientation is needed (its predicted one at L0 while it's simulated, its matrix at L1 while it's asleep
near an awake one, a sphere's final turn, the pick and the grab) the quaternion is rebuilt from the 3 registers there,
under that use's gate (quat_lets, register_quat), so a sleeping body pays nothing for it; LF turns the step's new,
unnormalized quaternion back into 3 numbers (from_quat), and the render (rigid3d.css's .bd, fx3d's ROTATION) builds
the rotation matrix from the 3 pose values --Ri --Rj --Rk.

Why not quat: qw = sqrt(1 - |v|²) turns var()'s 6-digit rounding into ~1e-3 rad of error near qw = 0, which is
every box resting upside down: they jitter and never sleep (experiments/orient/REPORT.md). The others stay at 1e-5.

  quat    the quaternion's vector part, qw = sqrt(1 - |v|²) kept >= 0 (main)
  euler   intrinsic x, then y, then z: R = Rz(c) Ry(b) Rx(a), radians; b in [-pi/2, pi/2], a and c in (-2pi, 2pi]
  rotvec  rotation vector (exponential coordinates) theta * axis, |r| <= pi
  mrp     modified Rodrigues parameters v / (1 + w) = tan(theta / 4) * axis, |p| <= 1 (no trig, no sqrt)
"""
from __future__ import annotations

import math
import os
import re

ORIENT = os.environ.get('ORIENT', 'quat')
assert ORIENT in ('quat', 'euler', 'rotvec', 'mrp'), ORIENT
QUAT = ORIENT == 'quat'
FIELDS = ('qx', 'qy', 'qz') if QUAT else ('oa', 'ob', 'oc')   # the registers' field names

_P = 3.15    # a hair past pi: atan2 returns [-pi, pi], and a value past a register's range is clamped to it
RANGES = {'quat': dict(qx=(-1, 1), qy=(-1, 1), qz=(-1, 1)),
          'euler': dict(oa=(-2 * _P, 2 * _P), ob=(-1.58, 1.58), oc=(-2 * _P, 2 * _P)),
          'rotvec': dict(oa=(-_P, _P), ob=(-_P, _P), oc=(-_P, _P)),
          'mrp': dict(oa=(-1.001, 1.001), ob=(-1.001, 1.001), oc=(-1.001, 1.001))}[ORIENT]


# ---- the generators' field lists and start states -----------------------------------------------------------------
def register_fields(fields):
    """a generator's state fields (x y z qw qx qy qz …) as the registers hold them: the quaternion's 4 as FIELDS"""
    out = [fl for fl in fields if fl not in ('qw', 'qx', 'qy', 'qz')]
    k = fields.index('qw')
    return out[:k] + list(FIELDS) + out[k:]


def encoded(st):
    """a canonical start state (x y z qw qx qy qz …)'s other encoding's fields, [(field, value)] ([] for quat: the
    quaternion's own fields are declared already, and statcheck reads them in every encoding)"""
    return [] if QUAT else list(zip(FIELDS, encode(st[3:7])))


def encode(q):
    """the 3 register values of the unit quaternion q = (w, x, y, z), w >= 0"""
    w, x, y, z = q
    if ORIENT == 'quat':
        return x, y, z
    if ORIENT == 'euler':     # (from_quat's half-angle form: defined at b = ±pi/2 too)
        s, d = math.atan2(z + x, w - y), math.atan2(z - x, w + y)
        b = math.atan2(2 * (w * y - x * z), math.hypot(2 * (w * x + y * z), w * w - x * x - y * y + z * z))
        return s - d, b, s + d
    s = math.sqrt(x * x + y * y + z * z)
    if ORIENT == 'rotvec':
        k = 2 * math.atan2(s, w) / max(s, 1e-9)
        return x * k, y * k, z * k
    return x / (1 + w), y / (1 + w), z / (1 + w)


def decode(e):
    """the unit quaternion (w, x, y, z) of 3 register values (the Python model of to_quat)"""
    a, b, c = e
    if ORIENT == 'quat':
        return math.sqrt(max(0, 1 - a * a - b * b - c * c)), a, b, c
    if ORIENT == 'euler':
        ca, sa, cb, sb, cc, sc = (f(t / 2) for t in (a, b, c) for f in (math.cos, math.sin))
        return (cc * cb * ca + sc * sb * sa, cc * cb * sa - sc * sb * ca, cc * sb * ca + sc * cb * sa,
                sc * cb * ca - cc * sb * sa)
    if ORIENT == 'rotvec':
        t = math.hypot(a, b, c)
        k = math.sin(t / 2) / max(t, 1e-9)
        return math.cos(t / 2), a * k, b * k, c * k
    s = a * a + b * b + c * c
    return (1 - s) / (1 + s), 2 * a / (1 + s), 2 * b / (1 + s), 2 * c / (1 + s)


# ---- cssgraph: #LS and LF ------------------------------------------------------------------------------------------
def to_quat(a, b, c, let=lambda name, e: e):
    """the quaternion (w, x, y, z) of the registers' 3 values (cssgraph expressions; unit length). let(name, e):
    declares a shared intermediate"""
    from cssgraph import cos, hypot, max_, sin, sqrt
    if ORIENT == 'quat':
        return sqrt(max_(0, 1 - a * a - b * b - c * c)), a, b, c
    if ORIENT == 'euler':
        ca, sa, cb, sb, cc, sc = (let(f'o{f.name}{t_n}', f(0.5 * t)) for t_n, t in zip('abc', (a, b, c)) for f in (cos, sin))
        return (cc * cb * ca + sc * sb * sa, cc * cb * sa - sc * sb * ca, cc * sb * ca + sc * cb * sa,
                sc * cb * ca - cc * sb * sa)
    if ORIENT == 'rotvec':
        t = let('ot', hypot(a, b, c))
        k = let('ok', sin(0.5 * t) / max_(t, 1e-9))
        return cos(0.5 * t), a * k, b * k, c * k
    d = let('od', 1 / (1 + a * a + b * b + c * c))
    return 2 * d - 1, 2 * a * d, 2 * b * d, 2 * c * d


def register_quat(br, i):
    """body i's current quaternion as expressions of its registers (inlined where it's read: for the rare readers)"""
    return to_quat(*(br.prop(f'{fl.upper()}{i}') for fl in FIELDS))


def quat_lets(br, i, name):
    """body i's current quaternion, declared at the current level and gate as name{i}w … name{i}z (with this
    encoding's shared intermediates)"""
    p = br.program
    q = to_quat(*(br.prop(f'{fl.upper()}{i}') for fl in FIELDS), let=lambda n, e: p.let(f'{name}{i}{n}', e))
    return tuple(p.let(f'{name}{i}{k}', e) for k, e in zip('wxyz', q))


def from_quat(p, name, q, length):
    """LF: the 3 register values of the unnormalized quaternion q (cssgraph expressions; length: |q|). Every form is
    scale-invariant, so it needs no normalized copy; q and -q give the same values. name: a prefix for the
    intermediates p.let declares."""
    from cssgraph import abs_, atan2, hypot, max_
    from cssgraph.expr import ZERO, greater
    w, x, y, z = q
    canonical = 1 - 2 * greater(ZERO, w)     # -1 where w < 0
    if ORIENT == 'quat':
        return tuple(canonical * e / length for e in (x, y, z))
    if ORIENT == 'euler':
        # with half angles al, be, ga of a, b, c: z + x = (cos be - sin be) sin(ga + al), w - y = (…) cos(ga + al),
        # z - x = (cos be + sin be) sin(ga - al), w + y = (…) cos(ga - al): a and c from these stay defined where
        # b = ±pi/2 (gimbal lock: a yaw of 90°), where the matrix's atan2(m21, m22) is atan2(0, 0) and loses the roll.
        # a and c land in (-2pi, 2pi] (their registers' range): a turn of 2pi more is the same rotation
        s, d = p.let(f'{name}s', atan2(z + x, w - y)), p.let(f'{name}d', atan2(z - x, w + y))
        return s - d, atan2(2 * (w * y - x * z), hypot(2 * (w * x + y * z), w * w - x * x - y * y + z * z)), s + d
    if ORIENT == 'rotvec':
        s = p.let(f'{name}s', hypot(x, y, z))
        k = p.let(f'{name}k', canonical * 2 * atan2(s, abs_(w)) / max_(s, 1e-9))
        return x * k, y * k, z * k
    k = p.let(f'{name}k', canonical / (length + abs_(w)))
    return x * k, y * k, z * k


# ---- the render: the rotation matrix from --Ri --Rj --Rk -----------------------------------------------------------
_MAT = ('--r00:calc(1 - 2 * ({y} * {y} + {z} * {z}));--r01:calc(2 * ({x} * {y} - {z} * {w}));'
        '--r02:calc(2 * ({x} * {z} + {y} * {w}));--r10:calc(2 * ({x} * {y} + {z} * {w}));'
        '--r11:calc(1 - 2 * ({x} * {x} + {z} * {z}));--r12:calc(2 * ({y} * {z} - {x} * {w}));'
        '--r20:calc(2 * ({x} * {z} - {y} * {w}));--r21:calc(2 * ({y} * {z} + {x} * {w}));'
        '--r22:calc(1 - 2 * ({x} * {x} + {y} * {y}))')
_V = dict(w='var(--Rw)', x='var(--oqx)', y='var(--oqy)', z='var(--oqz)')


def rotation_css():
    """the declarations of --r00 … --r22 (and their helpers) from --Ri --Rj --Rk, for .bd and fx3d.ROTATION"""
    if ORIENT == 'euler':
        sc = ';'.join(f'--oc{n}:cos(var(--R{n}));--os{n}:sin(var(--R{n}))' for n in 'ijk')
        c, s = (lambda n: f'var(--oc{n})'), (lambda n: f'var(--os{n})')
        a, b, k = 'i', 'j', 'k'
        R = [[f'{c(b)} * {c(k)}', f'{s(a)} * {s(b)} * {c(k)} - {c(a)} * {s(k)}', f'{c(a)} * {s(b)} * {c(k)} + {s(a)} * {s(k)}'],
             [f'{c(b)} * {s(k)}', f'{s(a)} * {s(b)} * {s(k)} + {c(a)} * {c(k)}', f'{c(a)} * {s(b)} * {s(k)} - {s(a)} * {c(k)}'],
             [f'-1 * {s(b)}', f'{s(a)} * {c(b)}', f'{c(a)} * {c(b)}']]
        return sc + ';' + ';'.join(f'--r{r}{col}:calc({R[r][col]})' for r in range(3) for col in range(3))
    if ORIENT == 'rotvec':
        pre = ('--oth:hypot(var(--Ri), var(--Rj), var(--Rk));--ohs:calc(sin(var(--oth) * 0.5) / max(var(--oth), 0.000000001));'
               '--Rw:cos(calc(var(--oth) * 0.5));--oqx:calc(var(--Ri) * var(--ohs));--oqy:calc(var(--Rj) * var(--ohs));'
               '--oqz:calc(var(--Rk) * var(--ohs))')
        return pre + ';' + _MAT.format(**_V)
    pre = ('--ohs:calc(1 / (1 + var(--Ri) * var(--Ri) + var(--Rj) * var(--Rj) + var(--Rk) * var(--Rk)));'
           '--Rw:calc(2 * var(--ohs) - 1);--oqx:calc(2 * var(--Ri) * var(--ohs));--oqy:calc(2 * var(--Rj) * var(--ohs));'
           '--oqz:calc(2 * var(--Rk) * var(--ohs))')
    return pre + ';' + _MAT.format(**_V)


HELPERS = {'euler': ['oci', 'osi', 'ocj', 'osj', 'ock', 'osk'], 'rotvec': ['oth', 'ohs', 'oqx', 'oqy', 'oqz'],
           'mrp': ['ohs', 'oqx', 'oqy', 'oqz'], 'quat': []}[ORIENT]
PROPS = ''.join(f"@property --{n}{{syntax:'<number>';inherits:false;initial-value:0}}" for n in HELPERS)


def patch_css(blocks):
    """rigid3d.css's blocks {name: text}: .bd's quaternion matrix swapped for this encoding's, its helpers registered"""
    if QUAT:
        return blocks
    text, n = re.subn(r'--Rw:calc\(sqrt\(max\(0, 1 - var\(--Ri\).*?--r22:calc\([^;]*\)\);', lambda m: rotation_css() + ';\n  ',
                      blocks['body-matrix'], count=1, flags=re.S)
    assert n == 1, 'rigid3d.css: .bd matrix not found'
    return dict(blocks, **{'body-matrix': text, 'pose-props': PROPS + blocks['pose-props']})


def patch_fx3d(fx3d):
    if not QUAT:
        fx3d.ROTATION = rotation_css()
