"""Orientation encodings for the registers (experiment, branch phys-angles): ORIENT=quat|euler|rotvec|mrp.

Every encoding stores 3 numbers per body (a general 3D orientation needs 3). The solver keeps working on quaternions:
#LS rebuilds QW QX QY QZ from the 3 registers (to_quat), LF turns the step's new, unnormalized quaternion back into
3 numbers (from_quat), and the render (.bd, fx3d's ROTATION) builds the rotation matrix from the 3 pose values
--Ri --Rj --Rk.

  quat    the quaternion's vector part, qw = sqrt(1 - |v|²) kept >= 0 (main)
  euler   intrinsic x, then y, then z: R = Rz(c) Ry(b) Rx(a), radians; b in [-pi/2, pi/2]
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
          'euler': dict(oa=(-_P, _P), ob=(-1.58, 1.58), oc=(-_P, _P)),
          'rotvec': dict(oa=(-_P, _P), ob=(-_P, _P), oc=(-_P, _P)),
          'mrp': dict(oa=(-1.001, 1.001), ob=(-1.001, 1.001), oc=(-1.001, 1.001))}[ORIENT]


# ---- Python: start states ----------------------------------------------------------------------------------------
def encode(q):
    """the 3 register values of the unit quaternion q = (w, x, y, z), w >= 0"""
    w, x, y, z = q
    if ORIENT == 'quat':
        return x, y, z
    if ORIENT == 'euler':
        a = math.atan2(2 * (w * x + y * z), w * w - x * x - y * y + z * z)
        b = math.atan2(2 * (w * y - x * z), math.hypot(2 * (w * x + y * z), w * w - x * x - y * y + z * z))
        c = math.atan2(2 * (w * z + x * y), w * w + x * x - y * y - z * z)
        return a, b, c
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
LET = os.environ.get('ORIENT_LET') == '1'   # #LS: name the shared subexpressions once (else the lowering inlines them)


def to_quat(a, b, c, let=lambda name, e: e):
    """#LS: the quaternion (w, x, y, z) of the registers' 3 values (cssgraph expressions; unit length). let(name, e):
    declares a shared intermediate (ORIENT_LET=1)"""
    from cssgraph import cos, hypot, max_, sin
    if not LET:
        let = lambda name, e: e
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


def from_quat(p, name, q, length):
    """LF: the 3 register values of the unnormalized quaternion q (cssgraph expressions; length: |q|). Every form is
    scale-invariant, so it needs no normalized copy; q and -q give the same values. name: a prefix for the
    intermediates p.let declares."""
    from cssgraph import abs_, atan2, hypot, max_
    from cssgraph.expr import ZERO, greater
    w, x, y, z = q
    if ORIENT == 'euler':
        m21, m22 = p.let(f'{name}m21', 2 * (w * x + y * z)), p.let(f'{name}m22', w * w - x * x - y * y + z * z)
        return (atan2(m21, m22), atan2(2 * (w * y - x * z), hypot(m21, m22)),
                atan2(2 * (w * z + x * y), w * w + x * x - y * y - z * z))
    canonical = 1 - 2 * greater(ZERO, w)     # -1 where w < 0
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


def patch_ui(text):
    """ui3d.css (expanded): .bd's quaternion matrix swapped for this encoding's, its helpers registered"""
    if QUAT:
        return text
    text, n = re.subn(r'--Rw:calc\(sqrt\(max\(0, 1 - var\(--Ri\).*?--r22:calc\([^;]*\)\);', lambda m: rotation_css() + ';\n  ',
                      text, count=1, flags=re.S)
    assert n == 1, 'ui3d.css: .bd matrix not found'
    assert text.count("@property --Rx{") == 1
    return text.replace("@property --Rx{", PROPS + "@property --Rx{", 1)


def patch_fx3d(fx3d):
    if not QUAT:
        fx3d.ROTATION = rotation_css()
