#!/usr/bin/env python3
"""Generator for rigid3d.css: a 3D rigid body physics engine in pure CSS (no JavaScript).

  readback   13 registers per body (position, orientation (solver/orient.py), linear and angular velocity, sleep
             counter) read back from layout through view timelines, two per register element (top, left)
  #LS, #LT, #LG  who is awake, the clock and time budget, what this step does with each body (a sleeping scene restyles
             nothing below #LT; a pass that steps nothing skips the levels and the registers: "The lock")
  L0         predict (gravity, grab spring, kick), quaternion integration, rotation matrices, broadphase
             flags, neighbourhood digests (decimal words), mouse ray cast on the first pass of a press
  L1         narrowphase for near box pairs: box/box SAT face axes, sphere/box closest point
  batches    one element per Gauss-Seidel batch: the tray planes, then round-robin rounds in which each
             body meets at most one other. A contact's geometry and solve (split impulse, friction,
             torsion, rolling resistance, shock propagation) sit in its round's element; each body's
             running totals (position, velocity and spin) are inherited props,
             renewed by an alias in the next element after a round that touched the body
  final      the next state and its writeback into the registers' top/left

Every rule that belongs to a body, or to a pair whose lower index is that body, names the container
b<i>; the levels carry that name only while the body is awake or near an awake one, so the rules of a
sleeping neighbourhood are rejected before their style() query is evaluated.

The solver's stages and the emit/render helpers are rigid3d.py's (shared with css-fps); this file builds the model
(bodies, scenes, registers, input, camera) and calls them.

Usage: gen3d.py [engine.json]   (NBOX/NSPH bodies, SCENE=name picks the scene that loads first)
TALK=1: the talk's page, in 2D until its camera moves (talk.py)
"""
import gc, json, math, sys, os, re
from contextlib import nullcontext
gc.disable()              # (a short run that keeps nearly all it makes: collecting took 12-40% of it; 1.5 GB at 32 bodies)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rigid3d import (f, Gen, V, S, mass_props,
                     predict_orientation, broadphase, schedule, contacts, final_state, lower_model,   # the shared solver
                     property_css, register_keyframes, gate_query, engine_rules, name_bodies, canon, on_floor, register_css,
                     model, register_body_flags, body_writeback, body_registers,
                     FACES, pose_keyframes, body_pose, box_faces, shadow_size, face_lighting)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'shared', 'py'))
from solver import orient   # (the registers' orientation)
import rigid3d
import csslabel as lbl     # section and group comments in the output (../../shared/README.md#labels-in-generated-css)
from cssgraph import FLAG, INTEGER, NUMBER, Vec3, abs_, clamp, cos, cross, dot, max_, min_, mod, round_ as cg_round, sign, sin, sum_
from cssgraph.readback import Readback, declarations, reader_count, spread, start_values
from solver import flags
from solver.bridge import Bridge
from solver.narrowphase import sum_vec
from solver.ray import BESIDE, MISS, ray_cast, rotation
from solver.settings import (STEP, GRAV, MU, E, BOUNCE_THR, LIN_DAMP, ANG_DAMP, SLOP, MAXCORR, MARGIN, SHOCK, ROLL, ROLLB, PATCHC,
                             STANDS, DENS, SLEEP_K, SLEEP_DX, SLEEP_DA, DUE)   # (shared with css-fps)
from solver.state import held
from touch3d import SLOTS, TOUCH, of     # the pointers: the mouse or the first finger, and on a touch screen a slot per finger more

TALK = os.environ.get('TALK') == '1'
if TALK:
    import talk

HS = 1_000_000          # register scroller height (CSS px); keep << 33.5M / DPR

# tray: floor y = 0 (y points down, as in CSS), walls at x = +-WX, z = +-WZ, ceiling y = -CEIL
# (TRAY scales the floor for big sparse scenes; the camera doesn't follow, so it's for benchmarks)
TRAY = float(os.environ.get('TRAY', 1))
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
YAW = 0.25              # ui3d.css's --yaw
CAM_IN = talk.CAMERA if TALK else ('yaw',)      # the camera's values that aren't constants (the talk's camera moves)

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
_OWN = len(BODIES) > 8          # (a BODIES_JSON with more than 8 bodies is the whole set)
for j in range(0 if _OWN else int(os.environ.get('NBOX', 8)) - 4):
    hh_, c_ = _XBOX[j % len(_XBOX)]
    BODIES.insert(4 + j, dict(k='box', h=hh_, col=c_))
for j in range(0 if _OWN else int(os.environ.get('NSPH', 8)) - 4):
    r_, c_ = _XSPH[j % len(_XSPH)]
    BODIES.append(dict(k='sph', r=r_, col=c_))
if TALK:
    BODIES = talk.bodies()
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
    'stack': [],    # every box in stacks of four to six, the balls out of the way (_stacks)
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


