#!/usr/bin/env python3
"""Generator for riftlab.css: a first-person physics sandbox in pure CSS (no JavaScript).

A fork of css-physics/src/gen3d.py: the same rigid-body engine (registers read back from layout through view
timelines, one nested element per solver level, gates as @container style() queries, the box/box SAT, the
Gauss-Seidel batches, sleeping and the neighbourhood digests), turned into a game:

  the player    body 0, a sphere that the solver moves like any other body. The arrow keys scroll the page,
                two sawtooth scroll timelines read it (--yaw, --wk), and a latch per axis on #LT turns those
                keydown events into a held direction (bridging the OS's repeat delay): --fW, --fX. Enter clicks
                the page's button, which toggles a popover (--jt): a jump (--jb). Space holds the button :active:
                a press is the next gun, as is a step of the gun wheel the mouse wheel scrolls (--gw): --wsk.
                On a touch screen (--tm) two pads read a finger each, at once (range inputs swung between two
                poses: --pa, --pb): the left walks, the right turns; jump, fire, swap buttons are sliders too.
                The player jumps off the floor, a platform or a body below it.
  platforms     axis-aligned blocks (PLATS) whose faces are finite planes: plane groups the solver masks to
                the face each body is at, chosen per step (plat_face)
  the camera    first person at the player's eye, yawed by YT (the mouse's edge band) plus YP (the portals')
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
# css-physics's solver (rigid3d.py): the stages and helpers this engine shares with gen3d.py
from rigid3d import (f, Gen, V, is0, mul, add, sub, dot, cross, vsub, vscale, num3, quat, S, mass_props, CORN,
                     predict_orientation, broadphase, ray_cast, schedule, contacts, final_state, optimize,
                     property_css, register_keyframes, make_rule, container_names, canon, on_floor, register_css,
                     model, AW, AS, register_body_flags, time_budget, body_readback, body_writeback, body_registers,
                     FACES, RF, pose_keyframes, body_pose, box_faces, shadow_size, face_lighting)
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
WX, WZ, CEIL = 560, 560, 440
WALLS = {'X': 0, 'Z': 2}
PLANES = {  # name: (normal into the room, point on plane)
    'F': ((0, -1, 0), (0, 0, 0)), 'C': ((0, 1, 0), (0, -CEIL, 0)),
    'L': ((1, 0, 0), (-WX, 0, 0)), 'R': ((-1, 0, 0), (WX, 0, 0)),
    'B': ((0, 0, 1), (0, 0, -WZ)), 'N': ((0, 0, -1), (0, 0, WZ)),
}
# platforms: axis-aligned blocks (centre x, z, half extents hx, hz, top height, bottom height; a bottom of 0 stands on
# the floor). Each is one plane group of the solver per body, a plane chosen per body and step (plat_face()): the top
# while the body's centre is over it and above it, else the side it is beside (below the top, within the face's
# extent). PLANES gets the faces only for drawing them (a face against a room wall isn't drawn). A step up the corner,
# a block, a ledge along the back wall, and an island over the room.
PLATS = [
    dict(x=-330, z=-150, hx=80, hz=80, top=60, bot=0),
    dict(x=-420, z=-380, hx=100, hz=100, top=130, bot=0),
    dict(x=0, z=-500, hx=250, hz=60, top=220, bot=196),
    dict(x=300, z=120, hx=90, hz=90, top=170, bot=146),
]
PSIDES = {'l': (0, -1), 'r': (0, 1), 'b': (2, -1), 'f': (2, 1)}     # side: (axis, outward sign)
PDS = 30.0              # a side still holds a body whose centre is this far inside the block
for k, pt in enumerate(PLATS):
    PLANES[f'U{k}'] = ((0, -1, 0), (pt['x'], -pt['top'], pt['z']))
    for sd, (ax, sg) in PSIDES.items():
        c = [pt['x'], 0, pt['z']]
        c[ax] += sg * pt['hx' if ax == 0 else 'hz']
        lim = WX if ax == 0 else WZ
        if abs(c[ax]) < lim - 1:
            n = [0, 0, 0]
            n[ax] = sg
            PLANES[f'G{k}{sd}'] = (tuple(n), tuple(c))
# the plane groups: the room's, and one per platform (P<k>: the face of it the body is at, chosen per step; DYN below)
PLANE_GROUPS = ('F', 'C', 'X', 'Z') + tuple(f'P{k}' for k in range(len(PLATS)))

# camera (must match .cam in ui.css: the build fills its placeholders from these)
VIEW_W, VIEW_H = 960, 540
PERSP = 560.0           # px: 81 degrees across
PITCH = -5.0            # degrees, rotateX (negative looks down)
EYE = 50.0              # the eye above the player's centre
WALKV = 380.0           # walking (running) speed (units/s)
JUMPV = 580.0           # jump speed: ~105 units up (the step is 60, the block 130 = the step + 70, the ledge the block + 90)
AIRC = 0.03             # in the air, the walk steers the velocity this much per step (and not at all with no key held)
JBUF = 0.2              # a jump pressed this long before landing still jumps
# input: the root scroller is R = YP * SROWS px each way; the page starts at its middle, a multiple of YP and WKP
YP = 3600               # scroll px per full turn of the yaw sawtooth (the left/right arrows' axis)
WKP = 400               # the walk timeline's period (scroll px); a step consumes at most +-WKP/2
# mouse look (no pointer lock in CSS): the pointer's offset from the screen's centre is the look's yaw and pitch, so
# moving the mouse turns at once; past EDGE px from the centre the view also keeps turning (up to SPIN rad/s at EDGE +
# EDGEW), so it can turn all the way round. The crosshair is the screen's centre.
LOOKX, LOOKY = 0.0025, 0.0029   # rad per view px: +-69 degrees across the width, +-45 up and down
EDGE, EDGEW, SPIN = 380, 90, 2.4
# touch screens (@media (pointer: coarse): --tm 1; ARCHITECTURE.md §2 "Touch"). Chrome makes one gesture of all the
# fingers, but a range input takes its own finger's touches (Blink's slider reads targetTouches), so each pad is a
# slider over a PADP px square pad, swung each frame between two poses: flat, the pad covers the track's first pad
# length (the value is the finger's x), turned 90deg, its last (its y). The thumb's view timeline reads the value back
# (--pa, --pb: its place in the track, 4 * PADP wide, a scroll container), and #LT keeps the last x and y of each (XA YA, XB YB) and when they
# last changed (UA, UB). A finger only shows by moving: a pad's push counts in full until FADE[0] s pass without a
# change, then fades out by FADE[1] s (a lifted finger turns or walks on that long; a reading that comes late, as in a
# slow frame, dips the speed instead of stopping it). Both assume a resting thumb keeps reporting tiny moves;
# experiments/touch/jitter.html measures that on a phone.
# Both pads are sticks (the centre is rest; TDEAD a dead zone, full at TFULL of the way to the edge): the left walks,
# the right turns at up to TSPIN rad/s and pitches at up to TPITCHV rad/s while pushed. Jump, fire and swap are PADB
# px sliders sliding back and forth (so any landing changes the value): a change is a press. A tap elsewhere aims the
# ray through the tapped point (and presses); fire aims at the centre; swap cycles the guns.
PADP, PADB = 160, 64
FADE = {'A': (0.18, 0.4), 'B': (0.1, 0.25)}     # (full until, gone at) s since the last change
TSTALE = FADE['A'][1]
TDEAD, TFULL = 0.1, 0.8
GTH, GSL = 0.12, 0.3      # the follower: frozen this long = a finger is down; a pad joins a gesture this long before it
TSPIN, TPITCHV, PEPS = 2.8, 1.4, 0.00007    # (PEPS: a change, of a pad width: 0.011 px, under a layout unit, 1/64 px)
BGAP = 0.15     # a button press is a change after BGAP s without one (a resting finger's jitter isn't a press)
# The arrow keys only reach CSS as scrolling, and a held key only as keydown events: one, then nothing for the OS's
# repeat delay (250-600 ms), then repeats; and only the last key pressed repeats. The scroll is therefore read as
# events, and each axis keeps a latch (registers on #LT): a run of scrolling sets the direction; a run shorter than
# RUNMIN (one press scrolls 40 px over ~150 ms) is a press that may become a hold, kept for BRIDGE from its start;
# once repeats keep the scroll moving, the latch lets go RELEASE after the scroll stops. Speed ramps up from R0 over
# RAMP s, so a tap (which can't be told from a hold for BRIDGE) moves less. Enter clicks the page's button, which
# toggles a popover (--jt): a flip is a jump. Space on the focused page holds the button :active: a press (an exact
# edge) is the next gun. The wheel over the game scrolls the gun wheel (--gw, 0-3 a period of three snapped slots): a
# slot's step is the next or the previous gun.
RUNMIN, BRIDGE, RELEASE = 0.25, 0.65, 0.06
# speed: full once repeats confirm a hold (the run outlasted RUNMIN); before that min(cap, r0 + t / ramp), t from the
# press, so a tap (which can't be told from a hold for BRIDGE) walks ~90 units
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
mass_props(BODIES, DENS)


# the scene: every body's start state, the portals' and the player's facing. The player starts facing -z.
SCENES = {
    'lab': dict(bodies=[
        S(0, -22, 380),
        S(-60, -25, -120), S(-60, -75, -120, (0, 0.3, 0)), S(-60, -125, -120, (0, -0.2, 0)),
        S(170, -18, -30, (0, 0.6, 0)), S(-250, -9, 140, (0, 0.2, 0)), S(250, -30, 170, (0, 0.4, 0)),
        S(120, -28, -280), S(0, -242, -500), S(300, -188, 120),
    ], portals=((3, -WX, -(PH - PSINK), 40), (5, 260, -(PH - PSINK), -WZ)), yo=0.0),
}
SCENE_NAMES = list(SCENES)

FIELDS = ['x', 'y', 'z', 'qw', 'qx', 'qy', 'qz', 'vx', 'vy', 'vz', 'wx', 'wy', 'wz']
RANGES = dict(x=(-760, 760), y=(-800, 200), z=(-760, 760), qw=(-1, 1), qx=(-1, 1), qy=(-1, 1), qz=(-1, 1),
              vx=(-5000, 5000), vy=(-5000, 5000), vz=(-5000, 5000), wx=(-150, 150), wy=(-150, 150), wz=(-150, 150))


g = Gen()
PE, P3E = g.PE, g.P3E


eqi = lambda x, k: f'(1 - min(1, abs({x} - {k})))'     # 1 if the integer x is k


# ---- time and input ---------------------------------------------------------------
# The clock and the time bank are css-physics's (#LT). The input comes from the page: --att (the pointer is
# pressed), --sx/--sy (the pointer, view px from the centre), --yaw and --wk (the root scroller's sawtooth timelines,
# on .ptr: the arrow keys), --kbw (Space holds the page), --mp (the pointer is pressed in the grid), --jt (the popover
# Enter toggles), --gw (the gun wheel), --wsel (a weapon slot is pressed: its index + 1), --rst (reset is pressed). #LT
# makes --fW/--fX (walk, strafe), --jb (a jump is pending: Enter) and --wsk (Space or the wheel picked a gun: its index
# + 1) of them.
g.reg('now', inherits=False)
for c in ['gy', 'att', 'sx', 'sy', 'rst', 'yaw', 'wk', 'gw', 'wsel', 'yt', 'kbw', 'fW', 'fX', 'wsk', 'tm', 'pa', 'pb', 'pj', 'pf', 'pq', 'fch', 'wch', 'fo']:
    g.reg(c)
for _n in ('jb', 'jt', 'jfl', 'mp'):
    g.reg(_n, syntax='<integer>')
for i in range(N):
    for fl in FIELDS:
        g.reg(f'i{fl}{i}')
        g.reg(f'{fl.upper()}{i}')
TP, DB = g.reg('TP', inherits=False), g.reg('DB', inherits=False)
# the keyboard and wheel (#LT): Space, the pointer, the popover and the wheel's slot as seen (QS = Space + 2 x pointer +
# 4 x popover + 8 x (slot + 1); the slot part 0 until the first live pass writes it), the last jump (JB: 1 + its time,
# 0 for none), and per latch axis the scroll seen (K), the direction (S), the last scroll (L), the run's start (R)
LREGS = ['QS', 'JB'] + [f'{v}{a}' for a in LATCH for v in 'KSLR'] + ['XA', 'YA', 'UA', 'XB', 'YB', 'UB', 'VJ', 'VF', 'VQ', 'UJ', 'UF', 'UQ', 'FV', 'FU', 'IA', 'IB', 'SPR']
for _n in LREGS:
    g.reg(_n, inherits=False)
    g.reg('N' + _n, inherits=False)
g.reg('NAP', inherits=False)     # (written from #LT too: the press seen, the turn)
g.reg('NYT', inherits=False)
g.reg('SWl')
g.reg('SXl')
g.reg('QSl')
for _n in ('UAl', 'TPl', 'JBl'):
    g.reg(_n)
for _n in ('isxA', 'rxA', 'ryA', 'chA', 'hlA', 'gnA', 'ghA', 'isxB', 'rxB', 'ryB', 'chB', 'hlB', 'gnB', 'ghB', 'jch', 'foc', 'gf'):
    g.reg(_n)     # (#LT: the touch pads' readings, below)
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
GLOB = ['GI', 'AP', 'WP', 'YT', 'PT', 'YP', 'PAs', 'PAx', 'PAy', 'PAz', 'PBs', 'PBx', 'PBy', 'PBz', 'PAn', 'PBn']
for _n in GLOB:
    g.reg(_n)
    g.reg('i' + _n)
SLEEP_K = int(os.environ.get('SLEEP_K', 45))
SLEEP_DX, SLEEP_DA = 0.03, 0.0008
register_body_flags(g, N)     # (sleep counter and flags; the gates AW, AS: rigid3d.py)
LS_TIME = time_budget(STEP)
h = f(STEP)
L0, L1, LC, L2, LF = 0, 1, 1, 2, 3

cur = {i: {fl: V(f'{fl.upper()}{i}') for fl in FIELDS} for i in range(N)}

# ---- the eye and the aim ray (L0) --------------------------------------------------
# camera: .cam is translateZ(PERSP) rotateX(PITCH) rotateY(yt) translate3d(-eye), the eye at the player's centre
# raised by EYE. The pointer (sx, sy) is the camera-space direction (sx, sy, -PERSP); undo rotateX, then rotateY.
# the look: yaw = YT + YP + sx * LOOKX, pitch = PITCH - sy * LOOKY (the pointer's offset); the aim is the screen's
# centre, the camera-space direction (0, 0, -PERSP): undo rotateX, then rotateY
# touch: the pointer doesn't look (1 - tm), the look pad's pitch (PT) does, and the aim goes through the tapped point
# (ax, ay), or the centre for the fire button (fch)
dz = lambda v: f'(sign({v}) * clamp(0, (abs({v}) - {TDEAD}) / {TFULL - TDEAD}, 1))'     # a stick's dead zone and reach
LYAW = f'(1 - var(--tm)) * var(--sx) * {LOOKX}'
LPITCHv = lambda pt: f'{f(math.radians(PITCH))} - (1 - var(--tm)) * var(--sy) * {LOOKY} + var(--tm) * {pt}'
LPITCH = LPITCHv('var(--PT)')
cyw = g.P('cyw', f'cos(var(--yt) + {LYAW})', 0)
syw = g.P('syw', f'sin(var(--yt) + {LYAW})', 0)
cp_ = g.P('cph', f'cos({LPITCH})', 0)
sp_ = g.P('sph', f'sin({LPITCH})', 0)
ax_, ay_ = 'var(--tm) * (1 - var(--fch)) * var(--sx)', 'var(--tm) * (1 - var(--fch)) * var(--sy)'
RO = g.P3('ro', (cur[PLAYER]['x'], f"{cur[PLAYER]['y']} - {f(EYE)}", cur[PLAYER]['z']), 0)
# the camera-space direction (ax, ay, -PERSP): undo rotateX (its z: rz), then rotateY
rz = g.P('rcz', f'-1 * {ay_} * {sp_} - {f(PERSP)} * {cp_}', 0)
RD = g.P3('rd', (f'{ax_} * {cyw} - {rz} * {syw}', f'{ay_} * {cp_} - {f(PERSP)} * {sp_}', f'{ax_} * {syw} + {rz} * {cyw}'), 0)
rdl = g.P('rdl', f"hypot({', '.join(RD)})", 0)
RDN = g.P3('rn', tuple(f'{c} / {rdl}' for c in RD), 0)

# ---- predict + rotation matrices + broadphase (L0) ------------------------------
B = {}
M = model(globals())     # (what rigid3d.py's stages read)
for i, b in enumerate(BODIES):
    c = cur[i]
    damp = f'(1 - {LIN_DAMP} * {h})'
    if i == PLAYER:
        # walking: the velocity eases toward the walk along the facing, so the two steps of a frame move the same in
        # sum. Flung faster than walking (a portal exit), the player keeps the momentum and steers only a little until
        # it has slowed down. In the air it keeps its velocity and the walk only steers it (AIRC), so a jump carries
        # the run-up. (forward fW, right fX, at most 1 together)
        wn = f'{f(WALKV)} / max(1, hypot(var(--fW), var(--fX)))'
        wvx = g.P('wvx', f'(var(--fW) * {syw} + var(--fX) * {cyw}) * {wn}', L0, AW(i))
        wvz = g.P('wvz', f'(var(--fX) * {syw} - var(--fW) * {cyw}) * {wn}', L0, AW(i))
        # on the ground: on the floor, on a platform's top, or resting on a body below (near it, above its centre, not
        # moving up or down much); from the current state, so the flag needn't wait for this step's contacts
        rr = b['r']
        on = [f"sign(max(0, {c['y']} + {f(rr + 4)}))"]
        for pt in PLATS:
            on.append(f"sign(max(0, {f(pt['hx'])} - abs({c['x']} - {f(pt['x'])}))) * sign(max(0, {f(pt['hz'])} - abs({c['z']} - {f(pt['z'])}))) * "
                      f"sign(max(0, 4 - abs({c['y']} + {f(pt['top'] + rr)})))")
        for j, bj in enumerate(BODIES):
            if j != i:
                cj = cur[j]
                on.append(f"sign(max(0, {f(rr + bj['R'] + 4)} - hypot({c['x']} - {cj['x']}, {c['y']} - {cj['y']}, {c['z']} - {cj['z']}))) * "
                          f"sign(max(0, {cj['y']} - {c['y']} - 5)) * sign(max(0, 60 - abs({c['vy']})))")
        gnd = g.P('gnd', f"min(1, {' + '.join(on)})", L0, AW(i), syntax='<integer>')
        jmp = g.P('jmp', f'var(--jb) * {gnd}', L0, AW(i), syntax='<integer>')
        spd = f"hypot({c['vx']}, {c['vz']})"
        ka = g.P('wka', f"{gnd} * (0.5 - 0.48 * clamp(0, ({spd} - 450) / 200, 1)) + (1 - {gnd}) * {f(AIRC)} * sign(abs(var(--fW)) + abs(var(--fX)))", L0, AW(i))
        vel = g.P3(f'u{i}', (f"({c['vx']} + ({wvx} - {c['vx']}) * {ka}) * {damp}",
                             f"(1 - {jmp}) * ({c['vy']} + var(--gy) * {h}) * {damp} - {jmp} * {f(JUMPV)}",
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
    q, col = predict_orientation(M, i, c, om)
    d = dict(v=vel, o=om, p=pos, q=q, X=tuple(c[a] for a in 'xyz'))
    if col:
        d['col'] = col
    B[i] = d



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


_pf = {}


def plat_face(i, k):
    """platform k's face that body i is at (props, L0): its normal, its depth d0 = n . (P0 - p) and whether it holds
    the body (a): the top while the centre is over it and above it (so a body below passes up through a ledge and
    lands on it), else the side the centre is furthest out past (an x side or a z side), while the centre is below the
    top, above the bottom (bottom - R), within the face's extent plus half the body's radius, and no more than PDS
    inside the block. One group instead of five: every group is rules tested on every level each pass."""
    if (i, k) in _pf:
        return _pf[(i, k)]
    p, R = B[i]['p'], BODIES[i]['R']
    pt = PLATS[k]
    pos = lambda e: f'sign(max(0, {e}))'
    P_ = lambda n, e, **kw: g.P(f'zq{k}{n}{i}', e, L0, AW(i), **kw)
    dx, dz = f"({p[0]} - {f(pt['x'])})", f"({p[2]} - {f(pt['z'])})"
    ox = P_('x', f"abs({dx}) - {f(pt['hx'])}")
    oz = P_('z', f"abs({dz}) - {f(pt['hz'])}")
    t = P_('t', f"{pos(f'-1 * {ox}')} * {pos(f'-1 * {oz}')} * {pos(f'{f(-pt['top'] + 2)} - {p[1]}')}", syntax='<integer>')
    sx = P_('s', pos(f'{ox} - {oz}'), syntax='<integer>')
    nn = (P_('a0', f'(1 - {t}) * {sx} * sign({dx})'), P_('a1', f'-1 * {t}'), P_('a2', f'(1 - {t}) * (1 - {sx}) * sign({dz})'))
    d0 = P_('d', f"{t} * ({f(pt['top'])} + {p[1]}) - (1 - {t}) * ({sx} * {ox} + (1 - {sx}) * {oz})")
    side = (f"(1 - {t}) * {pos(f'{p[1]} + {f(pt['top'] - 2)}')} * {pos(f'{f(-pt['bot'] + R)} - {p[1]}')} * "
            f"({sx} * {pos(f'{f(0.5 * R)} - {oz}')} + (1 - {sx}) * {pos(f'{f(0.5 * R)} - {ox}')}) * "
            f"({sx} * {pos(f'{ox} + {f(PDS)}')} + (1 - {sx}) * {pos(f'{oz} + {f(PDS)}')})")
    act = P_('h', f'{t} + {side}', syntax='<integer>')
    _pf[(i, k)] = (nn, d0, act)
    return _pf[(i, k)]


M.DYN = {f'P{k}': (lambda i, k=k: plat_face(i, k)[:2]) for k in range(len(PLATS))}


def plane_mask(i, pl):
    return hole(i, pl) if pl in ('F', 'C', 'X', 'Z') else f'(1 - {plat_face(i, int(pl[1:]))[2]})'


# (rigid3d.py: plane and pair flags, the holes and the platforms masking plane contacts; digests)
groups = broadphase(M, plane_mask, PLANE_GROUPS)

# ---- tractor gun (L0) ---------------------------------------------------------------
# Picking (pk: the first live pass of a press with weapon 0 and nothing held) ray-casts every body but the player
# once, as css-physics's pick does, and latches the nearest hit within RANGE (GI = index + 1; 0: nothing).
PK = ('pk', 1)
tvals, CC = ray_cast(M, RO, RD, PK, skip={PLAYER})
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

# A platform in the way stops the shot: no portal (portals go on the room's six surfaces only). The ray's slab test
# against each platform's box, as the tractor's against a box's.
tpl = []
for k, pt in enumerate(PLATS):
    lo, hi = (pt['x'] - pt['hx'], -pt['top'], pt['z'] - pt['hz']), (pt['x'] + pt['hx'], -pt['bot'], pt['z'] + pt['hz'])
    t1 = [g.P(f'pl{k}s{a}', f'({f(lo[a])} - {RO[a]}) / {dsafe(RD[a])}', 0, PS) for a in range(3)]
    t2 = [g.P(f'pl{k}e{a}', f'({f(hi[a])} - {RO[a]}) / {dsafe(RD[a])}', 0, PS) for a in range(3)]
    tn = g.P(f'pl{k}n', f"max({', '.join(f'min({x}, {y})' for x, y in zip(t1, t2))})", 0, PS)
    tf = g.P(f'pl{k}f', f"min({', '.join(f'max({x}, {y})' for x, y in zip(t1, t2))})", 0, PS)
    hit = f'sign(max(0, {tf} - {tn})) * sign(max(0, {tn}))'
    tpl.append(f'({hit} * {tn} + (1 - {hit}) * 1000000000)')
g.P('pbk', f"sign(max(0, {tM} - min({', '.join(tpl)})))", 0, PS, syntax='<integer>')

# Gauss-Seidel schedule (rigid3d.py): the planes first, then round-robin pair rounds, each batch its own level
M.sched = schedule(M)
LB, SCHED, PLANE_LEV, PAIR_LEV = M.sched.LB, M.sched.SCHED, M.sched.PLANE_LEV, M.sched.PAIR_LEV

# ---- narrowphase, touch flags, the solve, the final state (rigid3d.py) --------------------------------------
M.groups = groups
_solve = M.solve = contacts(M)
NBT, LF, LFIN, Kfin = _solve.NBT, _solve.LF, _solve.LFIN, _solve.Kfin
new = final_state(M)


# ---- next state (LF) and the portals (LP) -------------------------------------------------------------------
# The player's velocity is the solver's like any body's; its spin is dropped (it never rolls). The final velocities,
# spin and orientation are props here: the teleport on LP maps them.
for i, b in enumerate(BODIES):
    for k, a in enumerate('xyz'):
        new[(i, 'v' + a)] = g.P(f'fv{i}{a}', new[(i, 'v' + a)], LF, AW(i))
        new[(i, 'w' + a)] = '0' if i == PLAYER else g.P(f'fw{i}{a}', new[(i, 'w' + a)], LF, AW(i))
    for k in 'wxyz':
        new[(i, 'q' + k)] = g.P(f'fq{i}{k}', new[(i, 'q' + k)], LF, AW(i))

# (rigid3d.py: N* and the sleep counter; a rift shot wakes everything: what rests where a portal opens falls in)
body_writeback(M, new, LF, FIELDS, SLEEP_K, wake=lambda i: g.A(f'NSC{i}', '0', LF, ('ps', 1)))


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
# the weapon: a pressed bar tile (wsel) or the key 1, 2 or 3 (wsk, #LT)
_ws = 'max(var(--wsel), var(--wsk), var(--wch) * (mod(var(--WPr) + 1, 3) + 1))'     # (the touch swap button: the next gun)
g.P('NWP', f'sign({_ws}) * ({_ws} - 1) + (1 - sign({_ws})) * var(--WPr)', LF)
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
        g.A(f'NP{P}{c}', f'var(--ph{c}) * (1 - var(--pbk)) + var(--P{P}{c}) * var(--pbk)', LF, (f'ps{P.lower()}', 1))
        g.A(f'NP{P}{c}', f'var(--iP{P}{c})', LF, ('rst', 1))
    # P{P}n flips on each shot of portal P (psa/psb is one live pass): the page restarts the portal's opening and its
    # ripple by switching between two animation names on it
    g.P(f'NP{P}n', f'var(--P{P}n)', LF)
    g.A(f'NP{P}n', f'1 - var(--P{P}n)', LF, (f'ps{P.lower()}', 1))
    g.A(f'NP{P}n', '0', LF, ('rst', 1))
g.levels = max(g.levels, LP + 1)     # (LP holds only alternative declarations)
NLEV = g.levels
LFIN = NLEV - 1
assert LFIN == LP, (LFIN, LP)

# (the first NLT are written and read on #LT: the clock and the latches)
REGS = [('TP', 'NTP', 0, 100), ('DB', 'NDB', 0, 0.1)]
REGS += [('QS', 'NQS', 0, 40), ('JB', 'NJB', 0, 102)]
for a, la in LATCH.items():
    REGS += [(f'K{a}', f'NK{a}', 0, la['per']), (f'S{a}', f'NS{a}', -2, 2), (f'L{a}', f'NL{a}', 0, 100), (f'R{a}', f'NR{a}', 0, 100)]
for P in 'AB':      # the touch pads: the last x and y (0-1 across the pad) and when they last changed
    REGS += [(f'X{P}', f'NX{P}', -0.1, 1.1), (f'Y{P}', f'NY{P}', -0.1, 1.1), (f'U{P}', f'NU{P}', 0, 100)]
REGS += [('VJ', 'NVJ', -0.1, 1.1), ('VF', 'NVF', -0.1, 1.1), ('VQ', 'NVQ', -0.1, 1.1)]     # the touch buttons' values
REGS += [('UJ', 'NUJ', 0, 100), ('UF', 'NUF', 0, 100), ('UQ', 'NUQ', 0, 100)]     # ... and when they last changed
REGS += [('IA', 'NIA', 0, 2), ('IB', 'NIB', 0, 2)]     # the touch pads: the half (x or y) their last reading was in
REGS += [('FV', 'NFV', -0.1, 1.1), ('FU', 'NFU', 0, 100)]     # the touch follower: its reading, when it last changed
REGS += [('SPR', 'NSPR', 0, 1)]     # (a spare: #LT's registers fill their cells in pairs, NLT must be even)
NLA = len(REGS)     # (animated on #LT; the rest on #LS)
REGS += [('AP', 'NAP', 0, 5), ('YT', 'NYT', -1, 7.5), ('PT', 'NPT', -1.5, 1.5)]
NLT = len(REGS)
REGS += [('GI', 'NGI', 0, N + 1), ('WP', 'NWP', 0, 4), ('YP', 'NYP', -1, 7.5)]
for P in 'AB':
    REGS += [(f'P{P}s', f'NP{P}s', 0, 8), (f'P{P}x', f'NP{P}x', -800, 800), (f'P{P}y', f'NP{P}y', -800, 200), (f'P{P}z', f'NP{P}z', -800, 800),
             (f'P{P}n', f'NP{P}n', 0, 2)]
REGS += body_registers(N, FIELDS, RANGES, SLEEP_K)

# ---- inliner, minimal inheritance, shared names (rigid3d.py) -----------------------------
decl_level = optimize(M)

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
out.extend(property_css(g))
w(lbl.section('Clock and register keyframes', '--now counts 0 to 100 every 100 s; one keyframes rule per register maps its view timeline onto its value range'))
out.extend(register_keyframes(REGS))
_sl = [ri for ri, r in enumerate(REGS) if r[0] in ('SW', 'SX', 'QS', 'UA', 'TP', 'JB')]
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
  f'--pe:calc(var(--att) * {eqi("var(--APr)", "2 * var(--tm)")});--yt:calc(var(--YT) + var(--YP));')
w(portal_decls('P') + ';')
for P in 'AB':
    w(''.join(f'--q{P}{k}:{decode(f"s{P}", {s_: q_[ki] for s_, q_ in QF.items()})};' for ki, k in enumerate('wxyz')))
    w(f'--yN{P}:{decode(f"s{P}", YAWN)};--yM{P}:{decode(f"s{P}", YAWM)};')
for i in range(N):
    out.extend(body_readback(i, FIELDS))
    # awake unless still for SLEEP_K passes; reset or the tractor wakes it, and the player walking (an arrow's latch,
    # Space) wakes the player (SC comes back from its register a hair off, so it's compared with a margin of 0.5)
    wake = (' + sign(abs(round(var(--SWl))) + abs(round(var(--SXl))) + abs(var(--jt) - mod(round(down, round(var(--QSl)) / 4, 1), 2))'
            f' + var(--tm) * sign(max(0, {TSTALE} - mod(var(--TPl) - var(--UAl) + 100, 100))) + sign(max(0, var(--JBl) - 0.5)))') if i == PLAYER else ''
    w(f'--SC{i}:var(--isc{i}, 0);--aw{i}:calc(min(1, sign(max(0, {SLEEP_K + 0.5} - var(--SC{i}))) + var(--rst) + '
      f'1 - min(1, abs(var(--GI) - {i + 1})){wake}));'
      f'--nr{i}:calc(sign(max(0, {SLEEP_K - 0.5} - var(--SC{i}))));--mf{i}:calc(sign(max(0, 1.5 - var(--SC{i}))));')
w('--any:calc(sign(' + ' + '.join(f'var(--aw{i})' for i in range(N)) + '));}')
w(lbl.section('Clock and time budget (#LT)', 'the clock and the time bank: whether this pass advances time by one step; the passes a press acts on'))
_lt = range(NLA)
w(f'#LT{{animation-name:clk,{",".join(f"q{r}" for r in _lt)};animation-duration:100s{",auto" * NLA};animation-iteration-count:infinite{",1" * NLA};'
  f'animation-timing-function:linear;animation-fill-mode:both;animation-timeline:auto,{",".join(f"--t{r}" for r in _lt)};')
w('--TP:var(--now);--DB:0;' + LS_TIME)
md = lambda e: f'mod({e} + 100, 100)'
upd = lambda new, old: f'calc(var(--live) * ({new}) + (1 - var(--live)) * {old})'
# Space, the pointer, the popover and the wheel's slot as last seen (QS)
qs = 'round(var(--QS))'
sp0, mp0 = f'mod({qs}, 2)', f'mod(round(down, {qs} / 2, 1), 2)'
jt0, ws0 = f'mod(round(down, {qs} / 4, 1), 2)', f'round(down, {qs} / 8, 1)'
QNOW = 'var(--kbw) + 2 * var(--mp) + 4 * var(--jt) + 8 * (mod(round(var(--gw)), 3) + 1)'
w(f'--QS:calc({QNOW});--JB:0;--NQS:{upd(QNOW, qs)};')
# the touch pads (see PADP above): a reading t (px along the track) is the finger's x below PADP - 1, its y above
# The track is 4 pads long (thumb 2 px: t = the point along it - 1): flat, the pad is its first pad length (x); turned,
# its last (y); the two pad lengths between are a dead band, so a finger that slides past the pad's edge (it keeps
# the slider) clamps in its own axis: with the halves touching, pushing up past the top read as x = 1 every other
# frame (the view jittered sideways while looking up and down).
# (The pads' registers are written every pass, not only on live ones: at 90-120 Hz some frames have no live pass,
# and readings sampled only on live passes could fall in step with the pose and never show a resting thumb's moves.)
_pl = PADP - 1
for P, pv in (('A', 'pa'), ('B', 'pb')):
    t_ = f'(var(--{pv}) * {4 * PADP - 2})'     # (the thumb's place in its track, which is a scroll container: ui.css)
    isx = f'sign(max(0, {2 * PADP} - {t_}))'
    rx, ry = f'clamp(0, {t_} / {_pl}, 1)', f'clamp(0, ({t_} - {3 * PADP - 1}) / {_pl}, 1)'
    w(f'--X{P}:0.5;--Y{P}:0.5;--U{P}:0;--I{P}:0;--isx{P}:calc({isx});--rx{P}:calc({rx});--ry{P}:calc({ry});'
      # changed: the measured coordinate differs from the one kept; held (before this pass): changed within TSTALE
      # (or the reading switched halves: a slider's value only changes on a touch move, so a move in the other pose
      # than the last shows even if the finger didn't move, as a resting thumb's moves often don't)
      f'--ch{P}:calc(max(sign(abs(var(--isx{P}) - round(var(--I{P})))), sign(max(0, var(--isx{P}) * abs(var(--rx{P}) - var(--X{P})) + (1 - var(--isx{P})) * abs(var(--ry{P}) - var(--Y{P})) - {PEPS}))));'
      f'--hl{P}:calc(sign(max(0, {FADE[P][1]} - {md(f"var(--now) - var(--U{P})")})));'
      f'--gn{P}:calc(clamp(0, ({FADE[P][1]} - {md(f"var(--now) - var(--U{P})")}) / {f(FADE[P][1] - FADE[P][0])}, 1));'
      # a landing (changed, not held): the other coordinate starts at the middle (only then: a resting thumb that sends
      # nothing, held by the follower, keeps its push)
      f'--NX{P}:calc(var(--isx{P}) * var(--rx{P}) + (1 - var(--isx{P})) * ((1 - var(--ch{P}) * (1 - var(--hl{P}))) * var(--X{P}) + var(--ch{P}) * (1 - var(--hl{P})) * 0.5));'
      f'--NY{P}:calc((1 - var(--isx{P})) * var(--ry{P}) + var(--isx{P}) * ((1 - var(--ch{P}) * (1 - var(--hl{P}))) * var(--Y{P}) + var(--ch{P}) * (1 - var(--hl{P})) * 0.5));'
      f'--NU{P}:calc(var(--ch{P}) * var(--now) + (1 - var(--ch{P})) * var(--U{P}));'
      f'--NI{P}:calc(var(--isx{P}));')
# the buttons: a press is a change of the value (a landing; the slider slides, so any landing moves it)
# (the registers start at -0.1, below any reading: a button counts changes once its register was written, so the
# first reading at load isn't a press; and only a change after BGAP s without one, a landing, so a finger resting on
# it and jittering presses once)
_arm = lambda v: f'sign(max(0, var(--{v}) + 0.05))'
w('--VJ:-0.1;--VF:-0.1;--VQ:-0.1;--UJ:0;--UF:0;--UQ:0;--SPR:0;--NSPR:0;')
# A finger down that doesn't move: the follower (ui.css .fo) is a snap scroller whose snap area flips every frame, so it
# re-snaps after every layout, except while a scroll gesture is active (Chrome defers layout snaps then: css-physics's
# "finger down"); a vertical drag on a pad starts one (it scrolls nothing). Frozen for GTH s (gf): some finger is down,
# since FU, about when the gesture began. A pad whose finger joined it (its last change no earlier than FU - GSL) stays
# held while it lasts (gh), however still the finger: a phone sends no moves for a resting thumb. It's one bit for
# every finger: a thumb lifted while another stays down keeps its pad held until both lift.
w(f'--FV:0;--FU:0;--foc:calc(sign(max(0, abs(var(--fo) - var(--FV)) - 0.01)));--NFV:calc(var(--fo));'
  f'--NFU:calc(var(--foc) * var(--now) + (1 - var(--foc)) * var(--FU));'
  f'--gf:calc(var(--tm) * sign(max(0, {md("var(--now) - var(--FU)")} - {GTH})));'
  + ''.join(f'--gh{P}:calc(var(--gf) * sign(max(0, 50 - {md(f"var(--U{P}) - var(--FU) + {GSL}")})));' for P in 'AB'))
for nm, r, v, u, tmg in (('jch', 'pj', 'VJ', 'UJ', ''), ('fch', 'pf', 'VF', 'UF', ' * var(--tm)'), ('wch', 'pq', 'VQ', 'UQ', ' * var(--tm)')):
    chg = f'{_arm(v)} * sign(max(0, abs(var(--{r}) - var(--{v})) - {PEPS}))'
    w(f'--{nm}:calc(var(--live){tmg} * {chg} * sign(max(0, {md(f"var(--now) - var(--{u})")} - {BGAP})));'
      f"--N{v}:{upd(f'var(--{r})', f'var(--{v})')};--N{u}:{upd(f'{chg} * var(--now) + (1 - {chg}) * var(--{u})', f'var(--{u})')};")

# jump (Enter): Enter clicks the page's button, which toggles the popover (--jt); a flip since the last live pass is a
# click since, unless Space's hold or the pointer's press ended with it (their release clicks the button too). It's
# kept JBUF s (JB = 1 + its time; 0 once older than 0.3 s), so one pressed just before landing still jumps.
# On a touch screen only the jump button jumps: a tap on the game is a click on the button (it toggles the popover) that
# comes with its :active in the same frame, which the pointer test above doesn't catch.
w(f"--jfl:calc(max(var(--jch), (1 - var(--tm)) * var(--live) * abs(var(--jt) - {jt0}) * (1 - {sp0} * (1 - var(--kbw))) * (1 - {mp0} * (1 - var(--mp)))));")
jage = md('var(--now) - var(--JB) + 1')
w(f"--NJB:{upd(f'var(--jfl) * (1 + var(--now)) + (1 - var(--jfl)) * sign(max(0, var(--JB) - 0.5)) * sign(max(0, 0.3 - {jage})) * var(--JB)', 'var(--JB)')};"
  f"--jb:calc(max(var(--jfl), sign(max(0, var(--JB) - 0.5)) * sign(max(0, {JBUF} - {jage}))));")
# the next gun: a Space press (:active rising: an exact edge), or a step of the gun wheel: its slot (round(gw), 0-2 in
# a period of three) against the one seen (ws0 = 1 + it; 0 until the first live pass, which is no step); a step down
# is the next gun, up the previous one. wsk: the gun + 1, on the live pass that sees it.
press = f'((1 - {sp0}) * var(--kbw))'
GWD = f'(mod(round(var(--gw)) - {ws0} + 5, 3) - 1)'
gst = f'(sign({ws0}) * {GWD} + {press})'
w(f"--wsk:calc(var(--live) * sign(abs({gst})) * (mod(var(--WPr) + {gst} + 3, 3) + 1));")
# the arrow-key latches: the scroll since the last live pass, as events (see RUNMIN above)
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
    w(f'--NK{a}:{upd(cur_, K)};--NS{a}:{upd(f"{nr} * {m} + (1 - {nr}) * (1 - {rel}) * {Sr}", Sr)};'
      f'--NL{a}:{upd(f"abs({m}) * var(--now) + (1 - abs({m})) * {L_}", L_)};--NR{a}:{upd(f"{nr} * var(--now) + (1 - {nr}) * {R_}", R_)};')
conf = lambda a: f"sign(max(0, {md('var(--L' + a + ') - var(--R' + a + ')')} - {RUNMIN}))"
rmp = lambda a: f"({conf(a)} + (1 - {conf(a)}) * min({LATCH[a]['cap']}, {LATCH[a]['r0']} + {md('var(--now) - var(--R' + a + ')')} / {LATCH[a]['ramp']}))"
w(f'--fW:calc(clamp(-1, -1 * round(var(--SW)) * {rmp("W")} - var(--tm) * max(var(--gnA), var(--ghA)) * {dz("(2 * var(--YA) - 1)")}, 1));'
  f'--fX:calc(clamp(-1, round(var(--SX)) * {rmp("X")} + var(--tm) * max(var(--gnA), var(--ghA)) * {dz("(2 * var(--XA) - 1)")}, 1));')
# the press seen (AP: the live passes it has been seen on, up to 3) and the turn. A press acts on its first live pass
# (AP 0); on a touch screen on its third (AP 2): a tap brings :hover and :active in the same frame, and the tapped
# cell's position (--sx/--sy, a view timeline) arrives a frame later, so the first pass would aim at the last tap
w(f'--NAP:calc(var(--live) * var(--att) * min(var(--APr) + 1, 3) + (1 - var(--live)) * var(--APr));'
  f'--NYT:calc((1 - var(--rst)) * mod(var(--YT) + var(--live) * ((1 - var(--tm)) * sign(var(--sx)) * clamp(0, (abs(var(--sx)) - {EDGE}) / {EDGEW}, 1) * {f(SPIN * STEP)}'
  f' + var(--tm) * max(var(--gnB), var(--ghB)) * {dz("(2 * var(--XB) - 1)")} * {f(TSPIN * STEP)}) + 6.283185, 6.283185)'
  f' + var(--rst) * var(--iYT));'
  f'--NPT:calc((1 - var(--rst)) * clamp(-1.2, var(--PT) - var(--live) * var(--tm) * max(var(--gnB), var(--ghB)) * {dz("(2 * var(--YB) - 1)")} * {f(TPITCHV * STEP)}, 1.2));')
for i in range(N):
    w(f'--ac{i}:calc(var(--aw{i}) * var(--live));--as{i}:calc((1 - var(--aw{i})) * var(--live) * var(--any));'
      f'--rd{i}:calc(var(--ac{i}) * (1 - var(--nr{i})));')
w('--mix:calc(var(--live) * var(--any) * sign(' + ' + '.join(f'1 - var(--aw{i})' for i in range(N)) + '));')
w('--anyrd:calc(sign(' + ' + '.join(f'var(--rd{i})' for i in range(N)) + '));')
# the press acts once (pe: AP says it is the pass to act on, above); or the touch fire button's press (fch)
_pe = 'min(1, var(--pe) + var(--fch))'
w(f"--pk:calc(var(--live) * {_pe} * (1 - var(--hd)) * {eqi('var(--WPr)', 0)});"
  f"--ln:calc(var(--live) * {_pe} * var(--hd) * {eqi('var(--WPr)', 0)});"
  f"--psa:calc(var(--live) * {_pe} * {eqi('var(--WPr)', 1)});--psb:calc(var(--live) * {_pe} * {eqi('var(--WPr)', 2)});"
  '--ps:calc(var(--psa) + var(--psb))}')
blocks = OrderedDict()
for lev, gate, name, expr in g.decl:
    blocks.setdefault((lev, gate), []).append(f'--{name}:calc({_simplify(expr) if SIMPLIFY else expr})')
_ord_key = lambda kv: 1.2 if isinstance(kv[0][1], tuple) and kv[0][1][0] == 'GIr' else \
    {('pk', 1): 1.5, ('psa', 1): 1.6, ('psb', 1): 1.6, ('ps', 1): 1.7, ('rst', 1): 3}.get(kv[0][1], 0)
_ord = sorted(blocks.items(), key=_ord_key)
_rule = make_rule(g, decl_level)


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
w(lbl.section('Container names (named gates)', 'body i\'s rules name container bi, which the levels carry only while it is awake or near an awake body'))
w(container_names(N))
w(','.join(f'#L{l}' for l in range(NLEV)) + '{container-name:var(--AN)}#L1{--sx:0;--sy:0;--pa:0;--pb:0;--pj:0;--pf:0;--pq:0}')


def scene_decls(sn):
    """every body's start state (bodies resting on the floor start asleep), the portals and the facing"""
    sc = SCENES[sn]

    d = [f'--i{fl}{i}:{f(val)}' for i in range(N) for fl, val in zip(FIELDS, canon(sc['bodies'][i]))]
    d += [f'--isc{i}:{SLEEP_K + 1 if i != PLAYER and on_floor(sc["bodies"][i], BODIES[i]) else 0}' for i in range(N)]
    for P, (s_, x_, y_, z_) in zip('AB', sc['portals']):
        d += [f'--iP{P}s:{s_}', f'--iP{P}x:{f(x_)}', f'--iP{P}y:{f(y_)}', f'--iP{P}z:{f(z_)}', f'--iP{P}n:0']
    d.append(f"--iYT:{f(sc['yo'])};--iYP:0;--iPT:0")
    return ';'.join(d)


