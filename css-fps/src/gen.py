#!/usr/bin/env python3
"""Generator for riftlab.css: a first-person physics sandbox in pure CSS (no JavaScript).

A fork of css-physics/src/gen3d.py: the same rigid-body engine (registers read back from layout through view
timelines, one nested element per solver level, gates as @container style() queries, the box/box SAT, the
Gauss-Seidel batches, sleeping and the neighbourhood digests), turned into a game:

  the player    body 0, a sphere that the solver moves like any other body. Space holds the page's button
                :active (a real hold: walk); the arrow keys scroll the page, two sawtooth scroll timelines read
                it (--yaw, --wk), and a latch per axis on #LT turns those keydown events into a held direction
                (bridging the OS's repeat delay): --fW, --fX.
  the camera    first person at the player's eye, yawed by YT (the arrows' turn) plus YP (the portals')
  tractor gun   (weapon 0) a press casts the pointer's ray from the eye (css-physics's pick: sphere and box
                slab tests) and latches the hit (GI); the held body springs to a point on the aim ray; the
                next press launches it along the ray
  rift gun      (weapons 1, 2) a press casts the ray against the room's six planes and moves portal A or B
                there (registers PAs/PAx/PAy/PAz, PBs/...: surface 1-6 and centre)
  portals       while both are placed, a body whose centre is inside a portal's ellipse doesn't touch that
                portal's plane (a hole in the contact), and one whose centre crossed the plane is moved to
                the other portal by the rotation that maps one portal's frame onto the other's: position,
                velocity, spin and orientation, on an extra last level (LP). The player's turn goes into YP.

The page reads the pointer and the press like css-physics (hover cells, :active), and draws each portal as an
off-axis perspective window: the room seen from the other portal, with the eye's offset as perspective-origin.

Usage: gen.py [engine.json]
"""
import json, math, sys, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'css-physics', 'src'))
from simp import simplify as _simplify      # css-physics's calc() simplifier, shared as it is
sys.path.insert(0, os.path.join(HERE, '..', '..', 'shared', 'py'))
import csslabel as lbl     # section and group comments in the output (../../shared/README.md#labels-in-generated-css)
SIMPLIFY = os.environ.get('SIMPLIFY', '1') == '1'
from collections import OrderedDict

HS = 1_000_000          # register scroller height (CSS px)
STEP = 1 / float(os.environ.get("RATE", 90))
GRAV = 1600.0
MU = 0.5
E = 0.35
BOUNCE_THR = 220.0
LIN_DAMP = 0.05
ANG_DAMP = 0.35
SLOP = 0.3
MAXCORR = 1.0
MARGIN = 3.0
SHOCK = 0.1
ROLL = 0.06
ROLLB = 0.0
PATCHW = 'soft'
PATCHB = 'corners'
PATCHC = 1.0
DENS = 0.00001

# the room: floor y = 0 (y points down, as in CSS), walls at x = +-WX, z = +-WZ, ceiling y = -CEIL
WX, WZ, CEIL = 560, 560, 360
WALLS = {'X': 0, 'Z': 2}
PLANES = {  # name: (normal into the room, point on plane)
    'F': ((0, -1, 0), (0, 0, 0)), 'C': ((0, 1, 0), (0, -CEIL, 0)),
    'L': ((1, 0, 0), (-WX, 0, 0)), 'R': ((-1, 0, 0), (WX, 0, 0)),
    'B': ((0, 0, 1), (0, 0, -WZ)), 'N': ((0, 0, -1), (0, 0, WZ)),
}

# camera (must match .cam in ui.css: the build fills its placeholders from these)
VIEW_W, VIEW_H = 960, 540
PERSP = 560.0           # px: 81 degrees across
PITCH = -5.0            # degrees, rotateX (negative looks down)
EYE = 50.0              # the eye above the player's centre
# input: the root scroller is R = YP * SROWS px each way; the page starts at its middle, a multiple of YP and WKP
YP = 3600               # scroll px per full turn (left/right arrows: ~1240 px/s held, 2.2 rad/s)
WKP = 400               # the walk timeline's period (scroll px); a step consumes at most +-WKP/2
WALKV = 260.0           # walking speed (units/s)
# mouse look (no pointer lock in CSS): the pointer's offset from the screen's centre is the look's yaw and pitch, so
# moving the mouse turns at once; past EDGE px from the centre the view also keeps turning (up to SPIN rad/s at EDGE +
# EDGEW), so it can turn all the way round. The crosshair is the screen's centre.
LOOKX, LOOKY = 0.0025, 0.0029   # rad per view px: +-69 degrees across the width, +-45 up and down
EDGE, EDGEW, SPIN = 380, 90, 2.4
# The arrow keys only reach CSS as scrolling, and a held key only as keydown events: one, then nothing for the OS's
# repeat delay (250-600 ms), then repeats; and only the last key pressed repeats. The scroll is therefore read as
# events, and each axis keeps a latch (registers on #LT): a run of scrolling sets the direction; a run shorter than
# RUNMIN (one press scrolls 40 px over ~150 ms) is a press that may become a hold, kept for BRIDGE from its start;
# once repeats keep the scroll moving, the latch lets go RELEASE after the scroll stops. Speed ramps up from R0 over
# RAMP s, so a tap (which can't be told from a hold for BRIDGE) moves less. Space on the focused page is a real hold.
RUNMIN, BRIDGE, RELEASE = 0.25, 0.65, 0.06
# speed: full once repeats confirm a hold (the run outlasted RUNMIN); before that min(cap, r0 + t / ramp), t from the
# press, so a tap (which can't be told from a hold for BRIDGE) walks ~90 units or turns ~0.2 rad
LATCH = {'W': dict(src='wk', per=WKP, eps=0.05, r0=0.3, ramp=0.5, cap=0.6),       # up/down: walk
         'X': dict(src='yaw', per=2 * math.pi, eps=0.0005, r0=0.3, ramp=0.5, cap=0.6)}  # left/right: strafe
SROWS = 5556
SCR = YP * SROWS        # the scroll range
# tractor gun
HOLD = 110.0            # held body's centre: this far beyond its radius along the aim ray
RANGE = 800.0           # pick range from the eye
LAUNCH = 1500.0         # launch speed
TR_K, TR_C, TR_AMAX = 900.0, 50.0, 30000.0
# rift gun: portal ellipse half-width (along its t axis) and half-height (b axis)
PW, PH = 50.0, 80.0
PSINK = 30.0            # a wall portal may reach this far below the floor (the floor hides it), so a player fits
MUZZLE = (290.0, 196.0)  # the gun's muzzle on the screen, view px from the centre (ui.css draws the gun there)
PDEEP = 90.0            # a body behind a portal's plane by up to this much is still crossing it

PLAYER = 0
BODIES = [
    dict(k='sph', r=22, col='#c9d1d9', dens=4),       # the player
    dict(k='box', h=(25, 25, 25), col='#f2b134'),
    dict(k='box', h=(25, 25, 25), col='#ed6a5a'),
    dict(k='box', h=(25, 25, 25), col='#7bd389'),
    dict(k='box', h=(36, 18, 18), col='#9b8cff'),
    dict(k='box', h=(62, 9, 32), col='#d6d3cc', dens=0.6),
    dict(k='box', h=(30, 30, 30), col='#e9c46a'),
    dict(k='sph', r=28, col='#5aa9e6'),
    dict(k='sph', r=22, col='#ff8fb1'),
    dict(k='sph', r=18, col='#ff9f43'),
]
N = len(BODIES)
for b in BODIES:
    d = DENS * b.get('dens', 1)
    if b['k'] == 'box':
        hx, hy, hz = b['h']
        b['m'] = d * 8 * hx * hy * hz
        b['I'] = (b['m'] / 3 * (hy * hy + hz * hz), b['m'] / 3 * (hx * hx + hz * hz), b['m'] / 3 * (hx * hx + hy * hy))
        b['R'] = math.sqrt(hx * hx + hy * hy + hz * hz)
    else:
        b['m'] = d * 4 / 3 * math.pi * b['r'] ** 3
        b['I'] = (0.4 * b['m'] * b['r'] ** 2,) * 3
        b['R'] = b['r']
    b['im'] = 1 / b['m']
    b['ii'] = tuple(1 / v for v in b['I'])


def quat(ax=0.0, ay=0.0, az=0.0):
    """quaternion (w, x, y, z) for intrinsic rotations x, then y, then z (radians)"""
    def q(axis, a):
        s = math.sin(a / 2)
        return (math.cos(a / 2), axis[0] * s, axis[1] * s, axis[2] * s)
    def mul(a, b):
        aw, ax_, ay_, az_ = a; bw, bx, by, bz = b
        return (aw * bw - ax_ * bx - ay_ * by - az_ * bz, aw * bx + ax_ * bw + ay_ * bz - az_ * by,
                aw * by - ax_ * bz + ay_ * bw + az_ * bx, aw * bz + ax_ * by - ay_ * bx + az_ * bw)
    return mul(mul(q((0, 0, 1), az), q((0, 1, 0), ay)), q((1, 0, 0), ax))


def S(x, y, z, rot=(0, 0, 0), v=(0, 0, 0), w=(0, 0, 0)):
    return (x, y, z) + quat(*rot) + tuple(v) + tuple(w)


# the scene: every body's start state, the portals' and the player's facing. The player starts facing -z.
SCENES = {
    'lab': dict(bodies=[
        S(0, -22, 380),
        S(-60, -25, -120), S(-60, -75, -120, (0, 0.3, 0)), S(-60, -125, -120, (0, -0.2, 0)),
        S(170, -18, -30, (0, 0.6, 0)), S(-250, -9, 140, (0, 0.2, 0)), S(250, -30, 170, (0, 0.4, 0)),
        S(120, -28, -280), S(-220, -22, -300), S(320, -18, 20),
    ], portals=((3, -WX, -(PH - PSINK), 40), (5, 260, -(PH - PSINK), -WZ)), yo=0.0),
}
SCENE_NAMES = list(SCENES)

FIELDS = ['x', 'y', 'z', 'qw', 'qx', 'qy', 'qz', 'vx', 'vy', 'vz', 'wx', 'wy', 'wz']
RANGES = dict(x=(-760, 760), y=(-800, 200), z=(-760, 760), qw=(-1, 1), qx=(-1, 1), qy=(-1, 1), qz=(-1, 1),
              vx=(-5000, 5000), vy=(-5000, 5000), vz=(-5000, 5000), wx=(-150, 150), wy=(-150, 150), wz=(-150, 150))


def f(v):
    if isinstance(v, str):
        return v
    s = repr(round(float(v), 9))
    return s[:-2] if s.endswith('.0') else s


class Gen:
    def __init__(self):
        self.props = OrderedDict()
        self.decl = []
        self.levels = 0

    def reg(self, name, inherits=True, syntax='<number>', init='0'):
        assert name not in self.props, name
        self.props[name] = (syntax, inherits, init)
        return f'var(--{name})'

    def P(self, name, expr, level, gate=None, syntax='<number>'):
        v = self.reg(name, True, syntax)
        self.decl.append((level, gate, name, expr))
        self.levels = max(self.levels, level + 1)
        return v

    def P3(self, name, exprs, level, gate=None):
        return tuple(self.P(name + c, e, level, gate) for c, e in zip('xyz', exprs))

    def A(self, name, expr, level, gate):
        """an alternative declaration of an already registered property under another gate"""
        assert name in self.props, name
        self.decl.append((level, gate, name, expr))
        self.levels = max(self.levels, level + 1)


g = Gen()
V = lambda n: f'var(--{n})'
_ALIAS = re.compile(r'^\(?(-?\d+(\.\d+)?(e-?\d+)?|(-1 \* )?var\(--[A-Za-z0-9_]+\))\)?$')


def PE(name, expr, lev, gate, syntax='<number>'):
    """a prop, unless the expression simplifies to a constant or a plain (negated) alias"""
    s_ = _simplify(expr)
    if _ALIAS.match(s_):
        return s_ if ' ' not in s_ else f'({s_})'
    return g.P(name, expr, lev, gate, syntax)


def P3E(name, exprs, lev, gate):
    return tuple(PE(name + c, e, lev, gate) for c, e in zip('xyz', exprs))


# ---- small vector algebra on expression strings ------------------------------------
def is0(e):
    return e in ('0', '-0', '0.0')


def mul(a, b):
    if is0(a) or is0(b):
        return '0'
    if a == '1':
        return b
    if b == '1':
        return a
    if a == '-1':
        return f'(-1 * {b})'
    if b == '-1':
        return f'(-1 * {a})'
    return f'{a} * {b}'


def add(*ts):
    ts = [t for t in ts if not is0(t)]
    return '(' + ' + '.join(ts) + ')' if ts else '0'


def sub(a, b):
    if is0(b):
        return a
    if is0(a):
        return f'(-1 * {b})'
    return f'({a} - {b})'


def dot(a, b):
    return add(*(mul(x, y) for x, y in zip(a, b)))


def cross(a, b):
    return (sub(mul(a[1], b[2]), mul(a[2], b[1])), sub(mul(a[2], b[0]), mul(a[0], b[2])),
            sub(mul(a[0], b[1]), mul(a[1], b[0])))


def vsub(a, b):
    return tuple(sub(x, y) for x, y in zip(a, b))


def vscale(a, s):
    return tuple(mul(x, s) for x in a)


def num3(v):
    return tuple(f(x) for x in v)


eqi = lambda x, k: f'(1 - min(1, abs({x} - {k})))'     # 1 if the integer x is k


# ---- time and input ---------------------------------------------------------------
# The clock and the time bank are css-physics's (#LT). The input comes from the page: --att (the pointer is
# pressed), --sx/--sy (the pointer, view px from the centre), --yaw and --wk (the root scroller's sawtooth
# timelines, on .ptr), --wsel (a weapon slot is pressed: its index + 1), --rst (reset is pressed).
g.reg('now', inherits=False)
for c in ['gy', 'att', 'sx', 'sy', 'rst', 'yaw', 'wk', 'wsel', 'yt', 'kbw', 'fW', 'fX']:
    g.reg(c)
for i in range(N):
    for fl in FIELDS:
        g.reg(f'i{fl}{i}')
        g.reg(f'{fl.upper()}{i}')
TP, DB = g.reg('TP', inherits=False), g.reg('DB', inherits=False)
# the arrow-key latches (#LT): per axis the scroll seen (K), the direction (S), the last scroll (L), the run's start (R)
LREGS = [f'{v}{a}' for a in LATCH for v in 'KSLR']
for _n in LREGS:
    g.reg(_n, inherits=False)
    g.reg('N' + _n, inherits=False)
g.reg('NAP', inherits=False)     # (written from #LT too: the press seen, the turn)
g.reg('NYT', inherits=False)
g.reg('SWl')
g.reg('SXl')
for _n in ('raw', 'avail', 'consE', 'NTP', 'NDB'):
    g.reg(_n, inherits=False)
live = g.reg('live', inherits=False, syntax='<integer>')
g.reg('any', syntax='<integer>')
g.reg('mix', syntax='<integer>')
g.reg('anyrd', syntax='<integer>')
# game state flags (#LS, #LT): GIr held body + 1, pe press edge, lv live, pk pick pass, ln launch pass,
# psa/psb portal A/B shot pass, pp both portals placed, hd holding, WPr the weapon
for _n in ('GIr', 'APr', 'WPr', 'pe', 'lv', 'pk', 'ln', 'psa', 'psb', 'ps', 'pp', 'hd', 'sA', 'sB'):
    g.reg(_n, syntax='<integer>')
# the portals' frames: t (in-plane, the ellipse's width), b (in-plane, its height), n (into the room)
PFR = [f'{P}{v}{c}' for P in 'AB' for v in 'tbn' for c in 'xyz']
for _n in PFR:
    g.reg(_n)
for P in 'AB':
    for k in range(1, 7):
        g.reg(f'o{P}{k}', syntax='<integer>')   # portal P is on surface k
# global registers (read back on #LS)
GLOB = ['GI', 'AP', 'WP', 'YT', 'YP', 'PAs', 'PAx', 'PAy', 'PAz', 'PBs', 'PBx', 'PBy', 'PBz']
for _n in GLOB:
    g.reg(_n)
    g.reg('i' + _n)
SLEEP_K = int(os.environ.get('SLEEP_K', 45))
SLEEP_DX, SLEEP_DA = 0.03, 0.0008
for i in range(N):
    g.reg(f'SC{i}')
    g.reg(f'aw{i}', syntax='<integer>')
    g.reg(f'ac{i}', syntax='<integer>')   # awake and this pass advances time: simulate
    g.reg(f'as{i}', syntax='<integer>')   # asleep and this pass advances time: wake checks only
    g.reg(f'rd{i}', syntax='<integer>')   # ready: still for K passes, awake
    g.reg(f'mf{i}', syntax='<integer>')   # moving: stillness count just reset
    g.reg(f'nr{i}', syntax='<integer>')   # not ready
