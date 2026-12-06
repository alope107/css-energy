#!/usr/bin/env python3
"""Generator for rigid3d.css: a 3D rigid body physics engine in pure CSS (no JavaScript).

  readback   13 registers per body (position, orientation quaternion, linear and angular velocity, sleep
             counter) read back from layout through view timelines, two per register element (top, left)
  #LS / #LT  the state registers, then the clock and time budget (a sleeping scene restyles nothing below)
  L0         predict (gravity, grab spring, kick), quaternion integration, rotation matrices, broadphase
             flags, neighbourhood digests (decimal words), mouse ray cast on the first pass of a press
  L1         narrowphase for near box pairs: box/box SAT face axes, sphere/box closest point
  batches    one element per Gauss-Seidel batch: the tray planes, then round-robin rounds in which each
             body meets at most one other. A contact's geometry and solve (split impulse, friction,
             torsion, rolling resistance, shock propagation) sit in its round's element; each body's
             running totals (position, rotation and their position-only shares) are inherited props,
             renewed by an alias in the next element after a round that touched the body
  final      the next state and its writeback into the registers' top/left

Every rule that belongs to a body, or to a pair whose lower index is that body, names the container
b<i>; the levels carry that name only while the body is awake or near an awake one, so the rules of a
sleeping neighbourhood are rejected before their style() query is evaluated.

The solver's stages and the emit/render helpers are rigid3d.py's (shared with css-fps); this file builds the model
(bodies, scenes, registers, input, camera) and calls them.

Usage: gen3d.py [engine.json]   (NBOX/NSPH bodies, SCENE=name picks the scene that loads first)
"""
import json, math, sys, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from simp import simplify as _simplify
from rigid3d import (f, Gen, V, is0, mul, add, sub, dot, cross, vsub, S, mass_props, rot_of, CORN,
                     predict_orientation, broadphase, ray_cast, schedule, contacts, final_state, optimize,   # the shared solver
                     property_css, register_keyframes, make_rule, container_names, canon, on_floor, register_css,
                     model, AW, AS, register_body_flags, time_budget, body_readback, body_writeback, body_registers,
                     FACES, pose_keyframes, body_pose, box_faces, shadow_size, face_lighting)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'shared', 'py'))
import fx3d                # (the textured spheres' face count)
import csslabel as lbl     # section and group comments in the output (../../shared/README.md#labels-in-generated-css)
SIMPLIFY = os.environ.get('SIMPLIFY', '1') == '1'
from collections import OrderedDict

HS = 1_000_000          # register scroller height (CSS px); keep << 33.5M / DPR
STEP = 1 / float(os.environ.get("RATE", 90))   # 1/60 lets stacks sink; 1/120 is stiffer but slower
GRAV = 1600.0
MU = 0.5
E = 0.35
BOUNCE_THR = 220.0
LIN_DAMP = 0.05
ANG_DAMP = float(os.environ.get("ANG_DAMP", 0.35))
SLOP = 0.3
MAXCORR = float(os.environ.get("MAXCORR", 1.0))
MARGIN = 3.0
SHOCK = 0.1
ROLL = float(os.environ.get('ROLL', 0.06))   # rolling resistance arm, as a fraction of the radius
ROLLB = float(os.environ.get('ROLLB', 0))
PATCHW = os.environ.get('PATCHW', 'soft')      # box/plane patch: 'soft' (one contact), 'even' or 'depth' (8 corners)
PATCHB = os.environ.get('PATCHB', 'corners')   # box/box: 'corners' (clipped incident corners) or 'soft'
PATCHC = float(os.environ.get('PATCHC', 1.0))  # 'even': weight = depth + PATCHC for penetrating corners  # same for boxes, as a fraction of the smallest half extent
DENS = 0.00001

# tray: floor y = 0 (y points down, as in CSS), walls at x = +-WX, z = +-WZ, ceiling y = -CEIL
# (TRAY scales the floor for big sparse scenes; the camera doesn't follow, so it's for benchmarks)
TRAY = float(os.environ.get('TRAY', 1))
# touch handles (ARCHITECTURE.md "Touch"): 'resize' (a resize corner; Blink only: WebKit and Gecko don't resize by touch a finger drags; no slop, but Blink shows CSS no
# lift: a handle counts as held while it moved in the last HOLD_MS, and pulls only while it moved in the last PULL_MS)
# (12 ms: less than a frame, so "moving" is "this frame brings a new sample") or 'scroll' (a scroller per handle and the follower #FO)
HANDLE = os.environ.get('HANDLE', 'auto')     # 'auto': resize handles where @supports (app-region: drag) (Blink), else scroll
RZ_ON, SC_ON = HANDLE in ('resize', 'auto'), HANDLE in ('scroll', 'auto')
def handle_css(css, kind):
    """css for one kind of handle, behind the Blink test when the page carries both"""
    if HANDLE != 'auto':
        return css if (kind == 'rz') == RZ_ON else ''
    return ('@supports (app-region: drag){' if kind == 'rz' else '@supports not (app-region: drag){') + css + '}'
HOLD_MS = float(os.environ.get('HOLD_MS', 200))
PULL_MS = float(os.environ.get('PULL_MS', 12))
WX, WZ, CEIL = int(280 * TRAY), int(180 * TRAY), 280   # ceiling at the top edge of the default view
# contact groups per body against the tray: floor and ceiling as fixed planes, and the two
# opposite walls of each axis as ONE group whose normal faces away from the nearer wall
# (a body can't touch both at once): 4 groups instead of 6
WALLS = {'X': 0, 'Z': 2}
PLANES = {  # name: (normal into the tray, point on plane)
    'F': ((0, -1, 0), (0, 0, 0)), 'C': ((0, 1, 0), (0, -CEIL, 0)),
    'L': ((1, 0, 0), (-WX, 0, 0)), 'R': ((-1, 0, 0), (WX, 0, 0)),
    'B': ((0, 0, 1), (0, 0, -WZ)), 'N': ((0, 0, -1), (0, 0, WZ)),
}

# camera (must match the CSS transform on .cam exactly; picking unprojects through it)
VIEW_W, VIEW_H = 900, 560
PERSP = 1500.0
TILT = -28.0            # degrees, rotateX
CAM_TY = 95.0           # translateY, world units
CAM_DIST = -260.0       # translateZ(-DIST); negative pulls the camera in

BODIES = [
    dict(k='box', h=(25, 25, 25), col='#f2b134'),
    dict(k='box', h=(25, 25, 25), col='#ed6a5a'),
    dict(k='box', h=(36, 18, 18), col='#9b8cff'),
    dict(k='box', h=(62, 9, 32), col='#d6d3cc', dens=0.6),
    dict(k='sph', r=28, col='#5aa9e6'),
    dict(k='sph', r=22, col='#ff8fb1'),
    dict(k='sph', r=18, col='#7bd389'),
    dict(k='sph', r=24, col='#ff9f43'),
]
# BODIES_JSON=file replaces the 8 hand-made bodies (4 boxes, then 4 spheres) and, with "scenes", the hand-placed
# scenes: {"bodies": [{"k": "box", "h": [hx, hy, hz], "col": "#rgb"}, {"k": "sph", "r": r, …}, …],
# "scenes": {"name": [{"p": [x, y, z], "rot": […], "v": […], "w": […]}, …]}} (tools/bodies8.json, a test of this path)
_BJ = json.load(open(os.environ['BODIES_JSON'])) if os.environ.get('BODIES_JSON') else {}
if 'bodies' in _BJ:
    BODIES = _BJ['bodies']
# extra bodies (NBOX / NSPH environment knobs) for scaling tests and bigger scenes
_XBOX = [((20, 20, 20), '#e9c46a'), ((30, 15, 15), '#2a9d8f'), ((22, 22, 22), '#f4a261'), ((40, 10, 20), '#8ecae6'),
         ((18, 18, 18), '#e76f51'), ((26, 13, 26), '#b5838d'), ((24, 24, 24), '#90be6d'), ((34, 12, 17), '#c3aed6')]
_XSPH = [(20, '#43aa8b'), (16, '#f9c74f'), (26, '#577590'), (14, '#f94144'), (21, '#f8961e'), (18, '#9d4edd'),
         (23, '#4cc9f0'), (15, '#ffafcc')]
for j in range(int(os.environ.get('NBOX', 8)) - 4):
    hh_, c_ = _XBOX[j % len(_XBOX)]
    BODIES.insert(4 + j, dict(k='box', h=hh_, col=c_))
for j in range(int(os.environ.get('NSPH', 8)) - 4):
    r_, c_ = _XSPH[j % len(_XSPH)]
    BODIES.append(dict(k='sph', r=r_, col=c_))
N = len(BODIES)
mass_props(BODIES, DENS)


# (quat, S: rigid3d.py)