w(lbl.section('Scene start state (#INI)', 'every body\'s start state, the portals and the facing; reset returns to it'))
w(f'#INI{{{scene_decls(SCENE_NAMES[0])}}}')


_rc, NREGEL, NTS = register_css(g, REGS, HS, lbl)
out.extend(_rc)
PHYS_CSS = '\n'.join(out)

# ---- render ----------------------------------------------------------------------------
# The scene is drawn three times: from the eye, and inside each portal's window as seen out of the other portal.
# Every copy's bodies animate their own pose from the registers' timelines (classes, not ids, for that reason).
render_css, body_html, disc_html = [], [], []
render_css.append(lbl.section('Bodies', 'each body\'s wrapper animates its pose from the registers\' timelines (css-physics); boxes get six faces, spheres a disc facing the eye'))
render_css.append(lbl.group('Pose keyframes'))
_pk, RIDX = pose_keyframes(REGS, N)
render_css.extend(_pk)
_gi = RIDX['GI']
for i, b in enumerate(BODIES):
    render_css.append(lbl.group(f'Body {i}: {"the player" if i == PLAYER else "box" if b["k"] == "box" else "sphere"}'))
    render_css.append(body_pose(i, b, RIDX, '.'))
    if b['k'] == 'box':
        _fc, faces = box_faces(i, b, '.')
        render_css.extend(_fc)
        inner = f'<div class="bd bx b{i}">{faces}</div>'
    else:
        render_css.append(f'.w{i},.d{i}{{--r:{f(b["r"])}}}')
        inner = f'<div class="bd sp b{i}"><i class="eq"></i><i class="eq eq2"></i></div>'
        # the disc faces the eye, so it follows the camera every frame: it has a wrapper of its own (position only),
        # so that the box wrappers and their faces never restyle when only the eye moved
        dri = [RIDX[f'{fl}{i}'] for fl in 'XYZ'] + [_gi]
        render_css.append(f'.d{i}{{animation-name:{",".join(f"v{r}" for r in dri)};animation-timeline:{",".join(f"--t{r}" for r in dri)};'
                          f'--Rx:var(--ix{i});--Ry:var(--iy{i});--Rz:var(--iz{i});--c:{b["col"]};--sel:calc(1 - min(1, abs(var(--Rg) - {i + 1})))}}')
        disc_html.append(f'<div class="dw d{i}{" me" if i == PLAYER else ""}"><i class="disc"></i></div>')
    render_css.append(shadow_size(i, b, '.'))
    body_html.append(f'<div class="bw w{i}{" me" if i == PLAYER else ""}"><i class="sh s{i}"></i>{inner}</div>')
