#!/usr/bin/env python3
"""Generator for riftlab.css: a first-person physics sandbox in pure CSS (no JavaScript).

A fork of css-physics/src/gen3d.py: the same rigid-body engine (registers read back from layout through view
timelines, one nested element per solver level, gates as @container style() queries, the box/box SAT, the
Gauss-Seidel batches, sleeping and the neighbourhood digests), turned into a game:

  the player    body 0, a sphere that the solver moves like any other body. The arrow keys scroll the page,
                two sawtooth scroll timelines read it (--wk, --yaw), and a latch per axis on #LT turns those
                keydown events into a held direction (bridging the OS's repeat delay): --fW (forward or back; a touch pad too),
                --fX (strafe; a touch pad too). Space holds the page's button :active: a press is a jump (--jb). Enter clicks
                the button, which toggles a popover (--jt): the next gun, as is a step of the gun wheel the mouse
                wheel scrolls (--gw): --wsk.
                The player jumps off the floor, a platform or a body below it.
  the level     levels/*.json (LEVEL=, default levels/lab.json; level.py): the room, its blocks, the bodies, the start
  platforms     the level's axis-aligned blocks (PLATS) whose faces are finite planes: each body's few platform slots
                (plane groups) hold the platforms it is near (sl_near), each the face it is at, chosen per step (plat_face)
  the camera    first person at the player's eye, yawed by YT (the mouse's edge band) plus YP (the portals')
  tractor gun   (weapon 0) a press casts the pointer's ray from the eye (css-physics's pick: sphere and box
                slab tests) and latches the hit (GI); the held body springs to a point on the aim ray; the
                next press launches it along the ray. Through a portal: the ray goes on through it to pick,
                and a held body goes through (GT: the portal it's seen through; its target carried through)
  rift gun      (weapons 1, 2) a press casts the ray against the room's six planes and moves portal A or B
                there (registers PAs/PAx/PAy/PAz, PBs/...: surface 1-6 and centre)
  portals       while both are placed, a body whose centre is inside a portal's ellipse doesn't touch that
                portal's plane (a hole in the contact) but does touch the surface around the hole and its rim
                (the R group), and one whose centre crossed the plane is moved to the other portal by the
                rotation that maps one portal's frame onto the other's: position, velocity, spin and
                orientation, on an extra last level (LP). The part of a body through a portal feels the other
                room's gravity. The player's turn goes into YP.

The page reads the pointer and the press like css-physics (hover cells, :active), and draws each portal as an
off-axis perspective window: the room seen from the other portal, with the eye's offset as perspective-origin.

Usage: [LEVEL=levels/<name>.json] gen.py [engine.json]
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

# the level (levels/*.json, levels/README.md; LEVEL= picks the file, default levels/lab.json): the room, floor y = 0
# (y points down, as in CSS), walls at x = +-WX, z = +-WZ, ceiling y = -CEIL; its blocks (PLATS), bodies and start state
import level as _level
LEVEL = os.environ.get('LEVEL') or os.path.join(HERE, '..', 'levels', 'lab.json')
LV = _level.load(LEVEL)
WX, WZ, CEIL = LV.WX, LV.WZ, LV.CEIL
WALLS = {'X': 0, 'Z': 2}
PLANES = {  # name: (normal into the room, point on plane)
    'F': ((0, -1, 0), (0, 0, 0)), 'C': ((0, 1, 0), (0, -CEIL, 0)),
    'L': ((1, 0, 0), (-WX, 0, 0)), 'R': ((-1, 0, 0), (WX, 0, 0)),
    'B': ((0, 0, 1), (0, 0, -WZ)), 'N': ((0, 0, -1), (0, 0, WZ)),
}
# platforms: the level's blocks, axis-aligned (centre x, z, half extents hx, hz, top height, bottom height; a bottom of 0
# stands on the floor). The solver doesn't test every body against every platform: each body has two platform slots (plane
# groups Pa, Pb), filled per pass with the platforms it is near (sl_near()), and a slot's plane is the face of its
# platform the body is at (plat_face()): the top while the body's centre is over it and above it, else the side it is
# beside (below the top, within the face's extent). So a platform costs one test per awake body and pass, not a plane
# group: add as many as a level needs, as long as no point is near three at once (checked at build). PLANES gets the
# faces only for drawing them (level.drawn(): not a face against a room surface or covered by another block).
PLATS = LV.PLATS
# Test geometry (harness only: tools/plats.js and the cost A/Bs). XPLATS=n adds n pillars hanging under the ceiling on
# a grid 260 apart (out of every body's reach: what a platform costs), XPAIR=1 two blocks 20 apart near the front wall,
# 40 and 90 high (a body on one against the other: two slots), XSTAIR=1 a stair of four steps along the right wall
# (a body near four)
XGEOM = any(os.environ.get(k) for k in ('XPLATS', 'XBLOCKS', 'XPAIR', 'XSTAIR'))
for _k in range(int(os.environ.get('XPLATS', 0))):
    PLATS.append(dict(x=-390 + 260 * (_k % 4), z=-390 + 260 * (_k // 4 % 4), hx=25, hz=25, top=420 - 30 * (_k // 16), bot=400 - 30 * (_k // 16)))
if os.environ.get('XBLOCKS'):     # (n small blocks on the floor along the front wall, 80 apart: the rift gun's fit)
    PLATS += [dict(x=-480 + 80 * j, z=520, hx=15, hz=15, top=20, bot=0) for j in range(int(os.environ['XBLOCKS']))]
if os.environ.get('XPAIR'):
    PLATS += [dict(x=-340, z=420, hx=40, hz=40, top=40, bot=0), dict(x=-240, z=420, hx=40, hz=40, top=90, bot=0)]
if os.environ.get('XSTAIR'):
    PLATS += [dict(x=470, z=-300 + 65 * j, hx=60, hz=30, top=30 * (j + 1), bot=0) for j in range(4)]
PSIDES = {'l': (0, -1), 'r': (0, 1), 'b': (2, -1), 'f': (2, 1)}     # side: (axis, outward sign)
PDS = 30.0              # a side still holds a body whose centre is this far inside the block
DRAWN = _level.drawn(PLATS, WX, WZ, CEIL)
for k, pt in enumerate(PLATS):
    PLANES[f'U{k}'] = ((0, -1, 0), (pt['x'], -pt['top'], pt['z']))
for k, sd in DRAWN:
    if sd in PSIDES:
        pt, (ax, sg) = PLATS[k], PSIDES[sd]
        c = [pt['x'], 0, pt['z']]
        c[ax] += sg * pt['hx' if ax == 0 else 'hz']
        n = [0, 0, 0]
        n[ax] = sg
        PLANES[f'G{k}{sd}'] = (tuple(n), tuple(c))
# the plane groups: the room's, and the two platform slots (P<s>: the face of the slot's platform the body is at,
# chosen per step; DYN below)
def _depth(boxes):
    """the most boxes (((x0, x1), (y0, y1), (z0, z1)), ...) that overlap at one point (it's at some box's low corner)"""
    best = 0
    for x in sorted({b[0][0] for b in boxes}):
        bx = [b for b in boxes if b[0][0] <= x < b[0][1]]
        for y in sorted({b[1][0] for b in bx}):
            by = [b for b in bx if b[1][0] <= y < b[1][1]]
            for z in sorted({b[2][0] for b in by}):
                best = max(best, sum(1 for b in by if b[2][0] <= z < b[2][1]))
    return best


SLOTS = ()      # (set below, once the bodies' sizes are known: as many as the level needs)
PLANE_GROUPS = ('F', 'C', 'X', 'Z')

# camera (must match .cam in ui.css: the build fills its placeholders from these)
VIEW_W, VIEW_H = 960, 540
PERSP = 560.0           # px: 81 degrees across
PITCH = -5.0            # degrees, rotateX (negative looks down)
EYE = 50.0              # the eye above the player's centre
WALKV = 380.0           # walking speed (units/s)
JUMPV = 580.0           # jump speed: ~105 units up (the step is 60, the block 130 = the step + 70, the ledge the block + 90)
AIRC = 0.03             # in the air, the walk steers the velocity this much per step (and not at all with no key held)
JBUF = 0.2              # a jump pressed this long before landing still jumps
# input: the root scroller is R = YP * SROWS px each way; the page starts at its middle, a multiple of YP and WKP
YP = 3600               # (the scroll range's unit: R is a multiple of YP and WKP)
WKP = 400               # the walk timeline's period (scroll px); a step consumes at most +-WKP/2
# the mouse (no pointer lock in CSS): the cursor is visible and aims (the ray through it); hovering the screen's outer
# zones turns the view: ZX view px at the left and right turn it (up to SPIN rad/s at the edge), ZY at the top and
# bottom tilt it (up to PSPIN, between PMIN and PMAX). The pointer's place is no part of the look, so leaving the
# window just stops a turn. (It was: the look followed the pointer, and moving the mouse to turn took it off screen.)
ZX, ZY = 400, 220     # (the dead zone in the middle: 160 x 100 view px)
SPIN, PSPIN = 2.4, 1.2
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
dz = lambda v: f'(sign({v}) * clamp(0, (abs({v}) - {TDEAD}) / {TFULL - TDEAD}, 1))'     # a stick's dead zone and reach
PMIN, PMAX = -1.31, 0.7          # rad: 75 degrees down (low enough to put a floor portal under your feet), 40 up
# Through a portal the camera keeps exactly the view the window showed: its whole orientation carried through (rolled,
# pitched past PMIN/PMAX out of a floor or ceiling portal) and the eye where the portal put it, off its place above the
# player's centre; then the roll, the pitch past the limits and the eye's offset ease back, by exp(-t / REORIENT)
# (Portal's reorientation: the look direction is kept while the view rolls upright)
REORIENT = float(os.environ.get('REORIENT', 0.18))
# The arrow keys only reach CSS as scrolling, and a held key only as keydown events: one, then nothing for the OS's
# repeat delay (250-600 ms), then repeats; and only the last key pressed repeats. The scroll is therefore read as
# events, and each axis keeps a latch (registers on #LT): a run of scrolling sets the direction; a run shorter than
# RUNMIN (one press scrolls 40 px over ~150 ms) is a press that may become a hold, kept for BRIDGE from its start;
# once repeats keep the scroll moving, the latch lets go RELEASE after the scroll stops. Speed ramps up from R0 over
# RAMP s, so a tap (which can't be told from a hold for BRIDGE) moves less. Space on the focused page holds the button
# :active: a press (an exact edge) is a jump. Enter clicks the page's button, which toggles a popover (--jt): a flip is
# the next gun. The wheel over the game scrolls the gun wheel (--gw, 0-3 a period of three snapped slots): a
# slot's step is the next or the previous gun.
RUNMIN, BRIDGE, RELEASE = 0.25, 0.65, 0.06
# speed: full once repeats confirm a hold (the run outlasted RUNMIN); before that min(cap, r0 + t / ramp), t from the
# press, so a tap (which can't be told from a hold for BRIDGE) walks ~90 units
# (only the last arrow pressed repeats, so the OS gives no diagonals: pressing a second arrow ends the first's repeats)
LATCH = {'W': dict(src='wk', per=WKP, eps=0.05, r0=0.3, ramp=0.5, cap=0.6),       # up/down: walk
         'X': dict(src='yaw', per=2 * math.pi, eps=0.0005, r0=0.3, ramp=0.5, cap=0.6)}  # left/right: strafe (the root's inline scroll)
SROWS = 5556
SCR = YP * SROWS        # the scroll range
# tractor gun
HOLD = 110.0            # held body's centre: this far beyond its radius along the aim ray
RANGE = 800.0           # pick range from the eye
LAUNCH = 1500.0         # launch speed
TR_K, TR_C, TR_AMAX = 900.0, 50.0, 30000.0
# rift gun: portal ellipse half-width (along its t axis) and half-height (b axis)
PW, PH = 50.0, 80.0
MUZZLE = (290.0, 196.0)  # the gun's muzzle on the screen, view px from the centre (ui.css draws the gun there)
PDEEP = 90.0            # a body behind a portal's plane by up to this much is still crossing it
# ... and one this close in front of it (moving into it) crosses already: the eye (level with the centre in a wall
# portal) then never gets within PNEAR of the plane, where the window drew wrong (closer than its 0.6 off the wall, the
# bare wall; closer than 1.6, a window clamped to 1 px of perspective): the flash going through
PNEAR = 2.5
# Any other body crosses once its centre is PHYST behind the plane: out of the other portal it is PHYST in front, so
# one resting half through a portal (between two floor portals) doesn't hop from one to the other on a hair's motion
PHYST = 4.0
# Which block faces take portals: a top the portal fits on (PW along x, PH along z), and a drawn side of a block the
# level marks "portal" that's at least a portal wide and tall (PSIDE_OF[k]: its sides; PSURF: the surface number of a
# side, the room wall facing the same way: 3 faces +x, 4 -x, 5 +z, 6 -z). PBLK: the blocks a portal can be on.
PSURF = {'r': 3, 'l': 4, 'f': 5, 'b': 6}
PTOPS = [k for k, pt in enumerate(PLATS) if pt['hx'] >= PW and pt['hz'] >= PH]
PSIDE_OF = {}
for _k, _sd in DRAWN:
    _pt = PLATS[_k]
    if _pt.get('portal') and _sd in PSIDES and 2 * (_pt['hz'] if PSIDES[_sd][0] == 0 else _pt['hx']) >= 2 * PW and _pt['top'] - _pt['bot'] >= 2 * PH:
        PSIDE_OF.setdefault(_k, []).append(_sd)
PBLK = sorted(set(PTOPS) | set(PSIDE_OF))
# BEHIND[(k, face)]: for a face a portal can go on, the drawn faces wholly behind its plane (y down: a top faces -y)
def _fbox(k, fc):
    pt = PLATS[k]
    x0, x1, z0, z1, y0, y1 = pt['x'] - pt['hx'], pt['x'] + pt['hx'], pt['z'] - pt['hz'], pt['z'] + pt['hz'], -pt['top'], -pt['bot']
    return {'t': ((x0, x1), (y0, y0), (z0, z1)), 'u': ((x0, x1), (y1, y1), (z0, z1)), 'l': ((x0, x0), (y0, y1), (z0, z1)),
            'r': ((x1, x1), (y0, y1), (z0, z1)), 'b': ((x0, x1), (y0, y1), (z0, z0)), 'f': ((x0, x1), (y0, y1), (z1, z1))}[fc]


_ROOMF = {'.k1': ((-WX, WX), (0, 0), (-WZ, WZ)), '.k2': ((-WX, WX), (-CEIL, -CEIL), (-WZ, WZ)),
          '.k3': ((-WX, -WX), (-CEIL, 0), (-WZ, WZ)), '.k4': ((WX, WX), (-CEIL, 0), (-WZ, WZ)),
          '.k5': ((-WX, WX), (-CEIL, 0), (-WZ, -WZ)), '.k6': ((-WX, WX), (-CEIL, 0), (WZ, WZ))}
_FPLANE = {'t': (1, -1), 'l': (0, -1), 'r': (0, 1), 'b': (2, -1), 'f': (2, 1)}     # face: (axis, outward sign), y down
BEHIND = {}
for _k in PBLK:
    for _fc in (['t'] if _k in PTOPS else []) + list(PSIDE_OF.get(_k, ())):
        _a, _sg = _FPLANE[_fc]
        _c = _fbox(_k, _fc)[_a][0]
        _beh = lambda bx: bx[_a][1] <= _c + 0.5 if _sg > 0 else bx[_a][0] >= _c - 0.5
        BEHIND[(_k, _fc)] = ([n for n, bx in _ROOMF.items() if _beh(bx)] +
                             [f'.pq{j}{g_}' for j, g_ in DRAWN if (j, g_) != (_k, _fc) and _beh(_fbox(j, g_))])



PLAYER = 0
BODIES = LV.BODIES      # (the player first: a sphere)
N = len(BODIES)
mass_props(BODIES, DENS)

# the platform slots (below, sl_near): a body's margin, and how many slots the level needs
NEARM = 30


def near_m(i):
    return BODIES[i]['R'] + NEARM


# Each body gets as many slots as platforms it can be near at once: the most blocks, grown by its margin, that overlap
# at one point (2 for the lab's step and block; a stair of narrow steps, or a doorway beside other blocks, needs more;
# a big body more than a small one). Each slot is a plane group per body (about 35 us per awake body and pass while it
# touches nothing) and a rule per platform: spread platforms out to keep it low. NSLOT: the most any body has.
def _grown(m):
    return [((pt['x'] - pt['hx'] - m, pt['x'] + pt['hx'] + m), (-pt['top'] - m, -pt['bot'] + m),
             (pt['z'] - pt['hz'] - m, pt['z'] + pt['hz'] + m)) for pt in PLATS]


NSL = [_depth(_grown(near_m(i))) if PLATS else 0 for i in range(N)]
NSLOT = max(NSL)
SLOTS = tuple('abcdefgh'[:NSLOT])
assert len(SLOTS) == NSLOT, 'gen.py: more than 8 platforms within reach of one point'
SL = lambda i: SLOTS[:NSL[i]]       # body i's slots
PLANE_GROUPS += tuple(f'P{s_}' for s_ in SLOTS)


# the scene: every body's start state, the portals' and the player's facing. The player starts facing -z.
SCENES = {LV.name: LV.START}
SCENE_NAMES = list(SCENES)

FIELDS = ['x', 'y', 'z', 'qw', 'qx', 'qy', 'qz', 'vx', 'vy', 'vz', 'wx', 'wy', 'wz']
RANGES = dict(x=(-WX - 200, WX + 200), y=(-CEIL - 360, 200), z=(-WZ - 200, WZ + 200), qw=(-1, 1), qx=(-1, 1), qy=(-1, 1), qz=(-1, 1),
              vx=(-5000, 5000), vy=(-5000, 5000), vz=(-5000, 5000), wx=(-150, 150), wy=(-150, 150), wz=(-150, 150))


g = Gen()
PE, P3E = g.PE, g.P3E


eqi = lambda x, k: f'(1 - min(1, abs({x} - {k})))'     # 1 if the integer x is k


# ---- time and input ---------------------------------------------------------------
# The clock and the time bank are css-physics's (#LT). The input comes from the page: --att (the pointer is
# pressed), --sx/--sy (the pointer, view px from the centre), --wk (the root scroller's sawtooth timeline,
# on .ptr: the arrow keys; --yaw, the left and right ones), --kbw (Space holds the page), --mp (the pointer is pressed
# in the grid), --jt (the popover Enter toggles), --gw (the gun wheel), --rst (reset is pressed). #LT
# makes --fW, --fX (walk, strafe), --jb (a jump is pending: Space) and --wsk (Enter or the wheel picked a gun: its
# index + 1) of them.
g.reg('now', inherits=False)
for c in ['gy', 'att', 'sx', 'sy', 'rst', 'yaw', 'wk', 'gw', 'yt', 'kbw', 'kbh', 'mph', 'fW', 'fX', 'wsk', 'nz', 'ptd', 'tm', 'wsel', 'fch', 'wch']:
    g.reg(c)
# the touch pads', buttons' and follower's readings: animated on #LT itself (its touch block) and read only there, so
# not inherited (from .ptr they restyled every level, register cell and the view on every frame: the follower flips
# every frame, a finger down or not)
TOUCH_IN = [('pa', 'kpa', '--tpa', 'contain'), ('pb', 'kpb', '--tpb', 'contain'), ('pj', 'kpj', '--tpj', 'contain'),
            ('pf', 'kpf', '--tpf', 'contain'), ('pq', 'kpq', '--tpq', 'contain'), ('fo', 'kfo', '--tfo', 'normal')]
for c, *_ in TOUCH_IN:
    g.reg(c, inherits=False)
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
LREGS = ['QS', 'JB'] + [f'{v}{a}' for a in LATCH for v in 'KSLR'] + ['XA', 'YA', 'UA', 'XB', 'YB', 'UB', 'VJ', 'VF', 'VQ', 'UJ', 'UF', 'UQ', 'FV', 'FU', 'IA', 'IB', 'TH', 'TZ']
for _n in LREGS:
    g.reg(_n, inherits=False)
    g.reg('N' + _n, inherits=False)
g.reg('NAP', inherits=False)     # (written from #LT too: the press seen, the turn)
g.reg('NYT', inherits=False)
# (the registers #LS reads back for the player's wake, read there only: not inherited. The touch wake was once the
# clock and pad A's time read back here, TPl - UAl: inherited, the clock restyled the whole engine below #LS every
# frame, with everything asleep; and even not inherited, it restyled #LS every frame on a touch screen. Now #LT works
# it out, TH, which changes only when the pad starts or stops being pushed.)
for _n in ('SWl', 'SXl', 'QSl', 'THl', 'JBl'):
    g.reg(_n, inherits=False)
for _n in ('isxA', 'rxA', 'ryA', 'chA', 'hlA', 'gnA', 'ghA', 'isxB', 'rxB', 'ryB', 'chB', 'hlB', 'gnB', 'ghB', 'jch', 'foc', 'gf'):
    g.reg(_n, inherits=False)     # (#LT: the touch pads' readings, below; read there only: foc flips from pass to pass)
for _n in ('raw', 'avail', 'consE', 'NTP', 'NDB') + tuple(f'l{v}{a}' for a in 'WX' for v in 'dnrc'):
    g.reg(_n, inherits=False)
live = g.reg('live', inherits=False, syntax='<integer>')
g.reg('any', syntax='<integer>')
g.reg('mix', syntax='<integer>')
g.reg('anyrd', syntax='<integer>')
# game state flags (#LS, #LT): GIr held body + 1, GTr the portal it's seen through (0 none, 1 A, 2 B), pe press edge, lv live, pk pick pass, ln launch pass,
# psa/psb portal A/B shot pass, pp both portals placed, hd holding, WPr the weapon
for _n in ('GIr', 'GTr', 'APr', 'WPr', 'pe', 'lv', 'pk', 'ln', 'psa', 'psb', 'ps', 'pp', 'hd', 'sA', 'sB', 'rg'):
    g.reg(_n, syntax='<integer>')
# the portals' frames: t (in-plane, the ellipse's width), b (in-plane, its height), n (into the room)
PFR = [f'{P}{v}{c}' for P in 'AB' for v in 'tbn' for c in 'xyz']
for _n in PFR:
    g.reg(_n)
for P in 'AB':
    for k in range(1, 7):
        g.reg(f'o{P}{k}', syntax='<integer>')   # portal P is on surface k
    g.reg(f'g{P}', syntax='<integer>')          # ... on platform g - 1 (0: the room)
# global registers (read back on #LS)
GLOB = ['GI', 'GT', 'AP', 'WP', 'YT', 'YP', 'PT', 'RL', 'OX', 'OY', 'OZ', 'PAs', 'PAx', 'PAy', 'PAz', 'PBs', 'PBx', 'PBy', 'PBz', 'PAn', 'PBn', 'PAg', 'PBg', 'PAd', 'PBd']
for _n in GLOB:
    g.reg(_n)
    g.reg('i' + _n)
g.reg('AL')     # the portal sounds (§4): 1 while a rift shot at the aim would land (pbk, every pass)
SLEEP_K = int(os.environ.get('SLEEP_K', 45))
SLEEP_DX, SLEEP_DA = 0.03, 0.0008
register_body_flags(g, N)     # (sleep counter and flags; the gates AW, AS: rigid3d.py)
LS_TIME = time_budget(STEP)
h = f(STEP)
L0, L1, LC, L2, LF = 0, 1, 1, 2, 3

cur = {i: {fl: V(f'{fl.upper()}{i}') for fl in FIELDS} for i in range(N)}
CUR = cur      # (cur is reused below for the portal shot's position)

# ---- the eye and the aim ray (L0) --------------------------------------------------
# camera: .look is rotateX(pitch) about the eye, .cam translateZ(PERSP) rotateY(yaw) translate3d(-eye), the eye at the
# player's centre raised by EYE; yaw = YT + YP (yt), pitch = PT. The aim is the ray through the cursor (sx, sy: view px
# from the centre), the camera-space direction (sx, sy, -PERSP): undo rotateX, then rotateY
cyw = g.P('cyw', 'cos(var(--yt))', 0)
syw = g.P('syw', 'sin(var(--yt))', 0)
cp_ = g.P('cph', 'cos(var(--PT))', 0)
sp_ = g.P('sph', 'sin(var(--PT))', 0)
# the roll (RL, rotateZ outermost: the view is Rz(RL) Rx(PT) Ry(yt)): a screen point is unrolled first
cr_ = g.P('cro', 'cos(var(--RL))', 0)
sr_ = g.P('sro', 'sin(var(--RL))', 0)
# (the eye stays EYEC below the ceiling: out of a ceiling portal it would be up to EYE above it, outside the room, a
# textured plane a few px from it, which Chrome renders stretched and shifted for the moment it takes to fall clear)
EYEC = 4.0
RO = g.P3('ro', (f"{cur[PLAYER]['x']} + var(--OX)", f"max({cur[PLAYER]['y']} - {f(EYE)} + var(--OY), {f(-CEIL + EYEC)})", f"{cur[PLAYER]['z']} + var(--OZ)"), 0)
# (touch: the fire button's press aims at the screen's centre, a tap through the tapped cell)
_ax, _ay = '(1 - var(--fch)) * var(--sx)', '(1 - var(--fch)) * var(--sy)'
sxr = g.P('sxr', f'{_ax} * {cr_} + {_ay} * {sr_}', 0)
syr = g.P('syr', f'{_ay} * {cr_} - {_ax} * {sr_}', 0)
ry1 = f'({syr} * {cp_} - {f(PERSP)} * {sp_})'
rz1 = g.P('rz1', f'-1 * {syr} * {sp_} - {f(PERSP)} * {cp_}', 0)
RD = g.P3('rd', (f'{sxr} * {cyw} - {rz1} * {syw}', ry1, f'{sxr} * {syw} + {rz1} * {cyw}'), 0)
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
        # the run-up. (forward fW, -1...1)
        wn = f'{f(WALKV)} / max(1, hypot(var(--fW), var(--fX)))'
        wvx = g.P('wvx', f'(var(--fW) * {syw} + var(--fX) * {cyw}) * {wn}', L0, AW(i))
        wvz = g.P('wvz', f'(var(--fX) * {syw} - var(--fW) * {cyw}) * {wn}', L0, AW(i))
        # on the ground: on the floor, on a platform's top, or resting on a body below (near it, above its centre, not
        # moving up or down much); from the current state, so the flag needn't wait for this step's contacts
        rr = b['r']
        on = [f"sign(max(0, {c['y']} + {f(rr + 4)}))"]
        on += [V(f'zs{s_}g{i}') for s_ in SL(i)]     # (on a slot's platform's top: plat_face())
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
            g.A(f'u{i}{a}', f"(1 - var(--ln)) * ({c['v' + a]} + var(--ga{a}) * {h}) * {damp} + var(--ln) * {f(LAUNCH)} * var(--gl{a})",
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
    """1 while body i's (predicted) centre is inside a portal on the plane group pl and both portals are placed (awake bodies)"""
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
    # (gated on the body being awake, like the plane flag that reads it, not on pp alone: computed for every body
    # while both portals were placed, it was 40 props of pow() on every pass with everything asleep but the player)
    return g.P(f'ho{i}{pl}', f"var(--pp) * min(1, {' + '.join(terms)})", L0, AW(i), syntax='<integer>')