SCENES = {
    'tower': [
        S(70, -25, 10), S(70, -75, 10, (0, 0.5, 0)), S(70, -118, 10, (0, 0.2, 0)), S(70, -145, 10, (0, -0.15, 0)),
        S(-220, -28, 40, v=(520, 0, -60)), S(-240, -22, -90, v=(430, 0, 110)), S(-160, -240, 70, v=(320, 0, -70)),
        S(230, -24, 130, v=(-320, 0, -260)),
    ],
    'rain': [
        S(-120, -200, -40, (0.4, 0.3, 0.9), w=(3, -2, 4)), S(-20, -255, 30, (1.1, 0.2, 0.5), w=(-4, 2, 1)),
        S(80, -225, -20, (0.2, 1.3, 0.7), w=(2, 5, -2)), S(30, -120, 10, (0.3, 0.6, 0.2), w=(1, -3, 2)),
        S(-180, -150, 80, v=(120, 0, -60)), S(150, -230, -90, v=(-100, 0, 50)), S(190, -100, 100),
        S(-60, -250, -100, v=(40, 0, 80)),
    ],
    'calm': [
        S(-200, -25, -60, (0, 0.3, 0)), S(-60, -25, 60, (0, 0.9, 0)), S(80, -18, -60, (0, 0.5, 0)), S(150, -9, 80, (0, 0.2, 0)),
        S(-200, -28, 100), S(0, -22, -120), S(220, -18, -120), S(240, -24, 40),
    ],
    'pair': [
        S(0, -25, 0), S(-200, -25, 100), S(-200, -18, -100), S(150, -9, 100),
        S(52, -28, 0), S(200, -22, -120), S(220, -18, 0), S(-60, -24, -120),
    ],
    'stack': [
        S(-60, -25, 0), S(-60, -75, 0), S(-60, -118, 0), S(-60, -145, 0),
        S(-200, -28, -100), S(120, -22, 60), S(200, -18, -80), S(60, -24, -120),
    ],
    'field': [],    # every body at rest on the floor, shelf-packed (the sparse-regime benchmark scene)
}
for _k, _v in _BJ.get('scenes', {}).items():
    SCENES[_k] = [S(*o['p'], o.get('rot', (0, 0, 0)), o.get('v', (0, 0, 0)), o.get('w', (0, 0, 0))) for o in _v]
import random as _rnd