_bx, _bxf, _lams = face_lighting(('#fff', 45))
render_css.append(lbl.group('Box face lighting: each face\'s colour from its world normal'))
render_css += [_bx, _bxf]

# The window is a render surface (overflow: hidden around 3D content), and Chrome rasterizes a surface whose path to
# the screen has perspective at the device scale, whatever its size on the screen (cc EffectTree::
# UpdateSurfaceContentsScale: ComputeTransform2dScaleComponents falls back to the device scale under perspective). So
# the window is laid out K times its size and scaled back by 1/K: K follows the eye's distance to the portal and the
# view's scale on the page, rounded to whole steps (a step relayouts the window), up to WMAX.
WSS, WMAX = float(os.environ.get('WSS', 0.6)), int(os.environ.get('WMAX', 4))
# Up close the visible part of a window is a small piece of it, magnified far beyond any K the whole window can afford.
# So the window is cut to the part of the portal's plane on the screen: each corner of the view (WCM larger, for the
# look's 80 ms easing) is cast onto the plane, and the window is the box around the four hits, inside the ellipse's
# box (the ellipse then clips by clip-path; uncut, by border-radius). If a corner's ray misses the plane, the window is
# whole. K is then the eye's need (WSS) within a pixel budget for the box: WMAX squared times the whole window's area
# at a 1280 px page (so the whole window still gets at most WMAX there), up to KMAX.
WCM, KMAX = 1.15, 256
WAREA = WMAX ** 2 * 4 * PW * PH / (1280 / VIEW_W) ** 2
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
CAMV = [('X0', 'ex', 0), ('Y0', 'eyc', 0), ('Z0', 'ez', 0), ('YT', 'yo', 0), ('YP', 'yp', 0), ('PT', 'cpt', 0), ('WP', 'cwp', 1), ('GI', 'cgi', 1),
        ('UA', 'cua', 0), ('UB', 'cub', 0), ('TP', 'ctp', 0), ('FU', 'cfu', 0)] + \
       [(f'P{P}{c}', f'c{P}{c}', 1) for P in 'AB' for c in 'sxyzn']