AW = lambda i, v=1: (f'ac{i}', v)
AS = lambda i: (f'as{i}', 1)
LS_TIME = (f'--raw:calc(mod(var(--now) - var(--TP) + 100, 100));--avail:calc(min(var(--DB) + var(--raw), 0.05));'
           f'--live:calc(sign(max(0, var(--avail) - {f(STEP * 0.5)})));--consE:calc(var(--live) * {f(STEP)});'
           f'--NTP:var(--now);--NDB:calc(clamp(0, var(--avail) - var(--consE), 0.1));')
h = f(STEP)
L0, L1, LC, L2, LF = 0, 1, 1, 2, 3

cur = {i: {fl: V(f'{fl.upper()}{i}') for fl in FIELDS} for i in range(N)}

# ---- the eye and the aim ray (L0) --------------------------------------------------
# camera: .cam is translateZ(PERSP) rotateX(PITCH) rotateY(yt) translate3d(-eye), the eye at the player's centre
# raised by EYE. The pointer (sx, sy) is the camera-space direction (sx, sy, -PERSP); undo rotateX, then rotateY.
# the look: yaw = YT + YP + sx * LOOKX, pitch = PITCH - sy * LOOKY (the pointer's offset); the aim is the screen's
# centre, the camera-space direction (0, 0, -PERSP): undo rotateX, then rotateY
cyw = g.P('cyw', f'cos(var(--yt) + var(--sx) * {LOOKX})', 0)
syw = g.P('syw', f'sin(var(--yt) + var(--sx) * {LOOKX})', 0)
cp_ = g.P('cph', f'cos({f(math.radians(PITCH))} - var(--sy) * {LOOKY})', 0)
sp_ = g.P('sph', f'sin({f(math.radians(PITCH))} - var(--sy) * {LOOKY})', 0)
RO = g.P3('ro', (cur[PLAYER]['x'], f"{cur[PLAYER]['y']} - {f(EYE)}", cur[PLAYER]['z']), 0)
RD = g.P3('rd', (f'{f(PERSP)} * {cp_} * {syw}', f'{f(-PERSP)} * {sp_}', f'{f(-PERSP)} * {cp_} * {cyw}'), 0)
rdl = g.P('rdl', f"hypot({', '.join(RD)})", 0)
RDN = g.P3('rn', tuple(f'{c} / {rdl}' for c in RD), 0)

# ---- predict + rotation matrices + broadphase (L0) ------------------------------
B = {}
for i, b in enumerate(BODIES):
    c = cur[i]
    damp = f'(1 - {LIN_DAMP} * {h})'
    if i == PLAYER:
        # walking: this step's scroll (down = back) along the facing; the velocity eases toward it, so the two
        # steps of a frame (the second sees no new scroll) move the same in sum. Flung faster than walking (a
        # portal exit), the player keeps the momentum and steers only a little until it has slowed down.
        # (forward fW, right fX, at most 1 together)
        wn = f'{f(WALKV)} / max(1, hypot(var(--fW), var(--fX)))'
        wvx = g.P('wvx', f'(var(--fW) * {syw} + var(--fX) * {cyw}) * {wn}', L0, AW(i))
        wvz = g.P('wvz', f'(var(--fX) * {syw} - var(--fW) * {cyw}) * {wn}', L0, AW(i))
        spd = f"hypot({c['vx']}, {c['vz']})"
        ka = g.P('wka', f'0.5 - 0.48 * clamp(0, ({spd} - 450) / 200, 1)', L0, AW(i))
        vel = g.P3(f'u{i}', (f"({c['vx']} + ({wvx} - {c['vx']}) * {ka}) * {damp}",
                             f"({c['vy']} + var(--gy) * {h}) * {damp}",
                             f"({c['vz']} + ({wvz} - {c['vz']}) * {ka}) * {damp}"), L0, AW(i))
        om = ('0', '0', '0')
    else:
        acc0 = ('0', 'var(--gy)', '0')
        vexp = lambda acc: tuple(f"({c['v' + a]} + ({e}) * {h}) * {damp}" if not is0(e) else f"{c['v' + a]} * {damp}"
                                 for a, e in zip('xyz', acc))
        vel = g.P3(f'u{i}', vexp(acc0), L0, AW(i))
        # held by the tractor: the spring's acceleration instead of gravity; the press that lets go launches it
        for a in 'xyz':
            g.A(f'u{i}{a}', f"(1 - var(--ln)) * ({c['v' + a]} + var(--ga{a}) * {h}) * {damp} + var(--ln) * {f(LAUNCH)} * var(--rn{a})",
                L0, ('GIr', i + 1))
        om = g.P3(f'o{i}', tuple(f"{c['w' + a]} * {f(1 - ANG_DAMP * STEP)}" for a in 'xyz'), L0, AW(i))
        for a in 'xyz':
            g.A(f'o{i}{a}', f"{c['w' + a]} * {f(1 - (ANG_DAMP + 10) * STEP)}", L0, ('GIr', i + 1))
    pos = g.P3(f'p{i}', tuple(f"{c[a]} + {v} * {h}" for a, v in zip('xyz', vel)), L0, AW(i))
    for a in 'xyz':
        g.A(f'p{i}{a}', c[a], L0, AW(i, 0))
    qw, qx, qy, qz = c['qw'], c['qx'], c['qy'], c['qz']
    wx, wy, wz = om
    hh = f(0.5 * STEP)
    qn = (f'{qw} - {hh} * ({wx} * {qx} + {wy} * {qy} + {wz} * {qz})',
          f'{qx} + {hh} * ({qw} * {wx} + {wy} * {qz} - {wz} * {qy})',
          f'{qy} + {hh} * ({qw} * {wy} + {wz} * {qx} - {wx} * {qz})',
          f'{qz} + {hh} * ({qw} * {wz} + {wx} * {qy} - {wy} * {qx})')
    if b['k'] == 'box':
        q = [g.P(f'q{i}{k}', e, L0, AW(i)) for k, e in zip('wxyz', qn)]
        for k in 'wxyz':
            g.A(f'q{i}{k}', c['q' + k], L0, AW(i, 0))
    else:
        q = None    # a sphere's orientation never enters a collision: integrate once at the end
    d = dict(v=vel, o=om, p=pos, q=q, X=tuple(c[a] for a in 'xyz'))
    if b['k'] == 'box':
        w_, x_, y_, z_ = q
        il = g.P(f'il{i}', f'2 / ({w_} * {w_} + {x_} * {x_} + {y_} * {y_} + {z_} * {z_})', L0, AW(i))
        R = [[f'1 - {il} * ({y_} * {y_} + {z_} * {z_})', f'{il} * ({x_} * {y_} - {z_} * {w_})', f'{il} * ({x_} * {z_} + {y_} * {w_})'],
             [f'{il} * ({x_} * {y_} + {z_} * {w_})', f'1 - {il} * ({x_} * {x_} + {z_} * {z_})', f'{il} * ({y_} * {z_} - {x_} * {w_})'],
             [f'{il} * ({x_} * {z_} - {y_} * {w_})', f'{il} * ({y_} * {z_} + {x_} * {w_})', f'1 - {il} * ({x_} * {x_} + {y_} * {y_})']]
        Rv = [[g.P(f'R{i}{r}{cc}', R[r][cc], L0, AW(i)) for cc in range(3)] for r in range(3)]
        for r in range(3):
            for cc in range(3):
                g.A(f'R{i}{r}{cc}', R[r][cc], L1, f'nb{i}')
        g.A(f'il{i}', f'2 / ({w_} * {w_} + {x_} * {x_} + {y_} * {y_} + {z_} * {z_})', L1, f'nb{i}')
        d['col'] = [tuple(Rv[r][k] for r in range(3)) for k in range(3)]   # body axes in world
    B[i] = d

boxes = [i for i, b in enumerate(BODIES) if b['k'] == 'box']
CORN = [(sx, sy, sz) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]


# ---- portal holes (L0): a body inside a portal's ellipse doesn't touch that portal's plane ----------------
def held(i):
    return f'(1 - min(1, abs(var(--GIr) - {i + 1})))'


def inside(u, v):
    return f'sign(max(0, 1 - pow(({u}) / {f(PW)}, 2) - pow(({v}) / {f(PH)}, 2)))'


def hole(i, pl):
    """1 while body i's (predicted) centre is inside a portal on the plane group pl and both portals are placed"""
    p = B[i]['p']
    terms = []
    for P in 'AB':
        cP = (V(f'P{P}x'), V(f'P{P}y'), V(f'P{P}z'))
        dx, dy, dz = (f'({p[k]} - {cP[k]})' for k in range(3))
        if pl == 'F':
            on, u, v = V(f'o{P}1'), dx, dz
        elif pl == 'C':
            on, u, v = V(f'o{P}2'), dx, dz
        elif pl == 'X':
            on, u, v = f"(var(--o{P}3) * max(0, -1 * sign({p[0]})) + var(--o{P}4) * max(0, sign({p[0]})))", dz, dy
        else:
            on, u, v = f"(var(--o{P}5) * max(0, -1 * sign({p[2]})) + var(--o{P}6) * max(0, sign({p[2]})))", dx, dy
        terms.append(f'{on} * {inside(u, v)}')
    return g.P(f'ho{i}{pl}', f"min(1, {' + '.join(terms)}) * (1 - {held(i)})", L0, ('pp', 1), syntax='<integer>')


groups = []
for i in range(N):
    for pl in ('F', 'C', 'X', 'Z'):
        groups.append(dict(id=f'w{i}{pl}', a=i, b=None, plane=pl))
for x in range(N):
    for y in range(x + 1, N):
        groups.append(dict(id=f'p{x}_{y}', a=x, b=y, plane=None))

for gr in groups:
    a, bb, pl = gr['a'], gr['b'], gr['plane']
    Ra = BODIES[a]['R']
    gr['l0touch'] = False
    if pl:
        if pl in WALLS:
            ax_ = WALLS[pl]
            half = WX if pl == 'X' else WZ
            d0 = f"(abs({B[a]['p'][ax_]}) - {half})"
        else:
            n, P0 = PLANES[pl]
            d0 = dot(num3(n), vsub(num3(P0), B[a]['p']))
            ax_ = [k for k in range(3) if n[k]][0]
        if BODIES[a]['k'] == 'box':
            e = add(d0, *(mul(f(BODIES[a]['h'][k]), f"abs({B[a]['col'][k][ax_]})") for k in range(3)))
        else:
            e = add(f(BODIES[a]['r']), d0)
        gr['l0touch'] = True
        gr['flag'] = f'n{gr["id"]}'
        g.P(gr['flag'], f'sign(max(0, {e})) * (1 - {hole(a, pl)})', L0, AW(a), syntax='<integer>')
        continue
    elif BODIES[a]['k'] == 'sph' and BODIES[bb]['k'] == 'sph':
        dv = vsub(B[a]['p'], B[bb]['p'])
        e = f"{f(BODIES[a]['r'] + BODIES[bb]['r'])} - hypot({', '.join(dv)})"
        gr['l0touch'] = True
    else:
        rr = Ra + BODIES[bb]['R'] + MARGIN
        dv = vsub(B[a]['p'], B[bb]['p'])
        e = f"{f(rr)} - hypot({', '.join(dv)})"
    gr['flag'] = f'n{gr["id"]}'
    g.P(gr['flag'], f'sign(max(0, {e}))', L0, AW(a), syntax='<integer>')
    g.A(gr['flag'], f'sign(max(0, {e}))', L0, AW(bb))
# Neighbourhood digests (css-physics): each awake body j sums its near flags into decimal words (body i is digit
# i % 6 of word i // 6); the sum over all bodies tells every body whether an awake, moving or not-ready body is near.
NW = (N + 5) // 6
pflag = {(gr['a'], gr['b']): gr['flag'] for gr in groups if not gr['plane']}
fl_ = lambda i, j: V(pflag[(min(i, j), max(i, j))])
for j in range(N):
    for m in range(NW):
        terms = [mul(fl_(i, j), str(10 ** (i % 6))) for i in range(6 * m, min(N, 6 * m + 6)) if i != j]
        if terms:
            g.P(f'nm{j}_{m}', ' + '.join(terms), L0, AW(j))
for m in range(NW):
    ws_ = [V(f'nm{j}_{m}') for j in range(N) if (f'nm{j}_{m}') in g.props]
    g.P(f'SN{m}', ' + '.join(ws_), L0, ('mix', 1))
    g.P(f'SP{m}', ' + '.join(f'{w} * var(--mf{j})' for j, w in zip([j for j in range(N) if f'nm{j}_{m}' in g.props], ws_)), L0, ('mix', 1))
    g.P(f'SB{m}', ' + '.join(f'{w} * var(--nr{j})' for j, w in zip([j for j in range(N) if f'nm{j}_{m}' in g.props], ws_)), L0, ('anyrd', 1))
dig = lambda S_, i: f'sign(mod(round(down, var(--{S_}{i // 6}) / {10 ** (i % 6)}), 10))'
for i in range(N):
    g.P(f'pk{i}', dig('SP', i), L0, AS(i), syntax='<integer>')    # asleep, near a body that is moving
    g.P(f'bk{i}', dig('SB', i), L0, (f'rd{i}', 1), syntax='<integer>')   # ready, touching one that isn't
    g.P(f'nb{i}', dig('SN', i), L0, AS(i), syntax='<integer>')   # asleep, near an awake body (all-pairs digest)

# ---- tractor gun (L0) ---------------------------------------------------------------
# Picking (pk: the first live pass of a press with weapon 0 and nothing held) ray-casts every body but the player
# once, as css-physics's pick does, and latches the nearest hit within RANGE (GI = index + 1; 0: nothing).
PK = ('pk', 1)
def rot_of(w_, x_, y_, z_):
    return [[f'1 - 2 * ({y_} * {y_} + {z_} * {z_})', f'2 * ({x_} * {y_} - {z_} * {w_})', f'2 * ({x_} * {z_} + {y_} * {w_})'],
            [f'2 * ({x_} * {y_} + {z_} * {w_})', f'1 - 2 * ({x_} * {x_} + {z_} * {z_})', f'2 * ({y_} * {z_} - {x_} * {w_})'],
            [f'2 * ({x_} * {z_} - {y_} * {w_})', f'2 * ({y_} * {z_} + {x_} * {w_})', f'1 - 2 * ({x_} * {x_} + {y_} * {y_})']]
CC = {}
for i in boxes:
    R = rot_of(*(cur[i][k] for k in ('qw', 'qx', 'qy', 'qz')))
    Rv = [[g.P(f'gR{i}{r}{c}', R[r][c], 0, PK) for c in range(3)] for r in range(3)]
    CC[i] = [tuple(Rv[r][k] for r in range(3)) for k in range(3)]
tvals = []
for i, b in enumerate(BODIES):
    c = cur[i]
    pc = tuple(c[a] for a in 'xyz')
    if i == PLAYER:
        tvals.append('1000000000')
        continue
    if b['k'] == 'sph':
        oc_ = vsub(RO, pc)
        bq = g.P(f'gb{i}', dot(oc_, RD), 0, PK)
        dd = dot(RD, RD)
        cc = f"{dot(oc_, oc_)} - {f(b['r'] ** 2)}"
        disc = g.P(f'gd{i}', f'{bq} * {bq} - {dd} * ({cc})', 0, PK)
        t = f'(-1 * {bq} - sqrt(max({disc}, 0))) / {dd}'
        hit = f'sign(max(0, {disc})) * sign(max(0, {t}))'
        tv = g.P(f'gt{i}', f'{hit} * {t} + (1 - {hit}) * 1000000000', 0, PK)
    else:
        col = CC[i]
        rel = vsub(RO, pc)
        ol = [g.P(f'go{i}{k}', dot(col[k], rel), 0, PK) for k in range(3)]
        dl = [g.P(f'gq{i}{k}', dot(col[k], RD), 0, PK) for k in range(3)]
        ts1, ts2 = [], []
        for k in range(3):
            hk = b['h'][k]
            ds = f'(max(abs({dl[k]}), 0.000000001) * (sign({dl[k]}) + 1 - abs(sign({dl[k]}))))'
            t1 = g.P(f'gs{i}{k}', f'({-hk} - {ol[k]}) / {ds}', 0, PK)
            t2 = g.P(f'ge{i}{k}', f'({hk} - {ol[k]}) / {ds}', 0, PK)
            ts1.append(f'min({t1}, {t2})'); ts2.append(f'max({t1}, {t2})')
        tn = g.P(f'gn{i}', f"max({', '.join(ts1)})", 0, PK)
        tf = g.P(f'gf{i}', f"min({', '.join(ts2)})", 0, PK)
        hit = f'sign(max(0, {tf} - {tn})) * sign(max(0, {tn}))'
        tv = g.P(f'gt{i}', f'{hit} * {tn} + (1 - {hit}) * 1000000000', 0, PK)
    tvals.append(tv)