_pf = {}


# ---- platform slots ------------------------------------------------------------------------------------------
# A body is near platform k while its centre is within the block grown by its bounding radius + NEARM (one step's
# travel and more, at the speeds bodies reach): only then can it touch it this step. On #LW (above #L0, from the
# state read back on #LS, so #L0's rules can select on it), for each awake body: sla<i> the highest-numbered platform
# it is near (1-based; 0 none), slb<i> the highest below that, and so on (NSLOT slots). #L0 then declares each slot's
# face props from a rule per platform (@container style(--sla<i>: k)), the platform's numbers written in: a platform
# costs a term per slot prop and a rule test per slot and body, instead of a plane group per body (~50 props, rules).
# A level with many blocks (more than ZMIN) names each slot's platform for #L0 (below). (Tried 2026-12-06: cutting the
# floor into a grid of cells and testing only the blocks near a body's cell, picked by a nested if() on the cell: #LW
# got dearer, not cheaper. Chrome substitutes every var() in every branch of an if(), taken or not, and each block's
# near test (3 var()s) sat in the branches of every cell it reaches: more var()s than testing all 41 blocks.)
ZMIN = int(os.environ.get('ZMIN', 8))
ZNAMES = len(PLATS) > ZMIN and os.environ.get('ZNAMES', '1') == '1'     # (ZNAMES=0: the style() rules)


def sl_near(i):
    c = CUR[i]
    m = near_m(i)
    pos = lambda e: f'sign(max(0, {e}))'
    ns = [f"{pos(f'{f(pt['hx'] + m)} - abs({c['x']} - {f(pt['x'])})')} * {pos(f'{f(pt['hz'] + m)} - abs({c['z']} - {f(pt['z'])})')} * "
          f"{pos(f'{f((pt['top'] - pt['bot']) / 2 + m)} - abs({c['y']} + {f((pt['top'] + pt['bot']) / 2)})')}" for pt in PLATS]

    # (slot a: the highest-numbered platform it's near; each next slot the highest below the slot before)
    def slot(j, ks):
        below = (lambda k: '') if j == 0 else (lambda k, q=SL(i)[j - 1]: f' * sign(max(0, var(--sl{q}{i}) - {k + 1}))')
        return 'calc(max(0, ' + ', '.join(f'{k + 1} * {ns[k]}{below(k)}' for k in ks) + '))' if ks else '0'
    out = [f'--sl{s_}{i}:{slot(j, range(len(PLATS)))}' for j, s_ in enumerate(SL(i))]
    if ZNAMES:
        # ... and names it: y<i><s><k> (platform k in body i's slot s), a container name #LW carries (--A<i>), so that
        # #L0's rule for platform k in that slot is a name test (~0.2 us) instead of a name and a style() test (~1 us,
        # while the body is awake): an if() over the platforms, 0 (none near: the usual) first; its branches hold no
        # var(), so substituting them is cheap. (rooms, all bodies moving: #LW + #L0 from 41-43% of a pass to 37-41%)
        out += [f"--yn{s_}{i}:if(style(--sl{s_}{i}: 0): q; {'; '.join(f'style(--sl{s_}{i}: {k + 1}): y{i}{s_}{k + 1}' for k in range(len(PLATS)))}; else: q)"
                for s_ in SL(i)]
        out.append(f"--A{i}:b{i} {' '.join(f'var(--yn{s_}{i})' for s_ in SL(i))}")
    return ';'.join(out)


for i in range(N):
    for s_ in SL(i):
        g.reg(f'sl{s_}{i}', syntax='<integer>')


def plat_face(i, s_):
    """slot s_'s face that body i is at (props on L0, one block per platform: @container style(--sl<s_><i>: k)): its
    normal, its depth d0 = n . (P0 - p) and whether it holds the body (a): the top while the centre is over it and
    above it (so a body below passes up through a ledge and lands on it), else the side the centre is furthest out
    past (an x side or a z side), while the centre is below the top, above the bottom (bottom - R), within the face's
    extent plus half the body's radius, and no more than PDS inside the block. With no platform in the slot no block
    applies: every prop is 0 (a 0 normal, d0 0, not held). The player's ground flag on the slot's top (gnd) too."""
    if (i, s_) in _pf:
        return _pf[(i, s_)]
    p, R = B[i]['p'], BODIES[i]['R']
    pos = lambda e: f'sign(max(0, {e}))'
    names = {}
    for k, pt in enumerate(PLATS):
        gate = (f'sl{s_}{i}', k + 1)

        def P_(n, e, syntax='<number>'):
            nm = f'zs{s_}{n}{i}'
            if k == 0:
                g.P(nm, e, L0, gate, syntax=syntax)
            else:
                g.A(nm, e, L0, gate)
            names[n] = V(nm)
            return V(nm)
        dx, dz = f"({p[0]} - {f(pt['x'])})", f"({p[2]} - {f(pt['z'])})"
        ox = P_('x', f"abs({dx}) - {f(pt['hx'])}")
        oz = P_('z', f"abs({dz}) - {f(pt['hz'])}")
        t = P_('t', f"{pos(f'-1 * {ox}')} * {pos(f'-1 * {oz}')} * {pos(f'{f(-pt['top'] + 2)} - {p[1]}')}", syntax='<integer>')
        sx = P_('s', pos(f'{ox} - {oz}'), syntax='<integer>')
        P_('a0', f'(1 - {t}) * {sx} * sign({dx})')
        P_('a1', f'-1 * {t}')
        P_('a2', f'(1 - {t}) * (1 - {sx}) * sign({dz})')
        P_('d', f"{t} * ({f(pt['top'])} + {p[1]}) - (1 - {t}) * ({sx} * {ox} + (1 - {sx}) * {oz})")
        side = (f"(1 - {t}) * {pos(f'{p[1]} + {f(pt['top'] - 2)}')} * {pos(f'{f(-pt['bot'] + R)} - {p[1]}')} * "
                f"({sx} * {pos(f'{f(0.5 * R)} - {oz}')} + (1 - {sx}) * {pos(f'{f(0.5 * R)} - {ox}')}) * "
                f"({sx} * {pos(f'{ox} + {f(PDS)}')} + (1 - {sx}) * {pos(f'{oz} + {f(PDS)}')})")
        P_('h', f'{t} + {side}', syntax='<integer>')
        if i == PLAYER:
            # on the ground: on this platform's top (from the current state, as gnd's other terms)
            c, rr = CUR[i], BODIES[i]['r']
            P_('g', f"{pos(f'{f(pt['hx'])} - abs({c['x']} - {f(pt['x'])})')} * {pos(f'{f(pt['hz'])} - abs({c['z']} - {f(pt['z'])})')} * "
                    f"{pos(f'4 - abs({c['y']} + {f(pt['top'] + rr)})')}", syntax='<integer>')
    nn = (names['a0'], names['a1'], names['a2'])
    _pf[(i, s_)] = (nn, names['d'], names['h'], names['t'], names.get('g'))
    return _pf[(i, s_)]


M.DYN = {f'P{s_}': (lambda i, s_=s_: plat_face(i, s_)[:2] if s_ in SL(i) else None) for s_ in SLOTS}     # (None: no such slot)


def plat_hole(i, s_):
    """1 while body i's (predicted) centre is over a portal on its slot s_'s platform's top (both portals placed): the
    top doesn't hold it there. With portals on blocks' sides (PSIDE_OF): over a portal on the slot's face, whichever it
    is (the face's normal is the portal's, the centre inside its ellipse in its own frame)"""
    p = B[i]['p']
    same = lambda P: f"(1 - min(1, abs(var(--g{P}) - var(--sl{s_}{i}))))"
    if not PSIDE_OF:
        terms = [f"{same(P)} * {inside(f'({p[0]} - var(--P{P}x))', f'({p[2]} - var(--P{P}z))')}" for P in 'AB']
        return f"(var(--pp) * min(1, {' + '.join(terms)}))"
    nn, _, _, _, _ = plat_face(i, s_)
    terms = []
    for P in 'AB':
        rel = vsub(p, cen(P))
        a_, b_ = (f'({dot(rel, fr(P, v))})' for v in 'tb')
        terms.append(f"{same(P)} * sign(max(0, {dot(nn, fr(P, 'n'))} - 0.5)) * {inside(a_, b_)}")
    return f"(var(--pp) * min(1, {' + '.join(terms)}))"


def plane_mask(i, pl):
    if pl in RIMG:
        return None
    if pl in ('F', 'C', 'X', 'Z'):
        return hole(i, pl)
    _, _, act, top, _ = plat_face(i, pl[1:])
    if PSIDE_OF:        # (the hole on whichever face the slot is at: plat_hole checks the face)
        return f"(1 - {act} * (1 - {plat_hole(i, pl[1:])}))"
    return f"(1 - {act} * (1 - {top} * {plat_hole(i, pl[1:])}))"


# ---- portal maps --------------------------------------------------------------------------------------------
# Through portal P to Q: a point with coordinates (a, b, c) in P's frame (t, b, n about its centre) goes to
# cQ - a tQ + b bQ - c nQ (the teleport's map, the rotation by 180 degrees about b between the two frames).
fr = lambda P, v: tuple(V(f'{P}{v}{c}') for c in 'xyz')
cen = lambda P: (V(f'P{P}x'), V(f'P{P}y'), V(f'P{P}z'))


def pmapv(Q, va, vb, vc):
    tQ, bQ, nQ = fr(Q, 't'), fr(Q, 'b'), fr(Q, 'n')
    return tuple(add(f'(-1 * {va}) * {tQ[k]}', mul(vb, bQ[k]), f'(-1 * {vc}) * {nQ[k]}') for k in range(3))


def pmap(P, Q, pt):
    """the point pt (expressions) carried through portal P to Q"""
    rel = vsub(pt, cen(P))
    a, b, c = (f'({dot(rel, fr(P, v))})' for v in 'tbn')
    return tuple(add(cQk, m) for cQk, m in zip(cen(Q), pmapv(Q, a, b, c)))


PORT = (('A', 'B', 1, 2), ('B', 'A', 2, 1))      # (P, Q, P's GT code, Q's)

# ---- portal rims (L0 flags, contacts in the plane batch) ----------------------------------------------------------
# The surface around a portal's hole is solid, and so is the hole's edge (until 2026-12-05 a body whose centre was in
# the ellipse passed through the surface whole). While a body's centre is inside a portal's ellipse (where the
# surface's own plane lets go of it: hole()) and near its plane, one more contact group (R), its contacts solved as one
# patch (as separate groups pushing the same way, each pushed the whole way: a box lying across a hole bounced):
#   H  the surface around the hole: a box's corners outside the ellipse that crossed the plane by a little (RIMD, plus
#      1.5 steps of the body's speed along the normal: deeper ones came through the hole) push it back, as a soft
#      patch, as the plane does. Which way is "back": the centre's side. A box tipping in over the rim pivots on it
#      until its centre is through; out of the other portal its corners still outside meet that rim's far side (the
#      contact maps through the portal with the body). On a platform's top only corners over the platform count.
#   R  the rim: the point of the ellipse nearest the centre (scaled radially, a cheap stand-in for the nearest point)
#      and the one opposite it (a box lying across the hole rests on both: one alone rocked it), each tested against
#      the box (inside it: pushed out through the nearest face, so a box bonking the edge turns) or the sphere. The
#      same edge from both portals, so it needs no side.
# Not the player (it fits a portal: a centre within +-34 of the middle passes; the rim would trip it). Near the floor
# a wall portal's rim gives way (RIMF).
RIMG = ('R',)
RIMD = 6.0
RIMM = 8.0      # (the groups' flags: within R + RIMM of the plane)
# A wall portal's bottom touches the floor, where the ellipse narrows to a point: anything sliding along the floor into
# it met the arc and stopped (the player walks in there). Within RIMF of the floor a wall portal's rim gives way.
RIMF = 24.0
_rn = {}


def rim_near(i):
    """body i's L0 rim flag (centre inside a placed portal's ellipse, near its plane) and which portal (1: A, 0: B)"""
    if i not in _rn:
        p, R = B[i]['p'], BODIES[i]['R']
        fl = []
        for P in 'AB':
            rel = vsub(p, cen(P))
            a, b_, c = (g.P(f'rm{v}{P}{i}', dot(rel, fr(P, v)), L0, AW(i)) for v in 'tbn')
            fl.append(g.P(f'rmk{P}{i}', f"var(--pp) * {inside(a, b_)} * sign(max(0, {f(R + RIMM)} - abs({c})))", L0, AW(i), syntax='<integer>'))
        _rn[i] = (g.P(f'rmf{i}', f'min(1, {fl[0]} + {fl[1]})', L0, AW(i), syntax='<integer>'), fl[0])
    return _rn[i]


_rs = {}


def rim_sel(i, LP):
    """the nearer portal's quantities for body i (LP, while its rim flag is on): the centre's (a, b, c) in its frame,
    its frame (t, b, n), and for a box each axis k's components along them"""
    if i not in _rs:
        fl, sA = rim_near(i)
        gt = (f'rmf{i}', 1)
        sel = lambda ea, eb: f'({sA} * {ea} + (1 - {sA}) * {eb})'
        S = {v: g.P(f'rs{v}{i}', sel(V(f'rm{v}A{i}'), V(f'rm{v}B{i}')), LP, gt) for v in 'tbn'}
        for v in 'tbn':
            S[v + 'v'] = tuple(g.P(f'rs{v}{c}{i}', sel(V(f'A{v}{c}'), V(f'B{v}{c}')), LP, gt) for c in 'xyz')
        if BODIES[i]['k'] == 'box':
            col = B[i]['col']
            for v in 'tbn':
                S['c' + v] = [g.P(f'rc{v}{k}{i}', dot(col[k], S[v + 'v']), LP, gt) for k in range(3)]
        S['sA'] = sA
        _rs[i] = S
    return _rs[i]


def rim_wall(i, LP):
    """1 if body i's nearer portal is on a wall (its rim gives way near the floor: RIMF)"""
    return g.P(f'rmw{i}', f"(1 - abs({rim_sel(i, LP)['nv'][1]}))", LP, (f'rmf{i}', 1)) if f'rmw{i}' not in g.props else V(f'rmw{i}')


def rim_flag(i):
    return None if i == PLAYER else rim_near(i)[0]


def rim_contacts(i, LP, gate):
    return ([rim_H(i, LP, gate)] if BODIES[i]['k'] == 'box' else []) + [rim_R(i, LP, gate, 1), rim_R(i, LP, gate, -1)]