def _stacks():
    """every box in stacks of four to six, the widest at the bottom, each turned a little; the balls lie along the
    back wall (then the side walls), clear of the stacks"""
    rng = _rnd.Random(3)
    res = [None] * N
    boxes = sorted((i for i, b in enumerate(BODIES) if b['k'] == 'box'), key=lambda i: -min(BODIES[i]['h'][0], BODIES[i]['h'][2]))
    n = -(-len(boxes) // 6)
    cols = min(n, 4)
    for s in range(n):
        x, z, y = (s % cols - (cols - 1) / 2) * 125, 20 + 110 * (s // cols) * (-1) ** (s // cols), 0
        for i in boxes[s::n]:
            hy = BODIES[i]['h'][1]
            res[i] = S(x, y - hy, z, (0, rng.uniform(-0.15, 0.15), 0))
            y -= 2 * hy
    x, z, row = -WX + 8, -WZ + 8, 0
    for i, b in enumerate(BODIES):
        if b['k'] == 'sph':
            if x + 2 * b['r'] > WX - 8:
                x, z = -WX + 8, z + row + 6
                row = 0
            res[i] = S(x + b['r'], -b['r'], z + b['r'])
            x += 2 * b['r'] + 6
            row = max(row, 2 * b['r'])
    return res


def _extend(scene, name):
    """place bodies beyond the hand-made 8: resting on a non-overlapping grid clear of the hand-placed
    ones; once the floor is full, further layers are dropped from a little above, offset by half a
    cell ('rain' drops everything from random heights)"""
    if name == 'field':
        return _field()
    if name == 'stack' and not scene:     # (BODIES_JSON may bring its own)
        return _stacks()
    if _OWN:
        return list(scene) if len(scene) == N else _field()     # (its own scenes place every body)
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
        hy = b['h'][1] if b['k'] == 'box' else b['r']
        res[i] = S(x, -hy - 75 * lay, z, (0, rng.random(), 0))
    return res


SCENES = talk.scenes() if TALK else {k: _extend(v, k) for k, v in SCENES.items()}
if os.environ.get('SCENE'):
    k0 = os.environ['SCENE']
    SCENES = {k0: SCENES[k0], **{k: v for k, v in SCENES.items() if k != k0}}
SCENE_NAMES = list(SCENES) if TALK else [k for k in SCENES if k in os.environ.get('SCENE_LIST', 'tower,rain,stack').split(',') or k == os.environ.get('SCENE')]

# a body's registers (its orientation as solver/orient.py stores it: the quaternion is rebuilt where it's read)
FIELDS = ['x', 'y', 'z', *orient.FIELDS, 'vx', 'vy', 'vz', 'wx', 'wy', 'wz']
RANGES = dict(x=(-420, 420), y=(-760, 200), z=(-420, 420), **orient.RANGES,
              vx=(-5000, 5000), vy=(-5000, 5000), vz=(-5000, 5000), wx=(-150, 150), wy=(-150, 150), wz=(-150, 150))
if TALK:
    RANGES.update(talk.RANGES)


g = Gen()


# (the vector algebra on expression strings: rigid3d.py)

# ---- time ----------------------------------------------------------------------
# Everything that changes every pass even when the whole scene sleeps (the clock, the time
# registers, the pointer, the camera yaw) is kept NON-inherited on #LT, or zeroed above it: then a
# sleeping scene leaves the solver levels' inherited data unchanged and they aren't restyled.
g.reg('now', inherits=False)
for c in ['gy', 'att', 'sx', 'sy', 'kick', 'rst', 'sxg', 'syg', *(f'{c}g' for c in CAM_IN), 'tk', 'pad']:
    g.reg(c)
for s in SLOTS[1:]:
    for c in ('att', 'sx', 'sy', 'sxg', 'syg'):
        g.reg(of(c, s))
if TALK:
    g.reg('flat')       # 1: the 2D scene (talk.py)
    g.reg('entered')    # how many bodies are in play
for i in range(N):
    for fl in FIELDS:
        g.reg(f'i{fl}{i}')
        g.reg(f'{fl.upper()}{i}')
TP, DB = g.reg('TP', inherits=False), g.reg('DB', inherits=False)
for _n in ('raw', 'avail', 'consE', 'NTP', 'NDB'):
    g.reg(_n, inherits=False)
live = g.reg('live', inherits=False, syntax='<integer>')   # used on #LT only: the levels see ac/as
g.reg('any', syntax='<integer>')
FFQ = os.environ.get('FFQ', '1') == '1'   # Firefox-only rules: the re-match clock (see #LM below) and the names
if FFQ:
    g.reg('ffk')
    g.reg('ffb')
g.reg('mix', syntax='<integer>')
g.reg('anyrd', syntax='<integer>')
for s in SLOTS:
    g.reg(of('GIr', s), syntax='<integer>')
    g.reg(of('pick', s), syntax='<integer>')
g.reg('ray', syntax='<integer>')
GYP = g.reg('GYP')
register_body_flags(g, N)     # (sleep counter and flags; the gates AW, AS: rigid3d.py)
h = f(STEP)
L0, L1 = 0, 1

cur = {i: {fl: V(f'{fl.upper()}{i}') for fl in FIELDS} for i in range(N)}   # (and the quaternion, below)

# ---- the model (what the solver's stages read) and its cssgraph program --------------------------------------
B = {}
M = model(globals())
br = Bridge.of(M)
p = br.program
g.reg('GI')
for s in SLOTS:
    for n in ('GOX', 'GOY', 'GOZ', 'GT'):
        g.reg(of(n, s))
br.holds = tuple(of('GIr', s) for s in SLOTS)
# what only the later slots need, or only several at once, is declared for touch screens alone: a mouse's page has none of it
only = lambda s: p.media(TOUCH) if s else nullcontext()

# ---- #LS and #LT (solver/flags.py): the state read back, the grab's passes, sleep and wake, the time budget -------
flags.stages(br)
# Inside #LW, two branches: #LO, with what is drawn from the pointers' grab and from body 3 (the overlay, the drag hint), and
# the levels, in #LK (the lock: "The lock" below) and #LG (the bodies' flags). So #LO is nobody's ancestor: no later stage may read it
for name in ('LO', 'LK', 'LG'):
    with p.stage(name, f'#{name}'):
        pass
down, kick, rst = [br.flag(of('att', s)) for s in SLOTS], br.flag('kick'), br.flag('rst')
with p.stage('LS'):
    # GIr: the held body + 1 (0: none, N + 1: a press that missed); pick: a press's first pass, which casts the ray
    GIr = [flags.let(br, 'GIr', cg_round(br.prop('GI')), INTEGER)]
    pick = [flags.let(br, 'pick', down[0] * (1 - sign(GIr[0])), FLAG)]
    ray = flags.let(br, 'ray', pick[0], FLAG)
    if len(SLOTS) > 1:
        # several pointers: GI holds each one's, a digit in base N + 2 each. They cast one ray between them: a finger that
        # lands in the same pass as another picks in the next
        with p.media(TOUCH):
            digits = [cg_round(cg_round(br.prop('GI')) / (N + 2) ** s, 1, 'down') if s else cg_round(br.prop('GI')) for s in SLOTS]
            GIr = [flags.let(br, of('GIr', s), mod(d, N + 2) if s < SLOTS[-1] else d, INTEGER) for s, d in enumerate(digits)]
            for s in SLOTS[1:]:
                free = 1
                for other in pick:
                    free = free * (1 - other)
                pick.append(flags.let(br, of('pick', s), down[s] * (1 - sign(GIr[s])) * free, FLAG))
            flags.let(br, 'ray', sum_(pick), FLAG)
# awake unless still for SLEEP_K passes; shake, reset, a gravity change or grabbing wakes it (GYP comes back from its
# register a hair off: compared with a margin of 0.5)
with p.stage('LS'):
    all_up = p.let('wk', kick + rst + (abs_(br.prop('gy') - br.prop('GYP')) - 0.5 > 0), kind=FLAG, keep=True, inherits=False)
OFF = talk.waiting(br) if TALK else None
flags.read_back(br, N, FIELDS, SLEEP_K, lambda i: [all_up, held(br, i)], off=OFF, rest=False)
flags.step_flags(br, N, STEP, due=DUE, at='LG', rest=(SLEEP_K, OFF))
with p.stage('LT'):
    flags.let(br, 'tk', br.prop('now') * kick)     # (the shake's clock)
    # go: this pass has something to do on the levels: it steps and a body is awake (st), or reset is pressed, or a pointer
    # came down (the pick) or went up (its body is let go), which its register doesn't say yet
    def go(slots):
        changed = sum_(abs_(down[s] - sign(GIr[s])) for s in slots)
        p.let('go', min_(1, br.prop('st') + rst + changed), kind=FLAG, keep=True, inherits=False)
    go(SLOTS[:1])
    if len(SLOTS) > 1:
        with p.media(TOUCH):
            go(SLOTS)
# (the quaternion: expressions of the registers, rebuilt where they're read, under that reader's gate: solver/orient.py)
state = {i: {fl: br.prop(f'{fl.upper()}{i}') for fl in FIELDS} for i in range(N)}
for i in range(N):
    state[i].update(zip(('qw', 'qx', 'qy', 'qz'), orient.register_quat(br, i)))
    cur[i].update((k, state[i][k]) for k in ('qw', 'qx', 'qy', 'qz'))

# ---- the pointers' rays (L0, only while pressed) ------------------------------------------------------------
# camera space: eye (0, 0, PERSP), direction (sx, sy, -PERSP); undo the translation, then rotateX(-TILT), rotateY(-yaw)
SXY = [(br.prop(of('sxg', s)), br.prop(of('syg', s))) for s in SLOTS]


def camera(s):
    """(in the current stage) slot s's ray, its origin and direction, and the function that projects a world point to the screen"""
    if TALK:
        lens = talk.Lens(p, {c: br.prop(f'{c}g') for c in CAM_IN})
        return (*lens.ray(*SXY[s]), lens.screen)
    ct, st_ = math.cos(math.radians(TILT)), math.sin(math.radians(TILT))
    eye = (0.0, -CAM_TY, PERSP + CAM_DIST)
    eye_y, eye_z = eye[1] * ct + eye[2] * st_, -eye[1] * st_ + eye[2] * ct
    cyw, syw = p.let('cyw', cos(br.prop('yawg'))), p.let('syw', sin(br.prop('yawg')))
    sx, sy = SXY[s]
    dir_y, dir_z = sy * ct - PERSP * st_, -sy * st_ - PERSP * ct

    def screen(pt):
        x1 = pt.x * cyw + pt.z * syw
        z1 = -pt.x * syw + pt.z * cyw
        y3 = pt.y * ct - z1 * st_ + CAM_TY
        z3 = pt.y * st_ + z1 * ct - CAM_DIST
        return x1 * PERSP / (PERSP - z3), y3 * PERSP / (PERSP - z3)
    return Vec3(-eye_z * syw, eye_y, eye_z * cyw), Vec3(sx * cyw - dir_z * syw, dir_y, sx * syw + dir_z * cyw), screen


RD = []
for s in SLOTS:     # (what depends on the camera alone has one name: a slot after the first declares it again)
    with br.level(L0), only(s), p.when(down[s]):
        origin, direction, _ = camera(s)
        RO = p.let3('ro', origin, keep=True)
        RD.append(p.let3(of('rd', s), direction, keep=TALK))


# ---- predict (L0): velocity, spin and position after this step's forces; then each box's axes ------------------
# The cheap common case first; grabbing (GIr: this body is held) and shaking (kick) override it.
pull_of = [(Vec3(*(p.prop(of('ga', s) + a) for a in 'xyz')), Vec3(*(p.prop(of('gal', s) + a) for a in 'xyz'))) for s in SLOTS]     # (declared by the grab below)


def pulls(i):
    """the acceleration and spin a held body gets: [(slot, linear, angular)], for the slot that holds it, the last if
    several do: then the mean of theirs (the sum is twice a spring's stiffness, which a step of 1/60 s can't take)"""
    for s in SLOTS:
        too = [1 - min_(1, abs_(GIr[o] - (i + 1))) for o in range(s)]
        share = [1 / (1 + sum_(too))] if too else [1]
        yield (s, *((sum_vec([pull_of[s][k]] + [on * pull_of[o][k] for o, on in enumerate(too)]) if too else pull_of[s][k]) * share[0] for k in (0, 1)))


gravity = Vec3(0, br.prop('gy'), 0)
damp = 1 - LIN_DAMP * STEP
for i, b in enumerate(BODIES):
    c = state[i]
    v, w, at = (Vec3(*(c[k + a] for a in 'xyz')) for k in ('v', 'w', ''))
    tk = br.prop('tk')
    shake = Vec3(2600 * sin(tk * 23 + round(i * 2.1, 9)), -2600, 2600 * cos(tk * 19 + round(i * 1.3, 9)))
    awake = br.prop(f'ac{i}')
    with br.level(L0):
        with p.when(awake):
            vel = p.let3(f'u{i}', (v + gravity * STEP) * damp)
        for s, accel, _ in pulls(i):
            with only(s), p.when(GIr[s], i + 1, overrides=True):
                p.let3(f'u{i}', (v + (gravity + accel) * STEP) * damp)
        with p.when(kick, overrides=True):
            p.let3(f'u{i}', (v + (gravity + shake) * STEP) * damp)
        with p.when(awake):
            om = p.let3(f'o{i}', w * (1 - ANG_DAMP * STEP))
        for s, _, spin in pulls(i):
            with only(s), p.when(GIr[s], i + 1, overrides=True):
                p.let3(f'o{i}', (w + spin * STEP) * (1 - (ANG_DAMP + 3) * STEP))
        with p.when(awake):
            pos = p.let3(f'p{i}', at + vel * STEP)
        with p.when(awake, 0):
            p.let3(f'p{i}', at)
    q, col = predict_orientation(M, i, c, om)
    B[i] = dict(v=vel, o=om, p=pos, q=q, **({'col': col} if col else {}))


groups = broadphase(M, talk.way_in(br, WZ, CEIL) if TALK else None)    # (solver/broadphase.py: body/plane and pair flags, neighbourhood digests)

# ---- grab (L0, while a pointer is down) ---------------------------------------------------------------------
# Two phases, per pointer. Picking (down, nothing held yet: --pick at #LS) ray-casts every body once and latches the hit
# (GI = body, GT = ray parameter, GO = offset in the body's frame). Holding (GIr > 0) only reads the held body's
# state, through blocks gated on its index: no per-body work at all.
GRAB_K, GRAB_C, GRAB_AMAX = 1400.0, 55.0, 40000.0
with br.level(L0):
    with p.when(ray):
        RP = p.let3('rp', RD[0])
    if len(SLOTS) > 1:
        with p.media(TOUCH), p.when(ray):
            p.let3('rp', sum_vec(pick[s] * RD[s] for s in SLOTS))
# (the ray meets the CURRENT state, not the predicted one: that depends on the grab's pull, a dependency cycle)
hits, axes = ray_cast(M, RO, RP, ('ray', 1), pad=br.prop('pad'))     # (pad: a finger's, 0 for the mouse: touch3d.py)
hits = [hits[i] for i in range(N)]
with br.level(L0), p.when(ray):
    nearest = p.let('gtm', min_(*hits))
    # (the first of the nearest: two can be as near, and in 2D a row's bodies are right behind the front one's)
    picked = p.let('gpick', (MISS / 10 - nearest > 0) * min_(*((i + 1) + 1000 * (t - nearest - 0.001 > 0) for i, t in enumerate(hits))), kind=NUMBER)
    eqs = [p.let(f'eq{i}', 1 - min_(1, abs_(picked - (i + 1)))) for i in range(N)]

    def of_picked(values):
        return sum_(e * x for e, x in zip(eqs, values))

    # where it is grabbed: the point the ray hit; of a body the ray passes beside, the point of it nearest to where the
    # ray is closest to its centre. In the body's frame; a sphere by its centre
    centre = p.let3('gcp', Vec3(*(of_picked(state[i][a] for i in range(N)) for a in 'xyz')))
    beside = nearest - BESIDE + 0.001 > 0
    t_pick = p.let('gtp', sign(picked) * ((1 - beside) * nearest + beside * dot(centre - RO, RP) / dot(RP, RP)))
    grips = []
    for k in range(3):
        axis = Vec3(*(of_picked(axes[i][k][r] if i in axes else 0 for i in range(N)) for r in range(3)))
        half = p.let(f'gph{k}', of_picked(b['h'][k] if b['k'] == 'box' else 0 for b in BODIES))
        grips.append(p.let(f'gop{k}', clamp(-1 * half, dot(axis, RO + RP * t_pick - centre), half)))

for s in SLOTS:
    with br.level(L0), only(s):
        with p.when(down[s]):   # a press that hits nothing latches N + 1 ("missed"): no ray again until the release
            latched = picked + (1 - sign(picked)) * (N + 1)
            p.let(of('G', s), GIr[s] + (1 - sign(GIr[s])) * (pick[s] * latched if s else latched))
            t_hit = p.let(of('gtG', s), br.prop(of('GT', s)))
            offset = [p.let(of(f'gof{k}', s), br.prop(of(name, s))) for k, name in enumerate(('GOX', 'GOY', 'GOZ'))]
        with p.when(pick[s], overrides=True):
            p.let(of('gtG', s), t_pick)
            for k in range(3):
                p.let(of(f'gof{k}', s), grips[k])
        # holding: the held body's state, declared by the one block whose index matches
        for i, b in enumerate(BODIES):
            c, box = state[i], b['k'] == 'box'
            now = dict(gpx=c['x'], gpy=c['y'], gpz=c['z'])
            now.update(zip(('gqw', 'gqx', 'gqy', 'gqz'), (c['qw'], c['qx'], c['qy'], c['qz']) if box else (1, 0, 0, 0)))
            now.update((f'g{k}', c[k]) for k in ('vx', 'vy', 'vz', 'wx', 'wy', 'wz'))
            now.update(gim=b['im'], **{f'gii{k}': b['ii'][k] if box else 0 for k in range(3)})
            now.update(giso=0 if box else b['ii'][0], gimx=max(b['ii']))
            with p.when(GIr[s], i + 1):
                hv = {name: p.let(of(name, s), round(x, 9) if isinstance(x, float) else x, kind=NUMBER, keep=True)
                      for name, x in now.items()}
        with p.when(down[s]):
            R = rotation(hv['gqw'], hv['gqx'], hv['gqy'], hv['gqz'])
            cols = [Vec3(*(p.let(of(f'gc{k}{r}', s), R[r][k]) for r in range(3))) for k in range(3)]
            arm = p.let3(of('grr', s), sum_vec(offset[k] * cols[k] for k in range(3)))
            grip = p.let3(of('Ngw', s), Vec3(hv['gpx'], hv['gpy'], hv['gpz']) + arm)
            target = p.let3(of('gtg', s), RO + RD[s] * t_hit)
            v_grip = Vec3(hv['gvx'], hv['gvy'], hv['gvz']) + cross(Vec3(hv['gwx'], hv['gwy'], hv['gwz']), arm)
            mass_eff = hv['gim'] + dot(arm, arm) * hv['gimx']
            pull = p.let3(of('gF', s), Vec3(*(clamp(-GRAB_AMAX, GRAB_K * (t - gq) - GRAB_C * vg, GRAB_AMAX) / mass_eff
                                              for t, gq, vg in zip(target, grip, v_grip))))
            p.let3(of('ga', s), pull * hv['gim'])
            torque = p.let3(of('gtau', s), cross(arm, pull))
            # world inverse inertia: boxes through their axes; spheres are isotropic
            local = [p.let(of(f'gtb{k}', s), dot(cols[k], torque)) for k in range(3)]
            p.let3(of('gal', s), sum_vec(hv[f'gii{k}'] * local[k] * cols[k] for k in range(3)) + torque * hv['giso'])

# What the overlay shows of it (#LO, beside the levels, so that they can be skipped: "The lock" below): the grab point on
# the screen and the pointer. From the registers, as the levels have it; on the pick's own pass nothing is held yet
for s in SLOTS:
    with p.stage('LO'), only(s):
        for i, b in enumerate(BODIES):
            c, box = state[i], b['k'] == 'box'
            with p.when(GIr[s], i + 1):
                at = p.let3(of('oh', s), Vec3(c['x'], c['y'], c['z']), keep=True)
                turn = [p.let(of(f'ot{a}', s), e, kind=NUMBER, keep=True)
                        for a, e in zip('wxyz', [c['q' + a] for a in 'wxyz'] if box else (1, 0, 0, 0))]
        with p.when(down[s]):
            with p.scope('o'):
                *_, screen = camera(s)
            R = rotation(*turn)
            sx, sy = screen(at + Vec3(*(dot(Vec3(*R[r]), Vec3(*(br.prop(of(name, s)) for name in ('GOX', 'GOY', 'GOZ')))) for r in range(3))))
            shown = dict(keep=True, inherits=True)
            ends = p.let(of('Ngsx', s), sx, **shown), p.let(of('Ngsy', s), sy, **shown), p.let(of('Nosx', s), SXY[s][0], **shown), p.let(of('Nosy', s), SXY[s][1], **shown)
            if not s:
                # 1 once the pointer has pulled at the body, over 4 units from the grab point (a cell of the pointer grid is
                # 10): a drag, not a click (the drag hint goes then). Not on a miss, or in Firefox on a press's first
                # pass, when the held body's block hasn't matched yet and the grab point is nowhere: |q| is 0 there
                p.let('Npull', (abs_(turn[0]) + abs_(turn[1]) + abs_(turn[2]) + abs_(turn[3]) > 0) *
                      (max_(abs_(ends[2] - ends[0]), abs_(ends[3] - ends[1])) - 4 > 0), kind=NUMBER, **shown)

# Gauss-Seidel schedule (rigid3d.py): batch 0 = every body's planes, then round-robin rounds in which each body
# meets at most one other, each batch its own element (level LB + batch)
M.sched = schedule(M)
LB, SCHED, PLANE_LEV, PAIR_LEV = M.sched.LB, M.sched.SCHED, M.sched.PLANE_LEV, M.sched.PAIR_LEV

# ---- narrowphase (L1), touch flags, the solve (rigid3d.py: one element per Gauss-Seidel batch) -----------
M.groups = groups
_solve = M.solve = contacts(M)
NBT, LF, LFIN = _solve.NBT, _solve.LF, _solve.LFIN

# final state per body (rigid3d.py)
new = final_state(M)
body_writeback(M, new, LF, FIELDS, SLEEP_K)     # (rigid3d.py: N* and the sleep counter)
if TALK:
    talk.lock(br, LF)
with br.level(LF):     # the grab's registers
    p.let('NGI', (1 - rst) * br.prop('G'))
    if len(SLOTS) > 1:
        with p.media(TOUCH):    # (a digit per pointer: #LS)
            p.let('NGI', (1 - rst) * sum_(br.prop(of('G', s)) * (N + 2) ** s for s in SLOTS))
    for s in SLOTS:
        with only(s):
            for name, value in zip(('NGOX', 'NGOY', 'NGOZ', 'NGT'), ('gof0', 'gof1', 'gof2', 'gtG')):
                p.let(of(name, s), br.prop(of(value, s)))
    p.let('NGYP', br.prop('gy'))
NLEV = g.levels


def grip_registers(s):
    return [(of(n, s), of(f'N{n}', s), lo, hi) for n, lo, hi in (('GOX', -800, 800), ('GOY', -800, 800), ('GOZ', -800, 800), ('GT', 0, 4))]


REGS = [('TP', 'NTP', 0, 100), ('DB', 'NDB', 0, 0.1), ('GI', 'NGI', 0, (N + 2) ** len(SLOTS) - 1), *grip_registers(0), ('GYP', 'NGYP', -2000, 2000)]
REGS += body_registers(N, FIELDS, RANGES, SLEEP_K)
OWN = len(REGS)         # (the later slots' come last: read back on touch screens only, by #RB)
REGS += [r for s in SLOTS[1:] for r in grip_registers(s)]

# ---- lowering: dead values, inlining, minimal inheritance, shared names (rigid3d.py, cssgraph) ----------
sheet = lower_model(M, exports=tuple(of('G', s) for s in SLOTS))
NDECL = sum(len(r.decls) for r in sheet.rules)
# The engine's rules in cascade order: what every step computes, a section per stage of the step, then the input
# overrides (reset last). Each section is a stylesheet of its own on the published pages (build3d.py SHEETS). A rule
# only ever matches its own level (#L<lev>), so grouping the step's rules by level keeps each level's order.
# Named gates (rigid3d.gate_query): a rule owned by body i, or by a pair whose lower index is i, names container b<i>
# (OWNSET: which families of rules are named, an ablation knob). BOOLQ: style(--flag) for 0/1 flags
# (off by default: Firefox's style(--flag) is true whenever a registered flag has a value, i.e. always; Chrome's
# style(--flag: 1) costs within the noise at 48 bodies)
BOOLQ = os.environ.get('BOOLQ', '0') == '1'
LOCK = os.environ.get('LOCK', '1') == '1'     # (0: ablation, "The lock (#LK)" below)
LATE = {'ray': (1.5, 'Pick: the ray cast on the first pass of a press'),
        'kick': (2, 'Shake'), 'flat': (2.5, '2D: held in the plane'), 'rst': (3, 'Reset (last in the cascade)')}
for s in SLOTS:
    also = f'finger {s + 1}, touch screens only: ' if s else ''
    LATE.update({of('att', s): (1 + s / 100, f'Grab: {also}pointer down'),
                 of('GIr', s): (1.2 + s / 100, f'Holding: {also}the held body\'s state, one block per body'),
                 of('pick', s): (1.6 + s / 100, f'Pick: {also}what the ray hit, kept')})
# (the holding blocks name a container that is there only while a register says a body is held: a block per body and pointer, unevaluated else)
_step, _late = engine_rules(sheet, gate_query(sheet, os.environ.get('OWNSET', '01234'), BOOLQ, {of('GIr', s): 'held' for s in SLOTS}), LATE)
_step.update({lev: _step.get(lev, []) for lev in range(NLEV)})
NAMES = name_bodies(_step[0], N)

# ---- emit ----------------------------------------------------------------------------
out = []
w = out.append
w(lbl.section('Registered properties', f'the {N}-body engine: every value it computes, with its syntax, inheritance and initial value'))
out.extend(property_css(g))
w(lbl.section('Clock and register keyframes', '--now counts 0 to 100 every 100 s; one keyframes rule per register maps its view timeline onto its value range'))
out.extend(register_keyframes(REGS))
# #LR1 … read the state registers, #LS below them says who is awake, #LT inside it runs the clock and the time budget. In a
# sleeping scene the state registers don't move, so none of the first two is restyled; #LT is (every pass, for the clock),
# but nothing it passes down changes: the levels below are left alone.
# The read-backs are spread over nested readers (cssgraph.readback): Chrome's per-frame animation work on one element
# grows as (moving read-backs) x (read-backs on it). Their start values (the scene's) are on #INI, below.
_start = {'GI': '0', 'GOX': '0', 'GOY': '0', 'GOZ': '0', 'GT': '0', 'GYP': 'var(--gy)'}
_start.update({r[0]: '0' for r in REGS[OWN:]})
_start.update({f'{fl.upper()}{i}': f'var(--i{fl}{i})' for i in range(N) for fl in FIELDS})
_start.update({f'SC{i}': f'var(--isc{i}, 0)' for i in range(N)})
READS = [Readback(f'q{ri}', f'--t{ri}', prop=REGS[ri][0], start=_start[REGS[ri][0]], inherited=g.props[REGS[ri][0]][1])
         for ri in range(2, len(REGS))]
assert all(r.start is not None for r in READS)
READS, LATER_READS = READS[:OWN - 2], READS[OWN - 2:]
# (#LS itself runs none: a reader applies all its declarations again once its animations have run, and #LS has the bodies' flags)
NREAD = int(os.environ.get('READERS', 0)) or max(1, reader_count(len(READS)) - 1)
assert all(r.inherited for r in READS)
_groups = spread(READS, NREAD)
w(lbl.section('Pointer gating (#RB, .rz)', 'the pointer and the camera yaw reach the solver only while it is down'))
w(f'#RB{{--sxg:calc(var(--sx) * var(--att));--syg:calc(var(--sy) * var(--att))'
  + ''.join(f';--{c}g:calc(var(--{c}) * var(--att))' for c in CAM_IN) + '}')
w('.rt,.rt *{--NTP:inherit;--NDB:inherit}.rz{--sx:0;--sy:0' + ''.join(f';--{c}:0' for c in CAM_IN) + '}')
if len(SLOTS) > 1:
    w(lbl.group('The later fingers: their pointers, and the read-back of where each grabbed its body'))
    any_down = 'max(' + ', '.join(f'var(--{of("att", s)})' for s in SLOTS) + ')'
    w(f'@media {TOUCH}{{#RB{{' + declarations(LATER_READS)
      + ';'.join(f'--{of(v + "g", s)}:calc(var(--{of(v, s)}) * var(--{of("att", s)}))' for s in SLOTS[1:] for v in ('sx', 'sy'))
      + ''.join(f';--{c}g:calc(var(--{c}) * {any_down})' for c in CAM_IN) + '}'
      + '.rz{' + ';'.join(f'--{of(v, s)}:0' for s in SLOTS[1:] for v in ('sx', 'sy')) + '}'
      + '#L1{' + ';'.join(f'--{of(v + "g", s)}:0' for s in SLOTS[1:] for v in ('sx', 'sy')) + '}}')
w(lbl.section('State read-back (#LR1 …)', f'{len(READS)} register read-backs over {NREAD} nested elements, which animate the registers into each '
              'body\'s state: per-frame animation work on an element grows with the square of its read-backs'))
for k, grp in enumerate(_groups):
    w(f'#LR{k + 1}{{{declarations(grp, starts=False)}}}')
w(lbl.section('Sleep and wake (#LS)', 'which bodies are awake, and what the pointer holds'))
out.extend(_step['LS'])     # (the read-back and the flags: solver/flags.py)
w(lbl.section('Clock and time budget (#LT)', 'the clock and the time bank: whether this pass advances time by one step, and which bodies it simulates'))
w('#LT{animation-name:clk,q0,q1;animation-duration:100s,auto,auto;animation-iteration-count:infinite,1,1;'
  'animation-timing-function:linear;animation-fill-mode:both;animation-timeline:auto,--t0,--t1;')
w('--TP:var(--now);--DB:0;}')
out.extend(_step['LT'])     # (the time budget and the step's flags: solver/flags.py)
w('#LM,#LW{--go:inherit;--st:inherit}#LK{--st:inherit}')     # (not inherited by themselves: #LO would be restyled with them)
# (WebKit before 27.3 keeps what an explicit inherit gave first: "WebKit: explicit inherit" below. One frame too short to step, on
# a 120 Hz screen or an uneven one, and --st stayed 0 below #LT: every body stood still until a press. tools/statcheck.py)
WK_INHERIT = '(-webkit-backdrop-filter: none) and (not (width: inherit(--x)))'
w(f'@supports {WK_INHERIT}{{#LT{{--Qst:var(--st);--Qgo:var(--go)}}#LM,#LW{{--st:var(--Qst);--go:var(--Qgo)}}#LK{{--st:var(--Qst)}}}}')
w(lbl.section("The bodies' flags (#LG)", 'what this step does with each body; only in a pass that steps'))
out.extend(_step['LG'])     # (solver/flags.py)
assert LFIN == NLEV - 1, (LFIN, NLEV)
assert not {k for k, v in _step.items() if v and k not in ('LS', 'LT', 'LG') and not isinstance(k, int)}, 'a stage whose rules nobody writes'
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
w(lbl.section('Input overrides', 'grab, pick, shake and reset: blocks that replace the step\'s values while they apply, after every step rule'))
_grp = None
for (key, title), text in _late:
    if key != _grp:
        _grp = key
        w(lbl.group(title))
    w(text)
w(lbl.section('Container names (named gates)', 'body i\'s rules name container bi, which the levels carry only while it is awake or near an awake body'))
w(NAMES)
for s in SLOTS:     # (the parents of #LO and #L0, which have the holding blocks. By the register, not the pointer: a held body
    # has its block on the step after its pointer went up, too)
    named = f'@container not style(--{of("GIr", s)}: 0){{#LW,#LG{{container-name:held}}}}'
    w(f'@media {TOUCH}{{{named}}}' if s else named)
if FFQ:
    # Without if() (Firefox; Safari before 27.x) every body is always named. The names only let a sleeping
    # neighbourhood's rules be skipped unevaluated; with all of them present every rule evaluates its own gate, with
    # the same result. Without this the --A are the if() text, container-name is invalid and no named rule matches.
    w('@supports not (width: if(style(--x: 1): 1px; else: 2px)){#L0{' + ''.join(f'--A{i}:b{i};' for i in range(N)) + '}}')
# every level carries the names, so a named rule always resolves to its parent (Chrome only forces
# a re-match of rules that depend on a style container for that container's children)
w(','.join(f'#L{l}' for l in range(NLEV)) + '{container-name:var(--AN)}#L1{--sxg:0;--syg:0' + ''.join(f';--{c}g:0' for c in CAM_IN) + '}')
if LOCK:
    # Chrome styles and lays out twice a frame: a step moves the registers, their timelines change, and it goes round once
    # more with the new state (ARCHITECTURE.md §1). That second pass has nothing to do on the levels, but the state it
    # inherits is new, so all of them restyled, and the register cells, whose values it wrote again from the 6 digits a
    # var() gives: up to 0.25 px off, so the next frame began with every reader and every moving body restyled for nothing.
    # A hidden subtree isn't styled or laid out: its cells stay where the step put them, and their timelines stay active.
    # What's painted hangs beside it, on #LO. (contain: always, so that the lock doesn't change what the registers'
    # fixed-position wrapper is placed in.) Chrome only (it alone has scroll-initial-target): the others make one pass a frame.
    w(lbl.section('The lock (#LK)', 'Chrome only: a pass with nothing to do on the levels skips them and the registers'))
    # Open for the page's first frame whatever sleeps (the animation: it wins over the lock, and is over after 0.1 s): a register
    # cell that was never laid out has no timeline, and its body would show its start value, whose scene can be changed without
    # a reset (the arrow keys on the radios).
    # #LW's containment: opening and closing the lock marks the boxes above it for layout, up to the first whose size and layout are
    # contained; without one that was the whole document's (5400 boxes checked in both passes, 0.8 ms a frame).
    w('@supports (scroll-initial-target: nearest){#LW{contain:layout size}#LK{contain:strict;animation:open .1s}@keyframes open{0%,to{content-visibility:visible}}'
      '@container style(--go: 0){#LK{content-visibility:hidden}}}')
# Firefox only (FFQ): Gecko doesn't re-match rules that depend on a style container when the container's value
# changed through an animation (and every state value here comes from one), so the gates would keep their first
# result. It re-matches the whole subtree of a size container whose size changed: #LM's content box follows the clock
# while anything is awake and stays put once all sleep: its width the frame's clock, its height the time bank (solver/
# clock.py), which every step spends. (A frame longer than a step runs two passes, on one time: with the clock alone the
# second step kept the first one's gates, and missed every contact that began in it. --rst: a reset that wakes nobody has
# gates too: the talk's squares wait asleep, and back in 2D they stayed where they lay.)
# (Changing only its padding, i.e. its content box, doesn't trigger the re-match: the frame's size must change.) #LW
# then takes the arena's size again (--u is the arena's width / VW), so the grab overlay in it, positioned in
# percentages, stays put. Chrome never sees it: a size container there would move the subtree's style recalc
# into layout.
if FFQ:
    w(lbl.group('Firefox only: the size-container clock that re-matches the gates (#LM, #LW)'))
    w('@supports (-moz-appearance: none){#LT{--ffk:calc((var(--any) + var(--rst)) * var(--now));--ffb:calc((var(--any) + var(--rst)) * var(--DB))}'
      '#LM{container-type:size;right:auto;bottom:auto;width:calc(1000px + mod(var(--ffk) * 6000, 600) * 1px);'
      'height:calc(1000px + mod(var(--ffb) * 6000, 583) * 1px)}'
      f'#LW{{right:auto;bottom:auto;width:calc({VIEW_W} * var(--u));height:calc({VIEW_H} * var(--u))}}}}')


def scene_decls(sn):
    # bodies placed at rest start asleep (sleep counter past the threshold): a big scene loads settled
    # -- only bodies actually touching the floor: anything placed above it (upper grid layers, hand-built
    # stacks) starts awake and settles on its own, else it would hang in mid-air until jostled
    rest = [sn != 'rain' and on_floor(SCENES[sn][i], BODIES[i]) for i in range(N)]
    # every body's start counter is declared in every scene's rule, 0 when it doesn't start asleep: the scene rules
    # cascade over the first scene's, so an undeclared counter kept that scene's value and bodies started asleep in
    # mid-air in the next scene (tools/floatcheck.js, tools/statcheck.py)
    return ';'.join(f'--i{fl}{i}:{f(val)}' for i in range(N)
                    for fl, val in zip(FIELDS, orient.register_state(canon(SCENES[sn][i])))) + \
        ''.join(f';--isc{i}:{SLEEP_K + 1 if rest[i] else 0}' for i in range(N))


# the scene's initial state lives on this engine's .ini element (not on #app, which restyles on
# every control change) and is picked by the scene radios
w(lbl.section('Scene start states (#INI)', 'every body\'s start state for each scene; the checked or pressed scene\'s rule wins'))
# (and, once for all of them, what the readers' animations go over until the registers are there: inherited from here, so that no
# step declares it)
w(f'#INI{{{scene_decls(SCENE_NAMES[0])};{start_values(READS)}}}')
for sn in SCENE_NAMES[1:]:
    w(f'#app:has(#sc-{sn}:checked) #INI{{{scene_decls(sn)}}}')
for sn in SCENE_NAMES:
    w(f'#app:has(#lb-{sn}:active) #INI{{{scene_decls(sn)}}}')
# The register elements, two registers each: the grab's and the sleep counters', then each body's own, in a group (.rg) that
# is skipped while the body sleeps, as the levels are ("The lock"). A group has its own scroller: a hidden one keeps its
# scroller's size with its elements' places, whatever happens meanwhile (the page zoomed), so what the timelines say doesn't
# change. (Groups of 2 and 4 bodies cost as much with everything awake and more with most of it asleep.)
_at = {name: ri for ri, (name, *_) in enumerate(REGS)}
_own = [[_at[f'{fl.upper()}{i}'] for fl in FIELDS] for i in range(N)]
_shared = [ri for ri in range(len(REGS)) if ri not in {r for rs in _own for r in rs}]
_pairs = lambda rs: list(zip(rs[::2], rs[1::2] + [None] * (len(rs) % 2)))
CELLS = [('', _pairs(_shared))] + [(f'g{i}', _pairs(rs)) for i, rs in enumerate(_own)]
_rc, NREGEL, NTS = register_css(g, REGS, HS, lbl, [c for _, cs in CELLS for c in cs])     # (rigid3d.py: .ts scope wrappers)
out.extend(_rc)
if LOCK:
    w(lbl.group('Skipped while their body sleeps (Chrome only)'))
    # (open while reset is pressed: it writes the registers in a pass that doesn't step, too)
    w('@supports (scroll-initial-target: nearest){.rg{contain:strict;animation:open .1s}' + ''.join(
        f'@container style(--ac{i}: 0) and style(--rst: 0){{#g{i}{{content-visibility:hidden}}}}' for i in range(N)) + '}')
PHYS_CSS = '\n'.join(out)

# ---- render ----------------------------------------------------------------------------
render_css, render_html = [], []
render_css.append(lbl.section('Bodies', 'each body\'s wrapper animates its pose from the registers\' timelines; boxes get six faces, spheres a disc'))
render_css.append(lbl.group('Pose keyframes'))
_pk, RIDX = pose_keyframes(REGS, N)     # (rigid3d.py: the pose's non-inherited props --Rx … --Rk, --Rg)
render_css.extend(_pk)
for i, b in enumerate(BODIES):
    render_css.append(lbl.group(f'Body {i}: {"box" if b["k"] == "box" else "sphere"}'))
    render_css.append(body_pose(i, b, RIDX, '#'))
    if b['k'] == 'box':
        _fc, faces = box_faces(i, b, '#')
        render_css.extend(_fc)
        inner = f'<div class="bd bx" id="b{i}">{faces}</div>'
    else:
        render_css.append(f'#w{i}{{--r:{f(b["r"])}}}')
        inner = f'<i class="disc"></i><div class="bd sp" id="b{i}"><i class="eq"></i><i class="eq eq2"></i></div>'
    render_css.append(shadow_size(i, b, '#'))
    # (the shadow comes first: it cuts through its own body's lower faces, and Firefox doesn't split intersecting
    # planes as Chrome does but draws them in document order)
    render_html.append(f'<div class="{f"bw {talk.css_class(i)}".strip() if TALK else "bw"}" id="w{i}"><i class="sh" id="s{i}"></i>{inner}</div>')
if len(SLOTS) > 1:      # (--Rg is GI, which holds every pointer's body: #LS)
    render_css.append(lbl.group('Held bodies with several fingers: any of them'))
    _held = [f'round(down, var(--Rg) + 0.5, 1)' if not s else f'round(down, (var(--Rg) + 0.5) / {(N + 2) ** s}, 1)' for s in SLOTS]
    _held = [f'mod({h_}, {N + 2})' if s < SLOTS[-1] else h_ for s, h_ in enumerate(_held)]
    render_css.append(f'@media {TOUCH}{{' + ''.join(
        f'#b{i}{{--sel:calc(1 - min(1, abs(' + ' * '.join(f'({h_} - {i + 1})' for h_ in _held) + ')))}' for i in range(N)) + '}')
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
              f'@supports {WK_INHERIT}{{'
              '.bw{--Qi:var(--Ri);--Qj:var(--Rj);--Qk:var(--Rk);--Qg:var(--Rg);--Qy:var(--Ry)}'
              '.bd{--Ri:var(--Qi);--Rj:var(--Qj);--Rk:var(--Qk);--Rg:var(--Qg)}.sh{--Ry:var(--Qy)}'
              '.bx{' + ';'.join(f'--K{fi}:var(--k{fi})' for fi in range(6)) + '}'
              + ''.join(f'.bx .f{fi}{{--k{fi}:var(--K{fi})}}' for fi in range(6)) + '}']
# grab feedback, drawn flat over the scene in screen units (reads this engine's grab state): the ring at the pointer (as large
# as --ring, on a touch screen: touch3d.py), the pin where it grabbed the body, the tether between them. A set per pointer
# (.ov: no boxes, so no style to compute, unless the pointer is down: the tether alone was 3-6% of a frame)
OVERLAY_HTML = ''.join(f'<i class="{of("ov", s)}">' + ''.join(f'<i class="{of(k, s)}"></i>' for k in ('tether', 'pin', 'ring')) + '</i>' for s in SLOTS)


def overlay(s):
    ring, pin, tether = (f'#ENG .{of(k, s)}' for k in ('ring', 'pin', 'tether'))
    v = lambda name: f'var(--{of(name, s)})'
    ox, oy, gx, gy_ = v('Nosx'), v('Nosy'), v('Ngsx'), v('Ngsy')
    return f"""#ENG .{of('ov', s)}{{display:none}}
@container style(--{of('att', s)}: 1){{#ENG .{of('ov', s)}{{display:contents}}}}
{ring},{pin},{tether}{{position:absolute;left:50%;top:50%;pointer-events:none;opacity:clamp(0, ({N + 1} - {v('GIr')}) * {v('GIr')} * {v('att')}, 1)}}
{ring}{{width:var(--ring, calc(16 * var(--u)));height:var(--ring, calc(16 * var(--u)));border:2px solid var(--acc);border-radius:50%;
  transform:translate(calc({ox} * var(--u) - 50%),calc({oy} * var(--u) - 50%))}}
{pin}{{width:8px;height:8px;border-radius:50%;background:var(--acc);
  transform:translate(calc({gx} * var(--u) - 4px),calc({gy_} * var(--u) - 4px))}}
{tether}{{height:2px;background:var(--acc);transform-origin:0 50%;
  width:calc(hypot({ox} - {gx}, {oy} - {gy_}) * var(--u));
  transform:translate(calc({gx} * var(--u)),calc({gy_} * var(--u) - 1px))
    rotate(atan2(calc({oy} - {gy_}), calc({ox} - {gx})))}}"""


render_css.append(lbl.section('Grab feedback (ring, pin, tether)', 'drawn flat over the scene in screen units'))
render_css.append(overlay(0))
if len(SLOTS) > 1:
    render_css.append(lbl.group('The later fingers\' (touch screens only)'))
    render_css.append(','.join(f'.{of("ov", s)}' for s in SLOTS[1:]) + '{display:none}')
    render_css.append(f'@media {TOUCH}{{' + '\n'.join(overlay(s) for s in SLOTS[1:]) + '}')
# The drag hint (ui3d.css "Drag hint"): a hand over body HINT_BODY until the user first drags a body. It sits on #LO, as the
# grab overlay does, and follows the body: screen() in CSS, on the registers, at the camera's yaw (YAW: .rz zeroes --yaw
# up here). Its paused animation sets --seen at its end and runs only while a body is pulled at (--Npull): a latch. (A
# transition with a huge delay down latches too, but Firefox starts none for a change that an animation made, and every
# value here comes from the registers' animations.) tools/hintcheck.js checks it.
HINT_BODY = 3       # (the plank: in the open in every scene, at every count)
HINT_HTML = '<i class="hint"><i class="hw"><i class="hm"><i></i><i class="hg"></i></i></i></i>'


def hint_css():
    c, s, ct_, st = (f(v) for v in (math.cos(YAW), math.sin(YAW), math.cos(math.radians(TILT)), math.sin(math.radians(TILT))))
    x, y, z = (f'var(--{a}{HINT_BODY})' for a in 'XYZ')
    z1 = f'({z} * {c} - {x} * {s})'
    return (f'#ENG .hint{{--pp:({f(PERSP)} / ({f(PERSP + CAM_DIST)} - {y} * ({st}) - {z1} * {ct_}));'
            f'transform:translate(calc(({x} * {c} + {z} * {s}) * var(--pp) * var(--u)),'
            f'calc(({y} * {ct_} - {z1} * ({st}) + {f(CAM_TY)}) * var(--pp) * var(--u)))}}'
            '@container style(--Npull: 1){#ENG .hint{animation-play-state:running}}')


if TALK:
    HINT_HTML = ''      # (who gives the talk knows, and it is placed for css-physics's camera)
else:
    render_css.append(lbl.section('Drag hint: where it is, when it goes', 'its look and its animation: src/ui3d.css'))
    render_css.append(hint_css())
# the clock registers (TP, DB) are written from #LT itself, the rest from the last level
reg_html, _k = '', 0
for gid, cs in CELLS:
    els = ''.join(f'<i id="r{k}"></i>' for k in range(_k, _k + len(cs)) if k)      # (#r0 holds TP and DB: under #LT)
    _k += len(cs)
    reg_html += f'<div class="rg lv" id="{gid}"><div class="sc">{els}</div></div>' if gid else f'<div class="sc">{els}</div>'
reg_rt = '<div class="regs rt"><div class="sc"><i id="r0"></i></div></div>'
ENG_HTML = ('<div class="eng" id="ENG"><div class="ini" id="INI"><div class="ptr">' +
            ''.join(f'<div class="lv" id="ts{s_}">' for s_ in range(NTS)) +
            # (the pointer moves --sx/--sy on every hover; this wrapper zeroes them so #LS isn't restyled)
            '<div class="lv" id="RB"><div class="lv rz">' + ''.join(f'<div class="lv" id="LR{k}">' for k in range(1, NREAD + 1)) + '<div class="lv" id="LS"><div class="lv" id="LT">' + reg_rt +
            # (a plain wrapper: the clock registers make #LT restyle all its children every pass, and
            # this keeps L0 out of that unless its inputs really changed)
            # (L1 zeroes the pointer for everything below, so a pointer move alone restyles nothing past L1)
            # (two wrappers; in Firefox (FFQ) #LM is the size-container re-match clock and #LW restores the arena's size)
            '<div class="lv" id="LM"><div class="lv" id="LW"><div class="lv" id="LO">' + OVERLAY_HTML + HINT_HTML + '</div>'
            '<div class="lv" id="LK"><div class="lv" id="LG">' + ''.join(f'<div class="lv" id="L{l}">' for l in range(NLEV)) +
            '<div class="regs">' + reg_html + '</div>' +
            '</div>' * (NLEV + 7 + NREAD) +
            '<div class="view"><div class="cam">'
            '<i class="floor"></i><i class="ceil"></i><i class="post p1"></i><i class="post p2"></i>'
            '<i class="post p3"></i><i class="post p4"></i><i class="rail rb"></i><i class="rail rl"></i><i class="rail rr"></i>'
            '<i class="rail rn"></i>' + ('<i class="sheet"></i>' if TALK else '') + ''.join(render_html) + '</div></div></div>' + '</div>' * NTS + '</div></div></div>')
assert sorted(map(int, re.findall(r'<i id="r(\d+)">', ENG_HTML))) == list(range(NREGEL)), 'a register with no element: its value would stay its start value'
ENG_CSS = (PHYS_CSS + '\n' + '\n'.join(render_css))
# Firefox negates hypot() by negating its arguments, which leaves it unchanged: x - hypot(3, 4) is x + 5, also
# inside a subtracted min/max/sign/sum and through var(). A product stops the negation there (hypot(..) * 1 is
# folded away, 1 * hypot(..) of numbers is not: of lengths it is too), so every hypot is written 1 * hypot (here, on
# the finished text: cssgraph would fold the 1 away). An unreported Firefox bug: ../../bugs/firefox-hypot-negation.html.
def _calc_bare_hypot(css):
    """a declaration whose whole value is hypot(…) wrapped in calc(): 1 * hypot(…) alone isn't a <number>, so a registered
    property declared so was invalid, its initial value 0 (every box/sphere distance --p<i>_<j>di from aa84d17 on)"""
    out, k = [], 0
    for m in re.finditer(r':hypot\(', css):
        if m.start() < k:
            continue
        depth, j = 1, m.end()
        while depth:
            depth += {'(': 1, ')': -1}.get(css[j], 0)
            j += 1
        out += [css[k:m.start()], ':calc(', css[m.start() + 1:j], ')']
        k = j
    return ''.join(out) + css[k:]


if os.environ.get('HYPOT1', '1') == '1':
    ENG_CSS = re.sub(r'(?<![\w-])hypot\(', '1 * hypot(', _calc_bare_hypot(ENG_CSS))

# ---- per-engine names ------------------------------------------------------------------
# Several engines share one page, so every engine-owned name gets a prefix: custom properties
# (minified to short names), timelines, keyframes and element ids. Shared names (the controls'
# variables, the generic render props) stay as they are.
PFX = os.environ.get('PFX', '')
MINIFY = os.environ.get('MINIFY', '1' if PFX else '0') == '1'
SHARED_NAMES = {'gy', 'kick', 'rst', 'pad', *(of(n, s) for s in SLOTS for n in ('att', 'sx', 'sy'))} | ({'flat', 'entered'} if TALK else set())
if PFX or MINIFY:
    eng_names = [n for n in g.props if n not in SHARED_NAMES] + [f't{ri}' for ri in range(len(REGS))]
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
    ids = r'(RB|LR\d+|LS|LT|LM|LW|LO|LK|LG|L\d+|r\d+|g\d+|ts\d+|w\d+|b\d+|s\d+|ENG|INI)'
    for b_ in BODIES:
        assert not re.fullmatch(r'#[rwbs]\d+', b_['col']), b_['col']
    def rename_css(t):
        t = re.sub(r'--([A-Za-z_][A-Za-z0-9_]*)', lambda m: '--' + ren.get(m.group(1), m.group(1)), t)
        t = re.sub(r'#' + ids + r'(?![0-9A-Za-z_-])', lambda m: '#' + PFX + m.group(1), t)
        t = re.sub(r'@keyframes (clk|q\d+|v\d+)\{', lambda m: f'@keyframes {PFX}{m.group(1)}{{', t)
        t = re.sub(r'animation-name:([^;}]*)', lambda m: 'animation-name:' + ','.join(
            PFX + x if re.fullmatch(r'clk|q\d+|v\d+', x) else x for x in m.group(1).split(',')), t)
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
            shared_names=sorted(SHARED_NAMES),
            scenes=SCENE_NAMES, grav=f(GRAV), nprops=NDECL, nlev=NLEV, nreg=len(REGS),
            engine=dict(RATE=round(1 / STEP, 6), SLEEP_K=SLEEP_K),
            bodyinfo=[dict(k=b['k'], h=b.get('h'), r=b.get('r')) for b in BODIES],
            consts=dict(VW=VIEW_W, VH=VIEW_H, HS=HS, PERSP=f(PERSP), TILT=f(TILT), TY=f(CAM_TY), DIST=f(CAM_DIST),
                        WX=WX, WZ=WZ, CEIL=CEIL,
                        **(dict(VIEWS=talk.views((WX, CEIL), VIEW_W, VIEW_H, PERSP, TILT, CAM_TY, CAM_DIST, YAW)) if TALK else {})))
dst = sys.argv[1] if len(sys.argv) > 1 else 'engine.json'
open(dst, 'w').write(_json.dumps(frag))
print(f'{dst}: N={N} {NDECL} props ({sum(len(r.decls) for r in sheet.rules if r.gate is None)} ungated), {len(groups)} groups, '
      f'{NLEV} levels, {len(REGS)} registers, css {len(ENG_CSS) // 1024} KB', file=sys.stderr)