render_css.append(lbl.section('Camera and portals', 'the eye, the portals and the weapon from the registers; first-person camera; the portals\' windows'))
for rn, prop, inh in CAMV:
    ri = RIDX[rn]
    render_css.append(f'@property --{prop}{{syntax:\'<number>\';inherits:{"true" if inh else "false"};initial-value:0}}')
    render_css.append(f'@keyframes c{ri}{{from{{--{prop}:{f(REGS[ri][2])}}}to{{--{prop}:{f(REGS[ri][3])}}}}}')
for prop in ('ey', 'vex', 'vey', 'vez', 'xt', 'xb', 'xn', 'vyt', 'K', 'lkx', 'lky', 'wx0', 'wx1', 'wy0', 'wy1', 'Ww', 'Wh', 'whit',
             'vcy', 'vsy', 'vcp', 'vsp') + tuple(f'q{c}{v}' for c in range(4) for v in 'xyztbh'):
    render_css.append(f'@property --{prop}{{syntax:\'<number>\';inherits:false;initial-value:0}}')
render_css.append("@property --wpr{syntax:'<integer>';inherits:true;initial-value:0}")
render_css.append("@property --hgi{syntax:'<integer>';inherits:true;initial-value:0}")
render_css.append("@property --crop{syntax:'<integer>';inherits:false;initial-value:0}")
render_css.append("@property --nA{syntax:'<integer>';inherits:true;initial-value:0}@property --nB{syntax:'<integer>';inherits:true;initial-value:0}"
                  "@property --np{syntax:'<integer>';inherits:true;initial-value:0}")