def _field():
    """shelf-pack all bodies on the floor, axis-aligned, so the whole scene starts asleep; what doesn't
    fit is dropped from just above the pile"""
    fp = []
    for i, b in enumerate(BODIES):
        w, d, hgt = (2 * b['h'][0], 2 * b['h'][2], b['h'][1]) if b['k'] == 'box' else (2 * b['r'],) * 2 + (b['r'],)
        fp.append((i, w, d, hgt))
    fp.sort(key=lambda t: -t[2])
    GAP = float(os.environ.get('FIELD_GAP', 6))
    res = [None] * N
    x, z, rowd = -WX + GAP, -WZ + GAP, 0
    rest = []
    for i, w, d, hgt in fp:
        if x + w > WX - GAP:
            x, z, rowd = -WX + GAP, z + rowd + GAP, 0
        if z + d > WZ - GAP:
            rest.append((i, w, d, hgt)); continue
        res[i] = S(x + w / 2, -hgt, z + d / 2)
        x += w + GAP; rowd = max(rowd, d)
    rng = _rnd.Random(11)
    for k, (i, w, d, hgt) in enumerate(rest):
        res[i] = S(rng.uniform(-WX + w, WX - w), -90 - 70 * (k // 12), rng.uniform(-WZ + d, WZ - d))
    return res


def _extend(scene, name):
    """place bodies beyond the hand-made 8: resting on a non-overlapping grid clear of the hand-placed
    ones; once the floor is full, further layers are dropped from a little above, offset by half a
    cell ('rain' drops everything from random heights)"""
    if name == 'field':
        return _field()
    rng = _rnd.Random(7 + len(name))
    base = list(scene)
    order = [i for i, b in enumerate(BODIES) if b['k'] == 'box'] + [i for i, b in enumerate(BODIES) if b['k'] == 'sph']
    hand_box, hand_sph = base[:4], base[4:]
    res = [None] * N
    bi = si = 0
    SP = 66
    xs = [-231 + SP * c for c in range(8)]
    zs = [-132 + SP * r for r in range(5)]
    layer0 = [(x, z) for z in zs for x in xs]
    if name != 'rain':     # keep clear of the hand-placed bodies
        layer0 = [(x, z) for x, z in layer0 if all(math.hypot(x - b_[0], z - b_[2]) > 75 for b_ in base)]
    rng.shuffle(layer0)
    up = [(x + SP / 2, z + SP / 2) for z in zs[:-1] for x in xs[:-1]]
    rng.shuffle(up)
    slots = [(x, z, 0) for x, z in layer0] + [(x, z, 1 + k // len(up)) for k in range(4 * len(up)) for x, z in [up[k % len(up)]]]
    rslots = [(x, z) for z in (-120, -40, 40, 120) for x in (-220, -150, -80, 80, 150, 220)]
    _rnd.Random(7 + len(name)).shuffle(rslots)
    k = 0
    for i in order:
        b = BODIES[i]
        if b['k'] == 'box' and bi < 4:
            res[i] = hand_box[bi]; bi += 1; continue
        if b['k'] == 'sph' and si < 4:
            res[i] = hand_sph[si]; si += 1; continue
        if name == 'rain':
            # the original 24 drop columns; beyond those, a second set offset by half a column, higher up
            x, z = rslots[k % len(rslots)]
            if k >= len(rslots):
                x, z = x + 35, z + 40
            hgt = -60 - 190 * rng.random() if k < len(rslots) else -120 - 140 * rng.random()
            k += 1
            res[i] = S(x * 0.8, hgt, z * 0.8, (rng.random() * 3, rng.random() * 3, rng.random() * 3),
                       w=(rng.uniform(-3, 3), rng.uniform(-3, 3), rng.uniform(-3, 3)))
            continue
        x, z, lay = slots[k]; k += 1
        if False:
            pass
        else:
            hy = b['h'][1] if b['k'] == 'box' else b['r']
            res[i] = S(x, -hy - 75 * lay, z, (0, rng.random(), 0))
    return res


SCENES = {k: _extend(v, k) for k, v in SCENES.items()}
if os.environ.get('SCENE'):
    k0 = os.environ['SCENE']
    SCENES = {k0: SCENES[k0], **{k: v for k, v in SCENES.items() if k != k0}}
SCENE_NAMES = [k for k in SCENES if k in os.environ.get('SCENE_LIST', 'tower,rain,stack').split(',') or k == os.environ.get('SCENE')]

FIELDS = ['x', 'y', 'z', 'qw', 'qx', 'qy', 'qz', 'vx', 'vy', 'vz', 'wx', 'wy', 'wz']
RANGES = dict(x=(-420, 420), y=(-760, 200), z=(-420, 420), qw=(-1, 1), qx=(-1, 1), qy=(-1, 1), qz=(-1, 1),
              vx=(-5000, 5000), vy=(-5000, 5000), vz=(-5000, 5000), wx=(-150, 150), wy=(-150, 150), wz=(-150, 150))


g = Gen()
PE, P3E = g.PE, g.P3E


# (the vector algebra on expression strings: rigid3d.py)

# ---- time ----------------------------------------------------------------------
# Everything that changes every pass even when the whole scene sleeps (the clock, the time
# registers, the pointer, the camera yaw) is kept NON-inherited on #LS, or zeroed there: then a
# sleeping scene leaves the solver levels' inherited data unchanged and they aren't restyled.
g.reg('now', inherits=False)
for c in ['gy', 'att', 'sx', 'sy', 'kick', 'rst', 'sxg', 'syg', 'yawg', 'tk', 'tm', 'tdx', 'tdy', 'tgi', 'tdxg', 'tdyg', 'tgig', 'held', 'tst', 'tstg', 'trz']:
    g.reg(c)
for c in ['tgx', 'tgy', 'fox', 'foy', 'tmv']:   # touch input, on #TI only
    g.reg(c, inherits=False)
for i in range(N):
    for fl in FIELDS:
        g.reg(f'i{fl}{i}')
        g.reg(f'{fl.upper()}{i}')
TP, DB = g.reg('TP', inherits=False), g.reg('DB', inherits=False)
for _n in ('raw', 'avail', 'consE', 'NTP', 'NDB'):
    g.reg(_n, inherits=False)
live = g.reg('live', inherits=False, syntax='<integer>')   # used on #LS only: the levels see ac/as
g.reg('any', syntax='<integer>')
FFQ = os.environ.get('FFQ', '1') == '1'   # Firefox-only rules: the re-match clock (see #LM below) and the names
if FFQ:
    g.reg('ffk')
g.reg('mix', syntax='<integer>')
g.reg('anyrd', syntax='<integer>')
g.reg('GIr', syntax='<integer>')
g.reg('pick', syntax='<integer>')
g.reg('tpk', syntax='<integer>')
g.reg('tho', syntax='<integer>')
# sleeping: a body still for SLEEP_K passes stops being simulated until something wakes it
SLEEP_K = int(os.environ.get('SLEEP_K', 45))
SLEEP_DX, SLEEP_DA = 0.03, 0.0008
GYP = g.reg('GYP')
register_body_flags(g, N)     # (sleep counter and flags; the gates AW, AS: rigid3d.py)
LS_TIME = time_budget(STEP) + '--tk:calc(var(--now) * var(--kick));--sx:0;--sy:0;--yaw:0;'
h = f(STEP)
L0, L1, LC, L2, LF = 0, 1, 1, 2, 3   # (LC: formerly a separate level for box/box corner tests)

cur = {i: {fl: V(f'{fl.upper()}{i}') for fl in FIELDS} for i in range(N)}

# ---- mouse ray (L0, only while pressed) -----------------------------------------
AT = 'att'
GI, GOX, GOY, GOZ, GT = (g.reg(n) for n in ('GI', 'GOX', 'GOY', 'GOZ', 'GT'))
ct, st_ = math.cos(math.radians(TILT)), math.sin(math.radians(TILT))
cyw = g.P('cyw', 'cos(var(--yawg))', 0, AT)
syw = g.P('syw', 'sin(var(--yawg))', 0, AT)
# camera space: eye (0,0,PERSP), dir (sx, sy, -PERSP); undo translate, then rotateX(-t), rotateY(-yaw)
oc = (0.0, -CAM_TY, PERSP + CAM_DIST)
o_y = oc[1] * ct + oc[2] * st_
o_z1 = -oc[1] * st_ + oc[2] * ct
d_y = f"(var(--syg) * {f(ct)} + {f(-PERSP * st_)})"
d_z1 = f"(-1 * var(--syg) * {f(st_)} + {f(-PERSP * ct)})"
RO = g.P3('ro', (f'-1 * {f(o_z1)} * {syw}', f(o_y), f'{f(o_z1)} * {cyw}'), 0, AT)
RD = g.P3('rd', (f'var(--sxg) * {cyw} - {d_z1} * {syw}', d_y, f'var(--sxg) * {syw} + {d_z1} * {cyw}'), 0, AT)

# ---- predict + rotation matrices + broadphase (L0) ------------------------------
B = {}
M = model(globals())     # (what rigid3d.py's stages read)
for i, b in enumerate(BODIES):
    c = cur[i]
    kx = f'2600 * sin(var(--tk) * 23 + {f(i * 2.1)})'
    kz = f'2600 * cos(var(--tk) * 19 + {f(i * 1.3)})'
    damp = f'(1 - {LIN_DAMP} * {h})'
    # the cheap common case; grabbing (att) and shaking (kick) declare fuller alternatives in
    # blocks that come later in the cascade
    acc0 = ('0', 'var(--gy)', '0')
    accG = ('var(--gax)', 'var(--gy) + var(--gay)', 'var(--gaz)')
    accK = (kx, 'var(--gy) - 2600', kz)
    vexp = lambda acc: tuple(f"({c['v' + a]} + ({e}) * {h}) * {damp}" if not is0(e) else f"{c['v' + a]} * {damp}"
                             for a, e in zip('xyz', acc))
    vel = g.P3(f'u{i}', vexp(acc0), L0, AW(i))
    for a, e in zip('xyz', vexp(accG)):
        g.A(f'u{i}{a}', e, L0, ('GIr', i + 1))
    for a, e in zip('xyz', vexp(accK)):
        g.A(f'u{i}{a}', e, L0, ('kick', 1))
    om = g.P3(f'o{i}', tuple(f"{c['w' + a]} * {f(1 - ANG_DAMP * STEP)}" for a in 'xyz'), L0, AW(i))
    for a in 'xyz':
        g.A(f'o{i}{a}', f"({c['w' + a]} + var(--gal{a}) * {h}) * {f(1 - (ANG_DAMP + 3) * STEP)}", L0, ('GIr', i + 1))
    pos = g.P3(f'p{i}', tuple(f"{c[a]} + {v} * {h}" for a, v in zip('xyz', vel)), L0, AW(i))
    for a in 'xyz':
        g.A(f'p{i}{a}', c[a], L0, AW(i, 0))
    q, col = predict_orientation(M, i, c, om)
    d = dict(v=vel, o=om, p=pos, q=q, X=tuple(c[a] for a in 'xyz'))
    if col:
        d['col'] = col
    B[i] = d

boxes = [i for i, b in enumerate(BODIES) if b['k'] == 'box']
CORN = [(sx, sy, sz) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]

groups = broadphase(M)    # (rigid3d.py: body/plane and pair flags, neighbourhood digests)
# ---- grab (L0, gated on the pointer being down) ----------------------------------
# Two phases. Picking (pointer down, nothing held yet: --pick at #LS) ray-casts every body once and
# latches the hit (GI = body, GT = ray parameter, GO = offset in the body's frame). Holding (GIr > 0)
# only reads the held body's state, through blocks gated on its index: no per-body work at all.
GRAB_K, GRAB_C, GRAB_AMAX = 1400.0, 55.0, 40000.0
PK = ('pick', 1)
# rotation of the CURRENT state (not the predicted one: that depends on the grab torque,
# which would make a dependency cycle and invalidate the whole chain)
tvals, CC = ray_cast(M, RO, RD, PK)
tmin = g.P('gtm', f"min({', '.join(tvals)})", 0, PK)
anyhit = f'sign(max(0, 100000000 - {tmin}))'
pick = g.P('gpick', f"{anyhit} * (" + ' + '.join(f'{i + 1} * sign(max(0, {tmin} + 0.001 - {t}))' for i, t in enumerate(tvals)) + ')', 0, PK)
# a press that hits nothing latches N + 1 ("missed") so the ray isn't cast again until release
G = g.P('G', f'var(--GIr) + (1 - sign(var(--GIr))) * ({pick} + (1 - sign({pick})) * {N + 1})', 0, AT)
eqs = [g.P(f'eq{i}', f'1 - min(1, abs({pick} - {i + 1}))', 0, PK) for i in range(N)]
# Touch (--tm: 1, ARCHITECTURE.md "Touch"): the body comes from the handle the finger is on (--tgig = index + 1, never
# 0 while att is 1), and the latched "offset" GO is the body's centre in world coordinates, the anchor the drag is added
# to. No ray is cast: --pick is 0 in touch mode, --tpk replaces it.
TPK, THO = ('tpk', 1), ('tho', 1)
g.A('gpick', 'var(--tgig)', 0, TPK)
for i in range(N):
    g.A(f'eq{i}', f'1 - min(1, abs({pick} - {i + 1}))', 0, TPK)
sel = lambda terms: add(*(mul(e, t) for e, t in zip(eqs, terms) if not is0(t)))
# the pick pass latches where the ray hit and the hit point in the body's frame
tG = g.P('gtG', GT, 0, AT)
g.A('gtG', sel(tvals), 0, PK)
hitp = tuple(add(r, mul(tG, dv)) for r, dv in zip(RO, RD))
pGp = tuple(sel([cur[i][a] for i in range(N)]) for a in 'xyz')
colGp = [tuple(sel([CC[i][k][r] if BODIES[i]['k'] == 'box' else '0' for i in range(N)]) for r in range(3)) for k in range(3)]
isboxp = sel(['1' if b['k'] == 'box' else '0' for b in BODIES])
off = [g.P(f'gof{k}', prev, 0, AT) for k, prev in enumerate((GOX, GOY, GOZ))]
# touch: the ray's derivatives along the screen's x and y at the current yaw (unit, orthogonal): the axes of the
# camera-facing plane a handle measures the drag on
EX = (cyw, '0', syw)
EY = (f'{f(st_)} * {syw}', f(ct), f'{f(-st_)} * {cyw}')
for k in range(3):
    g.A(f'gof{k}', f'{isboxp} * {dot(colGp[k], vsub(hitp, pGp))}', 0, PK)
    # (resize handles: the centre less the drag so far, so a re-grab after a pause carries on from where the body is)
    # (--trz: 1 with resize handles)
    g.A(f'gof{k}', sub(pGp[k], mul('var(--trz)', add(mul('var(--tdxg)', EX[k]), mul('var(--tdyg)', EY[k])))) if RZ_ON else pGp[k], 0, TPK)
# holding: the held body's state, declared by the one block whose index matches
HOLD = ['gpx', 'gpy', 'gpz', 'gqw', 'gqx', 'gqy', 'gqz', 'gvx', 'gvy', 'gvz', 'gwx', 'gwy', 'gwz', 'gim', 'gii0', 'gii1', 'gii2', 'giso', 'gimx']
for i, b in enumerate(BODIES):
    c = cur[i]
    vals = [c['x'], c['y'], c['z']] + ([c['qw'], c['qx'], c['qy'], c['qz']] if b['k'] == 'box' else ['1', '0', '0', '0']) + \
        [c['vx'], c['vy'], c['vz'], c['wx'], c['wy'], c['wz'], f(b['im'])] + \
        ([f(b['ii'][k]) for k in range(3)] if b['k'] == 'box' else ['0', '0', '0']) + \
        ['0' if b['k'] == 'box' else f(b['ii'][0]), f(max(b['ii']))]
    for nm, v in zip(HOLD, vals):
        (g.P if i == 0 else g.A)(nm, v, 0, ('GIr', i + 1))
hv = {nm: V(nm) for nm in HOLD}
pG = (hv['gpx'], hv['gpy'], hv['gpz'])
RG = rot_of(hv['gqw'], hv['gqx'], hv['gqy'], hv['gqz'])
colG = [tuple(g.P(f'gc{k}{r}', RG[r][k], 0, AT) for r in range(3)) for k in range(3)]
r = g.P3('grr', tuple(add(*(mul(off[k], colG[k][a]) for k in range(3))) for a in range(3)), 0, AT)
for a in 'xyz':     # touch grabs the centre
    g.A(f'grr{a}', '0', 0, THO)
gp = g.P3('Ngw', tuple(add(pG[a], r[a]) for a in range(3)), 0, AT)
target = g.P3('gtg', tuple(add(o, mul(tG, dv)) for o, dv in zip(RO, RD)), 0, AT)
# touch: the anchor plus the drag, which the handle measured in world units on the camera-facing plane through the body
for k, a in enumerate('xyz'):
    g.A(f'gtg{a}', add(off[k], mul('var(--tdxg)', EX[k]), mul('var(--tdyg)', EY[k])), 0, THO)
vG = (hv['gvx'], hv['gvy'], hv['gvz'])
wG = (hv['gwx'], hv['gwy'], hv['gwz'])
vp = tuple(add(v, c) for v, c in zip(vG, cross(wG, r)))
imG = hv['gim']
iiG = [hv['gii0'], hv['gii1'], hv['gii2']]
weff = f"({imG} + ({dot(r, r)}) * ({hv['gimx']}))"
# (resize handles: no pull while the finger is still, --tstg: a finger that lifted mid-throw leaves the body its speed)
_pull = ' * (1 - var(--tstg))' if RZ_ON else ''
F = g.P3('gF', tuple(f'clamp(-{GRAB_AMAX}, {GRAB_K} * {sub(tg, gq)} - {GRAB_C} * {v}, {GRAB_AMAX}) / {weff}{_pull}'
                     for tg, gq, v in zip(target, gp, vp)), 0, AT)
for a, Fa in zip('xyz', F):
    g.P(f'ga{a}', f'{Fa} * {imG}', 0, AT)
tau = g.P3('gtau', cross(r, F), 0, AT)
# world inverse inertia: boxes via their axes, spheres are isotropic
tb = [g.P(f'gtb{k}', dot(colG[k], tau), 0, AT) for k in range(3)]
for a, ax in zip(range(3), 'xyz'):
    g.P(f'gal{ax}', add(*(mul(mul(iiG[k], tb[k]), colG[k][a]) for k in range(3)), mul(hv['giso'], tau[a])), 0, AT)
# tether: project the grab point to the screen for a 2D line to the pointer
x1 = f'({gp[0]} * {cyw} + {gp[2]} * {syw})'
z1 = f'(-1 * {gp[0]} * {syw} + {gp[2]} * {cyw})'
y3 = f'({gp[1]} * {f(ct)} - {z1} * {f(st_)} + {f(CAM_TY)})'
z3 = f'({gp[1]} * {f(st_)} + {z1} * {f(ct)} - {f(CAM_DIST)})'
g.P('Ngsx', f'{x1} * {f(PERSP)} / ({f(PERSP)} - {z3})', 0, AT)
g.P('Ngsy', f'{y3} * {f(PERSP)} / ({f(PERSP)} - {z3})', 0, AT)
# the overlay's pointer end: the pointer, or with touch the target projected to the screen
g.P('Nosx', 'var(--sxg)', 0, AT)
g.P('Nosy', 'var(--syg)', 0, AT)
x1 = f'({target[0]} * {cyw} + {target[2]} * {syw})'
z1 = f'(-1 * {target[0]} * {syw} + {target[2]} * {cyw})'
y3 = f'({target[1]} * {f(ct)} - {z1} * {f(st_)} + {f(CAM_TY)})'
z3 = f'({target[1]} * {f(st_)} + {z1} * {f(ct)} - {f(CAM_DIST)})'
g.A('Nosx', f'{x1} * {f(PERSP)} / ({f(PERSP)} - {z3})', 0, THO)
g.A('Nosy', f'{y3} * {f(PERSP)} / ({f(PERSP)} - {z3})', 0, THO)

# Gauss-Seidel schedule (rigid3d.py): batch 0 = every body's planes, then round-robin rounds in which each body
# meets at most one other, each batch its own element (level LB + batch)
M.sched = schedule(M)
LB, SCHED, PLANE_LEV, PAIR_LEV = M.sched.LB, M.sched.SCHED, M.sched.PLANE_LEV, M.sched.PAIR_LEV

# ---- narrowphase (L1), touch flags, the solve (rigid3d.py: one element per Gauss-Seidel batch) -----------
M.groups = groups
_solve = M.solve = contacts(M)
NBT, LF, LFIN, Kfin = _solve.NBT, _solve.LF, _solve.LFIN, _solve.Kfin

# final state per body (rigid3d.py)
new = final_state(M)
body_writeback(M, new, LF, FIELDS, SLEEP_K)     # (rigid3d.py: N* and the sleep counter)
g.P('NGI', '(1 - var(--rst)) * var(--G)', LF)
for k, nm in enumerate(('NGOX', 'NGOY', 'NGOZ')):
    g.P(nm, V(f'gof{k}'), LF)
g.P('NGT', V('gtG'), LF)
g.P('NGYP', 'var(--gy)', LF)
NLEV = g.levels

REGS = [('TP', 'NTP', 0, 100), ('DB', 'NDB', 0, 0.1), ('GI', 'NGI', 0, N + 1), ('GOX', 'NGOX', -800, 800),
        ('GOY', 'NGOY', -800, 800), ('GOZ', 'NGOZ', -800, 800), ('GT', 'NGT', 0, 4), ('GYP', 'NGYP', -2000, 2000)]
REGS += body_registers(N, FIELDS, RANGES, SLEEP_K)

# ---- inliner, minimal inheritance, shared names (rigid3d.py) -----------------------------
decl_level = optimize(M)

# ---- emit ----------------------------------------------------------------------------
out = []
w = out.append
w(lbl.section('Registered properties', f'the {N}-body engine: every value it computes, with its syntax, inheritance and initial value'))
out.extend(property_css(g))
w(lbl.section('Clock and register keyframes', '--now counts 0 to 100 every 100 s; one keyframes rule per register maps its view timeline onto its value range'))
out.extend(register_keyframes(REGS))
# #LS reads the state registers; #LT, inside it, runs the clock and the time budget. In a sleeping
# scene the state registers don't move, so #LS isn't restyled at all; #LT is (every pass, for the
# clock), but nothing it passes down changes: the levels below are left alone.
names = [f'q{ri}' for ri in range(2, len(REGS))]
tl = [f'--t{ri}' for ri in range(2, len(REGS))]
w(lbl.section('Pointer gating (#RB, .rz)', 'the pointer, camera yaw and touch drag reach the solver only while a body is held'))
w(f'#RB{{--sxg:calc(var(--sx) * var(--att));--syg:calc(var(--sy) * var(--att));--yawg:calc(var(--yaw) * var(--att));'
  '--tdxg:calc(var(--tdx) * var(--att));--tdyg:calc(var(--tdy) * var(--att));--tgig:calc(var(--tgi) * var(--att));--tstg:calc(var(--tst) * var(--att))}')
w('.rt,.rt *{--NTP:inherit;--NDB:inherit}.rz{--sx:0;--sy:0;--yaw:0;--tdx:0;--tdy:0;--tgi:0;--tst:0}')
w(lbl.section('State read-back (#LS)', 'animates the registers into each body\'s state; sleep and wake flags'))
w('#LS{')
w(f'animation-name:{",".join(names)};')
w(f'animation-duration:{",".join(["auto"] * len(names))};')
w(f'animation-iteration-count:1;')
w('animation-timing-function:linear;animation-fill-mode:both;')
w(f'animation-timeline:{",".join(tl)};')
w('--GI:0;--GOX:0;--GOY:0;--GOZ:0;--GT:0;--sx:0;--sy:0;--yaw:0;')
w('--GIr:calc(round(var(--GI)));--pick:calc(var(--att) * (1 - sign(var(--GIr))) * (1 - var(--tm)));'
  '--tpk:calc(var(--att) * (1 - sign(var(--GIr))) * var(--tm));--tho:calc(var(--att) * var(--tm));')
for i in range(N):
    out.extend(body_readback(i, FIELDS))
    # awake unless still for SLEEP_K passes; shake, reset, a gravity change or grabbing wakes it
    # (SC and GYP come back from their registers a hair off, so they're compared with a margin of 0.5: see NSC)
    w(f'--SC{i}:var(--isc{i}, 0);--aw{i}:calc(min(1, sign(max(0, {SLEEP_K + 0.5} - var(--SC{i}))) + var(--kick) + var(--rst) + '
      f'sign(max(0, abs(var(--gy) - var(--GYP)) - 0.5)) + 1 - min(1, abs(var(--GI) - {i + 1}))));'
      f'--nr{i}:calc(sign(max(0, {SLEEP_K - 0.5} - var(--SC{i}))));--mf{i}:calc(sign(max(0, 1.5 - var(--SC{i}))));')
w('--any:calc(sign(' + ' + '.join(f'var(--aw{i})' for i in range(N)) + '));')
w('--GYP:var(--gy);}')
w(lbl.section('Clock and time budget (#LT)', 'the clock and the time bank: whether this pass advances time by one step, and which bodies it simulates'))
w('#LT{animation-name:clk,q0,q1;animation-duration:100s,auto,auto;animation-iteration-count:infinite,1,1;'
  'animation-timing-function:linear;animation-fill-mode:both;animation-timeline:auto,--t0,--t1;')
w('--TP:var(--now);--DB:0;' + LS_TIME)
for i in range(N):
    w(f'--ac{i}:calc(var(--aw{i}) * var(--live));--as{i}:calc((1 - var(--aw{i})) * var(--live) * var(--any));'
      f'--rd{i}:calc(var(--ac{i}) * (1 - var(--nr{i})));')
# something awake and something asleep / some body ready to sleep: the neighbourhood digests are needed
w('--mix:calc(var(--live) * var(--any) * sign(' + ' + '.join(f'1 - var(--aw{i})' for i in range(N)) + '));')
w('--anyrd:calc(sign(' + ' + '.join(f'var(--rd{i})' for i in range(N)) + '));')
w('}')
blocks = OrderedDict()
for lev, gate, name, expr in g.decl:
    blocks.setdefault((lev, gate), []).append(f'--{name}:calc({_simplify(expr) if SIMPLIFY else expr})')
# reset overrides must come last in the cascade
_ord_key = lambda kv: 1.2 if isinstance(kv[0][1], tuple) and kv[0][1][0] == 'GIr' else \
    {('att', 1): 1, ('tho', 1): 1.1, ('pick', 1): 1.5, ('tpk', 1): 1.6, ('kick', 1): 2, ('rst', 1): 3}.get(kv[0][1], 0)
_ord = sorted(blocks.items(), key=_ord_key)
# Named gates (rigid3d.make_rule): a rule owned by body i, or by a pair whose lower index is i, names container b<i>
OWNLEV = int(os.environ.get('OWNLEV', 999))
# (off by default: Firefox's style(--flag) is true whenever a registered flag has a value, i.e. always; Chrome's
# style(--flag: 1) costs within the noise at 48 bodies)
BOOLQ = os.environ.get('BOOLQ', '0') == '1'
_rule = make_rule(g, decl_level, os.environ.get('OWNSET', '01234'), OWNLEV, BOOLQ)
# the blocks in cascade order: what every step computes, a section per stage of the step, then the input overrides
# (reset last). Each section is a stylesheet of its own on the published pages (build3d.py SHEETS). A rule only ever
# matches its own level (#L<lev>), so grouping the step's blocks by level keeps each level's order.
_GROUPS = {1: 'Grab: pointer down', 1.1: 'Touch hold', 1.2: 'Holding: the held body\'s state, one block per body',
           1.5: 'Pick: the ray cast on the first pass of a press', 1.6: 'Touch pick', 2: 'Shake', 3: 'Reset (last in the cascade)'}


_step = OrderedDict((lev, []) for lev in range(NLEV))
for (lev, gate), ds in _ord:
    if _ord_key(((lev, gate), ds)) == 0:
        _step[lev].append(_rule(lev, gate, ds))
assert LFIN == NLEV - 1, (LFIN, NLEV)
w(lbl.section('Predict and broadphase (#L0)', 'the solver\'s first level'))
out.extend(_step[0])
w(lbl.section('Narrowphase (#L1)', 'the contacts of each near pair and plane'))
out.extend(_step[1])
# the Gauss–Seidel batches, cut into runs of levels of about SOLVE_SHEET bytes each (a stylesheet each: 64 bodies'
# batches are 26 MB, and Cloudflare serves at most 25 MiB per file)
_bsz = [sum(len(r) + 1 for r in _step[lev]) for lev in range(LB, LFIN)]
_nrun = max(1, -(-sum(_bsz) // int(float(os.environ.get('SOLVE_SHEET', 10e6)))))
_cuts, _acc = [LB], 0
for lev, sz in zip(range(LB, LFIN), _bsz):
    if _acc >= sum(_bsz) * len(_cuts) / _nrun and lev > _cuts[-1]:
        _cuts.append(lev)
    _acc += sz
for lo, hi in zip(_cuts, _cuts[1:] + [LFIN]):
    w(lbl.section(f'Gauss–Seidel batches (#L{lo}–#L{hi - 1})', f'batches {lo - LB}–{hi - LB - 1} of {NBT}, one per level: '
                  + ('batch 0 every body against the tray planes, then ' if lo == LB else '')
                  + 'round-robin rounds in which each body meets at most one other'))
    for lev in range(lo, hi):
        out.extend(_step[lev])
w(lbl.section(f'Next state (#L{LFIN})', 'the solver\'s last level: the state the registers are written from'))
out.extend(_step[LFIN])
w(lbl.section('Input overrides', 'grab, touch, pick, shake and reset: blocks that replace the step\'s values while they apply, after every step rule'))
_grp = None
for (lev, gate), ds in _ord:
    _k = _ord_key(((lev, gate), ds))
    if _k == 0:
        continue
    if _k != _grp:
        _grp = _k
        w(lbl.group(_GROUPS[_k]))
    w(_rule(lev, gate, ds))
w(lbl.section('Container names (named gates)', 'body i\'s rules name container bi, which the levels carry only while it is awake or near an awake body'))
w(container_names(N))
if FFQ:
    # Without if() (Firefox; Safari before 27.x) every body is always named. The names only let a sleeping
    # neighbourhood's rules be skipped unevaluated; with all of them present every rule evaluates its own gate, with
    # the same result. Without this the --A are the if() text, container-name is invalid and no named rule matches.
    w('@supports not (width: if(style(--x: 1): 1px; else: 2px)){#L0{' + ''.join(f'--A{i}:b{i};' for i in range(N)) + '}}')
# every level carries the names, so a named rule always resolves to its parent (Chrome only forces
# a re-match of rules that depend on a style container for that container's children)
w(','.join(f'#L{l}' for l in range(NLEV)) + '{container-name:var(--AN)}#L1{--sxg:0;--syg:0;--yawg:0;--tdxg:0;--tdyg:0;--tgig:0;--tstg:0}')
# Firefox only (FFQ): Gecko doesn't re-match rules that depend on a style container when the container's value
# changed through an animation (and every state value here comes from one), so the gates would keep their first
# result. It re-matches the whole subtree of a size container whose size changed: #LM's content box follows the clock
# while anything is awake (two incommensurate periods, so it changes every frame) and stays put once all sleep.
# (Changing only its padding, i.e. its content box, doesn't trigger the re-match: the frame's size must change.) #LW
# then takes the arena's size again (--u is the arena's width / VW), so the grab overlay on #L0, positioned in
# percentages of it, stays put. Chrome never sees it: a size container there would move the subtree's style recalc
# into layout.
if FFQ:
    w(lbl.group('Firefox only: the size-container clock that re-matches the gates (#LM, #LW)'))
    w('@supports (-moz-appearance: none){#LT{--ffk:calc(var(--any) * var(--now))}'
      '#LM{container-type:size;right:auto;bottom:auto;width:calc(1000px + mod(var(--ffk) * 6000, 600) * 1px);'
      'height:calc(1000px + mod(var(--ffk) * 6000, 583) * 1px)}'
      f'#LW{{right:auto;bottom:auto;width:calc({VIEW_W} * var(--u));height:calc({VIEW_H} * var(--u))}}}}')


def scene_decls(sn):
    # bodies placed at rest start asleep (sleep counter past the threshold): a big scene loads settled
    # -- only bodies actually touching the floor: anything placed above it (upper grid layers, hand-built
    # stacks) starts awake and settles on its own, else it would hang in mid-air until jostled
    rest = [sn != 'rain' and on_floor(SCENES[sn][i], BODIES[i]) for i in range(N)]
    # every body's start counter is declared in every scene's rule, 0 when it doesn't start asleep: the scene rules
    # cascade over the first scene's, so an undeclared counter kept that scene's value and bodies started asleep in
    # mid-air in the next scene (tools/floatcheck.js, tools/statcheck.py)
    return ';'.join(f'--i{fl}{i}:{f(val)}' for i in range(N) for fl, val in zip(FIELDS, canon(SCENES[sn][i]))) + \
        ''.join(f';--isc{i}:{SLEEP_K + 1 if rest[i] else 0}' for i in range(N))


# the scene's initial state lives on this engine's .ini element (not on #app, which restyles on
# every control change) and is picked by the scene radios
w(lbl.section('Scene start states (#INI)', 'every body\'s start state for each scene; the checked or pressed scene\'s rule wins'))
w(f'#INI{{{scene_decls(SCENE_NAMES[0])}}}')
for sn in SCENE_NAMES[1:]:
    w(f'#app:has(#sc-{sn}:checked) #INI{{{scene_decls(sn)}}}')
for sn in SCENE_NAMES:
    w(f'#app:has(#lb-{sn}:active) #INI{{{scene_decls(sn)}}}')
_rc, NREGEL, NTS = register_css(g, REGS, HS, lbl)     # (rigid3d.py: two registers per element, .ts scope wrappers)
out.extend(_rc)
PHYS_CSS = '\n'.join(out)

# ---- render ----------------------------------------------------------------------------
render_css, render_html, shadow_html = [], [], []
HD_PAD = 14     # touch handle radius = bounding radius + this (world units)
HD_L = 3000     # a handle scrolls up to this far from its rest offset (world units)
render_css.append(lbl.section('Bodies', 'each body\'s wrapper animates its pose from the registers\' timelines; boxes get six faces, spheres a disc'))
render_css.append(lbl.group('Pose keyframes'))
_hd_rz, _hd_sc = [], []     # (each handle's timelines, per kind of handle: emitted with the touch input below)
_pk, RIDX = pose_keyframes(REGS, N)     # (rigid3d.py: the pose's non-inherited props --Rx … --Rk, --Rg)
render_css.extend(_pk)
for i, b in enumerate(BODIES):
    render_css.append(lbl.group(f'Body {i}: {"box" if b["k"] == "box" else "sphere"}'))
    render_css.append(body_pose(i, b, RIDX, '#'))
    if b['k'] == 'box':
        # (.g: the same face in the body's projected shadow, art3d.py)
        _fc, faces = box_faces(i, b, '#', f',#w{i} .g{{fi}}')
        render_css.extend(_fc)
        inner = f'<div class="bd bx" id="b{i}">{faces}</div>'
        proj = '<i class="ps"><b class="pb">' + ''.join(f'<i class="g g{fi}"></i>' for fi in range(6)) + '</b></i>'
    else:
        render_css.append(f'#w{i}{{--r:{f(b["r"])}}}')
        # (.sxw: the sphere's surface as facets, for a textured art style; hidden unless one shows it: fx3d.py)
        inner = ('<i class="disc"></i><i class="sxw"><i class="sx">'
                 + ''.join(f'<b class="q{k}"></b>' for k in range(fx3d.SPHERE_FACES))
                 + f'</i></i><div class="bd sp" id="b{i}"><i class="eq"></i><i class="eq eq2"></i></div>')
        proj = '<i class="ps"><b class="pd"></b></i>'
    render_css.append(shadow_size(i, b, '#'))
    # (the shadow comes first: it cuts through its own body's lower faces, and Firefox doesn't split intersecting
    # planes as Chrome does but draws them in document order)
    # touch handle: a camera-facing disc over the body that a finger scrolls (ARCHITECTURE.md "Touch"); a little bigger
    # than the body, for fingers
    render_css.append(f'#h{i}{{--hr:{f(round(b["R"] + HD_PAD))}}}')
    _hd_rz.append(f'#h{i}>b>s>i{{view-timeline:--H{i}x x}}#h{i}>b>s>u{{view-timeline:--H{i}y y}}#h{i}>b>s>em{{view-timeline:--H{i}m x}}')
    _hd_sc.append(f'#h{i}{{scroll-timeline:--H{i}x x,--H{i}y y}}')
    # (.ps: the body's shadow projected along an art style's light, hidden unless the style shows it: art3d.py)
    render_html.append(f'<div class="bw" id="w{i}"><i class="sh" id="s{i}"></i>{proj}{inner}' + ('<input type="range" class="hf" tabindex="-1" aria-hidden="true">' if RZ_ON else '') + f'<i class="hd" id="h{i}"><b>' + ('<i></i><u></u>' if SC_ON else '') + ('<s><i></i><u></u><em></em></s>' if RZ_ON else '') + '</b></i></div>')
# box face lighting: world normal of face (axis k, sign) is sign * column k of R (generic rules,
# the same for every engine)
# (LAMS: each face's lighting term, for the art styles' own shading: art3d.py)
_bx, _bxf, LAMS = face_lighting(('var(--acc)', 55))
SHARED_CSS = [lbl.section('Box face lighting', 'shared by every engine: each face\'s colour from its world normal'), _bx, _bxf,
              # Safari 26 (WebKit before 318999@main, which also brought inherit(): hence the query) doesn't re-apply an
              # explicit `inherit` of a registered non-inherited custom property when the parent's value changes: the
              # element's style comes back from the matched declarations cache with the old value (bugs.webkit.org
              # 321094). .bd's rotation, .sh's height and the faces' colours stayed stale: bodies slid without turning
              # and snapped when something else restyled them. There the parent copies each value into an inherited
              # property and the child reads that (ARCHITECTURE.md §7); Chrome and Firefox keep the explicit inherit
              # (3x cheaper than inherited registered properties in every face, §3).
              lbl.section('WebKit: explicit inherit', 'before 318999@main: children read inherited copies instead (Safari 26)'),
              '@supports (-webkit-backdrop-filter: none) and (not (width: inherit(--x))){'
              '.bw{--Qi:var(--Ri);--Qj:var(--Rj);--Qk:var(--Rk);--Qg:var(--Rg);--Qy:var(--Ry)}'
              '.bd{--Ri:var(--Qi);--Rj:var(--Qj);--Rk:var(--Qk);--Rg:var(--Qg)}.sh{--Ry:var(--Qy)}'
              '.bx{' + ';'.join(f'--K{fi}:var(--k{fi})' for fi in range(6)) + '}'
              + ''.join(f'.bx .f{fi}{{--k{fi}:var(--K{fi})}}' for fi in range(6)) + '}']
# grab feedback, drawn flat over the scene in screen units (reads this engine's grab state)
render_css.append(lbl.section('Grab feedback (ring, pin, tether)', 'drawn flat over the scene in screen units'))
render_css.append("""#ENG .ring,#ENG .pin,#ENG .tether{position:absolute;left:50%;top:50%;pointer-events:none;opacity:clamp(0, (__NP1__ - var(--GIr)) * var(--GIr) * var(--att), 1)}
#ENG .ring{width:calc(16 * var(--u));height:calc(16 * var(--u));border:2px solid var(--acc);border-radius:50%;
  transform:translate(calc(var(--Nosx) * var(--u) - 50%),calc(var(--Nosy) * var(--u) - 50%))}
#ENG .pin{width:8px;height:8px;border-radius:50%;background:var(--acc);
  transform:translate(calc(var(--Ngsx) * var(--u) - 4px),calc(var(--Ngsy) * var(--u) - 4px))}
#ENG .tether{height:2px;background:var(--acc);transform-origin:0 50%;
  width:calc(hypot(var(--Nosx) - var(--Ngsx), var(--Nosy) - var(--Ngsy)) * var(--u));
  transform:translate(calc(var(--Ngsx) * var(--u)),calc(var(--Ngsy) * var(--u) - 1px))
    rotate(atan2(calc(var(--Nosy) - var(--Ngsy)), calc(var(--Nosx) - var(--Ngsx))))}""")
# Touch input (ARCHITECTURE.md "Touch"), only on touch screens. #TI sums the handles' offsets from rest (only the dragged
# one is off rest) into the drag --tdx/--tdy and the dragged body's index + 1, --tgi: one additive animation per handle
# and axis on the handle's timeline. The index is a step function, 0 within 0.6 units of rest.
# Resize handles (Blink; HANDLE=resize or auto): a handle is a resize box whose corner is the disc over the body; a finger in it makes Blink write the
# box's inline size, its size at the press plus the finger's travel unprojected onto the handle's plane
# (PaintLayerScrollableArea::Resize; the touch path swallows the whole touch: no :active, no scroll, no lift CSS can
# see). The box's used size is clamped, so every press starts from HD_L; .hd>b reads the raw size (width: inherit),
# .hd>b>s says whether it changed in the last HOLD_MS (a transition's delay holds a copy), and the subjects i and u sit
# where the view timelines read the travel (at rest while still). #TI: --tst = no change for PULL_MS (the engine pulls
# the body only while the finger moves).
# Scroller handles (other engines; HANDLE=scroll or auto): a handle is a scroller; #FO follows the sum by snapping to an area placed at it, but Chrome defers that
# re-snap while a scroll gesture is active, so #FO stands still while a finger drags and catches up in the frame the
# gesture ends: --held is "#FO lags the sum".
render_css.append(lbl.section('Touch input (#TS, #TI, #FO)', 'the handles\' offsets summed into the drag and the dragged body'))
render_css.append(lbl.group('Handles'))
_face = f'transform-style:flat;transform:rotateY(calc(var(--yaw) * -1rad)) rotateX({f(-TILT)}deg)'
_cmn = 'pointer-events:auto;user-select:none;-webkit-user-select:none;-webkit-tap-highlight-color:transparent;'
if RZ_ON:
    _W = f'{2 * HD_L - 1}px'
    _rc = 'calc(100% - var(--hr) * 1px)'
    render_css.append(
        '@property --zrx{syntax:"<length>";inherits:false;initial-value:0px}@property --zry{syntax:"<length>";inherits:false;initial-value:0px}'
        '@property --zrxd{syntax:"<length>";inherits:false;initial-value:0px}@property --zryd{syntax:"<length>";inherits:false;initial-value:0px}'
        '@property --zra{syntax:"<number>";inherits:true;initial-value:0}@property --zrm{syntax:"<number>";inherits:true;initial-value:0}'
        '@property --zrxm{syntax:"<length>";inherits:false;initial-value:0px}@property --zrym{syntax:"<length>";inherits:false;initial-value:0px}'
        + handle_css('@media (pointer:coarse){'
        f'.bw>.hd{{display:block;position:absolute;box-sizing:border-box;left:calc(var(--hr) * 1px - {HD_L}px);top:calc(var(--hr) * 1px - {HD_L}px);'
        f'width:{HD_L}px;height:{HD_L}px;min-width:{HD_L}px;max-width:{HD_L}px;min-height:{HD_L}px;max-height:{HD_L}px;'
        f'overflow:scroll;resize:both;touch-action:none;{_cmn}transform-origin:{_rc} {_rc};{_face};'
        f'clip-path:circle(calc(var(--hr) * 1px) at {_rc} {_rc})}}'
        # (.hf: an invisible range under the disc. Android hands a touch to the page only where something listens for
        # touches, and a range registers a (passive) listener; the handle above it takes the touch)
        '.bw>.hf{display:block;position:absolute;margin:calc(var(--hr) * -1px) 0 0 calc(var(--hr) * -1px);padding:0;border:0;'
        'width:calc(var(--hr) * 2px);height:calc(var(--hr) * 2px);opacity:0;-webkit-appearance:none;appearance:none;'
        f'clip-path:circle(50%);touch-action:none;pointer-events:auto;{_face}}}'
        '.hd::-webkit-scrollbar{width:calc(var(--hr) * 2px);height:calc(var(--hr) * 2px);background:transparent}'
        '.hd::-webkit-scrollbar-thumb,.hd::-webkit-scrollbar-corner,.hd::-webkit-resizer{background:transparent}'
        '.hd>b{display:block;position:absolute;left:0;top:0;width:inherit;height:inherit;container-type:size;visibility:hidden;pointer-events:none}'
        f'.hd>b>s{{display:block;--zrx:100cqw;--zry:100cqh;--zrxd:var(--zrx);--zryd:var(--zry);transition:--zrxd 0s {HOLD_MS:g}ms,--zryd 0s {HOLD_MS:g}ms;'
        '--zra:calc(sign(abs(var(--zrx) - var(--zrxd)) / 1px + abs(var(--zry) - var(--zryd)) / 1px))}'
        # (the same with PULL_MS: --zrm, "moving"; a transition starts only from a base-style change, so #TI can't
        # derive this from its animated drag: the subject em carries it, at rest or a full HD_L along)
        f'.hd>b>s{{--zrxm:var(--zrx);--zrym:var(--zry);transition:--zrxd 0s {HOLD_MS:g}ms,--zryd 0s {HOLD_MS:g}ms,--zrxm 0s {PULL_MS:g}ms,--zrym 0s {PULL_MS:g}ms;'
        '--zrm:calc(sign(abs(var(--zrx) - var(--zrxm)) / 1px + abs(var(--zry) - var(--zrym)) / 1px))}'
        # (s is the subjects' scroller, 1 px and without scrollbars, so where they read doesn't depend on the handle's
        # scrollbars: with a 1 px scrollport and subjects 2 HD_L - 1 wide, progress = (HD_L - travel) / (2 HD_L))
        '.hd>b>s{position:absolute;left:0;top:0;width:1px;height:1px;overflow:hidden}'
        f'.hd>b>s>i,.hd>b>s>u,.hd>b>s>em{{display:block;position:absolute}}'
        f'.hd>b>s>em{{top:0;height:1px;width:{_W};left:calc(var(--zrm) * {HD_L}px + {1 - HD_L}px)}}'
        f'.hd>b>s>i{{top:0;height:1px;width:{_W};left:calc(var(--zra) * (100cqw - {HD_L}px) + {1 - HD_L}px)}}'
        f'.hd>b>s>u{{left:0;width:1px;height:{_W};top:calc(var(--zra) * (100cqh - {HD_L}px) + {1 - HD_L}px)}}'
        '.hd>b>i,.hd>b>u{display:none}' + ''.join(_hd_rz) + '}', 'rz'))
if SC_ON:
    render_css.append(handle_css(
        '@media (pointer:coarse){'
        '.bw>.hd{display:block;width:calc(var(--hr) * 2px);height:calc(var(--hr) * 2px);margin:calc(var(--hr) * -1px) 0 0 calc(var(--hr) * -1px);'
        'border-radius:50%;overflow:scroll;scrollbar-width:none;scroll-snap-type:both mandatory;overscroll-behavior:contain;'
        f'scroll-axis-lock:none;touch-action:pan-x pan-y;{_cmn}{_face}}}'
        '.hd::-webkit-scrollbar{display:none}'
        f'.hd>b{{display:block;position:relative;width:calc({2 * HD_L}px + var(--hr) * 2px);height:calc({2 * HD_L}px + var(--hr) * 2px)}}'
        f'.hd>b>i{{position:absolute;left:{HD_L}px;top:{HD_L}px;width:calc(var(--hr) * 2px);height:calc(var(--hr) * 2px);scroll-snap-align:start}}'
        '.hd>b>u{position:absolute;left:0;top:0;width:calc(var(--hr) * 2px + 80px);height:calc(var(--hr) * 2px + 80px);'
        'animation:hdl linear both,hdt linear both;animation-timeline:scroll(nearest x),scroll(nearest y)}'
        '@container style(--held: 1){.hd>b>u{scroll-snap-align:start}.hd>b>i{scroll-snap-align:none}}'
        '.hd>b>s{display:none}' + ''.join(_hd_sc) + '}', 'sc') +
        f'@keyframes hdl{{from{{left:-40px}}to{{left:{2 * HD_L - 40}px}}}}@keyframes hdt{{from{{top:-40px}}to{{top:{2 * HD_L - 40}px}}}}')
render_css.append(lbl.group('Handle keyframes'))
_hk, _hk_rz, _hk_sc = [], [], []
for i in range(N):
    for a in 'xy':
        render_css.append(f'@keyframes h{a}{i}{{0%{{--td{a}:{HD_L};--tg{a}:{i + 1}}}49.99%{{--tg{a}:{i + 1};animation-timing-function:step-start}}'
                          f'50.01%{{--tg{a}:0;animation-timing-function:step-start}}100%{{--td{a}:{-HD_L};--tg{a}:{i + 1}}}}}')
        _hk.append((f'h{a}{i}', f'--H{i}{a}', 'add'))
    _hk_rz.append(('hm', f'--H{i}m', 'add'))
if RZ_ON:
    # (a moving handle's em is at progress 0, a still one's at 0.5)
    render_css.append('@keyframes hm{0%{--tmv:1}50%,100%{--tmv:0}}')
for a in 'xy':
    _hk_sc.append((f'hf{a}', f'--F{a}', 'replace'))
    if SC_ON:
        render_css.append(f'@keyframes hf{a}{{from{{--fo{a}:{HD_L}}}to{{--fo{a}:{-HD_L}}}}}')
render_css.append(lbl.group('The drag sum, and held (touch screens only)'))
_ti_anim = lambda hk: ('#TI{animation-name:' + ','.join(n for n, _t, _c in hk) + ';animation-timeline:' + ','.join(t for _n, t, _c in hk) +
                       ';animation-composition:' + ','.join(c for _n, _t, c in hk) + ';animation-duration:auto;animation-timing-function:linear;'
                       'animation-fill-mode:both;--tgi:calc(max(var(--tgx), var(--tgy)));')
_ti = '#TS{timeline-scope:' + ','.join(t for _n, t, _c in _hk + (_hk_rz if RZ_ON else []) + (_hk_sc if SC_ON else [])) + '}'
_ti += handle_css(_ti_anim(_hk + _hk_rz) + '--trz:1;--tst:calc(1 - sign(round(var(--tmv), 0.01)));--att:calc(sign(var(--tgi)))}', 'rz')
_ti += handle_css(_ti_anim(_hk + _hk_sc) +
                  '--held:calc(sign(max(0, abs(var(--tdx) - var(--fox)) + abs(var(--tdy) - var(--foy)) - 0.01)));'
                  '--att:calc(var(--held) * sign(var(--tgi)))}'
                  f'#FO{{display:block;scroll-timeline:--Fx x,--Fy y}}#FO>i{{width:{2 * HD_L + 10}px;height:{2 * HD_L + 10}px}}'
                  f'#FO>i>b{{left:calc(({HD_L} - var(--tdx)) * 1px);top:calc(({HD_L} - var(--tdy)) * 1px)}}', 'sc')
render_css.append('@media (pointer:coarse){' + _ti +
                  # (the scene doesn't read the drag: zeroed, a drag doesn't restyle it, as .view does for the pointer)
                  '#TI .view{--tdx:0;--tdy:0;--tgi:0;--tst:0}}')
# the clock registers (TP, DB) are written from #LS itself, the rest from the last level
reg_html = ''.join(f'<i id="r{k}"></i>' for k in range(1, NREGEL))
reg_rt = '<div class="regs rt"><div class="sc"><i id="r0"></i></div></div>'
ENG_HTML = ('<div class="eng" id="ENG"><div class="ini" id="INI"><div class="ptr">' +
            # (touch input: #TS scopes the handles' timelines, #TI turns them into the drag, #FO is the follower. Above
            # the registers' .ts wrappers, so a register's timeline lookup finds its name before it reaches #TS's list)
            '<div class="lv" id="TS"><div class="lv" id="TI"><div class="fo" id="FO"><i><b></b></i></div>' +
            ''.join(f'<div class="lv" id="ts{s_}">' for s_ in range(NTS)) +
            # (the pointer moves --sx/--sy on every hover; this wrapper zeroes them so #LS isn't restyled)
            '<div class="lv" id="RB"><div class="lv rz"><div class="lv" id="LS"><div class="lv" id="LT">' + reg_rt +
            # (a plain wrapper: the clock registers make #LS restyle all its children every pass, and
            # this keeps L0 out of that unless its inputs really changed)
            # (the grab overlay hangs off L0, the only level that uses the pointer; L1 zeroes the pointer
            # for everything below, so a pointer move alone restyles nothing past L1)
            # (two wrappers; in Firefox (FFQ) #LM is the size-container re-match clock and #LW restores the arena's size)
            '<div class="lv" id="LM"><div class="lv" id="LW">' + ''.join(f'<div class="lv" id="L{l}">' + ('<i class="tether"></i><i class="pin"></i><i class="ring"></i>' if l == 0 else '')
                                         for l in range(NLEV)) +
            '<div class="regs"><div class="sc">' + reg_html + '</div></div>' +
            '</div>' * (NLEV + 5) +
            # (.deco: scenery an art style may show, first so that Firefox, which draws 3D planes in document order, draws
            # it behind the tray: art3d.py)
            '<div class="view"><div class="cam"><div class="deco">' + '<i></i>' * 5 + '</div>'
            '<i class="floor"></i><i class="ceil"></i><i class="post p1"></i><i class="post p2"></i>'
            '<i class="post p3"></i><i class="post p4"></i><i class="rail rb"></i><i class="rail rl"></i><i class="rail rr"></i>'
            '<i class="rail rn"></i>' + ''.join(render_html) + '</div></div></div>' + '</div>' * NTS + '</div></div></div></div></div>')
ENG_CSS = (PHYS_CSS + '\n' + '\n'.join(render_css)).replace('__NP1__', str(N + 1)).replace('__HVW__', f(VIEW_W / 2)).replace('__HVH__', f(VIEW_H / 2))
# Firefox negates hypot() by negating its arguments, which leaves it unchanged: x - hypot(3, 4) is x + 5, also
# inside a subtracted min/max/sign/sum and through var(). A product stops the negation there (hypot(..) * 1 is
# folded away, 1 * hypot(..) of numbers is not: of lengths it is too), so every hypot is written 1 * hypot (after
# simp.py, which would drop it). An unreported Firefox bug: ../../bugs/firefox-hypot-negation.html.
if os.environ.get('HYPOT1', '1') == '1':
    ENG_CSS = re.sub(r'(?<![\w-])hypot\(', '1 * hypot(', ENG_CSS)

# ---- per-engine names ------------------------------------------------------------------
# Several engines share one page, so every engine-owned name gets a prefix: custom properties
# (minified to short names), timelines, keyframes and element ids. Shared names (the controls'
# variables, the generic render props) stay as they are.
PFX = os.environ.get('PFX', '')
MINIFY = os.environ.get('MINIFY', '1' if PFX else '0') == '1'
SHARED_NAMES = {'gy', 'att', 'sx', 'sy', 'kick', 'rst', 'tm', 'held'}
if PFX or MINIFY:
    eng_names = [n for n in g.props if n not in SHARED_NAMES] + [f't{ri}' for ri in range(len(REGS))] + \
        [f'H{i}{a}' for i in range(N) for a in 'xy'] + ['Fx', 'Fy']
    def b36(k):
        d = '0123456789abcdefghijklmnopqrstuvwxyz'
        o = ''
        while True:
            o = d[k % 36] + o
            k //= 36
            if not k:
                return o
    ren = {}
    # (minified names start at two base-36 digits: PFX + one character can be a shared name, as --K0-K5, the WebKit
    # copies of the face colours, were for 48 bodies (PFX K); build3d.py checks that no shared name is an engine's)
    for n in eng_names:
        if n not in ren:
            ren[n] = f'{PFX}{b36(len(ren) + 36)}' if MINIFY else f'{PFX}{n}'
    ids = r'(RB|LS|LT|LM|LW|L\d+|r\d+|ts\d+|w\d+|b\d+|s\d+|h\d+|ENG|INI|TS|TI|FO)'
    for b_ in BODIES:
        assert not re.fullmatch(r'#[rwbs]\d+', b_['col']), b_['col']
    def rename_css(t):
        t = re.sub(r'--([A-Za-z_][A-Za-z0-9_]*)', lambda m: '--' + ren.get(m.group(1), m.group(1)), t)
        t = re.sub(r'#' + ids + r'(?![0-9A-Za-z_-])', lambda m: '#' + PFX + m.group(1), t)
        t = re.sub(r'@keyframes (clk|q\d+|v\d+|h[xy]\d+|hf[xy])\{', lambda m: f'@keyframes {PFX}{m.group(1)}{{', t)
        t = re.sub(r'animation-name:([^;}]*)', lambda m: 'animation-name:' + ','.join(
            PFX + x if re.fullmatch(r'clk|q\d+|v\d+|h[xy]\d+|hf[xy]', x) else x for x in m.group(1).split(',')), t)
        return t
    ENG_CSS = rename_css(ENG_CSS)
    if MINIFY:      # spaces are only required around + and - in calc()
        ENG_CSS = ENG_CSS.replace(' * ', '*').replace(' / ', '/')
    ENG_HTML = re.sub(r'id="' + ids + '"', lambda m: f'id="{PFX}{m.group(1)}"', ENG_HTML)
    ENG_ID, INI_ID = PFX + 'ENG', PFX + 'INI'
else:
    ENG_ID, INI_ID = 'ENG', 'INI'

import json as _json
frag = dict(N=N, eng_id=ENG_ID, ini_id=INI_ID, css=ENG_CSS, shared_css='\n'.join(SHARED_CSS), lams=LAMS, html=ENG_HTML,
            faces=[(k, sg, tf) for k, sg, tf, wa, ha in FACES], shared_names=sorted(SHARED_NAMES),
            scenes=SCENE_NAMES, grav=f(GRAV), nprops=len(g.decl), nlev=NLEV, nreg=len(REGS),
            bodyinfo=[dict(k=b['k'], h=b.get('h'), r=b.get('r')) for b in BODIES],
            consts=dict(VW=VIEW_W, VH=VIEW_H, HS=HS, PERSP=f(PERSP), TILT=f(TILT), TY=f(CAM_TY), DIST=f(CAM_DIST),
                        WX=WX, WZ=WZ, CEIL=CEIL))
dst = sys.argv[1] if len(sys.argv) > 1 else 'engine.json'
open(dst, 'w').write(_json.dumps(frag))
print(f'{dst}: N={N} {len(g.decl)} props ({sum(1 for d in g.decl if d[1] is None)} ungated), {len(groups)} groups, '
      f'{NLEV} levels, {len(REGS)} registers, css {len(ENG_CSS) // 1024} KB', file=sys.stderr)