def rim_H(i, LP, gate):
    S = rim_sel(i, LP)
    hb, col = BODIES[i]['h'], B[i]['col']
    P_ = lambda n, e, **kw: g.P(f'rh{n}{i}', e, LP, gate, **kw)
    a, b_, c = S['t'], S['b'], S['n']
    sg = P_('s', f'(1 - 2 * sign(max(0, -1 * {c})))')       # the centre's side: +1 in front
    D = P_('D', f"{f(RIMD)} + {f(1.5 * STEP)} * abs({dot(B[i]['v'], S['nv'])})")
    # on a platform's top, its footprint (the selected portal's platform; none on the room's surfaces)
    gs = f"({S['sA']} * var(--gA) + (1 - {S['sA']}) * var(--gB))"
    # (only the blocks a portal can be on: PBLK; on a side, the block's footprint again: the corners that reach into it)
    pb = [PLATS[k] for k in PBLK]
    on = [eqi(gs, k + 1) for k in PBLK]
    anyp = P_('pg', ' + '.join(on) or '0')
    fx = P_('px', ' + '.join(f"{o} * {f(pt['x'])}" for o, pt in zip(on, pb)) or '0')
    fz = P_('pz', ' + '.join(f"{o} * {f(pt['z'])}" for o, pt in zip(on, pb)) or '0')
    fhx = P_('hx', ' + '.join(f"{o} * {f(pt['hx'])}" for o, pt in zip(on, pb)) + f' + (1 - {anyp}) * 100000')
    fhz = P_('hz', ' + '.join(f"{o} * {f(pt['hz'])}" for o, pt in zip(on, pb)) + f' + (1 - {anyp}) * 100000')
    p = B[i]['p']
    wl = rim_wall(i, LP)
    pens, ws = [], []
    for j, s_ in enumerate(CORN):
        sc = [f(s_[k] * hb[k]) for k in range(3)]
        aj = add(a, *(mul(sc[k], S['ct'][k]) for k in range(3)))
        bj = add(b_, *(mul(sc[k], S['cb'][k]) for k in range(3)))
        pen = P_(f'q{j}', f"-1 * {sg} * ({add(c, *(mul(sc[k], S['cn'][k]) for k in range(3)))})")
        xj = add(p[0], *(mul(sc[k], col[k][0]) for k in range(3)))
        zj = add(p[2], *(mul(sc[k], col[k][2]) for k in range(3)))
        yj = add(p[1], *(mul(sc[k], col[k][1]) for k in range(3)))
        act = (f"sign(max(0, pow(({aj}) / {f(PW)}, 2) + pow(({bj}) / {f(PH)}, 2) - 1)) * sign(max(0, {pen})) * sign(max(0, {D} - {pen})) * "
               f"sign(max(0, {fhx} - abs({xj} - {fx}))) * sign(max(0, {fhz} - abs({zj} - {fz}))) * (1 - {wl} * sign(max(0, {yj} + {f(RIMF)})))")
        ac = P_(f'a{j}', act, syntax='<integer>')
        pens.append(f'{ac} * {pen}')
        ws.append(P_(f'w{j}', f'{ac} * ({PATCHC} + {pen})'))
    dd = P_('d', f"max({', '.join(pens)})")
    W = P_('W', f"max({' + '.join(ws)}, 0.000001)")
    Sk = [add(*(mul(f(s_[k]), w) for s_, w in zip(CORN, ws))) for k in range(3)]
    roff = tuple(f"({add(*(mul(mul(f(hb[k]), Sk[k]), col[k][cc]) for k in range(3)))}) / {W}" for cc in range(3))
    n = tuple(mul(sg, e) for e in S['nv'])
    return dd, n, roff


def rim_R(i, LP, gate, side):
    """the rim point nearest the centre (side 1) or opposite it (side -1, through the middle: a body lying across the
    hole rests on both), against the body: (depth, normal, offset)"""
    S = rim_sel(i, LP)
    tag = 'p' if side > 0 else 'm'
    P_ = lambda n, e, **kw: g.P(f'rr{tag}{n}{i}', e, LP, gate, **kw)
    a, b_, c = S['t'], S['b'], S['n']
    if side > 0:
        # (a hair along t keeps the middle from projecting onto itself: from there the nearest rim point is (PW, 0))
        a1 = f'({a} + 0.001)'
        rho = g.P(f'rro{i}', f"max(hypot({a1} / {f(PW)}, {b_} / {f(PH)}), 0.000001)", LP, gate)
        qa, qb = g.P(f'rrqa{i}', f'{a1} / {rho}', LP, gate), g.P(f'rrqb{i}', f'{b_} / {rho}', LP, gate)
    else:
        qa, qb = f"(-1 * {V(f'rrqa{i}')})", f"(-1 * {V(f'rrqb{i}')})"
    da, db = P_('a', f'{qa} - {a}'), P_('b', f'{qb} - {b_}')
    # the rim point relative to the centre: da t + db b - c n
    d = tuple(P_(f'v{cc}', add(mul(da, S['tv'][k]), mul(db, S['bv'][k]), f"-1 * {c} * {S['nv'][k]}")) for k, cc in enumerate('xyz'))
    if BODIES[i]['k'] == 'box':
        hb, col = BODIES[i]['h'], B[i]['col']
        l = [P_(f'l{k}', add(mul(da, S['ct'][k]), mul(db, S['cb'][k]), f"-1 * {c} * {S['cn'][k]}")) for k in range(3)]
        pen = [f'({f(hb[k])} - abs({l[k]}))' for k in range(3)]
        fx = P_('fx', f'sign(max(0, min({pen[1]}, {pen[2]}) - {pen[0]}))')
        fy = P_('fy', f'(1 - {fx}) * sign(max(0, {pen[2]} - {pen[1]}))')
        fl_ = (fx, fy, f'(1 - {fx} - {fy})')
        dd = P_('d', f"min({', '.join(pen)})")
        n = tuple(P_(f'n{cc}', add(*(f'-1 * {fl_[k]} * sign({l[k]}) * {col[k][m]}' for k in range(3)))) for m, cc in enumerate('xyz'))
    else:
        dist = P_('r', f"max(hypot({da}, {db}, {c}), 0.000001)")
        dd = f"({f(BODIES[i]['r'])} - {dist})"
        n = tuple(f'-1 * {e} / {dist}' for e in d)
    # Where the rim meets another surface the body touches (a wall portal's bottom on the floor), both would push the
    # same way from the same state, and their pushes add up (the plane batch sums a body's groups): the body hopped and
    # never slept. The rim gives way by how much its normal agrees with each room plane in touch.
    p = B[i]['p']
    pl_n = {'F': ('0', '-1', '0'), 'C': ('0', '1', '0'), 'X': (f'(-1 * sign({p[0]}))', '0', '0'), 'Z': ('0', '0', f'(-1 * sign({p[2]}))')}
    give = ' * '.join(f"(1 - var(--nw{i}{q}) * max(0, {dot(n, nq)}))" for q, nq in pl_n.items())
    low = f"(1 - {rim_wall(i, LP)} * sign(max(0, {p[1]} + {d[1]} + {f(RIMF)})))"
    return P_('k', f'{give} * {low} * {dd}'), n, d


M.CUSTOM = {'R': (rim_flag, rim_contacts)}

# (rigid3d.py: plane and pair flags, the holes and the platforms masking plane contacts, the rims; digests)
groups = broadphase(M, plane_mask, PLANE_GROUPS + RIMG)


# ---- tractor gun (L0) ---------------------------------------------------------------
# Picking (pk: the first live pass of a press with weapon 0 and nothing held) ray-casts every body but the player
# once, as css-physics's pick does, and latches the nearest hit within RANGE (GI = index + 1; 0: nothing).
PK = ('pk', 1)
tvals, CC = ray_cast(M, RO, RD, PK, skip={PLAYER})
# Reaching through a portal: the ray meets portal P's plane from its front at tP, inside its ellipse (both portals
# placed), and goes on through it: a second ray, from the eye carried through P to the other portal Q in the carried
# direction (the same length, so its t's are the first ray's), is cast again (its own props, the boxes' axes reused).
# The nearer hit of the two takes the pick; one on the second ray is held through that portal (GT). A body halfway
# through a portal is seen in four parts, each on one ray: on the first, in front of P (itself) and behind P (seen as
# its ghost in P's window); on the second, behind Q (its ghost sticking out of P) and in front of Q (seen through P's
# window). So a hit behind a portal's plane counts only for a body near that portal (its centre inside an ellipse,
# within its radius of the plane: anything else behind a plane is under a platform). Until 2026-12-05 the second ray
# started at Q's plane and only while P came before any body: a body resting halfway through a portal couldn't be
# picked through it (the ray started inside it), nor by its ghost.
near = {}
for i, b in enumerate(BODIES):
    if i == PLAYER:
        continue
    pc = tuple(cur[i][a_] for a_ in 'xyz')
    terms = []
    for P in 'AB':
        rel = vsub(pc, cen(P))
        terms.append(f"{inside(dot(rel, fr(P, 't')), dot(rel, fr(P, 'b')))} * sign(max(0, {f(b['R'] + 2)} - abs({dot(rel, fr(P, 'n'))})))")
    near[i] = g.P(f'gnr{i}', f"var(--pp) * min(1, {' + '.join(terms)})", 0, PK, syntax='<integer>')
tpo, OQ, DQ = [], [], []
for P, Q, cp, cq in PORT:
    nP = fr(P, 'n')
    dn = g.P(f'rq{P}d', dot(RD, nP), 0, PK)
    tt = g.P(f'rq{P}t', f'({dot(vsub(cen(P), RO), nP)}) / min(-0.000001, {dn})', 0, PK)
    rel = vsub(tuple(add(RO[k], mul(tt, RD[k])) for k in range(3)), cen(P))
    u = g.P(f'rq{P}u', dot(rel, fr(P, 't')), 0, PK)
    v = g.P(f'rq{P}v', dot(rel, fr(P, 'b')), 0, PK)
    ok = g.P(f'rq{P}k', f'var(--pp) * sign(max(0, -1 * {dn})) * sign(max(0, {tt})) * {inside(u, v)}', 0, PK, syntax='<integer>')
    tpo.append(g.P(f'rq{P}h', f'{ok} * {tt} + (1 - {ok}) * 1000000000', 0, PK))
    # the eye carried through P: the hit carried, backed off along the carried direction by the first ray's length
    DQ.append(pmapv(Q, f'({dot(RD, fr(P, "t"))})', f'({dot(RD, fr(P, "b"))})', dn))
    OQ.append(tuple(f'({add(cQk, m)} - {tt} * ({dq}))' for cQk, m, dq in zip(cen(Q), pmapv(Q, u, v, '0'), DQ[-1])))
tq = g.P('rqt', f'min({tpo[0]}, {tpo[1]})', 0, PK)
viaA = g.P('rqa', f'sign(max(0, {tpo[1]} - {tpo[0]}))', 0, PK, syntax='<integer>')      # (A is the nearer)
okq = g.P('rqy', f'sign(max(0, 100000000 - {tq}))', 0, PK, syntax='<integer>')      # (the ray goes through a portal)
RO2 = g.P3('rqo', tuple(f'{viaA} * {a_} + (1 - {viaA}) * {b_}' for a_, b_ in zip(*OQ)), 0, PK)
RD2 = g.P3('rqe', tuple(f'{viaA} * {a_} + (1 - {viaA}) * {b_}' for a_, b_ in zip(*DQ)), 0, PK)
tvals2, _ = ray_cast(M, RO2, RD2, PK, skip={PLAYER}, pre='hq', axes=CC)
# behind P's plane on the first ray, behind Q's on the second: only bodies near a portal
B9 = '1000000000'
t1 = [t if t == B9 else g.P(f'gtv{i}', f'{t} + (1 - {near[i]}) * sign(max(0, {t} - {tq})) * {B9}', 0, PK) for i, t in enumerate(tvals)]
t2 = [t if t == B9 else g.P(f'rqv{i}', f'{t} + (1 - {okq} * (1 - (1 - {near[i]}) * sign(max(0, {tq} - {t})))) * {B9}', 0, PK)
      for i, t in enumerate(tvals2)]
tmin = g.P('gtm', f"min({', '.join(t for t in t1 if t != B9)})", 0, PK)
tmin2 = g.P('rqm', f"min({', '.join(t for t in t2 if t != B9)})", 0, PK)
pfirst = g.P('rqf', f'sign(max(0, {tmin} - {tmin2}))', 0, PK, syntax='<integer>')     # the second ray's hit is the nearer
anyhit = f'sign(max(0, {f(RANGE)} / {rdl} - {tmin}))'
anyhit2 = f'sign(max(0, {f(RANGE)} / {rdl} - {tmin2}))'
pick1 = f"{anyhit} * (" + ' + '.join(f'{i + 1} * sign(max(0, {tmin} + 0.000001 - {t}))' for i, t in enumerate(t1) if i != PLAYER) + ')'
pick2 = f"{anyhit2} * (" + ' + '.join(f'{i + 1} * sign(max(0, {tmin2} + 0.000001 - {t}))' for i, t in enumerate(t2) if i != PLAYER) + ')'
g.P('gpick', f'(1 - {pfirst}) * {pick1} + {pfirst} * {pick2}', 0, PK)
g.P('gpgt', f'{pfirst} * {anyhit2} * sign({pick2}) * (2 - {viaA})', 0, PK)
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
target0 = tuple(add(o, mul(hv['ghr'], dv)) for o, dv in zip(RO, RDN))
# held through portal P (GT): the aim point carried through P (pull it back out of the portal and the body comes back
# through the other); the body itself is then seen through P, at its position carried back through Q
_ta, _tb = pmap('A', 'B', target0), pmap('B', 'A', target0)
target = g.P3('gtg', tuple(f"{eqi('var(--GTr)', 0)} * ({t0}) + {eqi('var(--GTr)', 1)} * ({ta}) + {eqi('var(--GTr)', 2)} * ({tb})"
                           for t0, ta, tb in zip(target0, _ta, _tb)), 0, HD)
for a, tg, gq, v in zip('xyz', target, pG, vG):
    g.P(f'ga{a}', f'clamp(-{TR_AMAX}, {TR_K} * {sub(tg, gq)} - {TR_C} * {v}, {TR_AMAX})', 0, HD)
# the beam: the held body projected onto the screen (the same transform as .cam)
# the launch: along the aim, carried through that portal too
_la = pmapv('B', *(f'({dot(RDN, fr("A", v))})' for v in 'tbn'))
_lb = pmapv('A', *(f'({dot(RDN, fr("B", v))})' for v in 'tbn'))
g.P3('gl', tuple(f"{eqi('var(--GTr)', 0)} * {r} + {eqi('var(--GTr)', 1)} * ({la}) + {eqi('var(--GTr)', 2)} * ({lb})"
                 for r, la, lb in zip(RDN, _la, _lb)), 0, HD)
_sa, _sb = pmap('B', 'A', pG), pmap('A', 'B', pG)
pSeen = g.P3('gsn', tuple(f"{eqi('var(--GTr)', 0)} * ({p0}) + {eqi('var(--GTr)', 1)} * ({sa}) + {eqi('var(--GTr)', 2)} * ({sb})"
                          for p0, sa, sb in zip(pG, _sa, _sb)), 0, HD)
rel_ = vsub(pSeen, RO)
x1 = f'({rel_[0]} * {cyw} + {rel_[2]} * {syw})'
z1 = f'(-1 * {rel_[0]} * {syw} + {rel_[2]} * {cyw})'
y2 = f'({rel_[1]} * {f(cp_)} - {z1} * {f(sp_)})'
z2 = g.P('gz2', f'({rel_[1]} * {f(sp_)} + {z1} * {f(cp_)})', 0, HD)
g.P('Ngsx', f'({x1} * {cr_} - {y2} * {sr_}) * {f(PERSP)} / max(1, -1 * {z2})', 0, HD)
g.P('Ngsy', f'({x1} * {sr_} + {y2} * {cr_}) * {f(PERSP)} / max(1, -1 * {z2})', 0, HD)

# ---- rift gun (L0): the ray against the room's planes --------------------------------------------------
# (ps: the first live pass of a press with weapon 1 or 2.) The ray meets the plane of each axis it points
# towards; the nearest of the three is the surface hit (1 floor, 2 ceiling, 3/4 the walls at x = -+WX, 5/6
# at z = -+WZ). The centre is clamped so the ellipse stays whole on its surface (a wall portal at most touches
# the floor; it used to sink 30 into it).
PS = None if os.environ.get('DEBUGPS') else ('ps', 1)
# (the props up to pbk, whether a shot at the aim would land, are computed on every pass while a rift gun is selected,
# not only on a shot's (PSK): the portal sound needs to know it before the press, §4)
PSK = ('rg', 1)     # (while a rift gun is selected: rg)
dsafe = lambda d_: f'(max(abs({d_}), 0.000001) * (sign({d_}) + 1 - abs(sign({d_}))))'
ypl = g.P('pyp', f'{-CEIL} * (1 - sign(max(0, {RD[1]})))', 0, PSK)
tX = g.P('ptx', f'(sign({RD[0]}) * {WX} - {RO[0]}) / {dsafe(RD[0])}', 0, PSK)
tY = g.P('pty', f'({ypl} - {RO[1]}) / {dsafe(RD[1])}', 0, PSK)
tZ = g.P('ptz', f'(sign({RD[2]}) * {WZ} - {RO[2]}) / {dsafe(RD[2])}', 0, PSK)
tM = g.P('ptm', f'min({tX}, {tY}, {tZ})', 0, PSK)
ux = g.P('pux', f'sign(max(0, {tM} + 0.000001 - {tX}))', 0, PSK, syntax='<integer>')
uy = g.P('puy', f'(1 - {ux}) * sign(max(0, {tM} + 0.000001 - {tY}))', 0, PSK, syntax='<integer>')
uz = f'(1 - {ux} - {uy})'
HIT = tuple(add(o, mul(tM, dv)) for o, dv in zip(RO, RD))
g.P('phs', f'{ux} * (3.5 + 0.5 * sign({RD[0]})) + {uy} * (1.5 - 0.5 * sign({RD[1]})) + {uz} * (5.5 + 0.5 * sign({RD[2]}))', 0, PSK)
g.P('phx', f'{ux} * sign({RD[0]}) * {WX} + (1 - {ux}) * clamp({-WX + PW}, {HIT[0]}, {WX - PW})', 0, PSK)
g.P('phy', f'{uy} * {ypl} + (1 - {uy}) * clamp({f(-CEIL + PH)}, {HIT[1]}, {f(-PH)})', 0, PSK)
g.P('phz', f'{uz} * sign({RD[2]}) * {WZ} + (1 - {uz}) * clamp(-1 * ({WZ} - {ux} * {f(PW)} - {uy} * {f(PH)}), {HIT[2]}, {WZ} - {ux} * {f(PW)} - {uy} * {f(PH)})', 0, PSK)

# Platforms: the ray's slab test against each one's box (as the tractor's against a box's). If the nearest platform it
# enters is nearer than the room's surface, the shot lands there: on its top, if the ray enters through the top and the
# portal fits on it (PW along x, PH along z: not the ledge); anywhere else on a platform it's blocked (pbk: no portal,
# and no opening replayed). A portal on a platform is a floor portal (surface 1) on the platform's top, with P?g = the
# platform + 1 (0: the room).
# (Per axis the slab's entry and exit: with i = 1 / d and r = o / d, the two planes lo and hi are hit at lo i - r and
# hi i - r, the entry the smaller: lo i + (hi - lo) min(0, i) - r, the exit lo i + (hi - lo) max(0, i) - r. Those four
# per axis are computed once, so a platform costs its entry (the latest axis entry), its exit and the hit: 3 props.)
piv = [g.P(f'piv{"xyz"[a]}', f'1 / {dsafe(RD[a])}', 0, PSK) for a in range(3)]
pro = [g.P(f'pro{"xyz"[a]}', f'{RO[a]} * {piv[a]}', 0, PSK) for a in range(3)]
pgn = [g.P(f'pgn{"xyz"[a]}', f'min(0, {piv[a]})', 0, PSK) for a in range(3)]
pgf = [g.P(f'pgf{"xyz"[a]}', f'max(0, {piv[a]})', 0, PSK) for a in range(3)]
slab = lambda a, lo, hi, m: f'({f(lo)} * {piv[a]} + {f(hi - lo)} * {m[a]} - {pro[a]})'
tpl, TN = [], []
for k, pt in enumerate(PLATS):
    lo, hi = (pt['x'] - pt['hx'], -pt['top'], pt['z'] - pt['hz']), (pt['x'] + pt['hx'], -pt['bot'], pt['z'] + pt['hz'])
    tn = g.P(f'pl{k}n', f"max({', '.join(slab(a, lo[a], hi[a], pgn) for a in range(3))})", 0, PSK)
    tf = g.P(f'pl{k}f', f"min({', '.join(slab(a, lo[a], hi[a], pgf) for a in range(3))})", 0, PSK)
    hit = f'sign(max(0, {tf} - {tn})) * sign(max(0, {tn}))'
    tpl.append(g.P(f'pl{k}t', f'{hit} * {tn} + (1 - {hit}) * 1000000000', 0, PSK))
    TN.append([slab(a, lo[a], hi[a], pgn) for a in range(3)])
plt = g.P('plt', f"min({', '.join(tpl)})", 0, PSK)
pfront = g.P('pfr', f'sign(max(0, {tM} - {plt}))', 0, PSK, syntax='<integer>')
HITP = tuple(add(o, mul(plt, dv)) for o, dv in zip(RO, RD))
valid, pgx, pgy, pgz, pgg, pgs = [], [], [], [], [], []
for k in PBLK:
    pt = PLATS[k]
    sel = g.P(f'pl{k}q', f'sign(max(0, {plt} + 0.000001 - {tpl[k]}))', 0, PSK, syntax='<integer>')     # the nearest
    if k in PTOPS:
        ymin = TN[k][1]                         # (enters through the top: the y slab's entry is the latest)
        xzmax = f"max({TN[k][0]}, {TN[k][2]})"
        top = g.P(f'pl{k}u', f'{sel} * sign(max(0, {ymin} + 0.000001 - {xzmax})) * sign(max(0, {RD[1]}))', 0, PSK, syntax='<integer>')
        valid.append(top)
        pgx.append(f"{top} * clamp({f(pt['x'] - pt['hx'] + PW)}, {HITP[0]}, {f(pt['x'] + pt['hx'] - PW)})")
        pgy.append(f"{top} * {f(-pt['top'])}")
        pgz.append(f"{top} * clamp({f(pt['z'] - pt['hz'] + PH)}, {HITP[2]}, {f(pt['z'] + pt['hz'] - PH)})")
        pgg.append(f'{top} * {k + 1}')
        pgs.append(top)
    # a side that takes portals (the block's "portal" flag): entered through it (that axis's slab entry is the latest,
    # the ray going into it), the portal centred where the ray hits, clamped to stay whole on the face
    for sd in PSIDE_OF.get(k, ()):
        ax, sg = PSIDES[sd]
        oth = [TN[k][a] for a in range(3) if a != ax]
        sd_ = g.P(f'pl{k}s{sd}', f"{sel} * sign(max(0, {TN[k][ax]} + 0.000001 - max({oth[0]}, {oth[1]}))) * sign(max(0, {-sg} * {RD[ax]}))",
                  0, PSK, syntax='<integer>')
        valid.append(sd_)
        ua = 2 - ax                             # (the face's horizontal axis: z on an x side, x on a z side)
        uc, uh = (pt['z'], pt['hz']) if ax == 0 else (pt['x'], pt['hx'])
        face = f((pt['x'] + sg * pt['hx']) if ax == 0 else (pt['z'] + sg * pt['hz']))
        uexp = f"clamp({f(uc - uh + PW)}, {HITP[ua]}, {f(uc + uh - PW)})"
        (pgx if ax == 0 else pgz).append(f'{sd_} * {face}')
        (pgz if ax == 0 else pgx).append(f'{sd_} * {uexp}')
        pgy.append(f"{sd_} * clamp({f(-pt['top'] + PH)}, {HITP[1]}, {f(-pt['bot'] - PH)})")
        pgg.append(f'{sd_} * {k + 1}')
        pgs.append(f'{sd_} * {PSURF[sd]}')