# touch debug (ui.css shows it on touch screens): each pad's held level, its push's gain from the time of its last
# change (UA, UB) against the clock (TP), as a bar: what the engine thinks of the finger on it
_gain = lambda u, P: (f'max(clamp(0, ({FADE[P][1]} - mod(var(--ctp) - var(--{u}) + 100, 100)) / {f(FADE[P][1] - FADE[P][0])}, 1), '
                      f'var(--tm) * sign(max(0, mod(var(--ctp) - var(--cfu) + 100, 100) - {GTH})) * sign(max(0, 50 - mod(var(--{u}) - var(--cfu) + {GSL} + 100, 100))))')
render_css.append(f'.hud,.dbg,.dbg>i{{--cua:inherit;--cub:inherit;--ctp:inherit;--cfu:inherit}}'
                  f'.dA{{--g:calc({_gain("cua", "A")})}}.dB{{--g:calc({_gain("cub", "B")})}}')
_cr = [RIDX[rn] for rn, _, _ in CAMV]
render_css.append(f'.view{{animation-name:{",".join(f"c{r}" for r in _cr)};animation-timeline:{",".join(f"--t{r}" for r in _cr)};'
                  'animation-duration:auto;animation-timing-function:linear;animation-fill-mode:both;--yaw:0;--wk:0;--gw:0;'
                  + ''.join(f'--{prop}:var(--i{rn}, 0);' for rn, prop, _ in CAMV if rn in GLOB) +
                  f'--ex:var(--ix{PLAYER});--eyc:var(--iy{PLAYER});--ez:var(--iz{PLAYER});'
                  '--wpr:calc(round(var(--cwp)));--hgi:calc(round(var(--cgi)));--nA:calc(round(var(--cAn)));--nB:calc(round(var(--cBn)));'
                  + portal_decls('c') + '}')