tmin = g.P('gtm', f"min({', '.join(t for t in tvals if t != '1000000000')})", 0, PK)
anyhit = f'sign(max(0, {f(RANGE)} / {rdl} - {tmin}))'
g.P('gpick', f"{anyhit} * (" + ' + '.join(f'{i + 1} * sign(max(0, {tmin} + 0.000001 - {t}))'
                                          for i, t in enumerate(tvals) if i != PLAYER) + ')', 0, PK)
# Holding (hd): the held body's state, declared by the one block whose index matches (css-physics's hold blocks)
HOLDV = ['gpx', 'gpy', 'gpz', 'gvx', 'gvy', 'gvz', 'ghr']
first = True
for i, b in enumerate(BODIES):
    if i == PLAYER:
        continue
    c = cur[i]
    vals = [c['x'], c['y'], c['z'], c['vx'], c['vy'], c['vz'], f(b['R'] + HOLD)]
    for nm, v in zip(HOLDV, vals):
        (g.P if first else g.A)(nm, v, 0, ('GIr', i + 1))
    first = False
hv = {nm: V(nm) for nm in HOLDV}
pG = (hv['gpx'], hv['gpy'], hv['gpz'])
vG = (hv['gvx'], hv['gvy'], hv['gvz'])
HD = ('hd', 1)
target = g.P3('gtg', tuple(add(o, mul(hv['ghr'], dv)) for o, dv in zip(RO, RDN)), 0, HD)
for a, tg, gq, v in zip('xyz', target, pG, vG):
    g.P(f'ga{a}', f'clamp(-{TR_AMAX}, {TR_K} * {sub(tg, gq)} - {TR_C} * {v}, {TR_AMAX})', 0, HD)
# the beam: the held body projected onto the screen (the same transform as .cam)
rel_ = vsub(pG, RO)
x1 = f'({rel_[0]} * {cyw} + {rel_[2]} * {syw})'
z1 = f'(-1 * {rel_[0]} * {syw} + {rel_[2]} * {cyw})'
y2 = f'({rel_[1]} * {f(cp_)} - {z1} * {f(sp_)})'
z2 = g.P('gz2', f'({rel_[1]} * {f(sp_)} + {z1} * {f(cp_)})', 0, HD)
g.P('Ngsx', f'{x1} * {f(PERSP)} / max(1, -1 * {z2})', 0, HD)
g.P('Ngsy', f'{y2} * {f(PERSP)} / max(1, -1 * {z2})', 0, HD)

# ---- rift gun (L0): the ray against the room's planes --------------------------------------------------
# (ps: the first live pass of a press with weapon 1 or 2.) The ray meets the plane of each axis it points
# towards; the nearest of the three is the surface hit (1 floor, 2 ceiling, 3/4 the walls at x = -+WX, 5/6
# at z = -+WZ). The centre is clamped so the ellipse stays on its surface (a wall portal may sink PSINK
# into the floor).
PS = ('ps', 1)
dsafe = lambda d_: f'(max(abs({d_}), 0.000001) * (sign({d_}) + 1 - abs(sign({d_}))))'
ypl = g.P('pyp', f'{-CEIL} * (1 - sign(max(0, {RD[1]})))', 0, PS)
tX = g.P('ptx', f'(sign({RD[0]}) * {WX} - {RO[0]}) / {dsafe(RD[0])}', 0, PS)
tY = g.P('pty', f'({ypl} - {RO[1]}) / {dsafe(RD[1])}', 0, PS)
tZ = g.P('ptz', f'(sign({RD[2]}) * {WZ} - {RO[2]}) / {dsafe(RD[2])}', 0, PS)
tM = g.P('ptm', f'min({tX}, {tY}, {tZ})', 0, PS)
ux = g.P('pux', f'sign(max(0, {tM} + 0.000001 - {tX}))', 0, PS, syntax='<integer>')
uy = g.P('puy', f'(1 - {ux}) * sign(max(0, {tM} + 0.000001 - {tY}))', 0, PS, syntax='<integer>')
uz = f'(1 - {ux} - {uy})'
HIT = tuple(add(o, mul(tM, dv)) for o, dv in zip(RO, RD))
g.P('phs', f'{ux} * (3.5 + 0.5 * sign({RD[0]})) + {uy} * (1.5 - 0.5 * sign({RD[1]})) + {uz} * (5.5 + 0.5 * sign({RD[2]}))', 0, PS)
g.P('phx', f'{ux} * sign({RD[0]}) * {WX} + (1 - {ux}) * clamp({-WX + PW}, {HIT[0]}, {WX - PW})', 0, PS)
g.P('phy', f'{uy} * {ypl} + (1 - {uy}) * clamp({f(-CEIL + PH)}, {HIT[1]}, {f(-PH + PSINK)})', 0, PS)
g.P('phz', f'{uz} * sign({RD[2]}) * {WZ} + (1 - {uz}) * clamp(-1 * ({WZ} - {ux} * {f(PW)} - {uy} * {f(PH)}), {HIT[2]}, {WZ} - {ux} * {f(PW)} - {uy} * {f(PH)})', 0, PS)