# A portal on a room surface is never cut off either: the clamps above keep it on its surface (no sinking into the
# floor), and where a platform stands on that surface (on the floor, or against a wall: the ledge) the portal slides
# out of its way, to the nearest edge of the platform's footprint grown by the portal's half-size; if it still overlaps
# one (the step and the block are close) or left its surface, the shot is blocked.
OBST = []          # (surface, u axis, v axis, u0, u1, v0, v1): the footprint in the surface's in-plane axes
for pt in PLATS:
    rg = {0: (pt['x'] - pt['hx'], pt['x'] + pt['hx']), 1: (-pt['top'], -pt['bot']), 2: (pt['z'] - pt['hz'], pt['z'] + pt['hz'])}
    if pt['bot'] == 0:
        OBST.append((1, 0, 2, *rg[0], *rg[2]))
    if rg[0][0] <= -WX + 1:
        OBST.append((3, 2, 1, *rg[2], *rg[1]))
    if rg[0][1] >= WX - 1:
        OBST.append((4, 2, 1, *rg[2], *rg[1]))
    if rg[2][0] <= -WZ + 1:
        OBST.append((5, 0, 1, *rg[0], *rg[1]))
    if rg[2][1] >= WZ - 1:
        OBST.append((6, 0, 1, *rg[0], *rg[1]))
HALF = {0: PW, 1: PH, 2: PH}       # the portal's half-size along x (t), y (b) and, on the floor, z (b)
pos = lambda e: f'sign(max(0, {e}))'
boxes = []
for j, (s_, ui, vi, u0, u1, v0, v1) in enumerate(OBST):
    hu, hv = PW, HALF[vi]
    boxes.append((s_, ui, vi, u0 - hu, u1 + hu, v0 - hv, v1 + hv))
# Two rounds, each: the first footprint (grown) the centre is in (poj<r>: its index + 1, 0 none), and out of it to its
# nearest edge, its bounds looked up by poj (if(): a branch per footprint, a quarter of a prop's cost). (Until
# 2026-12-06 a chain over every footprint, 11 props each on every pass with a rift gun selected; two rounds push the
# centre out of two footprints, as many as overlap anywhere here: what's still overlapped after them is blocked.)
cur = {0: 'var(--phx)', 1: 'var(--phy)', 2: 'var(--phz)'}
sF = g.P('pfF', f"{eqi('var(--phs)', 1)} + {eqi('var(--phs)', 2)}", 0, PSK, syntax='<integer>')    # floor or ceiling: u = x, v = z
sX = g.P('pfX', f"{eqi('var(--phs)', 3)} + {eqi('var(--phs)', 4)}", 0, PSK, syntax='<integer>')    # a wall at x = +-WX: u = z, v = y (else u = x, v = y)
for r in range(2 if boxes else 0):
    X_, Y_, Z_ = cur[0], cur[1], cur[2]
    P3_ = (X_, Y_, Z_)
    inn = [f"{eqi('var(--phs)', s_)} * {pos(f'{P3_[ui]} - {f(a)}')} * {pos(f'{f(b)} - {P3_[ui]}')} * {pos(f'{P3_[vi]} - {f(c)}')} * {pos(f'{f(d)} - {P3_[vi]}')}"
           for s_, ui, vi, a, b, c, d in boxes]
    lo = 'min(1000, ' + ', '.join(f'{j + 1} + (1 - {e}) * 1000' for j, e in enumerate(inn)) + ')'
    oj = g.P(f'poj{r}', f'({lo}) * sign(max(0, 999 - {lo}))', 0, PSK, syntax='<integer>')
    look = lambda col: g.P(f'pob{r}{"abcd"[col]}', 'if(' + '; '.join(f'style(--poj{r}: {j + 1}): {f(bx[3 + col])}' for j, bx in enumerate(boxes)) + '; else: 0)', 0, PSK)
    A_, B_, C_, D_ = (look(k) for k in range(4))
    u = f'({sX} * {Z_} + (1 - {sX}) * {X_})'
    v = f'({sF} * {Z_} + (1 - {sF}) * {Y_})'
    dl, dr, dc, dd = (g.P(f'po{r}{n}', e, 0, PSK) for n, e in (('l', f'{u} - {A_}'), ('r', f'{B_} - {u}'), ('c', f'{v} - {C_}'), ('d', f'{D_} - {v}')))
    m = g.P(f'po{r}m', f'min({dl}, {dr}, {dc}, {dd})', 0, PSK)
    sl = g.P(f'po{r}L', pos(f'{m} + 0.0001 - {dl}'), 0, PSK, syntax='<integer>')
    sr = g.P(f'po{r}R', f"(1 - {sl}) * {pos(f'{m} + 0.0001 - {dr}')}", 0, PSK, syntax='<integer>')
    sc = g.P(f'po{r}C', f"(1 - {sl}) * (1 - {sr}) * {pos(f'{m} + 0.0001 - {dc}')}", 0, PSK, syntax='<integer>')
    sd = f'(1 - {sl} - {sr} - {sc})'
    # (sign(poj) in both: inside a footprint; two readers keep the inliner from folding poj away: if() reads it by name)
    u2 = g.P(f'po{r}u', f'{u} + sign({oj}) * ({sr} * ({dr} + 0.01) - {sl} * ({dl} + 0.01))', 0, PSK)
    v2 = g.P(f'po{r}v', f'{v} + sign({oj}) * ({sd} * ({dd} + 0.01) - {sc} * ({dc} + 0.01))', 0, PSK)
    cur = {0: g.P(f'po{r}x', f'(1 - {sX}) * {u2} + {sX} * {X_}', 0, PSK),
           1: g.P(f'po{r}y', f'{sF} * {Y_} + (1 - {sF}) * {v2}', 0, PSK),
           2: g.P(f'po{r}z', f'{sX} * {u2} + {sF} * {v2} + (1 - {sX} - {sF}) * {Z_}', 0, PSK)}
for c, k in (('x', 0), ('y', 1), ('z', 2)):
    g.P(f'pr{c}', cur[k], 0, PSK)
X_, Y_, Z_ = (V(f'pr{c}') for c in 'xyz')
out = lambda e, lim: pos(f'abs({e}) - {f(lim + 0.5)}')
yout = f"({pos(f'{f(-CEIL + PH - 0.5)} - {Y_}')} + {pos(f'{Y_} - {f(-PH + 0.5)}')})"
oob = f"({uy} * ({out(X_, WX - PW)} + {out(Z_, WZ - PH)}) + {ux} * ({out(Z_, WZ - PW)} + {yout}) + {uz} * ({out(X_, WX - PW)} + {yout}))"
still = [f"{eqi('var(--phs)', s_)} * {pos(f'{(X_, Y_, Z_)[ui]} - {f(a)}')} * {pos(f'{f(b)} - {(X_, Y_, Z_)[ui]}')} * {pos(f'{(X_, Y_, Z_)[vi]} - {f(c)}')} * {pos(f'{f(d)} - {(X_, Y_, Z_)[vi]}')}"
         for s_, ui, vi, a, b, c, d in boxes]
g.P('prf', f"min(1, {oob} + {' + '.join(still) if still else '0'})", 0, PSK, syntax='<integer>')
pgo = g.P('pgo', f"{pfront} * min(1, {' + '.join(valid)})", 0, PSK, syntax='<integer>')
# the portal as shot so far: on a platform's top, or on the room's surface
cs = g.P('pcs', f"{pgo} * ({' + '.join(pgs) or '0'}) + (1 - {pgo}) * var(--phs)", 0, PSK)
cgg = g.P('pcg', f"{pgo} * ({' + '.join(pgg)})", 0, PSK)
CP = tuple(g.P(f'pc{c}', f"{pgo} * ({' + '.join(vals)}) + (1 - {pgo}) * var(--pr{c})", 0, PSK) for c, vals in (('x', pgx), ('y', pgy), ('z', pgz)))
# Clear of the other portal: on the same surface (and platform), two such ellipses overlap while their centres are
# less than 2 apart in units of the half-axes (PW along t, PH along b). The new one is pushed straight away from the
# other until they touch (RSEP), then clamped to its surface; if the clamp on one axis brought it back, it slides along
# the other one instead (to the side); if it still overlaps, or now overlaps a platform, the shot is blocked.
RSEP = 2.02
OQ = {c: g.P(f'po{c}', f"{eqi('var(--WPr)', 1)} * var(--PB{c}) + {eqi('var(--WPr)', 2)} * var(--PA{c})", 0, PSK)
      for c in 'sxyzg'}
isX = g.P('pxX', f"{eqi(cs, 3)} + {eqi(cs, 4)}", 0, PSK, syntax='<integer>')
isF = g.P('pxF', f"1 - {isX} - {eqi(cs, 5)} - {eqi(cs, 6)}", 0, PSK, syntax='<integer>')
U = lambda P_: f"({isX} * {P_[2]} + (1 - {isX}) * {P_[0]})"
Vv = lambda P_: f"({isF} * {P_[2]} + (1 - {isF}) * {P_[1]})"
QP = (OQ['x'], OQ['y'], OQ['z'])
uq, vq = g.P('pqu', U(QP), 0, PSK), g.P('pqv', Vv(QP), 0, PSK)
du = g.P('pdu', f'({U(CP)} - {uq}) / {f(PW)}', 0, PSK)
dv = g.P('pdv', f'({Vv(CP)} - {vq}) / {f(PH)}', 0, PSK)
rr = g.P('pdr', f'hypot({du}, {dv})', 0, PSK)
same = f"sign(round({OQ['s']})) * {eqi(f'round({OQ[chr(115)]})', cs)} * {eqi(f'round({OQ[chr(103)]})', cgg)}"
ov = g.P('pov', f"{same} * {pos(f'{RSEP - 0.02} - {rr}')}", 0, PSK, syntax='<integer>')
sgn = lambda e: f'(sign({e}) + 1 - abs(sign({e})))'
kk = f'({RSEP} / max({rr}, 0.000001))'
tiny = pos(f'0.001 - {rr}')         # (on top of it: pushed along t)
# the surface's bounds for the centre (the room's, or the platform's top)
room = f"(1 - sign({cgg}))"
# (on a block: its top's (u = x, v = z) or, on a side that takes portals, that face's (u = z on an x side, x on a z side;
# v = y), by the surface: isF a top, isX an x side, else a z side)
def plat(ftop, fx=None, fz=None):
    t = []
    for k in PBLK:
        pt = PLATS[k]
        e = f(ftop(pt))
        if PSIDE_OF.get(k):
            e = f"({isF} * {e} + {isX} * {f(fx(pt))} + (1 - {isF} - {isX}) * {f(fz(pt))})"
        t.append(f"{eqi(cgg, k + 1)} * {e}")
    return ' + '.join(t) or '0'
ulo = g.P('pbu0', f"{room} * ({isX} * {f(-WZ + PW)} + (1 - {isX}) * {f(-WX + PW)}) + {plat(lambda pt: pt['x'] - pt['hx'] + PW, lambda pt: pt['z'] - pt['hz'] + PW, lambda pt: pt['x'] - pt['hx'] + PW)}", 0, PSK)
uhi = g.P('pbu1', f"{room} * ({isX} * {f(WZ - PW)} + (1 - {isX}) * {f(WX - PW)}) + {plat(lambda pt: pt['x'] + pt['hx'] - PW, lambda pt: pt['z'] + pt['hz'] - PW, lambda pt: pt['x'] + pt['hx'] - PW)}", 0, PSK)
vlo = g.P('pbv0', f"{room} * ({isF} * {f(-WZ + PH)} + (1 - {isF}) * {f(-CEIL + PH)}) + {plat(lambda pt: pt['z'] - pt['hz'] + PH, lambda pt: -pt['top'] + PH, lambda pt: -pt['top'] + PH)}", 0, PSK)
vhi = g.P('pbv1', f"{room} * ({isF} * {f(WZ - PH)} + (1 - {isF}) * {f(-PH)}) + {plat(lambda pt: pt['z'] + pt['hz'] - PH, lambda pt: -pt['bot'] - PH, lambda pt: -pt['bot'] - PH)}", 0, PSK)
u1 = g.P('pu1', f'{uq} + ((1 - {tiny}) * {du} * {kk} + {tiny} * {RSEP}) * {f(PW)}', 0, PSK)
v1 = g.P('pv1', f'{vq} + (1 - {tiny}) * {dv} * {kk} * {f(PH)}', 0, PSK)
u2, v2 = g.P('pu2', f'clamp({ulo}, {u1}, {uhi})', 0, PSK), g.P('pv2', f'clamp({vlo}, {v1}, {vhi})', 0, PSK)
du2, dv2 = f'(({u2} - {uq}) / {f(PW)})', f'(({v2} - {vq}) / {f(PH)})'
vcl = g.P('pvc', pos(f'abs({v2} - {v1}) - 0.01'), 0, PSK, syntax='<integer>')     # the clamp moved v: slide along u
u3 = g.P('pu3', f"{vcl} * clamp({ulo}, {uq} + {sgn(du2)} * sqrt(max(0, {RSEP * RSEP} - pow({dv2}, 2))) * {f(PW)}, {uhi}) + (1 - {vcl}) * {u2}", 0, PSK)
v3 = g.P('pv3', f"(1 - {vcl}) * clamp({vlo}, {vq} + {sgn(dv2)} * sqrt(max(0, {RSEP * RSEP} - pow({du2}, 2))) * {f(PH)}, {vhi}) + {vcl} * {v2}", 0, PSK)
# back to x, y, z: on a floor (or top) u = x, v = z; on a wall at x = +-WX u = z, v = y; at z = +-WZ u = x, v = y
PX = g.P('ppx', f'{isX} * {CP[0]} + (1 - {isX}) * {u3}', 0, PSK)
PY = g.P('ppy', f'{isF} * {CP[1]} + (1 - {isF}) * {v3}', 0, PSK)
PZ = g.P('ppz', f'{isX} * {u3} + {isF} * {v3} + (1 - {isX} - {isF}) * {CP[2]}', 0, PSK)
still2 = [f"{eqi(cs, s_)} * {room} * {pos(f'{(PX, PY, PZ)[ui]} - {f(a)}')} * {pos(f'{f(b)} - {(PX, PY, PZ)[ui]}')} * {pos(f'{(PX, PY, PZ)[vi]} - {f(c)}')} * {pos(f'{f(d)} - {(PX, PY, PZ)[vi]}')}"
          for s_, ui, vi, a, b, c, d in boxes]
ovb = g.P('pob', f"{ov} * min(1, {pos(f'{RSEP - 0.03} - hypot(({u3} - {uq}) / {f(PW)}, ({v3} - {vq}) / {f(PH)})')} + {' + '.join(still2) if still2 else '0'})",
          0, PSK, syntax='<integer>')
g.P('pbk', f'min(1, {pfront} * (1 - {pgo}) + (1 - {pfront}) * var(--prf) + {ovb})', 0, PSK, syntax='<integer>')
# the portal as shot
g.P('pfs', cs, 0, PS)
for c, k, pp_ in (('x', 0, PX), ('y', 1, PY), ('z', 2, PZ)):
    g.P(f'pf{c}', f'{ov} * {pp_} + (1 - {ov}) * {CP[k]}', 0, PS)
g.P('pfg', cgg, 0, PS)
# how far behind the portal's plane a body may be and still cross it (and, the player, feel the other room's gravity):
# PDEEP, or on a block the block's thickness there (a body behind a thin wall, in the next room, isn't in the portal)
g.P('pfd', f"{room} * {f(PDEEP)} + {plat(lambda pt: min(PDEEP, pt['top'] - pt['bot']), lambda pt: min(PDEEP, 2 * pt['hx']), lambda pt: min(PDEEP, 2 * pt['hz']))}", 0, PS)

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
# Gravity through a portal: the part of a body that is through portal P is in the other room, where gravity pulls
# along that room's down; carried back through P it is M^-1 down (M: P's map, a rotation). A body with a fraction f
# through (its centre's depth over its extent along P's normal, the centre inside the ellipse) gets (1 - f) of the
# gravity here and f of that one: out of a wall portal it is pulled sideways; between two floor portals the part
# through pulls up, so a box dropped into one bobs and comes to rest half in each (until 2026-12-05 it fell with full
# gravity to the plane, crossed, and lost height every crossing, ending hopping between the portals every few
# frames). While it straddles, the velocity along the normal is damped by PDAMP (1/s, most at f = 0.5): the bob dies
# down in a few seconds; a fast fall passes through with little loss.
# The player too, by its centre, though it crosses by its eye (EYE above): into a floor portal its centre goes EYE
# through before the crossing, and with this room's gravity all the way there it came out of the other floor portal
# with 2 EYE of height to spare, gaining every pass (until 2026-12-06: between two floor portals it rose to the
# ceiling). Its fraction runs down to PDEEP (the crossing's band) and it gets only the change along P's normal (the
# work over those EYE): out of a floor portal into a wall one the other room's down lies along the hole, and the
# player sank sideways and stalled short of the crossing. Damped only where gravity along the normal reverses (two
# portals facing up): through a wall pair, or a floor and a wall one, it keeps its speed.
PDAMP = 3.0
# (the player's band behind portal P: PDEEP, but on a block no deeper than its thickness + the player's radius: behind
# a thin wall, in the next room, the player isn't in the portal)
pband = lambda P: f"min({f(PDEEP)}, var(--P{P}d) + {f(BODIES[PLAYER]['r'] - 2)})"
for P, Q in (('A', 'B'), ('B', 'A')):
    for k, c in enumerate('xyz'):     # M^-1 (0, 1, 0) = -tQy tP + bQy bP - nQy nP
        g.P(f'mg{P}{c}', f"-1 * var(--{Q}ty) * var(--{P}t{c}) + var(--{Q}by) * var(--{P}b{c}) - var(--{Q}ny) * var(--{P}n{c})", LF, ('pp', 1))
RP = {}
for i, b in enumerate(BODIES):
    pos = tuple(V(f's{i}{a}') for a in 'xyz')
    for P in 'AB':
        RP[(i, P)] = tuple(g.P(f'r{P}{v}{i}', dot(vsub(pos, cen(P)), fr(P, v)), LF, AW(i)) for v in 'tbn')