EYEI = '--ex:inherit;--ey:inherit;--ez:inherit;'
VEI = '--vex:inherit;--vey:inherit;--vez:inherit;'
# (touch: the pointer doesn't look and the look pad's pitch PT does: lkx/lky, which the portal windows read as the
# look's offset, carry it as an equivalent pointer offset)
render_css.append(f'.look{{--ex:inherit;--eyc:inherit;--ez:inherit;--yo:inherit;--yp:inherit;--cpt:inherit;'
                  f'--lkx:calc((1 - var(--tm)) * var(--sx));--lky:calc((1 - var(--tm)) * var(--sy) - var(--tm) * var(--cpt) / {LOOKY});'
                  f'transform:translateZ({f(PERSP)}px) rotateX(calc(({f(math.radians(PITCH))} - var(--lky) * {LOOKY}) * 1rad)) '
                  f'rotateY(calc(var(--lkx) * {LOOKX} * 1rad)) translateZ({f(-PERSP)}px)}}')
render_css.append(f'.cam{{--ex:inherit;--eyc:inherit;--ez:inherit;--yo:inherit;--yp:inherit;--lkx:inherit;--lky:inherit;--ey:calc(var(--eyc) - {f(EYE)});'
                  '--vyt:calc(var(--yo) + var(--yp));--vex:var(--ex);--vey:var(--ey);--vez:var(--ez);'
                  f'transform:translateZ({f(PERSP)}px) rotateY(calc(var(--vyt) * 1rad)) '
                  'translate3d(calc(var(--ex) * -1px),calc(var(--ey) * -1px),calc(var(--ez) * -1px))}')