# Gauss-Seidel schedule: batch 0 = every body's planes, then round-robin rounds in which each body
# meets at most one other. Each batch is its own element (level LB + batch); a pair's contact
# geometry is declared at its own batch level, next to its solve (one block instead of two).
LB = 2
_ring = list(range(N)) + ([None] if N % 2 else [])
SCHED = []
for _r in range(len(_ring) - 1):
    SCHED.append([(min(_ring[t], _ring[-1 - t]), max(_ring[t], _ring[-1 - t])) for t in range(len(_ring) // 2)
                  if _ring[t] is not None and _ring[-1 - t] is not None])
    _ring = [_ring[0]] + [_ring[-1]] + _ring[1:-1]
# (planes first: solved last, a stack's floor push never reaches the bodies above it in the same
# step and the stack settles into a state with phantom downward velocities that never sleeps)
PLANE_LEV = LB
PAIR_LEV = {pr: LB + 1 + r for r, rnd in enumerate(SCHED) for pr in rnd}

# ==== from css-physics/src/gen3d.py, unchanged: narrowphase, touch flags, the Gauss-Seidel solve ====
# ---- narrowphase (L1) ---------------------------------------------------------------
for gr in groups:
    gate = gr['flag']
    a, bb, pl = gr['a'], gr['b'], gr['plane']
    gid = gr['id']
    gr['cd'] = []

    def add_contact(cp, a_, b_, dd, n, pt, act=None, lev=L1, gt=None, prop=True):
        actv = g.P(cp + 'a', act or f'sign(max(0, {dd}))', lev, gt or gate, syntax='<integer>') if prop else act
        gr['cd'].append(dict(a=a_, bb=b_, dd=dd, n=n, pt=pt, act=actv, sg=cp + 'a'))

    ka = BODIES[a]['k']
    LP = PLANE_LEV if pl else PAIR_LEV[(a, bb)]
    if pl:
        if pl in WALLS:
            ax_ = WALLS[pl]
            sgw = g.P(f'{gid}sg', f"-1 * sign({B[a]['p'][ax_]})", LP, gate)
            nn = tuple(sgw if k == ax_ else '0' for k in range(3))
            d0e = f"abs({B[a]['p'][ax_]}) - {WX if pl == 'X' else WZ}"
        else:
            n, P0 = PLANES[pl]
            nn = num3(n)
            d0e = dot(nn, vsub(num3(P0), B[a]['p']))
        if ka == 'box' and PATCHW == 'soft':
            # one contact at a soft support patch: per box axis k, e_k = h_k (n . col_k) is half the
            # depth difference between the box's two faces across that axis. The deepest corner is
            # d0 + sum |e_k|; the patch centre sits -sign(e_k) h_k * w_k along each axis, with
            # w_k = |e_k| / (PATCHC + depth - |e_k|): the even-weighted centroid of the penetrating
            # corners of a box that rests (nearly) flat, the corner itself once it stands on it
            col = B[a]['col']
            hb = BODIES[a]['h']
            d0 = PE(f'{gid}d0', d0e, LP, gate)
            e = [g.P(f'{gid}e{k}', mul(f(hb[k]), dot(nn, col[k])), LP, gate) for k in range(3)]
            dm = g.P(f'{gid}dm', add(d0, *(f'abs({e[k]})' for k in range(3))), LP, gate)
            ok = [g.P(f'{gid}o{k}', f'-1 * sign({e[k]}) * {f(hb[k])} * min(1, abs({e[k]}) / max({PATCHC} + {dm} - abs({e[k]}), 0.000001))', LP, gate)
                  for k in range(3)]
            add_contact(f'{gid}c0', a, None, dm, nn, None, '1', prop=False)
            gr['cd'][-1]['roff'] = tuple(add(*(mul(ok[k], col[k][c]) for k in range(3))) for c in range(3))
        elif ka == 'box':
            # corner j = p + sum_k s_jk h_k col_k, so its depth is affine in the corner signs:
            # dd_j = d0 - sum_k s_jk e_k with e_k = h_k (n . col_k); no corner positions needed
            col = B[a]['col']
            d0 = PE(f'{gid}d0', d0e, LP, gate)
            e = [g.P(f'{gid}e{k}', mul(f(BODIES[a]['h'][k]), dot(nn, col[k])), LP, gate) for k in range(3)]
            for j, sg in enumerate(CORN):
                dd = add(d0, *(mul(f(-s_), e[k]) for k, s_ in enumerate(sg)))
                add_contact(f'{gid}c{j}', a, None, dd, nn, None, f'sign(max(0, {dd}))', prop=False)
                gr['cd'][-1]['cs'] = sg
        else:
            rr = BODIES[a]['r']
            dd = add(f(rr), f'({d0e})')
            roff = tuple(mul(nk, f(-rr)) for nk in nn)
            add_contact(f'{gid}c0', a, None, dd, nn, tuple(add(pa, o) for pa, o in zip(B[a]['p'], roff)),
                        '1', prop=False)
            gr['cd'][-1]['roff'] = roff
        continue
    kb = BODIES[bb]['k']
    if ka == 'sph' and kb == 'sph':
        ra, rb = BODIES[a]['r'], BODIES[bb]['r']
        dv = vsub(B[a]['p'], B[bb]['p'])
        tg = gate     # the broadphase flag is already the touch test
        dist = g.P(f'{gid}di', f"max(hypot({', '.join(dv)}), 0.000001)", LP, tg)
        n = g.P3(f'{gid}n', tuple(f'{t} / {dist}' for t in dv), LP, tg)
        dd = f'({f(ra + rb)} - {dist})'
        add_contact(f'{gid}c0', a, bb, dd, n, tuple(sub(pa, mul(nk, f(ra))) for pa, nk in zip(B[a]['p'], n)),
                    '1', prop=False)
        gr['cd'][-1]['roff'] = tuple(mul(nk, f(-ra)) for nk in n)
    elif ka != kb:
        si, bi = (a, bb) if ka == 'sph' else (bb, a)
        r_ = BODIES[si]['r']
        hb = BODIES[bi]['h']
        col = B[bi]['col']
        rel = vsub(B[si]['p'], B[bi]['p'])
        tg = f'tc{gid}'
        l = [g.P(f'{gid}l{k}', dot(col[k], rel), L1, gate) for k in range(3)]
        e = [g.P(f'{gid}e{k}', f'{l[k]} - clamp({-hb[k]}, {l[k]}, {hb[k]})', L1, gate) for k in range(3)]
        dist = g.P(f'{gid}di', f"hypot({', '.join(e)})", L1, gate)
        # touching iff the closest point is within r (a centre inside the box has dist 0)
        gr['touch'] = f'sign(max(0, {f(r_)} - {dist}))'
        o = g.P(f'{gid}o', f'sign({dist})', LP, tg)
        pen = [f'({hb[k]} - abs({l[k]}))' for k in range(3)]
        fx = g.P(f'{gid}fx', f'sign(max(0, min({pen[1]}, {pen[2]}) - {pen[0]}))', LP, tg)
        fy = g.P(f'{gid}fy', f'(1 - {fx}) * sign(max(0, {pen[2]} - {pen[1]}))', LP, tg)
        fz = f'(1 - {fx} - {fy})'
        fl_ = (fx, fy, fz)
        nl = [f'({o} * {e[k]} / max({dist}, 0.000001) + (1 - {o}) * {fl_[k]} * sign({l[k]}))' for k in range(3)]
        dd = g.P(f'{gid}d', f"{o} * ({r_} - {dist}) + (1 - {o}) * ({r_} + min({', '.join(pen)}))", LP, tg)
        n = g.P3(f'{gid}n', tuple(add(*(mul(nl[k], col[k][c]) for k in range(3))) for c in range(3)), LP, tg)
        add_contact(f'{gid}c0', si, bi, dd, n, tuple(sub(pa, mul(nk, f(r_))) for pa, nk in zip(B[si]['p'], n)),
                    '1', prop=False)
        gr['cd'][-1]['roff'] = tuple(mul(nk, f(-r_)) for nk in n)
    else:
        # box vs box: C[k][m] = axis k of a . axis m of bb
        cA, cB = B[a]['col'], B[bb]['col']
        C = [[g.P(f'{gid}C{k}{m}', dot(cA[k], cB[m]), L1, gate) for m in range(3)] for k in range(3)]
        refs = {}
        for Rb, Ib in ((a, bb), (bb, a)):
            rp = f'{gid}r{Rb}'
            Crow = (lambda k, m: C[k][m]) if Rb == a else (lambda k, m: C[m][k])   # axis k of R . axis m of I
            hR, hI = BODIES[Rb]['h'], BODIES[Ib]['h']
            colR = B[Rb]['col']
            rel = vsub(B[Ib]['p'], B[Rb]['p'])
            o_ = [g.P(f'{rp}o{k}', dot(colR[k], rel), L1, gate) for k in range(3)]
            ov = [f"({hR[k]} + {add(*(mul(f(hI[m]), f'abs({Crow(k, m)})') for m in range(3)))} - abs({o_[k]}))" for k in range(3)]
            ovv = [g.P(f'{rp}v{k}', ov[k], L1, gate) for k in range(3)]
            ovm = g.P(f'{rp}om', f"min({', '.join(ovv)})", L1, gate)
            # everything else about this reference face is only needed if it is the one in use
            ug = f'{gid}uA' if Rb == a else f'{gid}uB'
            fx = g.P(f'{rp}fx', f'sign(max(0, min({ovv[1]}, {ovv[2]}) - {ovv[0]}))', LP, ug)
            fy = g.P(f'{rp}fy', f'(1 - {fx}) * sign(max(0, {ovv[2]} - {ovv[1]}))', LP, ug)
            fz = g.P(f'{rp}fz', f'1 - {fx} - {fy}', LP, ug)
            fk = (fx, fy, fz)
            sgn = [f'sign({o_[k]})' for k in range(3)]
            nR = g.P3(f'{rp}n', tuple(add(*(mul(mul(fk[k], sgn[k]), colR[k][c]) for k in range(3))) for c in range(3)), LP, ug)
            # fx + fy + fz = 1, so write these as base + differences (constant for cubes)
            sel3 = lambda vals: add(f(vals[2]), mul(fx, f(vals[0] - vals[2])), mul(fy, f(vals[1] - vals[2])))
            hn = PE(f'{rp}hn', sel3([hR[k] for k in range(3)]), LP, ug)
            hl1 = PE(f'{rp}h1', sel3([hR[(k + 1) % 3] for k in range(3)]), LP, ug)
            hl2 = PE(f'{rp}h2', sel3([hR[(k + 2) % 3] for k in range(3)]), LP, ug)
            # incident corner local coordinates along (normal, lateral1, lateral2) are affine in the corner signs
            oa = g.P(f'{rp}oa', add(*(mul(mul(fk[k], sgn[k]), o_[k]) for k in range(3))), LP, ug)
            o1 = g.P(f'{rp}m1', add(*(mul(fk[k], o_[(k + 1) % 3]) for k in range(3))), LP, ug)
            o2 = g.P(f'{rp}m2', add(*(mul(fk[k], o_[(k + 2) % 3]) for k in range(3))), LP, ug)
            Am = [g.P(f'{rp}A{m}', add(*(mul(mul(fk[k], sgn[k]), Crow(k, m)) for k in range(3))) + f' * {hI[m]}', LP, ug) for m in range(3)]
            B1 = [g.P(f'{rp}P{m}', add(*(mul(fk[k], Crow((k + 1) % 3, m)) for k in range(3))) + f' * {hI[m]}', LP, ug) for m in range(3)]
            B2 = [g.P(f'{rp}Q{m}', add(*(mul(fk[k], Crow((k + 2) % 3, m)) for k in range(3))) + f' * {hI[m]}', LP, ug) for m in range(3)]
            ax1 = g.P3(f'{rp}e', tuple(add(*(mul(fk[k], colR[(k + 1) % 3][c]) for k in range(3))) for c in range(3)), LP, ug)
            ax2 = g.P3(f'{rp}g', tuple(add(*(mul(fk[k], colR[(k + 2) % 3][c]) for k in range(3))) for c in range(3)), LP, ug)
            refs[Rb] = dict(I=Ib, ovm=ovm, n=nR, hn=hn, hl1=hl1, hl2=hl2, oa=oa, o1=o1, o2=o2, A=Am, B1=B1, B2=B2, rp=rp,
                            ax1=ax1, ax2=ax2, R=Rb)
        # exactly one reference face per pair (ties go to `a`): with lateral clipping either face
        # yields the right patch, so testing both would only double the work
        gr['refsel'] = (refs[a], refs[bb])
        # face-axis SAT early out: separated along any face normal -> no corner tests at all
        ovl = g.P(f'{gid}ov', f"sign(max(0, min({refs[a]['ovm']}, {refs[bb]['ovm']})))", L1, gate, syntax='<integer>')
        useA = g.P(f'{gid}uA', f"{ovl} * (1 - sign(max(0, {refs[a]['ovm']} - {refs[bb]['ovm']})))", L1, gate, syntax='<integer>')
        g.P(f'{gid}uB', f'{ovl} - {useA}', L1, gate, syntax='<integer>')
        for Rb, ug in ((a, f'{gid}uA'), (bb, f'{gid}uB')):
            rf = refs[Rb]
            if PATCHB == 'soft':
                # (experimental: leaning box piles jitter and never sleep with it)
                # one contact at the incident box's soft support patch (as for the tray planes), its
                # centre clamped to the reference face: the deepest incident corner's depth is
                # hn - oa + sum |A_m|, and each incident axis m moves the patch -sign(A_m) w_m of the way
                cp = f"{rf['rp']}c0"
                absA = [f"abs({rf['A'][m]})" for m in range(3)]
                dm = g.P(cp + 'dm', f"{rf['hn']} - {rf['oa']} + {' + '.join(absA)}", LP, ug)
                wv = [g.P(cp + f'k{m}', f"-1 * sign({rf['A'][m]}) * min(1, {absA[m]} / max({PATCHC} + {dm} - {absA[m]}, 0.000001))", LP, ug)
                      for m in range(3)]
                lat1 = add(rf['o1'], *(mul(wv[m], rf['B1'][m]) for m in range(3)))
                lat2 = add(rf['o2'], *(mul(wv[m], rf['B2'][m]) for m in range(3)))
                l1c = g.P(cp + 'u', f"clamp(-1 * {rf['hl1']}, {lat1}, {rf['hl1']})", LP, ug)
                l2c = g.P(cp + 'w', f"clamp(-1 * {rf['hl2']}, {lat2}, {rf['hl2']})", LP, ug)
                add_contact(cp, rf['I'], Rb, dm, rf['n'], None, '1', LP, ug, prop=False)
                gr['cd'][-1].update(ref=rf, l1=l1c, l2=l2c, ug=ug)
                continue
            for j, sg in enumerate(CORN):
                cp = f"{rf['rp']}c{j}"
                lin = lambda base, coef: add(base, *(mul(f(s_), cf) for s_, cf in zip(sg, coef)))
                along = g.P(cp + 'al', lin(rf['oa'], rf['A']), LP, ug)
                lat1 = lin(rf['o1'], rf['B1'])
                lat2 = lin(rf['o2'], rf['B2'])
                dd = f"({rf['hn']} - {along})"
                # clip the corner laterally to the reference face: for crossed or overhanging boxes
                # the clipped points are the corners of the real overlap patch
                l1c = g.P(cp + 'u', f"clamp(-1 * {rf['hl1']}, {lat1}, {rf['hl1']})", LP, ug)
                l2c = g.P(cp + 'w', f"clamp(-1 * {rf['hl2']}, {lat2}, {rf['hl2']})", LP, ug)
                act = f"sign(max(0, min({dd}, {along} + {rf['hn']})))"
                add_contact(cp, rf['I'], Rb, dd, rf['n'], None, act, LP, ug)
                gr['cd'][-1].update(ref=rf, l1=l1c, l2=l2c, ug=ug)

# ---- touch flags (LC): the solve runs only for groups with an active contact -------------
# (a contact's q = act * max(0, depth - moved) needs act = 1, so this is exact, and most
# broadphase-near pairs are not actually touching)
for gr in groups:
    if gr['l0touch']:
        gr['tflag'] = gr['flag']
        continue
    gr['tflag'] = f'tc{gr["id"]}'
    if 'refsel' in gr:
        # box/box: no touch flag; the corner tests and the whole solve are declared in both
        # reference-face blocks (as alternatives), so a pair costs 3 blocks instead of 6
        gr['dup'] = (f"{gr['id']}uA", f"{gr['id']}uB")
    else:
        g.P(gr['tflag'], gr.get('touch') or 'sign(' + ' + '.join(cd['act'] for cd in gr['cd']) + ')', L1, gr['flag'], syntax='<integer>')
for i in range(N):
    g.P(f'tw{i}', 'sign(' + ' + '.join(V(gr['tflag']) for gr in groups if gr['plane'] and gr['a'] == i) + ')',
        L0, AW(i), syntax='<integer>')

# ---- solve (L2) ------------------------------------------------------------------------
pair_of = {(gr['a'], gr['b']): gr for gr in groups if not gr['plane']}
rounds = [[[pair_of[pr]] for pr in rnd] for rnd in SCHED]
batches = [[[gr for gr in groups if gr['plane'] and gr['a'] == i] for i in range(N)]] + rounds

# Each batch is its own element in the chain (levels LB, LB+1, ...). A body's running totals
# (position, rotation, and the position-only "pseudo" shares of both) are inherited '*' props K:
# a batch that touches the body computes the new totals J (named by batch parity) and the NEXT
# element aliases K = J. Reading the latest total is then one var() with no fallback chain, and
# the final state needs no sum over every group the body could have been in.
NBT = len(batches)
LFIN = LF = LB + NBT     # final state and writeback (the last batch is read directly, no aliases)
ACC = ('x', 'y', 'z', 'tx', 'ty', 'tz', 'ex', 'ey', 'ez', 'gx', 'gy', 'gz')
# a sphere's rotation never enters a contact, so it skips the pseudo share of rotation
ACCB = {i: ACC if BODIES[i]['k'] == 'box' and os.environ.get('PSEUDOROT', '1') == '1' else ACC[:9] for i in range(N)}
for i in range(N):
    for c in ACCB[i]:
        g.reg(f'K{i}{c}', syntax='*')
        g.reg(f'JP{i}{c}', syntax='*')
        for par in (0, 1):
            g.reg(f'J{par}{i}{c}')
has_acc = set()          # bodies that may already have K declared (statically)


def Kr(i, c):
    init = B[i]['p']['xyz'.index(c)] if c in ('x', 'y', 'z') else '0'
    if c not in ACCB[i]:
        return '0'
    return f'var(--K{i}{c}, {init})' if i in has_acc else init


def Kfin(i, c):
    """final total: the plane batch's (it is last, so it isn't aliased) or the pairs' latest"""
    return f'var(--JP{i}{c}, {Kr(i, c)})' if c in ACCB[i] else '0'


def moved(i):
    if i not in has_acc:
        return ('0', '0', '0')
    return tuple(sub(Kr(i, a), B[i]['p'][k]) for k, a in enumerate('xyz'))


def inv_inertia(i, vec, sname):
    """world-space I^-1 * vec for body i"""
    b = BODIES[i]
    if b['k'] == 'sph':
        return vscale(vec, f(b['ii'][0]))
    col = B[i]['col']
    dk = [g.P(f'{sname}{k}', dot(col[k], vec), L2, curgate) for k in range(3)]
    return tuple(add(*(mul(mul(f(b['ii'][k]), dk[k]), col[k][a]) for k in range(3))) for a in range(3))


def rot_iso(i, r, t):
    """approx t-direction rotational inverse mass at lever r: mean(I^-1) * |r x t|^2, t unit"""
    b = BODIES[i]
    im = sum(b['ii']) / 3
    return f"{f(im)} * ({dot(r, r)} - pow({dot(r, t)}, 2))"


def rot_w(i, cvec):
    """c . I^-1 c for a world vector c"""
    b = BODIES[i]
    if b['k'] == 'sph':
        return mul(f(b['ii'][0]), dot(cvec, cvec))
    col = B[i]['col']
    return add(*(mul(f(b['ii'][k]), f'pow({dot(col[k], cvec)}, 2)') for k in range(3)))


for bi, batch in enumerate(batches):
    L2 = LB + bi
    par = bi % 2
    newacc = []
    for unit in batch:
        contrib = {}
        for gr in unit:
            A_, Bo = gr['a'], gr['b']
            curgate = gate = gr['tflag']
            gp_ = f'b{bi}{gr["id"]}'
            qs = []
            # displacement of each body from earlier batches, read once per group (each read of
            # a version is a var() fallback chain, and every token is re-parsed every pass)
            mA_, mB_ = moved(A_), (moved(Bo) if Bo is not None else ('0', '0', '0'))
            one = len(gr['cd']) == 1     # a single contact reads the displacement once: inline
            # (box/box reads them once per reference block: inline too)
            inl = one or 'ref' in gr['cd'][0]
            dA = P3E(gp_ + 'mA', mA_, L2, gate) if not (inl or all(map(is0, mA_))) else mA_
            dB = P3E(gp_ + 'mB', mB_, L2, gate) if not (inl or all(map(is0, mB_))) else mB_
            dAB = tuple(sub(x, y) for x, y in zip(dA, dB))
            isref = 'ref' in gr['cd'][0]
            rAB = None
            if isref:
                # box/box: everything that depends on the chosen reference face is declared in that
                # face's own block (uA / uB) as alternatives of the same names; the touch block
                # then reads Q, H, D, n, ra, rb without caring which face it was
                first = True
                for Rb in (A_, Bo):
                    mine = [(ci, cd) for ci, cd in enumerate(gr['cd']) if cd['ref']['R'] == Rb]
                    rf, ug = mine[0][1]['ref'], mine[0][1]['ug']
                    sgn = 1 if mine[0][1]['a'] == A_ else -1
                    e = dot(dAB, rf['n'])
                    mv = '0' if is0(e) else g.P(f'{gp_}M{Rb}', e if sgn > 0 else f'-1 * ({e})', L2, ug)
                    ql = []
                    for ci, cd in mine:
                        qe = f"max(0, {cd['dd']})" if is0(mv) else f"max(0, {cd['dd']} - {mv})"
                        ql.append((g.P(f'{gp_}q{ci}', f"{cd['act']} * {qe}", L2, ug), cd))
                    D_ = (g.P if first else g.A)
                    kw = {} if not first else {}
                    Qr = D_(gp_ + 'Q', ' + '.join(q for q, _ in ql), L2, ug)
                    Qv = V(gp_ + 'Q')
                    iqr = f'(1 / max({Qv}, 0.000000001))'
                    D_(gp_ + 'H', f'sign({Qv})', L2, ug)
                    D_(gp_ + 'D', '(' + ' + '.join(f'{q} * {q}' for q, _ in ql) + f') * {iqr}', L2, ug)
                    S1 = g.P(f'{gp_}U{Rb}', ' + '.join(f"{q} * {cd['l1']}" for q, cd in ql), L2, ug)
                    S2 = g.P(f'{gp_}W{Rb}', ' + '.join(f"{q} * {cd['l2']}" for q, cd in ql), L2, ug)
                    # patch point relative to the reference body's centre
                    rr = tuple(f"{mul(rf['hn'], rf['n'][c])} + ({S1} * {rf['ax1'][c]} + {S2} * {rf['ax2'][c]}) * {iqr}" for c in range(3))
                    oth = Bo if Rb == A_ else A_
                    ro = tuple(f"{B[Rb]['p'][c]} + {V(gp_ + ('ra' if Rb == A_ else 'rb') + 'xyz'[c])} - {B[oth]['p'][c]}" for c in range(3))
                    ra_e, rb_e = (rr, ro) if Rb == A_ else (ro, rr)
                    for c in range(3):
                        D_(gp_ + 'ra' + 'xyz'[c], ra_e[c], L2, ug)
                        D_(gp_ + 'rb' + 'xyz'[c], rb_e[c], L2, ug)
                        D_(gp_ + 'n' + 'xyz'[c], f"-1 * {rf['n'][c]}" if Rb == A_ else rf['n'][c], L2, ug)
                    first = False
                Q, has, dbar = V(gp_ + 'Q'), V(gp_ + 'H'), V(gp_ + 'D')
                n = tuple(V(gp_ + 'n' + c) for c in 'xyz')
                rAB = (tuple(V(gp_ + 'ra' + c) for c in 'xyz'), tuple(V(gp_ + 'rb' + c) for c in 'xyz'))
                roff = pb = None
            else:
                mvcache = {}
                for ci, cd in enumerate(gr['cd']):
                    n, a_ = cd['n'], cd['a']
                    sgn = 1 if a_ == A_ else -1
                    key = (n, sgn)
                    if key not in mvcache:      # contacts sharing a normal (a box face) share this
                        e = dot(dAB, n)
                        if sgn < 0:
                            e = f'(-1 * {e})'
                        mvcache[key] = e
                    mv = mvcache[key]
                    if is0(mv):     # nothing moved yet (first batch): act * max(0, dd) = max(0, dd)
                        qe = f"max(0, {cd['dd']})"
                    elif cd['act'] == '1':
                        qe = f"max(0, {cd['dd']} - {mv})"
                    else:
                        qe = f"{cd['act']} * max(0, {cd['dd']} - {mv})"
                    qv = PE(f'{gp_}q{ci}', qe, L2, gate)
                    qs.append((qv, cd, '' if a_ == A_ else '-1 * '))
                single = len(qs) == 1
                Q = qs[0][0] if single else PE(gp_ + 'Q', ' + '.join(q for q, _, _ in qs), L2, gate)
                iq = f'(1 / max({Q}, 0.000000001))'
                has = PE(gp_ + 'H', f'sign({Q})', L2, gate)
                dbar = Q if single else PE(gp_ + 'D', '(' + ' + '.join(f'{q} * {q}' for q, _, _ in qs) + f') * {iq}', L2, gate)
                roff = qs[0][1].get('roff') if single else None
                if roff is not None:
                    pb = None     # the lever arms follow from the contact's offset from its own body
                elif 'cs' in qs[0][1]:
                    # box on a plane: patch point = p + sum_k h_k col_k (sum_j q_j s_jk) / Q, so the
                    # lever arm is the second term alone
                    if PATCHW == 'depth':
                        Sk = [PE(f'{gp_}S{k}', ' + '.join(mul(f(cd['cs'][k]), q) for q, cd, _ in qs), L2, gate) for k in range(3)]
                        iqw = iq
                    else:
                        # weight the penetrating corners more evenly than by depth: depth weighting
                        # puts the push next to the deepest corner, which over-levels a slightly
                        # tilted box and leaves it rocking every other step
                        wq = [PE(f'{gp_}k{j}', f'sign({q}) * ({PATCHC} + {q})', L2, gate) for j, (q, cd, _) in enumerate(qs)]
                        Sk = [PE(f'{gp_}S{k}', ' + '.join(mul(f(cd['cs'][k]), w_) for w_, (q, cd, _) in zip(wq, qs)), L2, gate) for k in range(3)]
                        iqw = f"(1 / max({PE(gp_ + 'K', ' + '.join(wq), L2, gate)}, 0.000000001))"
                    hb = BODIES[A_]['h']
                    roff = tuple(f"({add(*(mul(mul(f(hb[k]), Sk[k]), B[A_]['col'][k][c]) for k in range(3)))}) * {iqw}" for c in range(3))
                    pb = None
                else:
                    pb = P3E(gp_ + 'p', tuple('(' + ' + '.join(f'{q} * {cd["pt"][c]}' for q, cd, _ in qs) + f') * {iq}'
                                               for c in range(3)), L2, gate)
                if len(qs) == 1 or len({(cd['n'], sg_) for _, cd, sg_ in qs}) == 1:
                    # one contact, or all contacts share one normal (a plane): no averaging needed
                    n = qs[0][1]['n']
                    if qs[0][2]:
                        n = tuple(f'(-1 * {c})' for c in n)
                else:
                    nb_ = tuple('(' + ' + '.join(f"{s}{q} * {cd['n'][c]}" for q, cd, s in qs) + ')' for c in range(3))
                    nl = PE(gp_ + 'nl', f"max(hypot({', '.join(nb_)}), 0.000000001)", L2, gate)
                    n = P3E(gp_ + 'n', tuple(f'{c} / {nl}' for c in nb_), L2, gate)
            Aa = BODIES[A_]
            if rAB is not None:
                rA, rB_e = rAB
            elif roff is not None:
                own = qs[0][1]['a']
                other = Bo if own == A_ else A_
                if own == A_:
                    rA = P3E(gp_ + 'ra', roff, L2, gate)
                    rB_e = vsub(tuple(add(x, y) for x, y in zip(B[A_]['p'], roff)), B[Bo]['p']) if Bo is not None else None
                else:
                    rB_e = roff
                    rA = P3E(gp_ + 'ra', vsub(tuple(add(x, y) for x, y in zip(B[Bo]['p'], roff)), B[A_]['p']), L2, gate)
            else:
                rA = P3E(gp_ + 'ra', vsub(pb, B[A_]['p']), L2, gate)
                rB_e = vsub(pb, B[Bo]['p']) if Bo is not None else None
            # a sphere's lever arm to its own surface point along n is parallel to n: no normal
            # torque, and its tangential rotational mass is the constant ii * r^2
            sphA = roff is not None and Aa['k'] == 'sph'
            sphB = roff is not None and Bo is not None and BODIES[Bo]['k'] == 'sph'
            cAn = ('0', '0', '0') if sphA else P3E(gp_ + 'ca', cross(rA, n), L2, gate)
            vA = tuple(add(v, c) for v, c in zip(B[A_]['v'], cross(B[A_]['o'], rA)))
            wA = add(f(Aa['im']), rot_w(A_, cAn))
            if Bo is not None:
                Bb = BODIES[Bo]
                rB = rB_e if rAB is not None else P3E(gp_ + 'rb', rB_e, L2, gate)
                cBn = ('0', '0', '0') if sphB else P3E(gp_ + 'cb', cross(rB, n), L2, gate)
                vB = tuple(add(v, c) for v, c in zip(B[Bo]['v'], cross(B[Bo]['o'], rB)))
                vrel = P3E(gp_ + 'vr', vsub(vA, vB), L2, gate)
                up = f"(-1 * {dot(n, ('0', 'var(--gy)', '0'))} / max(abs(var(--gy)), 1))"
                # a sleeping partner is frozen this pass, so it acts as immovable (inverse mass 0)
                sA = PE(gp_ + 'sa', f'(1 - {f(1 - SHOCK)} * max(0, -1 * {up})) * var(--aw{A_})', L2, gate)
                sB = PE(gp_ + 'sb', f'(1 - {f(1 - SHOCK)} * max(0, {up})) * var(--aw{Bo})', L2, gate)
                wn = f"({wA}) * {sA} + ({add(f(Bb['im']), rot_w(Bo, cBn))}) * {sB}"
            else:
                vrel = P3E(gp_ + 'vr', vA, L2, gate)
                sA = sB = None
                wn = wA
            wnv = PE(gp_ + 'wn', wn, L2, gate)
            vn = PE(gp_ + 'vn', dot(vrel, n), L2, gate)
            vt = P3E(gp_ + 'vt', tuple(sub(vrel[c], mul(vn, n[c])) for c in range(3)), L2, gate)
            vtl = PE(gp_ + 'tl', f"max(hypot({', '.join(vt)}), 0.000001)", L2, gate)
            # split impulse: lvel cancels this step's approach whenever there is any overlap and
            # carries velocity; the rest pushes out older overlap (beyond the slop, capped) and is
            # removed again from the rederived velocity, so depenetration never launches bodies
            appr = f'max(0, -1 * {vn}) * {h}'
            lvel = PE(gp_ + 'lv', f'max(0, min({dbar}, {appr})) / {wnv}', L2, gate)
            lam = PE(gp_ + 'l', f'max({lvel}, max(0, min({dbar} - {SLOP}, {appr} + {MAXCORR})) / {wnv})', L2, gate)
            lex = PE(gp_ + 'le', f'{lam} - {lvel}', L2, gate)
            bounce = f'{has} * sign(max(0, -1 * {vn} - {BOUNCE_THR}))'
            pn = PE(gp_ + 'pn', f'{lam} + {bounce} * {f(E)} * -1 * {vn} / {wnv} * {h}', L2, gate)
            # friction: effective inverse mass along the sliding direction t (not the normal's:
            # at a box's bottom patch the lever arm is perpendicular to t, ~2.5x more compliant)
            iso_s = lambda b_: f(b_['im'] + b_['ii'][0] * b_['r'] ** 2)
            if not (sphA and (Bo is None or sphB)):
                tt = P3E(gp_ + 'td', tuple(f'{c} / {vtl}' for c in vt), L2, gate)
            wt = iso_s(Aa) if sphA else add(f(Aa['im']), rot_iso(A_, rA, tt))
            if Bo is not None:
                wt = f"({wt}) * {sA} + ({iso_s(Bb) if sphB else add(f(Bb['im']), rot_iso(Bo, rB, tt))}) * {sB}"
            wtv = PE(gp_ + 'wt', wt, L2, gate)
            lt = PE(gp_ + 'lt', f'{has} * min({MU} * {pn}, {vtl} * {h} / {wtv}) / {vtl}', L2, gate)
            Pv = P3E(gp_ + 'P', tuple(sub(mul(pn, n[c]), mul(lt, vt[c])) for c in range(3)), L2, gate)
            # torsional friction: one reduced contact point can't resist spin about the normal,
            # so cancel relative spin about n directly, limited by mu * normal impulse * patch radius
            rp_ = min(min(BODIES[x_]['h']) if BODIES[x_]['k'] == 'box' else 2.0 for x_ in (A_, Bo) if x_ is not None) * 0.6
            spin = dot(vsub(B[A_]['o'], B[Bo]['o']) if Bo is not None else B[A_]['o'], n)
            iimA = f(sum(Aa['ii']) / 3)
            wtor = iimA if Bo is None else f"{iimA} * {sA} + {f(sum(BODIES[Bo]['ii']) / 3)} * {sB}"
            lto = PE(gp_ + 'to', f'clamp(-1 * {MU} * {pn} * {f(rp_)}, -1 * ({spin}) * {h} / max({wtor}, 0.000000001), {MU} * {pn} * {f(rp_)})', L2, gate)
            # rolling resistance (a sphere in the contact): cancel relative angular velocity
            # perpendicular to n, limited by ROLL * radius * normal impulse, so balls come to rest
            rl = tuple('0' for _ in range(3))
            # boxes get a smaller arm: it stands in for the support polygon damping the rocking a
            # one-point patch otherwise keeps up (period-2 tilt flips that never let it sleep)
            sph_r = [BODIES[x_]['r'] * ROLL if BODIES[x_]['k'] == 'sph' else min(BODIES[x_]['h']) * ROLLB
                     for x_ in (A_, Bo) if x_ is not None and (BODIES[x_]['k'] == 'sph' or ROLLB > 0)]
            if sph_r and min(sph_r) > 0:
                wrel = vsub(B[A_]['o'], B[Bo]['o']) if Bo is not None else B[A_]['o']
                wrt = P3E(gp_ + 'rw', tuple(sub(wrel[k], mul(f'({spin})', n[k])) for k in range(3)), L2, gate)
                wrl = PE(gp_ + 'rl', f"max(hypot({', '.join(wrt)}), 0.000001)", L2, gate)
                # cancel at most half the relative spin per contact: every contact reads the same
                # predicted spin, so a ball touching two things would otherwise flip it each step
                lr = PE(gp_ + 'rr', f"min({f(min(sph_r))} * {pn}, {wrl} * {f(0.5 * STEP)} / max({wtor}, 0.000000001)) / {wrl}", L2, gate)
                rl = tuple(f'(-1 * {lr} * {c})' for c in wrt)
            tAe = tuple(add(c, mul(lto, n[k]), rl[k]) for k, c in enumerate(cross(rA, Pv)))
            # spheres use the torque once (isotropic inertia), boxes three times
            tA = tAe if Aa['k'] == 'sph' else P3E(gp_ + 'ta', tAe, L2, gate)
            dthA = inv_inertia(A_, tA, gp_ + 'ia')
            mA = (lambda e: f'{e} * {sA}') if sA else (lambda e: e)
            # the position change is used twice (version, pseudo part): cheaper inline than as props
            dx = tuple('(' + mA(f"{Pv[c]} * {f(Aa['im'])}") + ')' for c in range(3))
            dt = P3E(gp_ + 'qa', tuple(mA(e) for e in dthA), L2, gate)
            # split impulse, cheaply: the position-only share of this group's correction is the
            # fraction lex / pn of what it applied (exact for the normal part); the same share of
            # the rotation must not become spin either (a resting box would rock and never sleep)
            fr = PE(gp_ + 'fr', f'{lex} / max({pn}, 0.000000001)', L2, gate)
            contrib.setdefault(A_, []).append((dx, dt, fr))
            if Bo is not None:
                tBe = tuple(add(c, mul(lto, n[k]), rl[k]) for k, c in enumerate(cross(rB, Pv)))
                tB = tBe if Bb['k'] == 'sph' else P3E(gp_ + 'tb', tBe, L2, gate)
                dthB = inv_inertia(Bo, tB, gp_ + 'ib')
                dxb = tuple(f"(-1 * {Pv[c]} * {f(Bb['im'])} * {sB})" for c in range(3))
                dtb = P3E(gp_ + 'qb', tuple(f'-1 * {e} * {sB}' for e in dthB), L2, gate)
                contrib.setdefault(Bo, []).append((dxb, dtb, fr))
        last = bi == NBT - 1
        for body, cl in contrib.items():
            vgate = unit[0]['tflag'] if len(unit) == 1 else f'tw{body}'
            # the last batch's totals are '*' (left as text for the final to evaluate) and are read
            # there directly, with a fallback to K: no alias, no separate evaluation
            JN = (lambda c: f'JP{body}{c}') if last else (lambda c: f'J{par}{body}{c}')
            vals = {}
            for k, a in enumerate('xyz'):
                vals[a] = add(Kr(body, a), *(t[0][k] for t in cl))
                vals['t' + a] = add(Kr(body, 't' + a), *(t[1][k] for t in cl))
                vals['e' + a] = add(Kr(body, 'e' + a), *(mul(t[2], t[0][k]) for t in cl))
                vals['g' + a] = add(Kr(body, 'g' + a), *(mul(t[2], t[1][k]) for t in cl))
            for c in ACCB[body]:
                g.A(JN(c), vals[c], L2, vgate)
            if not last:
                # box/box has no single touch flag (its solve is duplicated into the two reference-face
                # blocks); its face-overlap flag covers both
                agate = f"{unit[0]['id']}ov" if 'dup' in unit[0] else vgate
                for c in ACCB[body]:
                    g.A(f'K{body}{c}', f'var(--J{par}{body}{c})', L2 + 1, agate)
            newacc.append(body)
    has_acc.update(newacc)

# box/box solve blocks: duplicate into the two reference-face blocks
_dup = {gr['tflag']: gr['dup'] for gr in groups if 'dup' in gr}
_nd = []
for lev, gate, name, expr in g.decl:
    if isinstance(gate, str) and gate in _dup:
        for ug in _dup[gate]:
            _nd.append((lev, ug, name, expr))
    else:
        _nd.append((lev, gate, name, expr))
g.decl = _nd

# final state per body
L2 = LFIN
new = {}
for i, b in enumerate(BODIES):
    d = B[i]
    # the totals are read many times below: evaluate them once
    pos = [g.P(f's{i}{a}', Kfin(i, a), L2, AW(i)) for a in 'xyz']
    if d['q'] is not None:
        th = [g.P(f'th{i}{a}', Kfin(i, 't' + a), L2, AW(i)) for a in 'xyz']
    else:   # sphere: this step's whole rotation (it has no predicted orientation)
        th = [g.P(f'th{i}{a}', f"{f(STEP)} * {o} + {Kfin(i, 't' + a)}", L2, AW(i)) for a, o in zip('xyz', d['o'])]
    # still this step? displacement and rotation below thresholds (velocity is no good: resting
    # boxes carry a bounded phantom velocity from the split impulse)
    # still if this step's motion is tiny, or if it just undoes the previous step's (a resting box
    # can rock back and forth by a hair every other step, which is not motion worth simulating)
    dsx = [sub(pos[k], d['X'][k]) for k in range(3)]
    rot1 = [f'{o} * {h} + {t}' for o, t in zip(d['o'], th)] if d['q'] is not None else th
    vstore = [cur[i]['v' + a] for a in 'xyz']
    lin = f"min(hypot({', '.join(dsx)}), hypot({', '.join(f'{x} + {v} * {h}' for x, v in zip(dsx, vstore))}))"
    ang = f"min(hypot({', '.join(rot1)}), hypot({', '.join(f'{r} + {o} * {h}' for r, o in zip(rot1, d['o']))}))"
    g.P(f'mv{i}', f"sign(max(0, {lin} - {SLEEP_DX}, {ang} - {SLEEP_DA})) + 1 - min(1, abs(var(--GIr) - {i + 1}))", L2, AW(i), syntax='<integer>')
    if d['q'] is not None:
        w_, x_, y_, z_ = d['q']
        tx, ty, tz = th
    else:
        w_, x_, y_, z_ = (cur[i][k] for k in ('qw', 'qx', 'qy', 'qz'))
        tx, ty, tz = th
    qn = (f'{w_} - 0.5 * ({tx} * {x_} + {ty} * {y_} + {tz} * {z_})',
          f'{x_} + 0.5 * ({w_} * {tx} + {ty} * {z_} - {tz} * {y_})',
          f'{y_} + 0.5 * ({w_} * {ty} + {tz} * {x_} - {tx} * {z_})',
          f'{z_} + 0.5 * ({w_} * {tz} + {tx} * {y_} - {ty} * {x_})')
    qr = [g.P(f'sq{i}{k}', e, L2, AW(i)) for k, e in zip('wxyz', qn)]
    ql = g.P(f'sl{i}', f'max(hypot({", ".join(qr)}), 0.000001)', L2, AW(i))
    # canonical sign (qw >= 0) so qw can be rederived from the other three
    cs_ = f"(1 - 2 * sign(max(0, -1 * {qr[0]})))"
    for k, e in zip('wxyz', qr):
        new[(i, 'q' + k)] = f'{cs_} * {e} / {ql}'
    for k, a in enumerate('xyz'):
        new[(i, a)] = pos[k]
        pe = Kfin(i, 'e' + a)
        new[(i, 'v' + a)] = f'({pos[k]} - {d["X"][k]} - {pe}) / {h}'
        pt_ = Kfin(i, 'g' + a)
        new[(i, 'w' + a)] = f'{d["o"][k]} + ({Kfin(i, "t" + a)} - {pt_}) / {h}'


# ---- next state (LF) and the portals (LP) -------------------------------------------------------------------
# The player's velocity is the solver's like any body's; its spin is dropped (it never rolls). The final velocities,
# spin and orientation are props here: the teleport on LP maps them.
for i, b in enumerate(BODIES):
    for k, a in enumerate('xyz'):
        new[(i, 'v' + a)] = g.P(f'fv{i}{a}', new[(i, 'v' + a)], LF, AW(i))
        new[(i, 'w' + a)] = '0' if i == PLAYER else g.P(f'fw{i}{a}', new[(i, 'w' + a)], LF, AW(i))
    for k in 'wxyz':
        new[(i, 'q' + k)] = g.P(f'fq{i}{k}', new[(i, 'q' + k)], LF, AW(i))

for i in range(N):
    for fl in FIELDS:
        if fl == 'qw':
            continue
        # awake & live: the new state; otherwise undeclared ('*'), so the register keeps its value; reset: the scene's
        ne = new[(i, fl)]
        if fl[0] in 'vw':
            ne = f'var(--zs{i}) * ({ne})'
        g.P(f'N{fl}{i}', ne, LF, AW(i), syntax='*')
        g.A(f'N{fl}{i}', f'var(--i{fl}{i})', LF, ('rst', 1))
    g.P(f'zs{i}', f'1 - sign(max(0, var(--NSC{i}) - {SLEEP_K + 0.5}))', LF, AW(i))
    sc = V(f'SC{i}')
    cnt = f'min({SLEEP_K}, {sc} + 1)'
    ready = f'sign(max(0, {sc} - {SLEEP_K - 0.5}))'
    g.P(f'NSC{i}', f'(1 - var(--rst)) * (1 - min(1, var(--mv{i}))) * ({cnt} + {ready} * (1 - var(--bk{i})))', LF, AW(i), syntax='*')
    g.A(f'NSC{i}', f'(1 - min(1, var(--pk{i}) + 1 - min(1, abs(var(--GIr) - {i + 1})))) * {sc}', LF, AS(i))
    g.A(f'NSC{i}', '0', LF, ('ps', 1))      # a rift shot wakes everything: what rests where a portal opens falls in
    g.A(f'NSC{i}', f'var(--isc{i}, 0)', LF, ('rst', 1))


def qmul(a, b):
    a1, b1, c1, d1 = a
    a2, b2, c2, d2 = b
    return (sub(sub(sub(mul(a1, a2), mul(b1, b2)), mul(c1, c2)), mul(d1, d2)),
            sub(add(mul(a1, b2), mul(b1, a2), mul(c1, d2)), mul(d1, c2)),
            add(sub(mul(a1, c2), mul(b1, d2)), mul(c1, a2), mul(d1, b2)),
            add(sub(add(mul(a1, d2), mul(b1, c2)), mul(c1, b2)), mul(d1, a2)))


# Crossing: body i's centre is behind portal P's plane (by less than PDEEP) and inside its ellipse, both portals
# are placed and it isn't held. It goes to the other portal Q by the rotation that maps P's frame (t, b, n) onto
# (-t, b, -n) of Q's: through the wall at P, out of the wall at Q, the same way up.
LP = LF + 1
fr = lambda P, v: tuple(V(f'{P}{v}{c}') for c in 'xyz')
cen = lambda P: (V(f'P{P}x'), V(f'P{P}y'), V(f'P{P}z'))
# the rotation's quaternion: q_Q * (0, 0, 1, 0) * conj(q_P), from each surface frame's quaternion (on #LS)
for P, Q in (('A', 'B'), ('B', 'A')):
    qp = tuple(V(f'q{P}{k}') for k in 'wxyz')
    qq = tuple(V(f'q{Q}{k}') for k in 'wxyz')
    flipc = (qp[2], f'(-1 * {qp[3]})', qp[0], qp[1])      # (0, 0, 1, 0) * conj(q_P)
    for k, e in zip('wxyz', qmul(qq, flipc)):
        g.P(f'qr{P}{k}', e, LF, ('pp', 1))
for i, b in enumerate(BODIES):
    pos = tuple(V(f's{i}{a}') for a in 'xyz')
    for P, Q in (('A', 'B'), ('B', 'A')):
        rel = vsub(pos, cen(P))
        ca, cb, cc = (g.P(f'r{P}{v}{i}', dot(rel, fr(P, v)), LF, AW(i)) for v in 'tbn')
        g.P(f'tp{P}{i}', f"(1 - var(--rst)) * var(--pp) * (1 - {held(i)}) * sign(max(0, -1 * {cc})) * sign(max(0, {cc} + {f(PDEEP)})) * {inside(ca, cb)}",
            LF, AW(i), syntax='<integer>')
        gate = (f'tp{P}{i}', 1)
        tQ, bQ, nQ, cQ = fr(Q, 't'), fr(Q, 'b'), fr(Q, 'n'), cen(Q)
        mapv = lambda va, vb, vc: tuple(add(f'(-1 * {va}) * {tQ[k]}', mul(vb, bQ[k]), f'(-1 * {vc}) * {nQ[k]}') for k in range(3))
        for k, a in enumerate('xyz'):
            g.A(f'N{a}{i}', add(cQ[k], mapv(ca, cb, cc)[k]), LP, gate)
        for kind in 'vw':
            if kind == 'w' and i == PLAYER:
                continue
            vec = tuple(V(f'f{kind}{i}{a}') for a in 'xyz')
            va, vb, vc = (f'({dot(vec, fr(P, v))})' for v in 'tbn')
            for k, a in enumerate('xyz'):
                g.A(f'N{kind}{a}{i}', mapv(va, vb, vc)[k], LP, gate)
        qq = tuple(V(f'fq{i}{k}') for k in 'wxyz')
        qn_ = qmul(tuple(V(f'qr{P}{k}') for k in 'wxyz'), qq)
        cs_ = f"(1 - 2 * sign(max(0, -1 * {qn_[0]})))"   # canonical sign: qw >= 0
        for k, e in zip('xyz', qn_[1:]):
            g.A(f'Nq{k}{i}', f'{cs_} * {e}', LP, gate)
# the globals
g.P('NGI', f"(1 - var(--rst)) * var(--GIr) * (1 - var(--ln)) * {eqi('var(--WPr)', 0)}", LF)
g.A('NGI', '(1 - var(--rst)) * var(--gpick)', LF, ('pk', 1))
g.P('NWP', 'sign(var(--wsel)) * (var(--wsel) - 1) + (1 - sign(var(--wsel))) * var(--WPr)', LF)
# the yaw is YT (the arrow keys' turn, #LT) + YP (the turns the portals gave the player, here)
g.P('NYP', '(1 - var(--rst)) * var(--YP)', LF)
# the player's turn through a portal: wall to wall, the yaw turns as the velocity did; out of a wall portal after a
# floor or ceiling one, it faces out of the wall; into the floor or ceiling, unchanged
for P, Q in (('A', 'B'), ('B', 'A')):
    wP, wQ = f'sign(max(0, var(--s{P}) - 2))', f'sign(max(0, var(--s{Q}) - 2))'
    g.A('NYP', f'mod({wQ} * ({wP} * (var(--YP) + var(--yN{Q}) - var(--yM{P})) + (1 - {wP}) * (var(--yN{Q}) - var(--YT))) + (1 - {wQ}) * var(--YP) + 6.283185, 6.283185)',
        LP, (f'tp{P}{PLAYER}', 1))
for P in 'AB':
    for c in 'sxyz':
        g.P(f'NP{P}{c}', f'var(--P{P}{c})', LF)
        g.A(f'NP{P}{c}', f'var(--ph{c})', LF, (f'ps{P.lower()}', 1))
        g.A(f'NP{P}{c}', f'var(--iP{P}{c})', LF, ('rst', 1))
NLEV = g.levels
LFIN = NLEV - 1
assert LFIN == LP, (LFIN, LP)

# (the first NLT are written and read on #LT: the clock and the latches)
REGS = [('TP', 'NTP', 0, 100), ('DB', 'NDB', 0, 0.1)]
for a, la in LATCH.items():
    REGS += [(f'K{a}', f'NK{a}', 0, la['per']), (f'S{a}', f'NS{a}', -2, 2), (f'L{a}', f'NL{a}', 0, 100), (f'R{a}', f'NR{a}', 0, 100)]
NLA = len(REGS)     # (animated on #LT; the rest on #LS)
REGS += [('AP', 'NAP', 0, 2), ('YT', 'NYT', -1, 7.5)]
NLT = len(REGS)
REGS += [('GI', 'NGI', 0, N + 1), ('WP', 'NWP', 0, 4), ('YP', 'NYP', -1, 7.5)]
for P in 'AB':
    REGS += [(f'P{P}s', f'NP{P}s', 0, 8), (f'P{P}x', f'NP{P}x', -800, 800), (f'P{P}y', f'NP{P}y', -800, 200), (f'P{P}z', f'NP{P}z', -800, 800)]
for i in range(N):
    REGS.append((f'SC{i}', f'NSC{i}', 0, SLEEP_K + 4))
for i in range(N):
    for fl in FIELDS:
        if fl == 'qw':      # derived: qw = sqrt(1 - |v|^2), quaternions kept with qw >= 0
            continue
        lo, hi = RANGES[fl]
        REGS.append((f'{fl.upper()}{i}', f'N{fl}{i}', lo, hi))

# ==== from css-physics/src/gen3d.py, unchanged: inliner, minimal inheritance, shared names ====
# ---- inliner: substitute cheap or single-use properties into their consumers -----------
# measured in Chrome: a registered property costs ~2.3us, each var() reference ~0.7us.
# A property with r references used k times is worth inlining when k*r*0.7 < 2.3 + 0.7*(r + k).
INL_R, INL_K, INL_LEN = int(os.environ.get('INL_R', 1)), int(os.environ.get('INL_K', 1)), int(os.environ.get('INL_LEN', 200))


def inline_pass():
    keep = set()
    for lev, gate, name, expr in g.decl:
        if gate:
            keep.add(gate[0] if isinstance(gate, tuple) else gate)
    for name, (syn, inh, init) in g.props.items():
        if syn != '<number>' or name.startswith('N') or name in ('G',):
            keep.add(name)
    pat = re.compile(r'var\(--([A-Za-z0-9_]+)\)')
    changed = True
    rounds = 0
    while changed and rounds < int(os.environ.get('INL_ROUNDS', 2)):
        changed = False
        rounds += 1
        info = {name: (lev, gate, expr) for lev, gate, name, expr in g.decl}
        uses = {}
        for lev, gate, name, expr in g.decl:
            for m in pat.finditer(expr):
                uses.setdefault(m.group(1), []).append(name)
        dead = set()
        subst = {}
        for name, (lev, gate, expr) in info.items():
            if name in keep or name not in uses:
                continue
            users = uses[name]
            if any(u in subst or u in dead for u in users):
                continue
            k = len(users)
            r = expr.count('var(')
            if not (r <= INL_R and k <= INL_K and len(expr) <= INL_LEN):
                continue
            if any(info[u][0] != lev or info[u][1] != gate and gate is not None for u in users if u in info):
                continue
            if any(u not in info for u in users):
                continue
            subst[name] = f'({expr})'
            dead.add(name)
        if not subst:
            break
        newdecl = []
        for lev, gate, name, expr in g.decl:
            if name in dead:
                continue
            e2 = pat.sub(lambda m: subst.get(m.group(1), m.group(0)), expr)
            newdecl.append((lev, gate, name, e2))
        g.decl = newdecl
        for nm in dead:
            g.props.pop(nm, None)
        changed = True
    return rounds

def inline2():
    """substitute small or single-use props into consumers in the same (level, gate) block.
    A registered prop costs ~2.5us per pass on top of its tokens, so an alias like
    --x:calc(var(--y)) or a one-use intermediate is pure overhead."""
    TOKR = re.compile(r'var\(--[A-Za-z0-9_]+|-?\d+\.?\d*(?:e-?\d+)?|[+*/]|(?<=\s)-(?=\s)|[a-z]+\(')
    pat = re.compile(r'var\(--([A-Za-z0-9_]+)\)')
    ndecl = {}
    for lev, gate, name, expr in g.decl:
        ndecl[name] = ndecl.get(name, 0) + 1
    gates = set()
    for lev, gate, name, expr in g.decl:
        if gate:
            gates.add(gate[0] if isinstance(gate, tuple) else gate)
    info = {name: (lev, gate, expr) for lev, gate, name, expr in g.decl}
    uses = {}
    for idx, (lev, gate, name, expr) in enumerate(g.decl):
        for m in re.finditer(r'var\(--([A-Za-z0-9_]+)', expr):
            uses.setdefault(m.group(1), []).append(idx)
    subst = {}
    for name, (lev, gate, expr) in info.items():
        syn = g.props[name][0]
        if ndecl[name] != 1 or syn not in ('<number>', '<integer>') or name in gates or name.startswith('N') or name not in uses:
            continue
        us = uses[name]
        if any(g.decl[u][0] != lev or g.decl[u][1] != gate for u in us):
            continue
        if any(f'var(--{name},' in g.decl[u][3] for u in us):
            continue
        nt = len(TOKR.findall(expr)) + 1
        k = len(us)
        # prop ~ 3.5us + 0.3us per token (its own and each reference); inlined ~ k copies
        if k == 1 if os.environ.get('INL_ONLY1', '1') == '1' else 8.3 + nt + k > k * nt:
            subst[name] = expr
    # keep nesting shallow: a substituted body may mention at most one more level of substitutes
    MAXD = int(os.environ.get('INL_DEPTH', 2))
    while True:
        depth = {}
        def dep(nm, seen=()):
            if nm in depth:
                return depth[nm]
            d = 1 + max([dep(m.group(1), seen + (nm,)) for m in pat.finditer(subst[nm]) if m.group(1) in subst] or [0])
            depth[nm] = d
            return d
        bad = [nm for nm in subst if dep(nm) > MAXD]
        if not bad:
            break
        for nm in bad:
            subst.pop(nm, None)
    def expand(e):
        for _ in range(MAXD + 1):
            e = pat.sub(lambda m: f'({subst[m.group(1)]})' if m.group(1) in subst else m.group(0), e)
        return e
    out2 = [(lev, gate, name, expand(expr)) for lev, gate, name, expr in g.decl if name not in subst]
    left = [m.group(1) for _, _, _, e in out2 for m in pat.finditer(e) if m.group(1) in subst]
    assert not left, left[:5]
    g.decl = out2
    for nm in subst:
        g.props.pop(nm, None)
    return len(subst)


if os.environ.get('INLINE2', '1') == '1':
    _k = inline2()
    print(f'inline2: removed {_k} props', file=sys.stderr)

if os.environ.get('NOINLINE', '1') != '1':
    _n0 = len(g.decl)
    _r = inline_pass()
    print(f'inliner: {_n0} -> {len(g.decl)} props in {_r} rounds', file=sys.stderr)

# ---- minimal inheritance -------------------------------------------------------------
decl_level = {}
for lev, gate, name, expr in g.decl:
    decl_level[name] = min(lev, decl_level.get(name, lev))
need = set()
for lev, gate, name, expr in g.decl:
    for ref in re.findall(r'var\(--([A-Za-z0-9_]+)', expr):
        if ref in decl_level and decl_level[ref] < lev:
            need.add(ref)
    gname = gate[0] if isinstance(gate, tuple) else gate
    if gname is not None and decl_level.get(gname, -1) < lev - 1:
        need.add(gname)
for name in decl_level:
    if name.startswith('N'):
        need.add(name)
need.add('G')
for name, (syn, inh, init) in list(g.props.items()):
    if name in decl_level and name not in need:
        g.props[name] = (syn, False, init)

# ---- shared names for level-local props -----------------------------------------------
# A prop declared and read only on one batch level (a contact's intermediates) is invisible to every
# other level (non-inherited), so the props of different levels can share names: the contacts of round
# r and round r' reuse the same few thousand names instead of each pair registering its own (this
# shrinks the stylesheet by a third at 64 bodies; @property rules alone were 12 MB).
if os.environ.get('SHARE', '1') == '1':
    _lv_decl, _lv_ref, _gates = {}, {}, set()
    for lev, gate, name, expr in g.decl:
        _lv_decl.setdefault(name, set()).add(lev)
        for ref in re.findall(r'var\(--([A-Za-z0-9_]+)', expr):
            _lv_ref.setdefault(ref, set()).add(lev)
        if gate:
            _gates.add(gate[0] if isinstance(gate, tuple) else gate)
    _local = {}
    for name, levs in _lv_decl.items():
        syn, inh, init = g.props[name]
        if inh or syn not in ('<number>', '<integer>') or name in _gates or name[0] in 'NG' or len(levs) != 1:
            continue
        lev = next(iter(levs))
        if lev < 2 or not _lv_ref.get(name, set()) <= {lev}:
            continue
        _local[name] = (lev, syn, init)
    _cnt, _ren = {}, {}
    for name, (lev, syn, init) in _local.items():
        key = (lev, syn, init)
        k = _cnt.get(key, 0); _cnt[key] = k + 1
        _ren[name] = f"z{'i' if syn == '<integer>' else 'n'}{k}"
    for name in _ren:
        g.props.pop(name)
    for name, (lev, syn, init) in _local.items():
        g.props.setdefault(_ren[name], (syn, False, init))
    _pat = re.compile(r'var\(--([A-Za-z0-9_]+)')
    g.decl = [(lev, gate, _ren.get(name, name), _pat.sub(lambda m: 'var(--' + _ren.get(m.group(1), m.group(1)), expr))
              for lev, gate, name, expr in g.decl]
    print(f'shared names: {len(_ren)} level-local props -> {len(set(_ren.values()))} names', file=sys.stderr)


# ---- emit ----------------------------------------------------------------------------
# (registered here, declared on #LS from the portal registers: the surface frames, their quaternions and yaws)
QF = {1: (0.707107, 0.707107, 0, 0), 2: (0, 0, 0.707107, 0.707107), 3: (0.707107, 0, 0.707107, 0),
      4: (0.707107, 0, -0.707107, 0), 5: (1, 0, 0, 0), 6: (0, 0, 1, 0)}
FRAMES = {1: ((1, 0, 0), (0, 0, 1), (0, -1, 0)), 2: ((-1, 0, 0), (0, 0, 1), (0, 1, 0)), 3: ((0, 0, -1), (0, 1, 0), (1, 0, 0)),
          4: ((0, 0, 1), (0, 1, 0), (-1, 0, 0)), 5: ((1, 0, 0), (0, 1, 0), (0, 0, 1)), 6: ((-1, 0, 0), (0, 1, 0), (0, 0, -1))}
YAWN = {3: math.pi / 2, 4: -math.pi / 2, 5: math.pi, 6: 0.0}      # the yaw facing along the surface's normal
YAWM = {3: -math.pi / 2, 4: math.pi / 2, 5: 0.0, 6: math.pi}      # ... and against it
for P in 'AB':
    for k in 'wxyz':
        g.reg(f'q{P}{k}')
    g.reg(f'yN{P}')
    g.reg(f'yM{P}')


def decode(sv, table):
    """js-minus-js's dispatch: one if() on a small integer code (here a portal's surface) picks a constant"""
    arms = [f'style(--{sv}: {k}): {f(v)}' for k, v in table.items() if v != 0]
    return f'if({"; ".join(arms)}; else: 0)' if arms else '0'


def portal_decls(src):
    """--sA/--sB, both frames, the on-surface flags and pp from the portal surface values --{src}As/--{src}Bs
    (#LS reads the registers, .cam the render copies)"""
    o = []
    for P in 'AB':
        o.append(f'--s{P}:calc(round(var(--{src}{P}s)))')
        for vi, v in enumerate('tbn'):
            for ci, c in enumerate('xyz'):
                o.append(f'--{P}{v}{c}:' + decode(f's{P}', {k: fr_[vi][ci] for k, fr_ in FRAMES.items()}))
        for k in range(1, 7):
            o.append(f'--o{P}{k}:' + decode(f's{P}', {k: 1}))
    o.append('--pp:calc(sign(var(--sA)) * sign(var(--sB)))')
    return ';'.join(o)


out = []
w = out.append
w(lbl.section('Registered properties', f'the {N}-body engine: every value it computes, with its syntax, inheritance and initial value'))
for name, (syn, inh, init) in g.props.items():
    if syn == '*':
        w(f"@property --{name}{{syntax:'*';inherits:{'true' if inh else 'false'}}}")
    else:
        w(f"@property --{name}{{syntax:'{syn}';inherits:{'true' if inh else 'false'};initial-value:{init}}}")
w(lbl.section('Clock and register keyframes', '--now counts 0 to 100 every 100 s; one keyframes rule per register maps its view timeline onto its value range'))
w('@keyframes clk{from{--now:0}to{--now:100}}')
for ri, (rn, nn, lo, hi) in enumerate(REGS):
    w(f'@keyframes q{ri}{{from{{--{rn}:{f(lo)}}}to{{--{rn}:{f(hi)}}}}}')
_sl = [ri for ri, r in enumerate(REGS) if r[0] in ('SW', 'SX')]
for ri in _sl:
    w(f'@keyframes s{ri}{{from{{--{REGS[ri][0]}l:{f(REGS[ri][2])}}}to{{--{REGS[ri][0]}l:{f(REGS[ri][3])}}}}}')
names = [f'q{ri}' for ri in range(NLA, len(REGS))] + [f's{ri}' for ri in _sl]
tl = [f'--t{ri}' for ri in range(NLA, len(REGS))] + [f'--t{ri}' for ri in _sl]
w(lbl.section('State read-back (#LS)', 'animates the registers into the state; the game\'s flags; sleep and wake flags'))
w('#LS{')
w(f'animation-name:{",".join(names)};')
w(f'animation-duration:{",".join(["auto"] * len(names))};')
w('animation-iteration-count:1;animation-timing-function:linear;animation-fill-mode:both;')
w(f'animation-timeline:{",".join(tl)};')
w(''.join(f'--{n_}:var(--i{n_}, 0);' for n_ in GLOB))
w('--GIr:calc(round(var(--GI)));--APr:calc(round(var(--AP)));--WPr:calc(round(var(--WP)));--hd:calc(sign(var(--GIr)));'
  '--pe:calc(var(--att) * (1 - var(--APr)));--yt:calc(var(--YT) + var(--YP));')
w(portal_decls('P') + ';')
for P in 'AB':
    w(''.join(f'--q{P}{k}:{decode(f"s{P}", {s_: q_[ki] for s_, q_ in QF.items()})};' for ki, k in enumerate('wxyz')))
    w(f'--yN{P}:{decode(f"s{P}", YAWN)};--yM{P}:{decode(f"s{P}", YAWM)};')
for i in range(N):
    for fl in FIELDS:
        if fl == 'qw':
            w(f'--QW{i}:calc(sqrt(max(0, 1 - var(--QX{i}) * var(--QX{i}) - var(--QY{i}) * var(--QY{i}) - var(--QZ{i}) * var(--QZ{i}))));')
        else:
            w(f'--{fl.upper()}{i}:var(--i{fl}{i});')
    # awake unless still for SLEEP_K passes; reset or the tractor wakes it, and the player walking (an arrow's latch,
    # Space) wakes the player (SC comes back from its register a hair off, so it's compared with a margin of 0.5)
    wake = ' + sign(abs(round(var(--SWl))) + abs(round(var(--SXl))) + var(--kbw))' if i == PLAYER else ''
    w(f'--SC{i}:var(--isc{i}, 0);--aw{i}:calc(min(1, sign(max(0, {SLEEP_K + 0.5} - var(--SC{i}))) + var(--rst) + '
      f'1 - min(1, abs(var(--GI) - {i + 1})){wake}));'
      f'--nr{i}:calc(sign(max(0, {SLEEP_K - 0.5} - var(--SC{i}))));--mf{i}:calc(sign(max(0, 1.5 - var(--SC{i}))));')
w('--any:calc(sign(' + ' + '.join(f'var(--aw{i})' for i in range(N)) + '));}')
w(lbl.section('Clock and time budget (#LT)', 'the clock and the time bank: whether this pass advances time by one step; the passes a press acts on'))
_lt = range(NLA)
w(f'#LT{{animation-name:clk,{",".join(f"q{r}" for r in _lt)};animation-duration:100s{",auto" * NLA};animation-iteration-count:infinite{",1" * NLA};'
  f'animation-timing-function:linear;animation-fill-mode:both;animation-timeline:auto,{",".join(f"--t{r}" for r in _lt)};')
w('--TP:var(--now);--DB:0;' + LS_TIME)
# the arrow-key latches: the scroll since the last live pass, as events (see RUNMIN above)
md = lambda e: f'mod({e} + 100, 100)'
for a, la in LATCH.items():
    K, S_, L_, R_ = (f'var(--{v}{a})' for v in 'KSLR')
    cur_, P_ = f"var(--{la['src']})", la['per']
    w(f'--K{a}:{cur_};--S{a}:0;--L{a}:0;--R{a}:0;')
    d = f'(mod({cur_} - {K} + {f(P_ / 2)}, {f(P_)}) - {f(P_ / 2)})'
    m = f"(sign(max(0, {d} - {la['eps']})) - sign(max(0, -1 * {d} - {la['eps']})))"
    Sr = f'round({S_})'
    nr = f'(abs({m}) * sign(abs({m} - {Sr})))'                               # a run starts (or turns round)
    age, run, since = md(f'var(--now) - {L_}'), md(f'{L_} - {R_}'), md(f'var(--now) - {R_}')
    rel = (f'((1 - abs({m})) * abs({Sr}) * sign(max(0, {age} - {RELEASE})) * '
           f'max(sign(max(0, {run} - {RUNMIN})), sign(max(0, {since} - {BRIDGE}))))')
    upd = lambda new, old: f'calc(var(--live) * ({new}) + (1 - var(--live)) * {old})'
    w(f'--NK{a}:{upd(cur_, K)};--NS{a}:{upd(f"{nr} * {m} + (1 - {nr}) * (1 - {rel}) * {Sr}", Sr)};'
      f'--NL{a}:{upd(f"abs({m}) * var(--now) + (1 - abs({m})) * {L_}", L_)};--NR{a}:{upd(f"{nr} * var(--now) + (1 - {nr}) * {R_}", R_)};')
conf = lambda a: f"sign(max(0, {md('var(--L' + a + ') - var(--R' + a + ')')} - {RUNMIN}))"
rmp = lambda a: f"({conf(a)} + (1 - {conf(a)}) * min({LATCH[a]['cap']}, {LATCH[a]['r0']} + {md('var(--now) - var(--R' + a + ')')} / {LATCH[a]['ramp']}))"
w(f'--fW:calc(clamp(-1, -1 * round(var(--SW)) * {rmp("W")} + var(--kbw), 1));--fX:calc(round(var(--SX)) * {rmp("X")});')
# the press seen (AP: only on live passes, so a press acts on its first live pass) and the turn
w(f'--NAP:calc(var(--live) * var(--att) + (1 - var(--live)) * var(--APr));'
  f'--NYT:calc((1 - var(--rst)) * mod(var(--YT) + var(--live) * sign(var(--sx)) * clamp(0, (abs(var(--sx)) - {EDGE}) / {EDGEW}, 1) * {f(SPIN * STEP)} + 6.283185, 6.283185)'
  f' + var(--rst) * var(--iYT));')
for i in range(N):
    w(f'--ac{i}:calc(var(--aw{i}) * var(--live));--as{i}:calc((1 - var(--aw{i})) * var(--live) * var(--any));'
      f'--rd{i}:calc(var(--ac{i}) * (1 - var(--nr{i})));')
w('--mix:calc(var(--live) * var(--any) * sign(' + ' + '.join(f'1 - var(--aw{i})' for i in range(N)) + '));')
w('--anyrd:calc(sign(' + ' + '.join(f'var(--rd{i})' for i in range(N)) + '));')
# the press acts on its first live pass (AP keeps the press it has seen, only on live passes)
w(f"--pk:calc(var(--live) * var(--pe) * (1 - var(--hd)) * {eqi('var(--WPr)', 0)});"
  f"--ln:calc(var(--live) * var(--pe) * var(--hd) * {eqi('var(--WPr)', 0)});"
  f"--psa:calc(var(--live) * var(--pe) * {eqi('var(--WPr)', 1)});--psb:calc(var(--live) * var(--pe) * {eqi('var(--WPr)', 2)});"
  '--ps:calc(var(--psa) + var(--psb))}')
blocks = OrderedDict()
for lev, gate, name, expr in g.decl:
    blocks.setdefault((lev, gate), []).append(f'--{name}:calc({_simplify(expr) if SIMPLIFY else expr})')
_ord_key = lambda kv: 1.2 if isinstance(kv[0][1], tuple) and kv[0][1][0] == 'GIr' else \
    {('pk', 1): 1.5, ('psa', 1): 1.6, ('psb', 1): 1.6, ('ps', 1): 1.7, ('rst', 1): 3}.get(kv[0][1], 0)
_ord = sorted(blocks.items(), key=_ord_key)
_OWN = [re.compile(p) for p in (r'^np(\d+)_\d+$', r'^tcp(\d+)_\d+$', r'^p(\d+)_\d+(uA|uB|ov)$', r'^nw(\d+)[FCXZ]$',
                                r'^(?:tw|nb|ac|as)(\d+)$')]


def owner(gn):
    for rx in _OWN:
        m = rx.match(gn)
        if m:
            return int(m.group(1))
    return None


def _rule(lev, gate, ds):
    rule = f'#L{lev}{{{";".join(ds)}}}'
    if gate is None:
        return rule
    gn, gv = gate if isinstance(gate, tuple) else (gate, 1)
    own = owner(gn) if lev >= 1 else None
    if own is not None:
        assert decl_level.get(gn, -1) <= 1, gn
    return f'@container {f"b{own} " if own is not None else ""}style(--{gn}: {gv}){{{rule}}}'


_step = OrderedDict((lev, []) for lev in range(NLEV))
for (lev, gate), ds in _ord:
    if _ord_key(((lev, gate), ds)) == 0:
        _step[lev].append(_rule(lev, gate, ds))
w(lbl.section('Predict, broadphase, tractor and rift rays (#L0)', 'the solver\'s first level'))
out.extend(_step[0])
w(lbl.section('Narrowphase (#L1)', 'the contacts of each near pair and plane'))
out.extend(_step[1])
w(lbl.section(f'Gauss–Seidel batches (#L{LB}–#L{LF - 1})', f'{NBT} batches, one per level: every body against the room\'s planes, '
              'then round-robin rounds in which each body meets at most one other'))
for lev in range(LB, LF):
    out.extend(_step[lev])
w(lbl.section(f'Next state (#L{LF})', 'the state the registers are written from, and which bodies cross a portal'))
out.extend(_step[LF])
w(lbl.section(f'Portals (#L{LP})', 'the last level: a body that crossed a portal leaves the other one'))
out.extend(_step[LP])
w(lbl.section('Input overrides', 'hold, pick, portal shots and reset: blocks that replace the step\'s values while they apply'))
_GROUPS = {1.2: 'Tractor: the held body', 1.5: 'Tractor: the pick', 1.6: 'Rift: the portal shot', 1.7: 'Rift: a shot wakes every body', 3: 'Reset (last in the cascade)'}
_grp = None
for (lev, gate), ds in _ord:
    _k = _ord_key(((lev, gate), ds))
    if _k == 0:
        continue
    if _k != _grp:
        _grp = _k
        w(lbl.group(_GROUPS[_k]))
    w(_rule(lev, gate, ds))
_names = ' '.join(f'var(--A{i})' for i in range(N))
w(lbl.section('Container names (named gates)', 'body i\'s rules name container bi, which the levels carry only while it is awake or near an awake body'))
w('#L0{' + ''.join(f'--A{i}:if(style(--ac{i}: 1): b{i}; style(--nb{i}: 1): b{i}; else: );' for i in range(N)) + f'--AN:q {_names}}}')
w(','.join(f'#L{l}' for l in range(NLEV)) + '{container-name:var(--AN)}#L1{--sx:0;--sy:0}')


def _canon(st):
    st = list(st)
    if st[3] < 0:       # q and -q are the same rotation; keep qw >= 0
        st[3:7] = [-x for x in st[3:7]]
    return st


def scene_decls(sn):
    """every body's start state (bodies resting on the floor start asleep), the portals and the facing"""
    sc = SCENES[sn]

    def on_floor(i):
        st = sc['bodies'][i]
        if i == PLAYER or any(abs(v) > 1e-9 for v in st[7:]):
            return False
        b = BODIES[i]
        if b['k'] == 'box':
            w_, x_, y_, z_ = st[3:7]
            r1 = (2 * (x_ * y_ + w_ * z_), 1 - 2 * (x_ * x_ + z_ * z_), 2 * (y_ * z_ - w_ * x_))
            ext = sum(abs(a) * h_ for a, h_ in zip(r1, b['h']))
        else:
            ext = b['r']
        return abs(st[1] + ext) < 0.5
    d = [f'--i{fl}{i}:{f(val)}' for i in range(N) for fl, val in zip(FIELDS, _canon(sc['bodies'][i]))]
    d += [f'--isc{i}:{SLEEP_K + 1 if on_floor(i) else 0}' for i in range(N)]
    for P, (s_, x_, y_, z_) in zip('AB', sc['portals']):
        d += [f'--iP{P}s:{s_}', f'--iP{P}x:{f(x_)}', f'--iP{P}y:{f(y_)}', f'--iP{P}z:{f(z_)}']
    d.append(f"--iYT:{f(sc['yo'])};--iYP:0")
    return ';'.join(d)


w(lbl.section('Scene start state (#INI)', 'every body\'s start state, the portals and the facing; reset returns to it'))
w(f'#INI{{{scene_decls(SCENE_NAMES[0])}}}')


def _rpos(ri):
    rn, nn, lo, hi = REGS[ri]
    src = f'var(--{nn}, var(--{rn}))' if g.props.get(nn, ('',))[0] == '*' else f'var(--{nn})'
    return f'calc(({HS} - clamp(0, ({src} - {f(lo)}) / {f(hi - lo)}, 1) * {HS + 1}) * 1px)'


NREGEL = (len(REGS) + 1) // 2
NTS = max(1, -(-NREGEL // 24))
w(lbl.section('Registers (#r0, #r1, …)', f'{len(REGS)} registers, two per element: its top and left are the next state, its view timelines read them back'))
w(lbl.group('Timeline scopes (.ts wrappers)'))
for s_ in range(NTS):
    ks = range(s_ * 24, min(NREGEL, s_ * 24 + 24))
    w(f'#ts{s_}{{timeline-scope:' + ','.join(f'--t{ri}' for k in ks for ri in (2 * k, 2 * k + 1) if ri < len(REGS)) + '}')
w(lbl.group('Register positions'))
for k in range(NREGEL):
    a, b_ = 2 * k, 2 * k + 1
    if b_ < len(REGS):
        w(f'#r{k}{{view-timeline:--t{a} block,--t{b_} inline;top:{_rpos(a)};left:{_rpos(b_)}}}')
    else:
        w(f'#r{k}{{view-timeline:--t{a} block;top:{_rpos(a)}}}')
PHYS_CSS = '\n'.join(out)

# ---- render ----------------------------------------------------------------------------
# The scene is drawn three times: from the eye, and inside each portal's window as seen out of the other portal.
# Every copy's bodies animate their own pose from the registers' timelines (classes, not ids, for that reason).
LIGHT = (-0.35, -1.0, 0.5)
ln_ = math.sqrt(sum(c * c for c in LIGHT))
LIGHT = tuple(c / ln_ for c in LIGHT)
FACES = [  # (axis k, sign, css transform to place the face, width axis, height axis)
    (2, 1, 'translateZ({hz})', 0, 1), (2, -1, 'rotateY(180deg) translateZ({hz})', 0, 1),
    (0, 1, 'rotateY(90deg) translateZ({hx})', 2, 1), (0, -1, 'rotateY(-90deg) translateZ({hx})', 2, 1),
    (1, -1, 'rotateX(90deg) translateZ({hy})', 0, 2), (1, 1, 'rotateX(-90deg) translateZ({hy})', 0, 2),
]
render_css, body_html, disc_html = [], [], []
RIDX = {rn: ri for ri, (rn, nn, lo, hi) in enumerate(REGS)}
RF = [('x', 'Rx'), ('y', 'Ry'), ('z', 'Rz'), ('qx', 'Ri'), ('qy', 'Rj'), ('qz', 'Rk')]
render_css.append(lbl.section('Bodies', 'each body\'s wrapper animates its pose from the registers\' timelines (css-physics); boxes get six faces, spheres a disc facing the eye'))
render_css.append(lbl.group('Pose keyframes'))
for i in range(N):
    for fl, rp in RF:
        ri = RIDX[f'{fl.upper()}{i}']
        render_css.append(f'@keyframes v{ri}{{from{{--{rp}:{f(REGS[ri][2])}}}to{{--{rp}:{f(REGS[ri][3])}}}}}')
_gi = RIDX['GI']
render_css.append(f'@keyframes v{_gi}{{from{{--Rg:{f(REGS[_gi][2])}}}to{{--Rg:{f(REGS[_gi][3])}}}}}')
for i, b in enumerate(BODIES):
    render_css.append(lbl.group(f'Body {i}: {"the player" if i == PLAYER else "box" if b["k"] == "box" else "sphere"}'))
    ris = [RIDX[f'{fl.upper()}{i}'] for fl, rp in RF] + [_gi]
    base = ';'.join(f'--{rp}:var(--i{fl}{i})' for fl, rp in RF)
    render_css.append(
        f'.w{i}{{animation-name:{",".join(f"v{r}" for r in ris)};animation-timeline:{",".join(f"--t{r}" for r in ris)};'
        f'{base};--c:{b["col"]}}}.b{i}{{--sel:calc(1 - min(1, abs(var(--Rg) - {i + 1})))}}')
    if b['k'] == 'box':
        faces = []
        for fi, (k, sg, tf, wa, ha) in enumerate(FACES):
            wv, hv_ = 2 * b['h'][wa], 2 * b['h'][ha]
            hx, hy, hz = b['h']
            t = tf.format(hx=f'{f(hx)}px', hy=f'{f(hy)}px', hz=f'{f(hz)}px')
            render_css.append(f'.b{i} .f{fi}{{width:{f(wv)}px;height:{f(hv_)}px;margin:{f(-hv_ / 2)}px 0 0 {f(-wv / 2)}px;transform:{t}}}')
            faces.append(f'<i class="f f{fi}"></i>')
        inner = f'<div class="bd bx b{i}">{"".join(faces)}</div>'
    else:
        render_css.append(f'.w{i},.d{i}{{--r:{f(b["r"])}}}')
        inner = f'<div class="bd sp b{i}"><i class="eq"></i><i class="eq eq2"></i></div>'
        # the disc faces the eye, so it follows the camera every frame: it has a wrapper of its own (position only),
        # so that the box wrappers and their faces never restyle when only the eye moved
        dri = [RIDX[f'{fl}{i}'] for fl in 'XYZ'] + [_gi]
        render_css.append(f'.d{i}{{animation-name:{",".join(f"v{r}" for r in dri)};animation-timeline:{",".join(f"--t{r}" for r in dri)};'
                          f'--Rx:var(--ix{i});--Ry:var(--iy{i});--Rz:var(--iz{i});--c:{b["col"]};--sel:calc(1 - min(1, abs(var(--Rg) - {i + 1})))}}')
        disc_html.append(f'<div class="dw d{i}{" me" if i == PLAYER else ""}"><i class="disc"></i></div>')
    R_ = b['R'] if b['k'] == 'sph' else max(b['h'][0], b['h'][2]) * 1.1
    render_css.append(f'.s{i}{{width:{f(2 * R_)}px;height:{f(2 * R_)}px;margin:{f(-R_)}px 0 0 {f(-R_)}px}}')
    body_html.append(f'<div class="bw w{i}{" me" if i == PLAYER else ""}"><i class="sh s{i}"></i>{inner}</div>')
LIT = []
for fi, (k, sg, tf, wa, ha) in enumerate(FACES):
    lam = ' + '.join(f'var(--r{rr}{k}) * {f(sg * LIGHT[rr])}' for rr in range(3))
    LIT.append(f'--k{fi}:color-mix(in oklab,var(--cs) calc((0.42 + 0.58 * max(0, {lam})) * 100%),#07080a)')
render_css.append(lbl.group('Box face lighting: each face\'s colour from its world normal'))
render_css.append('.bx{--cs:color-mix(in oklab,var(--c),#fff calc(var(--sel) * 45%));' + ';'.join(LIT) + '}')
render_css.append(''.join(f'.bx .f{fi}{{--k{fi}:inherit;background:var(--k{fi})}}' for fi in range(6)))

# ---- the camera, the portals and their windows ------------------------------------------------------------
# .view animates the eye, the portals, the weapon and the held body from the registers' timelines; .cam is the
# first-person camera; each portal is a plane on its surface, and its window (overflow hidden, an ellipse) holds the
# room again, seen from the eye through the other portal: perspective = the eye's distance to the window's plane,
# perspective-origin = its foot point, the room mapped by the inverse of the teleport (Q's frame onto (-t, b, -n) of
# P's). That off-axis projection is exactly what the eye sees through the hole.
# What changes every frame (the eye, the turn) is NON-inherited, and only the elements that use it pull it with an
# explicit inherit (css-physics's pose props): .cam, the portals' windows and the spheres' discs. As inherited props
# they restyled every element of all three copies on every pass (2.8 ms of a 9.7 ms pass for the main view, 3.5 ms
# for the two windows). .view zeroes the scroll and pointer inputs for the same reason.
CAMV = [('X0', 'ex', 0), ('Y0', 'eyc', 0), ('Z0', 'ez', 0), ('YT', 'yo', 0), ('YP', 'yp', 0), ('WP', 'cwp', 1), ('GI', 'cgi', 1)] + \
       [(f'P{P}{c}', f'c{P}{c}', 1) for P in 'AB' for c in 'sxyz']
render_css.append(lbl.section('Camera and portals', 'the eye, the portals and the weapon from the registers; first-person camera; the portals\' windows'))
for rn, prop, inh in CAMV:
    ri = RIDX[rn]
    render_css.append(f'@property --{prop}{{syntax:\'<number>\';inherits:{"true" if inh else "false"};initial-value:0}}')
    render_css.append(f'@keyframes c{ri}{{from{{--{prop}:{f(REGS[ri][2])}}}to{{--{prop}:{f(REGS[ri][3])}}}}}')
for prop in ('ey', 'vex', 'vey', 'vez', 'xt', 'xb', 'xn', 'vyt'):
    render_css.append(f'@property --{prop}{{syntax:\'<number>\';inherits:false;initial-value:0}}')
render_css.append("@property --wpr{syntax:'<integer>';inherits:true;initial-value:0}")
render_css.append("@property --hgi{syntax:'<integer>';inherits:true;initial-value:0}")
_cr = [RIDX[rn] for rn, _, _ in CAMV]
render_css.append(f'.view{{animation-name:{",".join(f"c{r}" for r in _cr)};animation-timeline:{",".join(f"--t{r}" for r in _cr)};'
                  'animation-duration:auto;animation-timing-function:linear;animation-fill-mode:both;--yaw:0;--wk:0;'
                  + ''.join(f'--{prop}:var(--i{rn}, 0);' for rn, prop, _ in CAMV if rn in GLOB) +
                  f'--ex:var(--ix{PLAYER});--eyc:var(--iy{PLAYER});--ez:var(--iz{PLAYER});'
                  '--wpr:calc(round(var(--cwp)));--hgi:calc(round(var(--cgi)));' + portal_decls('c') + '}')
EYEI = '--ex:inherit;--ey:inherit;--ez:inherit;'
VEI = '--vex:inherit;--vey:inherit;--vez:inherit;'
render_css.append(f'.look{{--ex:inherit;--eyc:inherit;--ez:inherit;--yo:inherit;--yp:inherit;transform:translateZ({f(PERSP)}px) rotateX(calc(({f(math.radians(PITCH))} - var(--sy) * {LOOKY}) * 1rad)) '
                  f'rotateY(calc(var(--sx) * {LOOKX} * 1rad)) translateZ({f(-PERSP)}px)}}')
render_css.append(f'.cam{{--ex:inherit;--eyc:inherit;--ez:inherit;--yo:inherit;--yp:inherit;--ey:calc(var(--eyc) - {f(EYE)});'
                  '--vyt:calc(var(--yo) + var(--yp));--vex:var(--ex);--vey:var(--ey);--vez:var(--ez);'
                  f'transform:translateZ({f(PERSP)}px) rotateY(calc(var(--vyt) * 1rad)) '
                  'translate3d(calc(var(--ex) * -1px),calc(var(--ey) * -1px),calc(var(--ez) * -1px))}')
render_css.append(f'.cam>.pt,.cam>.pt>.win{{{EYEI}}}.vc{{--xt:inherit;--xb:inherit;--xn:inherit}}'
                  f'.discs,.discs>.dw,.dw>.disc{{{VEI}}}')
for P, Q in (('A', 'B'), ('B', 'A')):
    T = lambda X, v: [f'var(--{X}{v}{c})' for c in 'xyz']
    cP = [f'var(--c{P}{c})' for c in 'xyz']
    cQ = [f'var(--c{Q}{c})' for c in 'xyz']
    nP = T(P, 'n')
    m = T(P, 't') + ['0'] + T(P, 'b') + ['0'] + nP + ['0'] + [f'calc({cP[k]} + 0.6 * {nP[k]})' for k in range(3)] + ['1']
    render_css.append(f'.p{P}{{transform:matrix3d({",".join(m)})}}')
    eyev = ['var(--ex)', 'var(--ey)', 'var(--ez)']
    rel = [f'({eyev[k]} - {cP[k]})' for k in range(3)]
    dots = {v: ' + '.join(f'{rel[k]} * {T(P, v)[k]}' for k in range(3)) for v in 'tbn'}
    render_css.append(f'.p{P}>.win{{--xt:calc({dots["t"]});--xb:calc({dots["b"]});--xn:calc({dots["n"]});'
                      f'perspective:calc(max(1, var(--xn) - 0.6) * 1px);'
                      f'perspective-origin:calc((var(--xt) + {f(PW)}) * 1px) calc((var(--xb) + {f(PH)}) * 1px)}}')
    tQ, bQ, nQ = T(Q, 't'), T(Q, 'b'), T(Q, 'n')
    dotc = lambda v: ' + '.join(f'{v[k]} * {cQ[k]}' for k in range(3))
    mv = []
    for k in range(3):
        mv += [f'calc(-1 * {tQ[k]})', bQ[k], f'calc(-1 * {nQ[k]})', '0']
    mv += [f'calc({dotc(tQ)} + {f(PW)})', f'calc(-1 * ({dotc(bQ)}) + {f(PH)})', f'calc({dotc(nQ)})', '1']
    # the eye seen from inside the copy (for the spheres' discs): Q's centre - xt tQ + xb bQ - xn nQ
    ve = [f'calc({cQ[k]} - var(--xt) * {tQ[k]} + var(--xb) * {bQ[k]} - var(--xn) * {nQ[k]})' for k in range(3)]
    render_css.append(f'.p{P}>.win>.vc{{transform:matrix3d({",".join(mv)});--vex:{ve[0]};--vey:{ve[1]};--vez:{ve[2]}}}')
    # in this window: the wall of the portal it looks out of is the window itself, and that portal too
    render_css.append(f'.p{P} .vc .p{Q}{{display:none}}')
    for k in range(1, 7):
        render_css.append(f'@container style(--s{Q}: {k}){{.p{P} .vc .k{k}{{display:none}}}}')
    render_css.append(f'@container style(--s{P}: 0){{.p{P}{{display:none}}}}')
render_css.append('@container style(--pp: 0){.pt>.win{display:none}.pt>.fill{display:block}}')

MX, MY = MUZZLE
render_css.append(lbl.group('The tractor beam (on #L0, which has the held body on the screen)'))
render_css.append(f'.beam{{position:absolute;left:50%;top:50%;height:calc(10 * var(--u));transform-origin:0 50%;border-radius:5px;'
                  'background:linear-gradient(90deg,color-mix(in oklab,var(--tg),#fff 50%),color-mix(in oklab,var(--tg),transparent 30%) 60%,transparent);'
                  'filter:blur(calc(1.5 * var(--u)));opacity:calc(var(--hd) * 0.9);'
                  f'width:calc(hypot(calc(var(--Ngsx) - {f(MX)}), calc(var(--Ngsy) - {f(MY)})) * var(--u));'
                  f'transform:translate(calc({f(MX)} * var(--u)),calc({f(MY - 5)} * var(--u))) '
                  f'rotate(atan2(calc(var(--Ngsy) - {f(MY)}), calc(var(--Ngsx) - {f(MX)})))}}')

ROOM_HTML = '<div class="room">' + ''.join(f'<i class="wl k{k}"></i>' for k in range(1, 7)) + '</div>'
BODIES_HTML = '<div class="bodies">' + ''.join(body_html) + '</div><div class="discs">' + ''.join(disc_html) + '</div>'


def portal_html(P, window):
    inner = (f'<div class="win"><div class="vc">{ROOM_HTML}{BODIES_HTML}{portal_html("A", False)}{portal_html("B", False)}</div></div>'
             if window else '')
    return f'<div class="pt p{P}"><i class="fill"></i>{inner}<i class="rim"></i></div>'


SCENE_HTML = ROOM_HTML + BODIES_HTML + portal_html('A', True) + portal_html('B', True)

# the HUD inside the view (it reads the weapon and the portals): the gun, the weapon bar, the portal pips
HUD_HTML = ('<div class="hud"><div class="gun"><i class="g1"></i><i class="g2"></i><i class="g3"></i><i class="g4"></i></div>'
            '<div class="bar"><i class="wp0"><b>1</b>tractor</i><i class="wp1"><b>2</b>rift</i><i class="wp2"><b>3</b>rift</i><i class="wpr">reset</i></div>'
            '<i class="xh"></i>'
            '<div class="pips"><i class="pa"></i><i class="pb"></i></div></div>')

NRT = (NLT + 1) // 2
assert NLT % 2 == 0
reg_html = ''.join(f'<i id="r{k}"></i>' for k in range(NRT, NREGEL))
reg_rt = '<div class="regs rt"><div class="sc">' + ''.join(f'<i id="r{k}"></i>' for k in range(NRT)) + '</div></div>'
render_css.append('.rt,.rt *{' + ''.join(f'--{rn}:inherit;' for rn, *_ in [(r[1],) for r in REGS[:NLT]]) + '}')
ENG_HTML = ('<div class="eng" id="ENG"><div class="ini" id="INI"><div class="ptr">' +
            ''.join(f'<div class="lv" id="ts{s_}">' for s_ in range(NTS)) +
            '<div class="lv" id="LS"><div class="lv" id="LT">' + reg_rt +
            '<div class="lv" id="LM"><div class="lv" id="LW">' +
            ''.join(f'<div class="lv" id="L{l}">' + ('<i class="beam"></i>' if l == 0 else '') for l in range(NLEV)) +
            '<div class="regs"><div class="sc">' + reg_html + '</div></div>' +
            '</div>' * (NLEV + 4) +
            f'<div class="view"><div class="look"><div class="cam">{SCENE_HTML}</div></div>{HUD_HTML}</div>' +
            '</div>' * NTS + '</div></div></div>')
ENG_CSS = PHYS_CSS + '\n' + '\n'.join(render_css)

frag = dict(N=N, css=ENG_CSS, html=ENG_HTML, nprops=len(g.decl), nlev=NLEV, nreg=len(REGS),
            bodyinfo=[dict(k=b['k'], h=b.get('h'), r=b.get('r')) for b in BODIES],
            regs=[r[0] for r in REGS],
            consts=dict(VW=VIEW_W, VH=VIEW_H, HS=HS, PERSP=f(PERSP), PITCH=f(PITCH), LOOKX=LOOKX, LOOKY=LOOKY, EDGE=EDGE, EYE=f(EYE), WX=WX, WZ=WZ, CEIL=CEIL,
                        PW=f(PW), PH=f(PH), YP=YP, WKP=WKP, SROWS=SROWS, SCR=SCR, GRAV=f(GRAV)))
dst = sys.argv[1] if len(sys.argv) > 1 else 'engine.json'
open(dst, 'w').write(json.dumps(frag))
print(f'{dst}: N={N} {len(g.decl)} props ({sum(1 for d in g.decl if d[1] is None)} ungated), {len(groups)} groups, '
      f'{NLEV} levels, {len(REGS)} registers, css {len(ENG_CSS) // 1024} KB', file=sys.stderr)