for i, b in enumerate(BODIES):
    vraw = {a: new[(i, 'v' + a)] for a in 'xyz'}
    for k, a in enumerate('xyz'):
        new[(i, 'v' + a)] = g.P(f'fv{i}{a}', new[(i, 'v' + a)], LF, AW(i))
        new[(i, 'w' + a)] = '0' if i == PLAYER else g.P(f'fw{i}{a}', new[(i, 'w' + a)], LF, AW(i))
    if i == PLAYER:     # (its flag: the centre inside a placed portal's ellipse, from R in front to PDEEP behind)
        p0 = B[i]['p']
        fl = []
        for P in 'AB':
            a_, b_, c_ = (dot(vsub(p0, cen(P)), fr(P, v)) for v in 'tbn')
            fl.append(f"{inside(a_, b_)} * sign(max(0, {f(b['r'])} - ({c_}))) * sign(max(0, {c_} + {pband(P)}))")
        g.P(f'pgf{i}', f"var(--pp) * min(1, {fl[0]} + {fl[1]})", L0, AW(i), syntax='<integer>')
    gt = (f'pgf{i}', 1) if i == PLAYER else (f'rmf{i}', 1)
    dv = [[], [], []]
    for P in 'AB':
        ca, cb, cc = RP[(i, P)]
        nP = fr(P, 'n')
        if b['k'] == 'box':
            e = add(*(mul(f(b['h'][k]), f"abs({dot(B[i]['col'][k], nP)})") for k in range(3)))
        else:
            e = f(b['r'])
        ex = g.P(f'pe{P}{i}', e, LF, gt)
        low = pband(P) if i == PLAYER else f'{ex} + 1'
        fP = g.P(f'pf{P}{i}', f"var(--pp) * {inside(ca, cb)} * sign(max(0, {cc} + {low})) * clamp(0, ({ex} - {cc}) / (2 * {ex}), 1)", LF, gt)
        vn = g.P(f'pv{P}{i}', dot(tuple(vraw[a] for a in 'xyz'), nP), LF, gt)
        if i == PLAYER:     # (along P's normal only, damped only where the two rooms' gravity there is opposite)
            mgn = g.P(f'pm{P}{i}', dot(tuple(V(f'mg{P}{c}') for c in 'xyz'), nP), LF, gt)
            for k in range(3):
                dv[k].append(f"({fP} * ({mgn} - {nP[1]}) * var(--gy) * {h} - {f(4 * PDAMP)} * {h} * max(0, -1 * {mgn} * {nP[1]}) * {fP} * (1 - {fP}) * {vn}) * {nP[k]}")
            continue
        for k, c in enumerate('xyz'):
            dv[k].append(f"{fP} * (var(--mg{P}{c}) - {1 if c == 'y' else 0}) * var(--gy) * {h} - {f(4 * PDAMP)} * {h} * {fP} * (1 - {fP}) * {vn} * {nP[k]}")
    for k, a in enumerate('xyz'):
        g.A(f'fv{i}{a}', f"{vraw[a]} + ({' + '.join(dv[k])})" if i == PLAYER else f"{vraw[a]} + (1 - var(--hd) * {held(i)}) * ({' + '.join(dv[k])})", LF, gt)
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
# are placed (held or not: GT keeps track of a held one). It goes to the other portal Q by the rotation that maps P's frame (t, b, n) onto
# (-t, b, -n) of Q's: through the wall at P, out of the wall at Q, the same way up.
LP = LF + 1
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
        ca, cb, cc = RP[(i, P)]
        # (crossing: within PNEAR in front of the plane or PDEEP behind it, moving into it: out of the other portal a
        # body arrives up to PNEAR behind that one, moving out, and doesn't cross back). The player crosses when its
        # eye does (EYE above the centre, plus the offset easing back from the last crossing): into a floor portal the
        # centre is EYE through by then, into a ceiling one EYE short of it; the view then goes on unbroken
        xa, xb, xc = ca, cb, cc
        if i == PLAYER:
            erel = vsub((f'({pos[0]} + var(--OX))', f'({pos[1]} - {f(EYE)} + var(--OY))', f'({pos[2]} + var(--OZ))'), cen(P))
            xa, xb, xc = (g.P(f'e{P}{v}', dot(erel, fr(P, v)), LF, AW(i)) for v in 'tbn')
        vn = dot(tuple(V(f'fv{i}{a}') for a in 'xyz'), fr(P, 'n'))
        near = f(PNEAR) if i == PLAYER else f(-PHYST)
        g.P(f'tp{P}{i}', f"(1 - var(--rst)) * var(--pp) * sign(max(0, {near} - {xc})) * sign(max(0, {xc} + var(--P{P}d))) * "
                         f"sign(max(0, -1 * ({vn}))) * {inside(xa, xb)}", LF, AW(i), syntax='<integer>')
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
# GT: kept while the body is held; the pick sets it; the held body through portal P (code p, the other's o): seen
# through P, or back on this side if it was seen through the other; the player through P: a body seen through P is on
# this side now, one on this side is seen through the other
_keep = f"(1 - var(--rst)) * (1 - var(--ln)) * {eqi('var(--WPr)', 0)} * var(--hd)"
g.P('NGT', f"{_keep} * var(--GTr)", LF)
g.A('NGT', '(1 - var(--rst)) * var(--gpgt)', LF, ('pk', 1))
for P, Q, cp, cq in PORT:
    for i in range(N):
        if i != PLAYER:
            g.A('NGT', f"{_keep} * ({held(i)} * {cp} * (1 - {eqi('var(--GTr)', cq)}) + (1 - {held(i)}) * var(--GTr))", LP, (f'tp{P}{i}', 1))
    g.A('NGT', f"{_keep} * {cq} * (1 - {eqi('var(--GTr)', cp)})", LP, (f'tp{P}{PLAYER}', 1))
# the weapon: Space or the wheel stepped it (wsk: the gun + 1, #LT); the bar shows it, its tiles aren't buttons
_ws = 'max(var(--wsk), var(--wsel), var(--wch) * (mod(var(--WPr) + 1, 3) + 1))'     # (touch: the top bar's tiles, the swap button: the next gun)
g.P('NWP', f'sign({_ws}) * ({_ws} - 1) + (1 - sign({_ws})) * var(--WPr)', LF)
# the yaw is YT (the arrow keys' turn, #LT) + YP (the turns the portals gave the player, here)
g.P('NYP', '(1 - var(--rst)) * var(--YP)', LF)
# the pitch: the top and bottom zones' tilt (ptd, #LT, on live passes); past PMIN or PMAX (out of a portal) it eases
# back; the roll and the eye's offset ease to 0 (and stop below a threshold, so the camera comes to rest)
DK = f(math.exp(-STEP / REORIENT))
_pt = '(var(--PT) + var(--ptd))'
_pc = f'clamp({PMIN}, {_pt}, {PMAX})'
g.P('NPT', f'(1 - var(--rst)) * ({_pc} + ({_pt} - {_pc}) * {DK} * sign(max(0, abs({_pt} - {_pc}) - 0.002))) + var(--rst) * var(--iPT)', LF)
g.P('NRL', f'(1 - var(--rst)) * var(--RL) * {DK} * sign(max(0, abs(var(--RL)) - 0.002))', LF)
_on = "sign(max(0, abs(var(--OX)) + abs(var(--OY)) + abs(var(--OZ)) - 0.05))"
for a in 'XYZ':
    g.P(f'NO{a}', f'(1 - var(--rst)) * var(--O{a}) * {DK} * {_on}', LF)
# Through portal P the camera's axes map by the portal's rotation M (t, b, n of P onto -t, b, -n of Q), as the velocity
# does: the view after the crossing is exactly the one the window showed. Its rows (camera right, down, back in the
# world, with y down): back = (-cp sy, sp, cp cy); down = sr (cy, 0, sy) + cr (sp sy, cp, -sp cy). Out of them: the
# pitch from the forward f' = M (-back), the yaw from f's heading (from the camera's up u' = M (-down) where f' is
# vertical: a 1e-4 blend, exact enough elsewhere), the roll as the angle from the upright camera's up to u' about f'.
# The eye's offset: the eye is EYE above the centre, and M turns that offset too: O' = M O + EYE (y - M y).
_fw = (f'({cp_} * {syw})', f'(-1 * {sp_})', f'(-1 * {cp_} * {cyw})')
_dn = (f'({sr_} * {cyw} + {cr_} * {sp_} * {syw})', f'({cr_} * {cp_})', f'({sr_} * {syw} - {cr_} * {sp_} * {cyw})')
for P, Q in (('A', 'B'), ('B', 'A')):
    tQ, bQ, nQ = fr(Q, 't'), fr(Q, 'b'), fr(Q, 'n')
    Mv = lambda vec: tuple(add(f'(-1 * ({dot(vec, fr(P, "t"))})) * {tQ[k]}', mul(f'({dot(vec, fr(P, "b"))})', bQ[k]),
                               f'(-1 * ({dot(vec, fr(P, "n"))})) * {nQ[k]}') for k in range(3))
    gt = (f'tp{P}{PLAYER}', 1)
    F = g.P3(f'kf{P}', Mv(_fw), LP, gt)
    U = tuple(f'(-1 * {e})' for e in g.P3(f'kd{P}', Mv(_dn), LP, gt))
    hx = g.P(f'kh{P}x', f'{F[0]} + 0.0001 * {F[1]} * {U[0]}', LP, gt)
    hz = g.P(f'kh{P}z', f'{F[2]} + 0.0001 * {F[1]} * {U[2]}', LP, gt)
    hl = f'max(1e-9, hypot({hx}, {hz}))'
    sy2, cy2 = g.P(f'ks{P}', f'{hx} / {hl}', LP, gt), g.P(f'kc{P}', f'-1 * {hz} / {hl}', LP, gt)
    sp2, cp2 = f'(-1 * {F[1]})', f'hypot({F[0]}, {F[2]})'
    # (atan2 is an angle: / 1rad makes it the register's number)
    g.A('NPT', f'atan2({sp2}, {cp2}) / 1rad', LP, gt)
    g.A('NYP', f'mod(atan2({sy2}, {cy2}) / 1rad - var(--YT) + 12.566371, 6.283185)', LP, gt)
    g.A('NRL', f'atan2(-1 * ({U[0]} * {cy2} + {U[2]} * {sy2}), '
               f'-1 * {sp2} * {sy2} * {U[0]} - {cp2} * {U[1]} + {sp2} * {cy2} * {U[2]}) / 1rad', LP, gt)
    Oy = Mv(('0', '1', '0'))
    Om = Mv(tuple(V(f'O{a}') for a in 'XYZ'))
    for k, a in enumerate('XYZ'):
        g.A(f'NO{a}', f'{Om[k]} + {f(EYE)} * ({1 if a == "Y" else 0} - ({Oy[k]}))', LP, gt)
for P in 'AB':
    for c in 'sxyzgd':
        g.P(f'NP{P}{c}', f'var(--P{P}{c})', LF)
        g.A(f'NP{P}{c}', f'var(--pf{c}) * (1 - var(--pbk)) + var(--P{P}{c}) * var(--pbk)', LF, (f'ps{P.lower()}', 1))
        g.A(f'NP{P}{c}', f'var(--iP{P}{c})', LF, ('rst', 1))
    # P{P}n flips on each shot of portal P (psa/psb is one live pass): the page restarts the portal's opening and its
    # ripple by switching between two animation names on it
    g.P(f'NP{P}n', f'var(--P{P}n)', LF)
    g.A(f'NP{P}n', f'var(--pbk) * var(--P{P}n) + (1 - var(--pbk)) * (1 - var(--P{P}n))', LF, (f'ps{P.lower()}', 1))   # (not on a shot that didn't land)
    g.A(f'NP{P}n', '0', LF, ('rst', 1))
# AL: a rift shot at the aim now would land (the sound page each click loads reads it with the gun, §4); written every
# pass, so it's settled before the press (the press itself takes the engine a few passes to see)
g.P('NAL', '1 - var(--pbk)', LF)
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
REGS += [('FV', 'NFV', -0.1, 1.1), ('FU', 'NFU', 0, 100)]     # the touch follower: its reading, when it last changed
REGS += [('IA', 'NIA', 0, 2), ('IB', 'NIB', 0, 2)]     # the touch pads: the half (x or y) their last reading was in
REGS += [('TH', 'NTH', 0, 1)]     # the move pad pushed within TSTALE: the player's touch wake, read back on #LS
if (len(REGS) + 2) % 2:     # (#LT's registers fill whole register cells, two each: a spare that never moves)
    REGS += [('TZ', 'NTZ', 0, 1)]
NLA = len(REGS)     # (animated on #LT; the rest on #LS)
# the registers only a touch screen uses (the pads, the buttons, the follower): read back only under (pointer: coarse),
# so on a desktop #LT animates 12 registers, not 28, and its touch declarations aren't computed every pass
TOUCH_REGS = {f'{v}{P}' for P in 'AB' for v in 'XYUI'} | {'VJ', 'VF', 'VQ', 'UJ', 'UF', 'UQ', 'FV', 'FU', 'TH', 'TZ'}
REGS += [('AP', 'NAP', 0, 5), ('YT', 'NYT', -1, 7.5)]
NLT = len(REGS)
REGS += [('GI', 'NGI', 0, N + 1), ('GT', 'NGT', 0, 3), ('WP', 'NWP', 0, 4), ('YP', 'NYP', -1, 7.5), ('PT', 'NPT', -1.65, 1.65), ('RL', 'NRL', -3.2, 3.2),
         ('OX', 'NOX', -150, 150), ('OY', 'NOY', -150, 150), ('OZ', 'NOZ', -150, 150)]
for P in 'AB':
    # (the centre's ranges are the bodies', sized to the level's room; g: the block it's on + 1)
    REGS += [(f'P{P}s', f'NP{P}s', 0, 8), (f'P{P}x', f'NP{P}x', *RANGES['x']), (f'P{P}y', f'NP{P}y', *RANGES['y']), (f'P{P}z', f'NP{P}z', *RANGES['z']),
             (f'P{P}n', f'NP{P}n', 0, 2), (f'P{P}g', f'NP{P}g', 0, len(PLATS) + 2), (f'P{P}d', f'NP{P}d', 0, PDEEP + 10)]
REGS += [('AL', 'NAL', 0, 1)]
REGS += body_registers(N, FIELDS, RANGES, SLEEP_K)

# ---- shade from the platforms (registers SH<i>) ------------------------------------------------------------
# The baked light's counterpart for bodies, which move: --ls, the light at a body's centre. A platform off the floor
# shades a body whose centre is below its bottom: coverage per axis ramps over a penumbra that widens with the depth
# below (the bake's lobe), times a ramp over the first 8 units below; L = BAMB + (1 - BAMB) * the product of
# (1 - coverage), in steps of 1/16. Computed here, once per awake body and pass, into a register the body's wrappers
# animate --ls from (a term per floating platform; as a product on the wrappers themselves it was recomputed in every
# scene copy, and on a sphere's disc wrapper at every move of the eye: ~0.14 ms per floating platform per walking pass).
BAMB = 0.45
SHADE = os.environ.get('BODYSHADE', '1') != '0' and any(pt['bot'] > 0 for pt in PLATS)
SHADED = [i for i in range(N) if i != PLAYER] if SHADE else []


def shade_expr(x, y, z, num=False):
    """the light at (x, y, z): CSS (expressions in) or, num, a number"""
    if num:
        L = 1.0
        for pt in PLATS:
            if pt['bot'] > 0:
                h = y + pt['bot']
                w = max(8, 0.44 * h + 8)
                cov = lambda c, hw, v: min(1, max(0, 0.5 + (hw - abs(v - c)) / w))
                L *= 1 - min(1, max(0, h / 8)) * cov(pt['x'], pt['hx'], x) * cov(pt['z'], pt['hz'], z)
        return round((BAMB + (1 - BAMB) * L) * 16) / 16
    terms = []
    for pt in PLATS:
        if pt['bot'] > 0:
            h = f"({y} + {f(pt['bot'])})"
            w = f'max(8, 0.44 * {h} + 8)'
            cov = lambda c, hw, v: f'clamp(0, 0.5 + ({f(hw)} - abs({v} - {f(c)})) / {w}, 1)'
            terms.append(f"(1 - clamp(0, {h} / 8, 1) * {cov(pt['x'], pt['hx'], x)} * {cov(pt['z'], pt['hz'], z)})")
    return f"round({f(BAMB)} + {f(1 - BAMB)} * {' * '.join(terms)}, 0.0625)"


for i in SHADED:
    g.reg(f'SH{i}')
    g.reg(f'iSH{i}')
    REGS.append((f'SH{i}', f'NSH{i}', 0, 1))
    g.P(f'NSH{i}', shade_expr(CUR[i]['x'], CUR[i]['y'], CUR[i]['z']), L0, AW(i), syntax='*')

# ---- inliner, minimal inheritance, shared names (rigid3d.py) -----------------------------
decl_level = optimize(M)
assert all(f'poj{r}' in g.props for r in range(2 if OBST else 0)), 'the inliner folded poj away: if() reads it by name'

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
        o.append(f'--s{P}:calc(round(var(--{src}{P}s)));--g{P}:calc(round(var(--{src}{P}g)))')
        for vi, v in enumerate('tbn'):
            for ci, c in enumerate('xyz'):
                o.append(f'--{P}{v}{c}:' + decode(f's{P}', {k: fr_[vi][ci] for k, fr_ in FRAMES.items()}))
        for k in range(1, 7):     # (on the room's surface k: not on a platform)
            o.append(f'--o{P}{k}:calc({decode(f"s{P}", {k: 1})} * (1 - sign(var(--g{P}))))')
    o.append('--pp:calc(sign(var(--sA)) * sign(var(--sB)))')
    return ';'.join(o)


out = []
w = out.append
w(lbl.section('Registered properties', f'the {N}-body engine: every value it computes, with its syntax, inheritance and initial value'))
out.extend(property_css(g))
w(lbl.section('Clock and register keyframes', '--now counts 0 to 100 every 100 s; one keyframes rule per register maps its view timeline onto its value range'))
out.extend(register_keyframes(REGS))
_sl = [ri for ri, r in enumerate(REGS) if r[0] in ('SW', 'SX', 'QS', 'TH', 'JB')]
for ri in _sl:
    w(f'@keyframes s{ri}{{from{{--{REGS[ri][0]}l:{f(REGS[ri][2])}}}to{{--{REGS[ri][0]}l:{f(REGS[ri][3])}}}}}')
names = [f'q{ri}' for ri in range(NLA, len(REGS))] + [f's{ri}' for ri in _sl]
tl = [f'--t{ri}' for ri in range(NLA, len(REGS))] + [f'--t{ri}' for ri in _sl]
# (TH, the player's touch wake, only on a touch screen)
_slt = {ri for ri in _sl if REGS[ri][0] == 'TH'}
names_d = [n_ for n_, ri in zip(names, list(range(NLA, len(REGS))) + _sl) if ri not in _slt]
tl_d = [t_ for t_, ri in zip(tl, list(range(NLA, len(REGS))) + _sl) if ri not in _slt]
w(lbl.section('State read-back (#LS)', 'animates the registers into the state; the game\'s flags; sleep and wake flags'))
w('#LS{')
w(f'animation-name:{",".join(names_d)};')
w('animation-duration:auto;')
w('animation-iteration-count:1;animation-timing-function:linear;animation-fill-mode:both;')
w(f'animation-timeline:{",".join(tl_d)};')
w(''.join(f'--{n_}:var(--i{n_}, 0);' for n_ in GLOB) + ''.join(f'--SH{i}:var(--iSH{i}, 1);' for i in SHADED))
w('--GIr:calc(round(var(--GI)));--GTr:calc(round(var(--GT)));--APr:calc(round(var(--AP)));--WPr:calc(round(var(--WP)));--hd:calc(sign(var(--GIr)));'
  f'--pe:calc(var(--att) * {eqi("var(--APr)", "2 * var(--tm)")});--yt:calc(var(--YT) + var(--YP));')
w(portal_decls('P') + ';')
for P in 'AB':
    w(''.join(f'--q{P}{k}:{decode(f"s{P}", {s_: q_[ki] for s_, q_ in QF.items()})};' for ki, k in enumerate('wxyz')))
    w(f'--yN{P}:{decode(f"s{P}", YAWN)};--yM{P}:{decode(f"s{P}", YAWM)};')
for i in range(N):
    out.extend(body_readback(i, FIELDS))
    # awake unless still for SLEEP_K passes; reset or the tractor wakes it, and the player walking (an arrow's latch)
    # or jumping (a Space press) wakes the player (SC comes back from its register a hair off, so it's compared with a margin of 0.5);
    # on touch a pad pushed within TSTALE, or a jump pending (JB: the jump button)
    wake = (' + sign(abs(round(var(--SWl))) + abs(round(var(--SXl))) + var(--kbh) * (1 - mod(round(var(--QSl)), 2))'
            f' + var(--tm) * sign(max(0, var(--THl) - 0.5)) + sign(max(0, var(--JBl) - 0.5)))') if i == PLAYER else ''
    w(f'--SC{i}:var(--isc{i}, 0);--aw{i}:calc(min(1, sign(max(0, {SLEEP_K + 0.5} - var(--SC{i}))) + var(--rst) + '
      f'1 - min(1, abs(var(--GI) - {i + 1})){wake}));'
      f'--nr{i}:calc(sign(max(0, {SLEEP_K - 0.5} - var(--SC{i}))));--mf{i}:calc(sign(max(0, 1.5 - var(--SC{i}))));')
w('--any:calc(sign(' + ' + '.join(f'var(--aw{i})' for i in range(N)) + '));}')
w(f'@media (pointer: coarse){{#LS{{animation-name:{",".join(names)};animation-timeline:{",".join(tl)}}}}}')
w(lbl.section('Clock and time budget (#LT)', 'the clock and the time bank: whether this pass advances time by one step; the passes a press acts on'))
_lt = range(NLA)
_ltd = [r for r in _lt if REGS[r][0] not in TOUCH_REGS]
_lt_anim = lambda rs: (f'animation-name:clk,{",".join(f"q{r}" for r in rs)};animation-duration:100s{",auto" * len(rs)};'
                       f'animation-iteration-count:infinite{",1" * len(rs)};'
                       f'animation-timeline:auto,{",".join(f"--t{r}" for r in rs)};')
w('#LT{' + _lt_anim(_ltd) + 'animation-timing-function:linear;animation-fill-mode:both;')
# (the touch declarations: computed only on a touch screen, in a block of their own after this rule; on a desktop the
# registers keep their start values and the flags read elsewhere are 0)
_tw = []
tw = _tw.append
w('--TP:var(--now);--DB:0;' + LS_TIME)
md = lambda e: f'mod({e} + 100, 100)'
upd = lambda new, old: f'calc(var(--live) * ({new}) + (1 - var(--live)) * {old})'
# Space, the pointer, the popover and the wheel's slot as last seen (QS)
qs = 'round(var(--QS))'
sp0 = f'mod({qs}, 2)'
jt0, ws0 = f'mod(round(down, {qs} / 4, 1), 2)', f'round(down, {qs} / 8, 1)'
QNOW = 'var(--kbh) + 2 * var(--mph) + 4 * var(--jt) + 8 * (mod(round(var(--gw)), 3) + 1)'     # (kbh, mph: ui.css, held 0.12 and 0.3 s past a release)
w(f'--QS:calc({QNOW});--JB:0;--NQS:{upd(QNOW, qs)};')
# (The pads' registers are written every pass, not only on live ones: at 90-120 Hz some frames have no live pass,
# and readings sampled only on live passes could fall in step with the pose and never show a resting thumb's moves.)
_pl = PADP - 1
for P, pv in (('A', 'pa'), ('B', 'pb')):
    t_ = f'(var(--{pv}) * {4 * PADP - 2})'     # (the thumb's place in its track, which is a scroll container: ui.css)
    isx = f'sign(max(0, {2 * PADP} - {t_}))'
    rx, ry = f'clamp(0, {t_} / {_pl}, 1)', f'clamp(0, ({t_} - {3 * PADP - 1}) / {_pl}, 1)'
    w(f'--X{P}:0.5;--Y{P}:0.5;--U{P}:0;--I{P}:0;--hl{P}:0;--gn{P}:0;--gh{P}:0;' + ('--TH:0;--TZ:0;' if P == 'A' else ''))
    tw(f'--isx{P}:calc({isx});--rx{P}:calc({rx});--ry{P}:calc({ry});'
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
      f'--NI{P}:calc(var(--isx{P}));' + (f'--NTH:calc(sign(max(0, {TSTALE} - {md("var(--now) - var(--NUA)")})));' if P == 'A' else ''))