render_css.append(f'.cam>.pt,.cam>.pt>.win{{{EYEI}--vyt:inherit;--lkx:inherit;--lky:inherit}}.vc{{--xt:inherit;--xb:inherit;--xn:inherit;--K:inherit;--wx0:inherit;--wy0:inherit}}'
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
    # the window: the part of the portal's plane on the screen (WCM), supersampled by K within a pixel budget (WSS)
    U = f'(100cqw / {VIEW_W}px)'
    yaw, pitch = f'(var(--vyt) + var(--lkx) * {LOOKX})', f'({f(math.radians(PITCH))} - var(--lky) * {LOOKY})'
    wd = [f'--xt:calc({dots["t"]});--xb:calc({dots["b"]});--xn:calc({dots["n"]})',
          f'--vcy:cos(calc({yaw} * 1rad));--vsy:sin(calc({yaw} * 1rad));--vcp:cos(calc({pitch} * 1rad));--vsp:sin(calc({pitch} * 1rad))']
    for c, (X, Y) in enumerate([(-1, -1), (1, -1), (-1, 1), (1, 1)]):
        X, Y = f(X * VIEW_W / 2 * WCM), f(Y * VIEW_H / 2 * WCM)
        # the corner's ray in the world: the camera's rotation undone (pitch, then yaw) on (X, Y, -PERSP)
        z1 = f'({Y} * -1 * var(--vsp) - {f(PERSP)} * var(--vcp))'
        wd.append(f'--q{c}y:calc({Y} * var(--vcp) - {f(PERSP)} * var(--vsp));'
                  f'--q{c}x:calc({X} * var(--vcy) - {z1} * var(--vsy));--q{c}z:calc({X} * var(--vsy) + {z1} * var(--vcy))')
        dn = ' + '.join(f'var(--q{c}{a}) * {nP[k]}' for k, a in enumerate('xyz'))
        dv = lambda v: ' + '.join(f'var(--q{c}{a}) * {T(P, v)[k]}' for k, a in enumerate('xyz'))
        wd.append(f'--q{c}h:calc(sign(max(0, -1 * ({dn}) - 1)));'
                  f'--q{c}t:calc(var(--xt) + var(--xn) * ({dv("t")}) / max(1, -1 * ({dn})));'
                  f'--q{c}b:calc(var(--xb) + var(--xn) * ({dv("b")}) / max(1, -1 * ({dn})))')
    qs = lambda v: ', '.join(f'var(--q{c}{v})' for c in range(4))
    wd.append(f'--whit:min({qs("h")});'
              f'--wx0:calc(var(--whit) * round(down, clamp({f(-PW)}, min({qs("t")}) - 2, {f(PW)}), 1) + (1 - var(--whit)) * {f(-PW)});'
              f'--wx1:calc(var(--whit) * round(up, clamp({f(-PW)}, max({qs("t")}) + 2, {f(PW)}), 1) + (1 - var(--whit)) * {f(PW)});'
              f'--wy0:calc(var(--whit) * round(down, clamp({f(-PH)}, min({qs("b")}) - 2, {f(PH)}), 1) + (1 - var(--whit)) * {f(-PH)});'
              f'--wy1:calc(var(--whit) * round(up, clamp({f(-PH)}, max({qs("b")}) + 2, {f(PH)}), 1) + (1 - var(--whit)) * {f(PH)});'
              '--Ww:max(0, var(--wx1) - var(--wx0));--Wh:max(0, var(--wy1) - var(--wy0));'
              f'--crop:calc(sign(max(0, var(--wx0) + var(--wy0) - var(--wx1) - var(--wy1) + {f(2 * PW + 2 * PH - 0.5)})));'
              f'--K:clamp(1, round(min({f(PERSP * WSS)} * {U} / max(1, hypot(var(--xn), max(0, abs(var(--xt)) - {f(PW)}), max(0, abs(var(--xb)) - {f(PH)}))), '
              f'sqrt({f(WAREA)} * {U} * {U} / max(1, var(--Ww) * var(--Wh))))), {KMAX})')
    wd.append('left:calc(var(--wx0) * var(--K) * 1px);top:calc(var(--wy0) * var(--K) * 1px);'
              'width:calc(var(--Ww) * var(--K) * 1px);height:calc(var(--Wh) * var(--K) * 1px);'
              'transform-origin:calc(var(--wx0) * var(--K) * -1px) calc(var(--wy0) * var(--K) * -1px);transform:scale(calc(1 / var(--K)));'
              'perspective:calc(max(1, var(--xn) - 0.6) * var(--K) * 1px);'
              'perspective-origin:calc((var(--xt) - var(--wx0)) * var(--K) * 1px) calc((var(--xb) - var(--wy0)) * var(--K) * 1px);'
              'border-radius:if(style(--crop: 1): 0; else: 50%);'
              f'clip-path:if(style(--crop: 1): ellipse(calc({f(PW)} * var(--K) * 1px) calc({f(PH)} * var(--K) * 1px) at '
              'calc(var(--wx0) * var(--K) * -1px) calc(var(--wy0) * var(--K) * -1px)); else: none)')
    render_css.append(f'.p{P}>.win{{{";".join(wd)}}}')
    tQ, bQ, nQ = T(Q, 't'), T(Q, 'b'), T(Q, 'n')
    dotc = lambda v: ' + '.join(f'{v[k]} * {cQ[k]}' for k in range(3))
    mv = []
    for k in range(3):
        mv += [f'calc(-1 * {tQ[k]})', bQ[k], f'calc(-1 * {nQ[k]})', '0']
    mv += [f'calc({dotc(tQ)} - var(--wx0))', f'calc(-1 * ({dotc(bQ)}) - var(--wy0))', f'calc({dotc(nQ)})', '1']
    # the eye seen from inside the copy (for the spheres' discs): Q's centre - xt tQ + xb bQ - xn nQ
    ve = [f'calc({cQ[k]} - var(--xt) * {tQ[k]} + var(--xb) * {bQ[k]} - var(--xn) * {nQ[k]})' for k in range(3)]
    render_css.append(f'.p{P}>.win>.vc{{transform:scale3d(var(--K), var(--K), var(--K)) matrix3d({",".join(mv)});--vex:{ve[0]};--vey:{ve[1]};--vez:{ve[2]}}}')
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

# the platforms: a top, the sides that aren't against a room wall, and a bottom for those off the floor (static: each
# face is placed once, like the walls)
render_css.append(lbl.group('Platforms: each face placed once'))
_plh = []
for k, pt in enumerate(PLATS):
    x, z, hx, hz, top, bot = (pt[n] for n in ('x', 'z', 'hx', 'hz', 'top', 'bot'))
    hh, my = top - bot, -(top + bot) / 2
    faces = [('t', 'tp', 2 * hx, 2 * hz, f'translate3d({f(x)}px,{f(-top)}px,{f(z)}px) rotateX(90deg)')]
    if bot > 0:
        faces.append(('u', 'bt', 2 * hx, 2 * hz, f'translate3d({f(x)}px,{f(-bot)}px,{f(z)}px) rotateX(-90deg)'))
    for sd, rot, dx, dz, wd in (('l', 'rotateY(-90deg)', -hx, 0, 2 * hz), ('r', 'rotateY(90deg)', hx, 0, 2 * hz),
                                ('b', 'rotateY(180deg)', 0, -hz, 2 * hx), ('f', '', 0, hz, 2 * hx)):
        if f'G{k}{sd}' in PLANES:
            faces.append((sd, 'sd', wd, hh, f'translate3d({f(x + dx)}px,{f(my)}px,{f(z + dz)}px) {rot}'.strip()))
    for fc, kind, wd, ht, tr in faces:
        render_css.append(f'.pq{k}{fc}{{width:{f(wd)}px;height:{f(ht)}px;margin:{f(-ht / 2)}px 0 0 {f(-wd / 2)}px;transform:{tr}}}')
        _plh.append(f'<i class="pq {kind} pq{k}{fc}"></i>')
ROOM_HTML = ('<div class="room">' + ''.join(f'<i class="wl k{k}"></i>' for k in range(1, 7)) + ''.join(_plh) + '</div>')
BODIES_HTML = '<div class="bodies">' + ''.join(body_html) + '</div><div class="discs">' + ''.join(disc_html) + '</div>'


def portal_html(P, window):
    inner = (f'<div class="win"><div class="vc">{ROOM_HTML}{BODIES_HTML}{portal_html("A", False)}{portal_html("B", False)}</div></div>'
             if window else '')
    # (the ripple, a backdrop filter, only in the eye's view)
    return f'<div class="pt p{P}"><i class="fill"></i>{inner}<i class="rim"></i>{"<i class=rip></i>" if window else ""}</div>'


SCENE_HTML = ROOM_HTML + BODIES_HTML + portal_html('A', True) + portal_html('B', True)

# the HUD inside the view (it reads the weapon and the portals): the gun, the weapon bar, the portal pips
HUD_HTML = ('<div class="hud"><div class="gun"><i class="g1"></i><i class="g2"></i><i class="g3"></i><i class="g4"></i></div>'
            '<div class="bar"><i class="wp0"><b>1</b>tractor</i><i class="wp1"><b>2</b>rift</i><i class="wp2"><b>3</b>rift</i><i class="wpr">reset</i></div>'
            '<i class="xh"></i>'
            '<div class="pips"><i class="pa"></i><i class="pb"></i></div>'
            '<div class="dbg"><i class="dA"></i><i class="dB"></i></div></div>')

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
            consts=dict(WALKV=WALKV, PADP=PADP, PADB=PADB, VW=VIEW_W, VH=VIEW_H, HS=HS, PERSP=f(PERSP), PITCH=f(PITCH), LOOKX=LOOKX, LOOKY=LOOKY, EDGE=EDGE, EYE=f(EYE), WX=WX, WZ=WZ, CEIL=CEIL,
                        PW=f(PW), PH=f(PH), YP=YP, WKP=WKP, SROWS=SROWS, SCR=SCR, GRAV=f(GRAV), JUMPV=f(JUMPV)),
            plats=PLATS)
dst = sys.argv[1] if len(sys.argv) > 1 else 'engine.json'
open(dst, 'w').write(json.dumps(frag))
print(f'{dst}: N={N} {len(g.decl)} props ({sum(1 for d in g.decl if d[1] is None)} ungated), {len(groups)} groups, '
      f'{NLEV} levels, {len(REGS)} registers, css {len(ENG_CSS) // 1024} KB', file=sys.stderr)