# the buttons: a press is a change of the value (a landing; the slider slides, so any landing moves it)
# (the registers start at -0.1, below any reading: a button counts changes once its register was written, so the
# first reading at load isn't a press; and only a change after BGAP s without one, a landing, so a finger resting on
# it and jittering presses once)
_arm = lambda v: f'sign(max(0, var(--{v}) + 0.05))'
w('--VJ:-0.1;--VF:-0.1;--VQ:-0.1;--UJ:0;--UF:0;--UQ:0;')
# A finger down that doesn't move: the follower (ui.css .fo) is a snap scroller whose snap area flips every frame, so it
# re-snaps after every layout, except while a scroll gesture is active (Chrome defers layout snaps then: css-physics's
# "finger down"); a vertical drag on a pad starts one (it scrolls nothing). Frozen for GTH s (gf): some finger is down,
# since FU, about when the gesture began. A pad whose finger joined it (its last change no earlier than FU - GSL) stays
# held while it lasts (gh), however still the finger: a phone sends no moves for a resting thumb. It's one bit for
# every finger: a thumb lifted while another stays down keeps its pad held until both lift.
w('--FV:0;--FU:0;--foc:0;--gf:0;--jch:0;--fch:0;--wch:0;')
tw(f'--foc:calc(sign(max(0, abs(var(--fo) - var(--FV)) - 0.01)));--NFV:calc(var(--fo));'
  f'--NFU:calc(var(--foc) * var(--now) + (1 - var(--foc)) * var(--FU));'
  # (against this pass's FU, not the last pass's: after a frame longer than GTH the follower has moved on, and the
  # last pass's FU made a slow frame look like a finger down: a lifted pad stayed held and the turn ran on)
  f'--gf:calc(var(--tm) * sign(max(0, {md("var(--now) - var(--NFU)")} - {GTH})));'
  + ''.join(f'--gh{P}:calc(var(--gf) * sign(max(0, 50 - {md(f"var(--U{P}) - var(--NFU) + {GSL}")})));' for P in 'AB'))
for nm, r, v, u, tmg in (('jch', 'pj', 'VJ', 'UJ', ''), ('fch', 'pf', 'VF', 'UF', ' * var(--tm)'), ('wch', 'pq', 'VQ', 'UQ', ' * var(--tm)')):
    chg = f'{_arm(v)} * sign(max(0, abs(var(--{r}) - var(--{v})) - {PEPS}))'
    tw(f'--{nm}:calc(var(--live){tmg} * {chg} * sign(max(0, {md(f"var(--now) - var(--{u})")} - {BGAP})));'
      f"--N{v}:{upd(f'var(--{r})', f'var(--{v})')};--N{u}:{upd(f'{chg} * var(--now) + (1 - {chg}) * var(--{u})', f'var(--{u})')};")

# jump (Space): a Space press (:active rising: an exact edge). It's kept JBUF s (JB = 1 + its time; 0 once older than
# 0.3 s), so one pressed just before landing still jumps. (Enter jumped until 2026-12-05, Space was the next gun.)
# On a touch screen only the jump button jumps (jch): a tap on the page outside the grid makes #app :active too.
w(f"--jfl:calc(max(var(--jch), (1 - var(--tm)) * var(--live) * (1 - {sp0}) * var(--kbh)));")
jage = md('var(--now) - var(--JB) + 1')
w(f"--NJB:{upd(f'var(--jfl) * (1 + var(--now)) + (1 - var(--jfl)) * sign(max(0, var(--JB) - 0.5)) * sign(max(0, 0.3 - {jage})) * var(--JB)', 'var(--JB)')};"
  f"--jb:calc(max(var(--jfl), sign(max(0, var(--JB) - 0.5)) * sign(max(0, {JBUF} - {jage}))));")
# the next gun: Enter, or a step of the gun wheel. Enter clicks the page's button, which toggles the popover (--jt): a
# flip since the last live pass is a click since, unless Space or the pointer is down or was within 0.12 or 0.3 s
# (their release clicks the button too; --kbh and --mph hold their press that long, ui.css). The wheel: its slot (round(gw), 0-2 in a period of three) against the one seen
# (ws0 = 1 + it; 0 until the first live pass, which is no step); a step down is the next gun, up the previous one.
# wsk: the gun + 1, on the live pass that sees it.
press = f'((1 - var(--tm)) * abs(var(--jt) - {jt0}) * (1 - var(--kbh)) * (1 - var(--mph)))'     # (a flip while Space or the pointer is down or just up: theirs)
GWD = f'(mod(round(var(--gw)) - {ws0} + 5, 3) - 1)'
gst = f'(sign({ws0}) * {GWD} + {press})'
w(f"--wsk:calc(var(--live) * sign(abs({gst})) * (mod(var(--WPr) + {gst} + 3, 3) + 1));")
# the arrow-key latches: the scroll since the last live pass, as events (see RUNMIN above)
for a, la in LATCH.items():
    K, S_, L_, R_ = (f'var(--{v}{a})' for v in 'KSLR')
    cur_, P_ = f"var(--{la['src']})", la['per']
    w(f'--K{a}:{cur_};--S{a}:0;--L{a}:0;--R{a}:0;')
    # (each subexpression is a registered property of its own, computed once: written out in place, the same text
    # was parsed again at every use, and #LT runs every pass)
    d = f'(mod({cur_} - {K} + {f(P_ / 2)}, {f(P_)}) - {f(P_ / 2)})'
    Sr = f'round({S_})'
    w(f"--ld{a}:calc(sign(max(0, {d} - {la['eps']})) - sign(max(0, -1 * {d} - {la['eps']})));")
    m = f'var(--ld{a})'
    w(f'--ln{a}:calc(abs({m}) * sign(abs({m} - {Sr})));')                    # a run starts (or turns round)
    nr = f'var(--ln{a})'
    age, run, since = md(f'var(--now) - {L_}'), md(f'{L_} - {R_}'), md(f'var(--now) - {R_}')
    w(f'--lr{a}:calc((1 - abs({m})) * abs({Sr}) * sign(max(0, {age} - {RELEASE})) * '
      f'max(sign(max(0, {run} - {RUNMIN})), sign(max(0, {since} - {BRIDGE}))));')
    rel = f'var(--lr{a})'
    w(f'--NK{a}:{upd(cur_, K)};--NS{a}:{upd(f"{nr} * {m} + (1 - {nr}) * (1 - {rel}) * {Sr}", Sr)};'
      f'--NL{a}:{upd(f"abs({m}) * var(--now) + (1 - abs({m})) * {L_}", L_)};--NR{a}:{upd(f"{nr} * var(--now) + (1 - {nr}) * {R_}", R_)};')
for a in LATCH:
    w(f"--lc{a}:calc(sign(max(0, {md('var(--L' + a + ') - var(--R' + a + ')')} - {RUNMIN})));")
conf = lambda a: f'var(--lc{a})'
rmp = lambda a: f"({conf(a)} + (1 - {conf(a)}) * min({LATCH[a]['cap']}, {LATCH[a]['r0']} + {md('var(--now) - var(--R' + a + ')')} / {LATCH[a]['ramp']}))"
w(f'--fW:calc(clamp(-1, -1 * round(var(--SW)) * {rmp("W")} - var(--tm) * max(var(--gnA), var(--ghA)) * {dz("(2 * var(--YA) - 1)")}, 1));'
  f'--fX:calc(clamp(-1, round(var(--SX)) * {rmp("X")} + var(--tm) * max(var(--gnA), var(--ghA)) * {dz("(2 * var(--XA) - 1)")}, 1));')
# the press seen (AP: the live passes it has been seen on, up to 3) and the turn. A press acts on its first live pass
# (AP 0); on a touch screen on its third (AP 2): a tap brings :hover and :active in the same frame, and the tapped
# cell's position (--sx/--sy, a view timeline) arrives a frame later, so the first pass would aim at the last tap.
# On touch the screen's zones don't turn (a tap's hover stays where it was): the look pad turns and tilts.
w(f'--NAP:calc(var(--live) * var(--att) * min(var(--APr) + 1, 3) + (1 - var(--live)) * var(--APr));'
  f'--NYT:calc((1 - var(--rst)) * mod(var(--YT) + var(--live) * ((1 - var(--tm)) * sign(var(--sx)) * clamp(0, (abs(var(--sx)) - {VIEW_W / 2 - ZX}) / {ZX - 10}, 1) * {f(SPIN * STEP)}'
  f' + var(--tm) * max(var(--gnB), var(--ghB)) * {dz("(2 * var(--XB) - 1)")} * {f(TSPIN * STEP)}) + 6.283185, 6.283185)'
  f' + var(--rst) * var(--iYT));'
  # the top and bottom zones tilt (not over the weapon bar: --nz); on touch the look pad
  f'--ptd:calc(var(--live) * ((1 - var(--tm)) * (1 - var(--nz)) * -1 * sign(var(--sy)) * clamp(0, (abs(var(--sy)) - {VIEW_H / 2 - ZY}) / {ZY - 10}, 1) * {f(PSPIN * STEP)}'
  f' - var(--tm) * max(var(--gnB), var(--ghB)) * {dz("(2 * var(--YB) - 1)")} * {f(TPITCHV * STEP)}));')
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
  '--ps:calc(var(--psa) + var(--psb));--rg:calc(sign(var(--WPr)))}')
w(lbl.group('#LT on a touch screen: the pads, the buttons and the follower'))
w('@media (pointer: coarse){#LT{animation-name:clk,' + ','.join([f'q{r}' for r in _lt] + [k for _, k, _, _ in TOUCH_IN]) + ';'
  f'animation-duration:100s{",auto" * (len(_lt) + len(TOUCH_IN))};animation-iteration-count:infinite{",1" * (len(_lt) + len(TOUCH_IN))};'
  'animation-timeline:auto,' + ','.join([f'--t{r}' for r in _lt] + [tl for _, _, tl, _ in TOUCH_IN]) + ';'
  'animation-range:' + ','.join(['normal'] * (1 + len(_lt)) + [rg for _, _, _, rg in TOUCH_IN]) + ';' + ''.join(_tw) + '}}')
blocks = OrderedDict()
for lev, gate, name, expr in g.decl:
    blocks.setdefault((lev, gate), []).append(f'--{name}:calc({_simplify(expr) if SIMPLIFY else expr})')
_ord_key = lambda kv: 1.2 if isinstance(kv[0][1], tuple) and kv[0][1][0] == 'GIr' else \
    {('pk', 1): 1.5, ('psa', 1): 1.6, ('psb', 1): 1.6, ('ps', 1): 1.7, ('rst', 1): 3}.get(kv[0][1], 0)
_ord = sorted(blocks.items(), key=_ord_key)
_rule1 = make_rule(g, decl_level)
_slg = re.compile(r'sl[a-h](\d+)$')


def _rule(lev, gate, ds):
    """(a platform slot's block on #L0 names its body's container, which #LW carries while the body is awake: an asleep
    body's blocks are rejected by the absent name, at a quarter of a style() test's cost)"""
    r = _rule1(lev, gate, ds)
    m = lev == 0 and isinstance(gate, tuple) and _slg.match(gate[0])
    if m and ZNAMES:     # (#LW names the slot's platform: sl_near)
        return re.sub(r'^@container style\(--sl([a-h])(\d+): (\d+)\)', r'@container y\2\1\3', r, 1)
    return r.replace('@container style(', f'@container b{m.group(1)} style(', 1) if m else r


_step = OrderedDict((lev, []) for lev in range(NLEV))
for (lev, gate), ds in _ord:
    if _ord_key(((lev, gate), ds)) == 0:
        _step[lev].append(_rule(lev, gate, ds))
w(lbl.section('Platform slots (#LW)', 'the platforms each awake body is near, for #L0\'s slot rules; its container names'))
if ZNAMES:       # (an asleep body's names: none (q); an awake one's from its rule below, later in the sheet)
    w('#LW{' + ''.join(f'--A{i}:q;' for i in range(N)) + f"--AN:q {' '.join(f'var(--A{i})' for i in range(N))};container-name:var(--AN)}}")
for i in range(N):
    w(f'@container style(--ac{i}: 1){{#LW{{{sl_near(i)}}}}}')
if SLOTS and not ZNAMES:
    w('#LW{' + ''.join(f'--A{i}:if(style(--ac{i}: 1): b{i}; else: );' for i in range(N)) +
      f"--AN:q {' '.join(f'var(--A{i})' for i in range(N))};container-name:var(--AN)}}")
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
w(','.join(f'#L{l}' for l in range(NLEV)) + '{container-name:var(--AN)}#L1{--sx:0;--sy:0}')


def scene_decls(sn):
    """every body's start state (bodies resting on the floor start asleep), the portals and the facing"""
    sc = SCENES[sn]

    d = [f'--i{fl}{i}:{f(val)}' for i in range(N) for fl, val in zip(FIELDS, canon(sc['bodies'][i]))]
    d += [f'--isc{i}:{SLEEP_K + 1 if i != PLAYER and on_floor(sc["bodies"][i], BODIES[i]) else 0}' for i in range(N)]
    d += [f'--iSH{i}:{f(shade_expr(*sc["bodies"][i][:3], num=True))}' for i in SHADED]
    for P, (s_, x_, y_, z_) in zip('AB', sc['portals']):
        d += [f'--iP{P}s:{s_}', f'--iP{P}x:{f(x_)}', f'--iP{P}y:{f(y_)}', f'--iP{P}z:{f(z_)}', f'--iP{P}n:0', f'--iP{P}g:0', f'--iP{P}d:{f(PDEEP)}']
    d.append(f"--iYT:{f(sc['yo'])};--iYP:0;--iPT:{f(math.radians(PITCH))};--iRL:0;--iOX:0;--iOY:0;--iOZ:0")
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
    _bp = body_pose(i, b, RIDX, '.')
    if i in SHADED:     # (+ the shade: --ls from SH<i>)
        _bp = re.sub(r'animation-name:([^;]*);animation-timeline:([^;]*);', lambda m: f'animation-name:{m.group(1)},v{RIDX[f"SH{i}"]};'
                     f'animation-timeline:{m.group(2)},--t{RIDX[f"SH{i}"]};', _bp, count=1)
    render_css.append(_bp)
    if b['k'] == 'box':
        _fc, faces = box_faces(i, b, '.')
        render_css.extend(_fc)
        inner = f'<div class="bd bx b{i}">{faces}</div>'
    else:
        render_css.append(f'.w{i},.d{i}{{--r:{f(b["r"])}}}')
        inner = f'<div class="bd sp b{i}"><i class="eq"></i><i class="eq eq2"></i></div>'
        # the disc faces the eye, so it follows the camera every frame: it has a wrapper of its own (position only),
        # so that the box wrappers and their faces never restyle when only the eye moved
        dri = [RIDX[f'{fl}{i}'] for fl in 'XYZ'] + [_gi] + ([RIDX[f'SH{i}']] if i in SHADED else [])
        render_css.append(f'.d{i}{{animation-name:{",".join(f"v{r}" for r in dri)};animation-timeline:{",".join(f"--t{r}" for r in dri)};'
                          f'--Rx:var(--ix{i});--Ry:var(--iy{i});--Rz:var(--iz{i});--c:{b["col"]};--sel:calc(1 - min(1, abs(var(--Rg) - {i + 1})))}}')
        disc_html.append((f'<div class="dw d{i}{" me" if i == PLAYER else ""}">', '<i class="disc"></i>'))
        render_css.append(f'.d{i}{{--gr:{f(b["R"])}}}')
    render_css.append(shadow_size(i, b, '.'))
    body_html.append((f'<div class="bw w{i}{" me" if i == PLAYER else ""}"><i class="sh s{i}"></i>', inner))
    render_css.append(f'.w{i}{{--gr:{f(b["R"])}}}')
_bx, _bxf, _lams = face_lighting(('#fff', 45))
render_css.append(lbl.group('Box face lighting: each face\'s colour from its world normal'))
# shade from the platforms: --ls on each body's wrappers, animated from its register SH<i> (computed in the engine,
# above), which the faces and the disc mix in
if SHADE:
    render_css.append("@property --ls{syntax:'<number>';inherits:false;initial-value:1}")
    # (the disc turns to the eye, so it restyles every frame while the eye moves: its colour is shaded on its wrapper
    # as a registered colour it pulls in place of --c)
    render_css.append("@property --cl{syntax:'<color>';inherits:false;initial-value:#000}")
    render_css += [f'@keyframes v{RIDX[f"SH{i}"]}{{from{{--ls:0}}to{{--ls:1}}}}' for i in SHADED]
    render_css.append('.bx{--ls:inherit}.dw{--cl:color-mix(in oklab,var(--c) calc(var(--ls) * 100%),#07080a)}.dw>.disc{--cl:inherit}')
    _bx = _bx.replace(' * 100%),#07080a)', ' * var(--ls) * 100%),#07080a)')
    assert _bx.count('var(--ls)') == 6
render_css += [_bx, _bxf]

# The window is a render surface (overflow: hidden around 3D content), and Chrome rasterizes a surface whose path to
# the screen has perspective at the device scale, whatever its size on the screen (cc EffectTree::
# UpdateSurfaceContentsScale: ComputeTransform2dScaleComponents falls back to the device scale under perspective). So
# the window is laid out K times its size and scaled back by 1/K: K follows the eye's distance to the portal and the
# view's scale on the page, rounded to a power of 2 (a step relayouts the window and re-rasters all in it), up to WMAX.
WSS, WMAX = float(os.environ.get('WSS', 0.6)), int(os.environ.get('WMAX', 4))
LOD, LOD_D = int(os.environ.get('LOD', 2)), 150     # the lighter copies (portal_html)
# Up close the visible part of a window is a small piece of it, magnified far beyond any K the whole window can afford.
# So the window is cut to the part of the portal's plane on the screen: each corner of the view (WCM larger, for the
# look's 80 ms easing) is cast onto the plane, and the window is the box around the four hits, inside the ellipse's
# box (the ellipse then clips by clip-path; uncut, by border-radius). If a corner's ray misses the plane, the window is
# whole. K is then the eye's need (WSS) within a pixel budget for the box: WMAX squared times the whole window's area
# at a 1280 px page (so the whole window still gets at most WMAX there), up to KMAX. The quality presets scale the
# budget by --qwa (ui.css "Quality presets": low 1/4, a WMAX of 2).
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
CAMV = [('X0', 'exr', 0), ('Y0', 'eyc', 0), ('Z0', 'ezr', 0), ('YT', 'yo', 0), ('YP', 'yp', 0), ('PT', 'cpt', 0), ('WP', 'cwp', 1), ('GI', 'cgi', 1),
        ('RL', 'crr', 0), ('OX', 'cox', 0), ('OY', 'coy', 0), ('OZ', 'coz', 0), ('UA', 'cua', 0), ('UB', 'cub', 0), ('TP', 'ctp', 0), ('FU', 'cfu', 0)] + \
       [(f'P{P}{c}', f'c{P}{c}', 1) for P in 'AB' for c in 'sxyzng'] + [('AL', 'cal', 0)]
render_css.append(lbl.section('Camera and portals', 'the eye, the portals and the weapon from the registers; first-person camera; the portals\' windows'))
for rn, prop, inh in CAMV:
    ri = RIDX[rn]
    render_css.append(f'@property --{prop}{{syntax:\'<number>\';inherits:{"true" if inh else "false"};initial-value:0}}')
    render_css.append(f'@keyframes c{ri}{{from{{--{prop}:{f(REGS[ri][2])}}}to{{--{prop}:{f(REGS[ri][3])}}}}}')
for prop in ('ex', 'ey', 'ez', 'vcr', 'vsr', 'vex', 'vey', 'vez', 'xt', 'xb', 'xn', 'vyt', 'K', 'wx0', 'wx1', 'wy0', 'wy1', 'Ww', 'Wh', 'whit',
             'vcy', 'vsy', 'vcp', 'vsp', 'wrx', 'wry', 'wrz') + tuple(f'q{c}{v}' for c in range(4) for v in 'xyztbh'):
    # (every value the eye's windows compute per frame: not inherited, or the whole copy in the window restyles each frame;
    # --wr* were left unregistered on 2026-12-07 and did that)
    render_css.append(f'@property --{prop}{{syntax:\'<number>\';inherits:false;initial-value:0}}')
render_css.append("@property --wpr{syntax:'<integer>';inherits:true;initial-value:0}")
render_css.append("@property --hgi{syntax:'<integer>';inherits:true;initial-value:0}")
render_css.append("@property --crop{syntax:'<integer>';inherits:false;initial-value:0}")
render_css.append("@property --wof{syntax:'<integer>';inherits:false;initial-value:0}")
render_css.append("@property --ebh{syntax:'<integer>';inherits:false;initial-value:0}")
render_css.append('@container style(--ebh: 1){.cam>.pt>.win,.cam>.pt>.rim,.cam>.pt>.fill{visibility:hidden}}')
render_css.append("@property --nA{syntax:'<integer>';inherits:true;initial-value:0}@property --nB{syntax:'<integer>';inherits:true;initial-value:0}"
                  "@property --np{syntax:'<integer>';inherits:true;initial-value:0}")
# touch debug (ui.css shows it on touch screens): each pad's held level, its push's gain from the time of its last
# change (UA, UB) against the clock (TP), as a bar: what the engine thinks of the finger on it
_gain = lambda u, P: (f'max(clamp(0, ({FADE[P][1]} - mod(var(--ctp) - var(--{u}) + 100, 100)) / {f(FADE[P][1] - FADE[P][0])}, 1), '
                      f'var(--tm) * sign(max(0, mod(var(--ctp) - var(--cfu) + 100, 100) - {GTH})) * sign(max(0, 50 - mod(var(--{u}) - var(--cfu) + {GSL} + 100, 100))))')
render_css.append(f'.hud,.dbg,.dbg>i{{--cua:inherit;--cub:inherit;--ctp:inherit;--cfu:inherit}}'
                  f'.dA{{--g:calc({_gain("cua", "A")})}}.dB{{--g:calc({_gain("cub", "B")})}}')
_cr = [RIDX[rn] for rn, _, _ in CAMV]
# (the touch debug bar's registers, UA UB TP FU, only on a touch screen: the clock's read-back would restyle .view and
# the HUD every frame)
_crd = [RIDX[rn] for rn, _, _ in CAMV if rn not in ('UA', 'UB', 'TP', 'FU')]
render_css.append(f'.view{{animation-name:{",".join(f"c{r}" for r in _crd)};animation-timeline:{",".join(f"--t{r}" for r in _crd)};'
                  'animation-duration:auto;animation-timing-function:linear;animation-fill-mode:both;--wk:0;--yaw:0;--gw:0;'
                  + ''.join(f'--{prop}:var(--i{rn}, 0);' for rn, prop, _ in CAMV if rn in GLOB) +
                  f'--exr:var(--ix{PLAYER});--eyc:var(--iy{PLAYER});--ezr:var(--iz{PLAYER});'
                  '--wpr:calc(round(var(--cwp)));--hgi:calc(round(var(--cgi)));--nA:calc(round(var(--cAn)));--nB:calc(round(var(--cBn)));'
                  + portal_decls('c') + '}')
render_css.append(f'@media (pointer: coarse){{.view{{animation-name:{",".join(f"c{r}" for r in _cr)};animation-timeline:{",".join(f"--t{r}" for r in _cr)}}}}}')
EYEI = '--ex:inherit;--ey:inherit;--ez:inherit;'
VEI = '--vex:inherit;--vey:inherit;--vez:inherit;'
_EOI = '--exr:inherit;--eyc:inherit;--ezr:inherit;--cox:inherit;--coy:inherit;--coz:inherit;--yo:inherit;--yp:inherit;--cpt:inherit;--crr:inherit;'
render_css.append(f'.look{{{_EOI}'
                  f'transform:translateZ({f(PERSP)}px) rotateZ(calc(var(--crr) * 1rad)) rotateX(calc(var(--cpt) * 1rad)) translateZ({f(-PERSP)}px)}}')
render_css.append(f'.cam{{{_EOI}--ex:calc(var(--exr) + var(--cox));--ez:calc(var(--ezr) + var(--coz));'
                  f'--ey:max(calc(var(--eyc) - {f(EYE)} + var(--coy)), {f(-CEIL + EYEC)});'
                  '--vyt:calc(var(--yo) + var(--yp));--vex:var(--ex);--vey:var(--ey);--vez:var(--ez);'
                  f'transform:translateZ({f(PERSP)}px) rotateY(calc(var(--vyt) * 1rad)) '
                  'translate3d(calc(var(--ex) * -1px),calc(var(--ey) * -1px),calc(var(--ez) * -1px))}')
render_css.append(f'.cam>.pt,.cam>.pt>.win{{{EYEI}--vyt:inherit;--cpt:inherit;--crr:inherit}}.vc{{--xt:inherit;--xb:inherit;--xn:inherit;--K:inherit;--wx0:inherit;--wy0:inherit}}'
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
    # the eye behind the portal's plane (a safety: out of a ceiling portal the eye is kept below the ceiling, EYEC):
    # nothing to see through it from there, so the window, rim and fill aren't drawn. Only well behind it, and by
    # visibility: hidden at 0.6 in front (display: none), the window vanished for the frame or two before a teleport
    # (a flash of the wall behind it), and coming back restarted the opening animations
    render_css.append(f'.cam>.p{P}{{--ebh:calc(sign(max(0, -0.5 - ({dots["n"]}))))}}')
    # the window: the part of the portal's plane on the screen (WCM), supersampled by K within a pixel budget (WSS)
    U = f'(100cqw / {VIEW_W}px)'
    yaw, pitch = '(var(--vyt))', '(var(--cpt))'      # (the camera's: the view's yaw, the zones' pitch)
    wd = [f'--xt:calc({dots["t"]});--xb:calc({dots["b"]});--xn:calc({dots["n"]})']
    wc = [f'--vcy:cos(calc({yaw} * 1rad));--vsy:sin(calc({yaw} * 1rad));--vcp:cos(calc({pitch} * 1rad));--vsp:sin(calc({pitch} * 1rad));'
          '--vcr:cos(calc(var(--crr) * 1rad));--vsr:sin(calc(var(--crr) * 1rad))']
    for c, (X, Y) in enumerate([(-1, -1), (1, -1), (-1, 1), (1, 1)]):
        X, Y = f(X * VIEW_W / 2 * WCM), f(Y * VIEW_H / 2 * WCM)
        X, Y = f'({X} * var(--vcr) + {Y} * var(--vsr))', f'({Y} * var(--vcr) - {X} * var(--vsr))'     # (unrolled)
        # the corner's ray in the world: the camera's rotation undone (pitch, then yaw) on (X, Y, -PERSP)
        z1 = f'({Y} * -1 * var(--vsp) - {f(PERSP)} * var(--vcp))'
        wc.append(f'--q{c}y:calc({Y} * var(--vcp) - {f(PERSP)} * var(--vsp));'
                  f'--q{c}x:calc({X} * var(--vcy) - {z1} * var(--vsy));--q{c}z:calc({X} * var(--vsy) + {z1} * var(--vcy))')
        dn = ' + '.join(f'var(--q{c}{a}) * {nP[k]}' for k, a in enumerate('xyz'))
        dv = lambda v: ' + '.join(f'var(--q{c}{a}) * {T(P, v)[k]}' for k, a in enumerate('xyz'))
        wc.append(f'--q{c}h:calc(sign(max(0, -1 * ({dn}) - 1)));'
                  f'--q{c}t:calc(var(--xt) + var(--xn) * ({dv("t")}) / max(1, -1 * ({dn})));'
                  f'--q{c}b:calc(var(--xb) + var(--xn) * ({dv("b")}) / max(1, -1 * ({dn})))')
    qs = lambda v: ', '.join(f'var(--q{c}{v})' for c in range(4))
    wc.append(f'--whit:min({qs("h")});'
              f'--wx0:calc(var(--whit) * round(down, clamp({f(-PW)}, min({qs("t")}) - 2, {f(PW)}), 1) + (1 - var(--whit)) * {f(-PW)});'
              f'--wx1:calc(var(--whit) * round(up, clamp({f(-PW)}, max({qs("t")}) + 2, {f(PW)}), 1) + (1 - var(--whit)) * {f(PW)});'
              f'--wy0:calc(var(--whit) * round(down, clamp({f(-PH)}, min({qs("b")}) - 2, {f(PH)}), 1) + (1 - var(--whit)) * {f(-PH)});'
              f'--wy1:calc(var(--whit) * round(up, clamp({f(-PH)}, max({qs("b")}) + 2, {f(PH)}), 1) + (1 - var(--whit)) * {f(PH)});'
              '--Ww:max(0, var(--wx1) - var(--wx0));--Wh:max(0, var(--wy1) - var(--wy0));'
              f'--crop:calc(sign(max(0, var(--wx0) + var(--wy0) - var(--wx1) - var(--wy1) + {f(2 * PW + 2 * PH - 0.5)})));'
              f'--K:clamp(1, pow(2, round(log(min({f(PERSP * WSS)} * {U} / max(1, hypot(var(--xn), max(0, abs(var(--xt)) - {f(PW)}), max(0, abs(var(--xb)) - {f(PH)}))), '
              f'sqrt({f(WAREA)} * var(--qwa, 1) * {U} * {U} / max(1, var(--Ww) * var(--Wh)))), 2))), {KMAX})')
    wd.append('left:calc(var(--wx0) * var(--K) * 1px);top:calc(var(--wy0) * var(--K) * 1px);'
              'width:calc(var(--Ww) * var(--K) * 1px);height:calc(var(--Wh) * var(--K) * 1px);'
              'transform-origin:calc(var(--wx0) * var(--K) * -1px) calc(var(--wy0) * var(--K) * -1px);transform:scale(calc(1 / var(--K)));'
              'perspective:calc(max(1, var(--xn) - 0.6) * var(--K) * 1px);'
              'perspective-origin:calc((var(--xt) - var(--wx0)) * var(--K) * 1px) calc((var(--xb) - var(--wy0)) * var(--K) * 1px);'
              'border-radius:if(style(--crop: 1): 0; else: 50%);'
              f'clip-path:if(style(--crop: 1): ellipse(calc({f(PW)} * var(--K) * 1px) calc({f(PH)} * var(--K) * 1px) at '
              'calc(var(--wx0) * var(--K) * -1px) calc(var(--wy0) * var(--K) * -1px)); else: none)')
    # Off screen (--wof): the window's box on the screen is empty (every corner's ray hits the plane and the box is
    # outside the ellipse's), or the eye is behind the plane, or the portal's centre is more than a portal behind the
    # camera (the corners' rays may then miss the plane: no box). Then the window's contents aren't styled at all
    # (content-visibility: hidden skips its copy of the room and the windows within it, keeping their state): the
    # copies were over a third of a walking pass, restyled every frame whether the portal was in view or not
    # (rooms, high: 68 units walked a second, 200 with no windows at all).
    fw = ('(var(--vcp) * var(--vsy))', '(-1 * var(--vsp))', '(-1 * var(--vcp) * var(--vcy))')     # (the view's direction)
    fd = lambda v: ' + '.join(f'{T(P, v)[k]} * {fw[k]}' for k in range(3))
    zc = f"(-1 * (var(--xt) * ({fd('t')}) + var(--xb) * ({fd('b')}) + var(--xn) * ({fd('n')})))"
    # (and outside the view's frustum, WCM wide: by more than the portal's radius from one of the four planes through
    # the eye and two neighbouring corners' rays, their inward normals cross(q0, q2) left, cross(q3, q1) right,
    # cross(q1, q0) top, cross(q2, q3) bottom; the portal's centre from the eye is -(xt t + xb b + xn n))
    rel = [f"(-1 * (var(--xt) * {T(P, 't')[k]} + var(--xb) * {T(P, 'b')[k]} + var(--xn) * {T(P, 'n')[k]}))" for k in range(3)]
    wc.append(';'.join(f'--wr{"xyz"[k]}:calc({rel[k]})' for k in range(3)))
    qv = lambda c: [f'var(--q{c}{a})' for a in 'xyz']
    cr = lambda u, v: [f'({u[1]} * {v[2]} - {u[2]} * {v[1]})', f'({u[2]} * {v[0]} - {u[0]} * {v[2]})', f'({u[0]} * {v[1]} - {u[1]} * {v[0]})']
    outs = []
    for a_, b_ in ((0, 2), (3, 1), (1, 0), (2, 3)):
        n_ = cr(qv(a_), qv(b_))
        outs.append(f"sign(max(0, -1 * ({' + '.join(f'var(--wr{c}) * {n_[k]}' for k, c in enumerate('xyz'))}) - {f(PH + 4)} * hypot({', '.join(n_)})))")
    wc.append(f"--wof:calc(min(1, sign(max(0, -0.5 - var(--xn))) + sign(max(0, -100 - {zc})) + var(--whit) * (1 - sign(var(--Ww) * var(--Wh))) + {' + '.join(outs)}));"
              'content-visibility:if(style(--wof: 1): hidden; else: visible)')
    render_css.append(f'.p{P}>.win{{{";".join(wd)}}}.cam>.p{P}>.win{{{";".join(wc)}}}')
    tQ, bQ, nQ = T(Q, 't'), T(Q, 'b'), T(Q, 'n')
    dotc = lambda v: ' + '.join(f'{v[k]} * {cQ[k]}' for k in range(3))
    mv = []
    for k in range(3):
        mv += [f'calc(-1 * {tQ[k]})', bQ[k], f'calc(-1 * {nQ[k]})', '0']
    mv += [f'calc({dotc(tQ)} - var(--wx0))', f'calc(-1 * ({dotc(bQ)}) - var(--wy0))', f'calc({dotc(nQ)})', '1']
    # the eye seen from inside the copy (for the spheres' discs): Q's centre - xt tQ + xb bQ - xn nQ
    ve = [f'calc({cQ[k]} - var(--xt) * {tQ[k]} + var(--xb) * {bQ[k]} - var(--xn) * {nQ[k]})' for k in range(3)]
    render_css.append(f'.p{P}>.win>.lo>.discs{{' + ''.join(f'--ve{a}:calc({cQ[k]} - {LOD_D} * {nQ[k]});' for k, a in enumerate('xyz')) + '}')
    render_css.append(f'.p{P}>.win>.vc{{transform:scale3d(var(--K), var(--K), var(--K)) matrix3d({",".join(mv)});--vex:{ve[0]};--vey:{ve[1]};--vez:{ve[2]}}}')
    # in this window: the wall of the portal it looks out of is the window itself, and that portal too
    render_css.append(f'.p{P} .vc .p{Q}{{display:none}}')
    for k in range(1, 7):
        render_css.append(f'@container style(--s{Q}: {k}) and style(--g{Q}: 0){{.p{P} .vc .k{k}{{display:none}}}}')
    # ... and on a block: that face, and every face wholly behind its plane (BEHIND): the window's copy is placed so
    # that Q's plane lies on P's, so what's behind Q (the block itself, the floor under a top, the next room behind a
    # wall) would come out in front of P's window and cover it (the room's surfaces have nothing behind them)
    for k in PBLK:
        for sd, s_ in ([('t', 1)] if k in PTOPS else []) + [(sd, PSURF[sd]) for sd in PSIDE_OF.get(k, ())]:
            # (as flags on the copy's .room, --bh<face>, each face hiding itself on its own: a rule on the faces with
            # :is(<those faces>) was tried, list and all, on every face restyled, every pass)
            fl = [f'.pq{k}{sd}'] + BEHIND[(k, sd)]
            render_css.append(f'@container style(--g{Q}: {k + 1}) and style(--s{Q}: {s_}){{.p{P} .vc>.room{{' +
                              ''.join(f'--bh{x[1:]}:1;' for x in fl) + '}}')
    render_css.append(f'@container style(--s{P}: 0){{.p{P}{{display:none}}}}')
render_css.append('@container style(--pp: 0){.pt>.win{display:none}.pt>.fill{display:block}}')
# a window within a window: its eye is the copy's (the eye mapped through the outer portal: --vex...), and it is drawn
# whole at K 1 (the crop and the supersampling follow the real camera's rays, which a copy doesn't have)
# (the eye's windows alone compute the cast: in a copy it's the whole window, a constant)
render_css.append('.vc>.pt{--vex:inherit;--vey:inherit;--vez:inherit;--ex:var(--vex);--ey:var(--vey);--ez:var(--vez)}'
                  f'.vc>.pt>.win{{--ex:inherit;--ey:inherit;--ez:inherit;--K:1;--wx0:{f(-PW)};--wx1:{f(PW)};--wy0:{f(-PH)};--wy1:{f(PH)};'
                  f'--Ww:{f(2 * PW)};--Wh:{f(2 * PH)}}}')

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
    faces = []
    if (k, 't') in DRAWN:
        faces.append(('t', 'tp', 2 * hx, 2 * hz, f'translate3d({f(x)}px,{f(-top)}px,{f(z)}px) rotateX(90deg)'))
    if (k, 'u') in DRAWN:
        faces.append(('u', 'bt', 2 * hx, 2 * hz, f'translate3d({f(x)}px,{f(-bot)}px,{f(z)}px) rotateX(-90deg)'))
    for sd, rot, dx, dz, wd in (('l', 'rotateY(-90deg)', -hx, 0, 2 * hz), ('r', 'rotateY(90deg)', hx, 0, 2 * hz),
                                ('b', 'rotateY(180deg)', 0, -hz, 2 * hx), ('f', '', 0, hz, 2 * hx)):
        if f'G{k}{sd}' in PLANES:
            faces.append((sd, 'sd', wd, hh, f'translate3d({f(x + dx)}px,{f(my)}px,{f(z + dz)}px) {rot}'.strip()))
    for fc, kind, wd, ht, tr in faces:
        render_css.append(f'.pq{k}{fc}{{width:{f(wd)}px;height:{f(ht)}px;margin:{f(-ht / 2)}px 0 0 {f(-wd / 2)}px;transform:{tr}}}')
        po = (fc == 't' and k in PTOPS) or fc in PSIDE_OF.get(k, ())     # (takes portals: ui.css draws it as the walls)
        _plh.append(f'<i class="pq {kind}{" po" if po else ""} pq{k}{fc}"></i>')
# the portals' light on the surface each is on: two radial gradients (A's, B's) in a ::before over the face (above its
# lightmap), placed from the portal's centre (c{P}x…, inherited: they change only on a shot) in the face's own box
# coordinates, as strong as the portal is on this face (its surface code, and on a platform's top its platform). Static
# paint: the face repaints when a portal moves, never per frame. Surfaces as phs codes: 1 floor, 2 ceiling, 3/4 the x
# walls (-/+), 5/6 the z walls (-/+); a portal is PW wide along the face and PH along its other axis
render_css.append(lbl.group("Portal light: each portal's glow on the face it is on"))
SPILL = 0.42      # the glow's strength at the portal's edge
def _spill(sel, surf, g_, px, py, rx, ry):
    """sel's ::before: the glow of each portal on surface surf (platform g_, 0 the room) at box coordinates (px, py)
    (expressions in a portal's centre, P -> its c{P}x/y/z vars), with radii rx, ry"""
    dec = []
    for P in 'AB':
        on = f"max(0, 1 - abs(var(--c{P}s) - {surf})) * max(0, 1 - abs(var(--c{P}g) - {g_}))"
        dec.append(f"--sp{P}:calc({on} * {f(SPILL * 100)}%);--sx{P}:calc(({px(P)}) * 1px);--sy{P}:calc(({py(P)}) * 1px)")
    render_css.append(f"{sel}{{{';'.join(dec)};--srx:{f(rx)}px;--sry:{f(ry)}px}}")
cv = lambda c: (lambda P: f'var(--c{P}{c})')
_spill('.k1', 1, 0, lambda P: f'{cv("x")(P)} + {WX}', lambda P: f'{cv("z")(P)} + {WZ}', 2.6 * PW, 2.1 * PH)
_spill('.k2', 2, 0, lambda P: f'{cv("x")(P)} + {WX}', lambda P: f'{WZ} - {cv("z")(P)}', 2.6 * PW, 2.1 * PH)
_spill('.k3', 3, 0, lambda P: f'{WZ} - {cv("z")(P)}', lambda P: f'{cv("y")(P)} + {CEIL}', 2.6 * PW, 2.1 * PH)
_spill('.k4', 4, 0, lambda P: f'{cv("z")(P)} + {WZ}', lambda P: f'{cv("y")(P)} + {CEIL}', 2.6 * PW, 2.1 * PH)
_spill('.k5', 5, 0, lambda P: f'{cv("x")(P)} + {WX}', lambda P: f'{cv("y")(P)} + {CEIL}', 2.6 * PW, 2.1 * PH)
_spill('.k6', 6, 0, lambda P: f'{WX} - {cv("x")(P)}', lambda P: f'{cv("y")(P)} + {CEIL}', 2.6 * PW, 2.1 * PH)
for k in PTOPS:      # (a top is placed like the floor: rotateX(90deg) about its centre; only tops a portal fits on)
    pt = PLATS[k]
    _spill(f'.pq{k}t', 1, k + 1, lambda P, pt=pt: f'{cv("x")(P)} - {f(pt["x"] - pt["hx"])}',
           lambda P, pt=pt: f'{cv("z")(P)} - {f(pt["z"] - pt["hz"])}', 2.6 * PW, 2.1 * PH)
# a side that takes portals (PSIDE_OF): placed as the room's wall facing the same way (box x along the face as the
# wall's, box y down from the block's top)
for k, sds in PSIDE_OF.items():
    pt = PLATS[k]
    x0, x1, z0, z1 = pt['x'] - pt['hx'], pt['x'] + pt['hx'], pt['z'] - pt['hz'], pt['z'] + pt['hz']
    bx = {'l': lambda P, z0=z0: f'{cv("z")(P)} - {f(z0)}', 'r': lambda P, z1=z1: f'{f(z1)} - {cv("z")(P)}',
          'b': lambda P, x1=x1: f'{f(x1)} - {cv("x")(P)}', 'f': lambda P, x0=x0: f'{cv("x")(P)} - {f(x0)}'}
    for sd in sds:
        _spill(f'.pq{k}{sd}', PSURF[sd], k + 1, bx[sd], lambda P, pt=pt: f'{cv("y")(P)} + {f(pt["top"])}', 2.6 * PW, 2.1 * PH)
render_css.append('.wl::before,.pq.tp::before,.pq.sd.po::before{content:"";position:absolute;inset:0;pointer-events:none;background:'
                  'radial-gradient(var(--srx) var(--sry) at var(--sxA) var(--syA),color-mix(in srgb,var(--ta) var(--spA),transparent) 38%,transparent),'
                  'radial-gradient(var(--srx) var(--sry) at var(--sxB) var(--syB),color-mix(in srgb,var(--tb) var(--spB),transparent) 38%,transparent)}')
# Face culling (a level with more than ZMIN blocks; cull.py): the floor is cut into cells, and each cell's set of the
# block faces that can be seen from anywhere in it (any eye height; grown by a portal's size) is computed at build. The
# eye's cell (--ecel, on .cam from the eye; inherited, so it restyles the scene only when it changes) hides the rest in
# the eye's view (visibility: hidden: the face's layer isn't drawn, and showing it again is cheap); a window's copy is
# the view out of its far portal Q, so it hides what the cell just in front of Q can't see (--qcQ). (Rooms' 168 faces:
# 35-105 seen from a cell, median 68: the compositor drew every face of every room in every copy, every frame.)
CULL = ZNAMES and not XGEOM and os.environ.get('CULL', '1') == '1'
if CULL:
    import cull as _cull
    CC_, CNX, CNZ, CSETS = _cull.visible(PLATS, WX, WZ, CEIL, DRAWN, _cull.cache_for(LEVEL))
    render_css.append(lbl.group('Face culling: each cell hides the block faces it can\'t see'))
    # (--ecel changes as the eye walks: not inherited, handed to .room alone, so a change restyles the eye's faces and
    # nothing else; the portals' cells change only with a shot)
    render_css.append("@property --ecel{syntax:'<integer>';inherits:false;initial-value:-1}")
    for _n in ('qcA', 'qcB'):
        render_css.append(f"@property --{_n}{{syntax:'<integer>';inherits:true;initial-value:-1}}")
    cellof = lambda x, z: (f'calc(clamp(0, round(down, ({x} + {f(WX)}) / {f(CC_)}, 1), {CNX - 1}) + '
                           f'{CNX} * clamp(0, round(down, ({z} + {f(WZ)}) / {f(CC_)}, 1), {CNZ - 1}))')
    render_css.append('.cam{--ecel:' + cellof('var(--ex)', 'var(--ez)') + ';' +
                      ''.join(f"--qc{P}:" + cellof(f'(var(--c{P}x) + 20 * var(--{P}nx))', f'(var(--c{P}z) + 20 * var(--{P}nz))') + ';' for P in 'AB') + '}'
                      '.cam>.room{--ecel:inherit}')
    # The cell's rule is on .room (a few elements, one rule tried each per cell): it sets --cu<k><face> 1 for each face
    # the cell hides, and each face hides itself on its own flag (one rule per face, filed under its own class: one if()
    # per restyle). (Until 2026-12-07 a rule per cell on the faces, .pq:is(<the cell's hidden faces>): the faces restyle
    # every pass, and each restyle scanned all those lists: 92 of 123 ms of selector matching in a second of walking.)
    _all = set(DRAWN)
    for cel in range(CNX * CNZ):
        hid = sorted(_all - set(CSETS.get(cel, ())))
        if not hid:
            continue
        decl = ''.join(f'--cu{k}{fc}:1;' for k, fc in hid)
        render_css.append(f'@container style(--ecel: {cel}){{.cam>.room{{{decl}}}}}')
        for P, Q in (('A', 'B'), ('B', 'A')):
            render_css.append(f'@container style(--qc{Q}: {cel}){{.p{P} .vc>.room{{{decl}}}}}')
    render_css.append(''.join(f'.pq{k}{fc}{{visibility:if(style(--cu{k}{fc}: 1): hidden; else: visible)}}' for k, fc in DRAWN))
# (the faces behind a far portal on a block hide themselves on their flags, set above on the window's copy)
render_css.append(''.join(f'.pq{k}{fc}{{display:if(style(--bhpq{k}{fc}: 1): none; else: block)}}' for k, fc in DRAWN) +
                  ''.join(f'.k{k}{{display:if(style(--bhk{k}: 1): none; else: block)}}' for k in range(1, 7)))
ROOM_HTML = ('<div class="room">' + ''.join(f'<i class="wl k{k}"></i>' for k in range(1, 7)) + ''.join(_plh) + '</div>')


# A body partway through a portal: the part behind P's plane is hidden behind P's window, and the part that comes out
# of Q is drawn by a ghost. Each body's wrapper (and a sphere's disc wrapper) holds a ghost per portal P it might
# straddle (.gh.gP: its centre within its bounding radius of P's plane and of P's ellipse, both portals placed;
# display:none otherwise, so only that flag costs anything), and in it .gm maps the body by the teleport map P -> Q
# (relative to the wrapper, which sits at the body's centre), with the body's faces again. The ghost's part that maps
# behind Q's wall is hidden by the wall and Q's window (which shows that part from the other side); what sticks out of
# Q is the part behind P. The eye's view has both ghosts; the copy in P's window (the view out of Q) has P's.
def bodies_html(ghosts):
    gh = lambda inner: ('<div class="gg">' + ''.join(f'<div class="gh g{P}"><div class="gm">{inner}</div></div>' for P in ghosts) + '</div>'
                        if ghosts else '')
    # (a sphere's ghost is its disc's: its rings' planes split the far portal's rim in the 3D sort, and pieces of the
    # rim then sort behind the wall)
    return ('<div class="bodies">' + ''.join(f'{o}{inner}{gh(inner) if "bd sp" not in inner else ""}</div>' for o, inner in body_html) +
            '</div><div class="discs">' + ''.join(f'{o}{inner}{gh(inner)}</div>' for o, inner in disc_html) + '</div>')


render_css.append(lbl.group('Ghosts: a body partway through a portal, drawn coming out of the other'))
# The flags (--gsA, --gsB: the body is near A, B) are on the wrapper, which restyles only when the body moves; a ghost
# takes its flag by inheritance and is display:none without it, so a hidden ghost costs one small restyle when the body
# moves (a sphere's: each frame the eye moves, since it passes the eye on) and its contents nothing.
_PI = '--Rx:inherit;--Ry:inherit;--Rz:inherit;--Ri:inherit;--Rj:inherit;--Rk:inherit;--Rg:inherit;--sel:inherit;--ls:inherit;--cl:inherit'
for _n in ('gsA', 'gsB', 'bk'):
    render_css.append(f"@property --{_n}{{syntax:'<integer>';inherits:false;initial-value:0}}")
for _n in ('gex', 'gey', 'gez'):
    render_css.append(f"@property --{_n}{{syntax:'<number>';inherits:false;initial-value:0}}")
# (between the wrapper and its ghosts, .gg passes the pose (and a disc's eye) on only while a flag is on: otherwise its
# values never change, and Blink recalculates the ghosts only when their parent's values changed; a wrapper's children
# are all recalculated whenever its own values change, since the body's .bd or the disc inherits explicitly)
render_css.append(f'.bw>.gg,.dw>.gg{{position:absolute;left:0;top:0;display:block;transform-style:preserve-3d}}'
                  f'@container style(--gsA: 1){{.bw>.gg,.dw>.gg{{{_PI};--gsA:inherit;--gsB:inherit}}.dw>.gg{{{VEI}}}}}'
                  f'@container style(--gsB: 1){{.bw>.gg,.dw>.gg{{{_PI};--gsA:inherit;--gsB:inherit}}.dw>.gg{{{VEI}}}}}')
render_css.append(f'.gg>.gh{{position:absolute;left:0;top:0;transform-style:preserve-3d;{_PI}}}'
                  f'.gh>.gm{{position:absolute;left:0;top:0;width:0;height:0;display:block;transform-style:preserve-3d;{_PI}}}'
                  '.gm>.bd{position:absolute;left:0;top:0;display:block;transform-style:preserve-3d}')   # (rigid3d.css: .bw > *)
# (the flags only in the eye's view and the full copies: the lighter ones (.lo) have no ghosts)
GSEL = ','.join(f'{c}>.{g}>.{w}' for c in ('.cam', '.vc:not(.lo)') for g, w in (('bodies', 'bw'), ('discs', 'dw')))
for P, Q in (('A', 'B'), ('B', 'A')):
    T = lambda X, v: [f'var(--{X}{v}{c})' for c in 'xyz']
    cP, cQ = [f'var(--c{P}{c})' for c in 'xyz'], [f'var(--c{Q}{c})' for c in 'xyz']
    tP, bP, nP, tQ, bQ, nQ = T(P, 't'), T(P, 'b'), T(P, 'n'), T(Q, 't'), T(Q, 'b'), T(Q, 'n')
    R = ['var(--Rx)', 'var(--Ry)', 'var(--Rz)']
    rel = [f'({R[k]} - {cP[k]})' for k in range(3)]
    d = {v: ' + '.join(f'{rel[k]} * {X[k]}' for k in range(3)) for v, X in (('t', tP), ('b', bP), ('n', nP))}
    # straddling P: the centre inside P's ellipse and within the bounding radius of its plane, both portals placed.
    # (It was a looser test, the centre within PH + the radius of P's centre, on the grounds that a body near P but not
    # straddling it maps wholly behind Q's wall: but with the portals side by side (a shot pushed aside by the other) a
    # body straddling Q was near P too, and its part through Q's hole, behind P's plane as well, was drawn coming out
    # beside Q, a third copy sunk in bare floor. The portals never overlap, so a centre is inside one ellipse at most.)
    render_css.append(f'{GSEL}{{--gs{P}:calc(sign(var(--cAs) * var(--cBs)) * sign(max(0, 1 - pow(({d["t"]}) / {f(PW)}, 2) - pow(({d["b"]}) / {f(PH)}, 2))) * '
                      f'sign(max(0, var(--gr) - abs({d["n"]}))))}}')
    render_css.append(f'.gg>.g{P}{{--gs{P}:inherit;display:if(style(--gs{P}: 1): block; else: none)}}')
    # In P's window (the view out of Q), a body whose centre is behind Q's plane by more than its radius isn't drawn,
    # while Q is on a block (the next room's bodies, behind a wall; those under a top): it would come out in front of P
    # (as the faces behind Q, BEHIND). On the room's surfaces nothing is behind: --bk stays 0.
    dQ = ' + '.join(f'({R[k]} - {cQ[k]}) * {nQ[k]}' for k in range(3))
    render_css.append(f'.p{P}>.win>.vc>.bodies>.bw,.p{P}>.win>.vc>.discs>.dw{{--bk:calc(sign(var(--g{Q})) * sign(max(0, -1 * ({dQ}) - var(--gr))));'
                      f'display:if(style(--bk: 1): none; else: block)}}')
    # the map's linear part L = -tQ tP' + bQ bP' - nQ nP' (column-major for matrix3d), and the shift that takes the
    # wrapper's origin (the body's centre R) to its image: cQ + L (R - cP) - R
    L = lambda r, c: f'(-1 * {tQ[r]} * {tP[c]} + {bQ[r]} * {bP[c]} - {nQ[r]} * {nP[c]})'
    m = []
    for c in range(3):
        m += [f'calc{L(r, c)}' for r in range(3)] + ['0']
    m += [f'calc({cQ[r]} - ({d["t"]}) * {tQ[r]} + ({d["b"]}) * {bQ[r]} - ({d["n"]}) * {nQ[r]} - {R[r]})' for r in range(3)] + ['1']
    render_css.append(f'.g{P}>.gm{{transform:matrix3d({",".join(m)})}}')
    # a sphere's disc turns to the eye: in the ghost, to the eye carried back through Q to P (on .gm, styled only while
    # the ghost shows; the disc takes it as its eye)
    ve = ['var(--vex)', 'var(--vey)', 'var(--vez)']
    erel = [f'({ve[k]} - {cQ[k]})' for k in range(3)]
    e = {v: ' + '.join(f'{erel[k]} * {X[k]}' for k in range(3)) for v, X in (('t', tQ), ('b', bQ), ('n', nQ))}
    render_css.append(f'.dw>.gg>.g{P}{{{VEI}}}.dw>.gg>.g{P}>.gm{{{VEI}' + ';'.join(
        f'--ge{a}:calc({cP[k]} - ({e["t"]}) * {tP[k]} + ({e["b"]}) * {bP[k]} - ({e["n"]}) * {nP[k]})' for k, a in enumerate('xyz')) + '}')
# A ghost's faces are lit by their mapped normals: L R's columns, so each face's lighting term takes the light carried
# back through the portal, L^T light (--lgx, --lgy, --lgz on .gm): between two floor portals L turns the body upside
# down, and a ghost lit as the body itself showed its top faces dark beside the window's view of the other half, lit
# right (it read as a second box)
import rigid3d as _r3
for _n in ('lgx', 'lgy', 'lgz'):
    render_css.append(f"@property --{_n}{{syntax:'<number>';inherits:false;initial-value:0}}")
for P, Q in (('A', 'B'), ('B', 'A')):
    T = lambda X, v: [f'var(--{X}{v}{c})' for c in 'xyz']
    tP, bP, nP, tQ, bQ, nQ = T(P, 't'), T(P, 'b'), T(P, 'n'), T(Q, 't'), T(Q, 'b'), T(Q, 'n')
    L = lambda r, c: f'(-1 * {tQ[r]} * {tP[c]} + {bQ[r]} * {bP[c]} - {nQ[r]} * {nP[c]})'
    render_css.append(f'.bw .g{P}>.gm{{' + ';'.join(f'--lg{"xyz"[j]}:calc({" + ".join(f"{L(r, j)} * {f(_r3.LIGHT[r])}" for r in range(3))})' for j in range(3)) + '}')
_glit = []
for fi, (k, sg, *_x) in enumerate(_r3.FACES):
    lam = ' + '.join(f'var(--r{rr}{k}) * {f(sg)} * var(--lg{"xyz"[rr]})' for rr in range(3))
    _glit.append(f'--k{fi}:color-mix(in oklab,var(--cs) calc((0.42 + 0.58 * max(0, {lam})) * var(--ls) * 100%),#07080a)')
render_css.append('.gm>.bx{--lgx:inherit;--lgy:inherit;--lgz:inherit;' + ';'.join(_glit) + '}')
render_css.append('.gm>.disc{--gex:inherit;--gey:inherit;--gez:inherit;--vex:var(--gex);--vey:var(--gey);--vez:var(--gez);--cl:inherit}')
# A sphere is a disc turned to the eye, set 0.7 r towards it, so no plane cuts it. While it straddles a portal its disc
# goes through its centre instead (--dz 0), where the portal's plane cuts it and the 3D sort hides the part behind
# (P's window, Q's wall): half a disc each side for a sphere half through. (Near the portal, not straddling, no plane
# cuts it.) (Facing an eye above or below, a disc through
# the centre never reaches below the sphere's lowest point, so the floor doesn't cut it.) The flags are the wrapper's;
# a ghost's disc always goes through the centre.
render_css.append('@container style(--gsA: 1){.dw>.disc{--dz:0}}@container style(--gsB: 1){.dw>.disc{--dz:0}}.gm>.disc{--dz:0}')

BODIES_HTML = bodies_html('AB')


# Portal recursion: the eye's portals have windows (level REC), and in each window's copy of the room the portals have
# windows again, down to level 0: flat discs (.pd). REC 3: two windows within the eye's (the portal you look through,
# seen again in its own view, and again). In a window's copy the portal it looks out of is hidden, so a window holds one more window.
REC = int(os.environ.get('REC', 3))
# The copies from the LOD-th on (a window within a window: small and far) are lighter (.lo): the bodies cast no shadows
# and aren't shaded by the platforms, and the spheres' discs face a fixed point behind the portal the copy looks out of
# (LOD_D from its centre) instead of the eye, so they don't restyle every frame while the eye moves.
# (they have no ghosts either: bodies_html(''))
BODIES_LO = re.sub(r'<i class="sh s\d+"></i>', '', bodies_html(''))


def portal_html(P, level, main=False):
    lo = REC - level + 1 >= LOD     # (the copy in this portal's window: the eye's portals' copies are the 1st)
    inner = (f'<div class="win"><div class="vc{" lo" if lo else ""}">{ROOM_HTML}{BODIES_LO if lo else bodies_html(P)}'
             f'{portal_html("A", level - 1)}{portal_html("B", level - 1)}</div></div>'
             if level > 0 else '')
    # (the ripple, a backdrop filter, only in the eye's view)
    return (f'<div class="pt p{P}{"" if level else " pd"}"><i class="fill"></i>{inner}<i class="rim"></i>'
            f'{"<i class=rip></i>" if main else ""}</div>')


SCENE_HTML = ROOM_HTML + BODIES_HTML + portal_html('A', REC, True) + portal_html('B', REC, True)

# the HUD inside the view (it reads the weapon and the portals): the gun, the weapon bar, the portal pips
HUD_HTML = ('<div class="hud"><i class="zh zhl"></i><i class="zh zhr"></i><i class="zh zht"></i><i class="zh zhb"></i>'
            '<div class="gun"><i class="g1"></i><i class="g2"></i><i class="g3"></i><i class="g4"></i></div>'
            '<div class="bar"><i class="wp0"><b>1</b>tractor</i><i class="wp1"><b>2</b>rift</i><i class="wp2"><b>3</b>rift</i><i class="wpr">reset</i></div>'
            '<div class="pips"><i class="pa"></i><i class="pb"></i></div>'
            '<div class="dbg"><i class="dA"></i><i class="dB"></i></div><i class="xh"></i></div>')

# The portal sounds (sfx/README.md): no script can play one, so every click on the grid loads a page into #snd (the
# grid is a <label> for a hidden submit button, page.html; a hidden button never takes the focus), and that page plays
# what #snd's width says the click does (below; sfx/gate.html: an <audio autoplay> whose <source media> picks by the
# page's width, the sounds inline). The width comes from what is settled
# before the press, the gun (WP) and whether the shot at the aim would land (AL), not from the shot's own pass: the page
# loads ~50 ms after the button comes up, which can be before the engine has seen the press. Pointing at the reset
# tile, its own sound (below). One frame, any number of sounds; a click replaces the page, so it cuts a sound still playing.
# Sandboxed (an opaque origin, so a process of its own): the page loads and plays without waiting for the engine's
# style passes on this page's main thread. allow-scripts only lifts the sandbox's block on autoplay; allow="autoplay *"
# lets the page's click count.
render_css.append(lbl.section('Portal sounds', 'the sound page every click on the grid loads; its width (the gun, AL) says which sound it plays'))
# the widths (10 px a step, sfx/gate.html), by --snz (ui.css: what the pointer is on): 0 the game, 1 the reset tile
# (70 px: its sound), 2 a touch tool bar's gun tile (10: nothing). On the game: a rift gun (WP 1, 2) 20 or 30 px
# (portal A or B opens) if the shot at the aim would land, else 40 (blocked: a buzz); the tractor 10 (nothing)
_rift = 'min(1, var(--wpr))'
_on = lambda k: f'max(0, 1 - abs(var(--snz) - {k}))'
render_css.append('#snd{position:absolute;left:0;top:0;height:1px;border:0;pointer-events:none;--cal:inherit;'
                  f'width:calc(({_on(0)} * ({_rift} * (round(var(--cal)) * (var(--wpr) + 1) + (1 - round(var(--cal))) * 4) + 1 - {_rift})'
                  f' + {_on(1)} * 7 + {_on(2)}) * 10px)}}')
SND_HTML = '<iframe id="snd" name="snd" tabindex="-1" sandbox="allow-scripts" allow="autoplay *" src="about:blank"></iframe>'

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
            f'<div class="view"><div class="look"><div class="cam">{SCENE_HTML}</div></div>{HUD_HTML}{SND_HTML}</div>' +
            '</div>' * NTS + '</div></div></div>')
ENG_CSS = PHYS_CSS + '\n' + '\n'.join(render_css)

frag = dict(N=N, css=ENG_CSS, html=ENG_HTML, nprops=len(g.decl), nlev=NLEV, nreg=len(REGS),
            bodyinfo=[dict(k=b['k'], h=b.get('h'), r=b.get('r')) for b in BODIES],
            regs=[r[0] for r in REGS],
            consts=dict(WALKV=WALKV, PADP=PADP, PADB=PADB, VW=VIEW_W, VH=VIEW_H, HS=HS, PERSP=f(PERSP), PITCH=f(PITCH), ZX=ZX, ZY=ZY, EYE=f(EYE), WX=WX, WZ=WZ, CEIL=CEIL,
                        PW=f(PW), PH=f(PH), YP=YP, WKP=WKP, SROWS=SROWS, SCR=SCR, GRAV=f(GRAV), JUMPV=f(JUMPV)),
            plats=PLATS, drawn=DRAWN, level=dict(name=LV.name, path=os.path.abspath(LEVEL), test=XGEOM))
dst = sys.argv[1] if len(sys.argv) > 1 else 'engine.json'
open(dst, 'w').write(json.dumps(frag))
print(f'{dst}: N={N} {len(g.decl)} props ({sum(1 for d in g.decl if d[1] is None)} ungated), {len(groups)} groups, '
      f'{NLEV} levels, {len(REGS)} registers, level {LV.name}: {len(PLATS)} platforms in {'/'.join(map(str, NSL))} slots ({len(DRAWN)} faces drawn), css {len(ENG_CSS) // 1024} KB', file=sys.stderr)
