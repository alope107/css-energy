#!/usr/bin/env python3
"""Generator for { Cascade }: a first-person physics sandbox in pure CSS (no JavaScript).

A fork of css-physics/src/gen3d.py: the same rigid-body engine (registers read back from layout through view
timelines, one nested element per solver level, gates as @container style() queries, the box/box SAT, the
Gauss-Seidel batches, sleeping and the neighbourhood digests), turned into a game:

  the player    body 0, a sphere that the solver moves like any other body. The arrow keys scroll the page,
                two sawtooth scroll timelines read it (--wk, --yaw), and a latch per axis on #LT turns those
                keydown events into a held direction (bridging the OS's repeat delay): --fW (forward or back; a touch pad too),
                --fX (strafe; a touch pad too). Enter clicks the page's button, which toggles a popover (--jt): the next gun, as is a step of the gun wheel the mouse
                wheel scrolls (--gw): --wsk. The player doesn't jump: it reaches a platform's
                top through the portals. Space does nothing (it holds the button :active; its release's click is no gun step).
  the level     levels/*.css (LEVEL=, default levels/lab.css; level.py): the room, its blocks, the bodies, the start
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

Usage: [LEVEL=levels/<name>.css] gen.py [engine.json]
"""
import gc, json, math, sys, os, re
from types import SimpleNamespace
gc.disable()     # (a short run that keeps nearly all it makes: collecting took 15-30% of it)
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'css-physics', 'src'))
# css-physics's solver (rigid3d.py): the stages and helpers this engine shares with gen3d.py
from rigid3d import (f, Gen, V, mass_props, CORN,
                     predict_orientation, broadphase, schedule, contacts, final_state, lower_model, level_of,
                     property_css, register_keyframes, gate_query, engine_rules, container_names, canon, on_floor, register_css,
                     model, register_body_flags, body_writeback, body_registers,
                     pose_keyframes, body_pose, box_faces, shadow_size, face_lighting)
sys.path.insert(0, os.path.join(HERE, '..', '..', 'shared', 'py'))
import csslabel as lbl     # section and group comments in the output (../../shared/README.md#labels-in-generated-css)
import cssgraph as cg
from cssgraph import ANY, FLAG, INTEGER, NUMBER, Vec3, ZERO3
from cssgraph.readback import Readback, declarations, reader_count, spread
from solver import orient   # (the registers' orientation: css-physics/src/solver/orient.py)
from solver import flags
from solver.bridge import Bridge
from solver.narrowphase import Narrowphase, sum_vec
from solver.ray import ray_cast
from solver.settings import (STEP, GRAV, MU, E, BOUNCE_THR, LIN_DAMP, ANG_DAMP, SLOP, MAXCORR, MARGIN, SHOCK, ROLL, ROLLB, PATCHC,
                             STANDS, DENS, SLEEP_K, SLEEP_DA, DUE, at_step)   # (css-physics's: one engine, one set)

HS = 1_000_000          # register scroller height (CSS px)

# the level (levels/*.css, levels/README.md; LEVEL= picks the file, default levels/lab.css): the room, floor y = 0
# (y points down, as in CSS), walls at x = +-WX, z = +-WZ, ceiling y = -CEIL; its blocks (PLATS), bodies and start state
import level as _level
import sticks
LEVEL = os.environ.get('LEVEL') or os.path.join(HERE, '..', 'levels', 'lab.css')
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
# SHOW=1: the presentation page (levels/show.css, src/show.css, `make out/show.html`): it opens as css-physics's
# demo (a camera looking down on the room, click and drag the bodies, no textures) and a button plays a slow
# transition into the game. What the engine needs for that, and nothing else, is gated on SHOW (the game's build is
# byte-identical without it):
#   --rx   the room's size, 0 to 1: css-physics's tray (SHOW_ROOM) before the button, the level's room once its
#          first step has grown it (show.py animates it on .eng; the walls' and the ceiling's planes follow it, and the
#          page draws the room and frames the camera from the same value). The player, outside the tray, has no walls
#          until it's whole (plane_mask)
#   --iv   1 until the button: the aim ray comes from the overview camera (SHOW_CAM), the pick reaches across the
#          room, and the tractor holds a body at the distance it was picked from and lets go when the button comes
#          up (css-physics's drag) instead of launching it on the next press
#   --lk   1 until the transition ends: no walking, turning, tilting or gun change
#   --pgo<k> 0 until platform k starts to rise (show.py times it from the button)
# and two registers: GD (the drag's distance) and PD<k>, how far platform k is still lowered (from SHOW_DROP: its top
# that far under the floor; to 0). It moves in physics time, a step at a time, not by the clock: a platform must never
# rise faster than the solver can push what rests on it (its pushes are about a unit a step), and on a slow page the
# physics runs slower than the clock. Its faces' heights in the slots' near tests and face rules, and in the shade
# under it, are its level's minus PD<k>; the page draws it from the same register. While one rises every body is awake.
SHOW = os.environ.get('SHOW') == '1'
# The show's settings are ../timeline.json's (src/timeline.py): what the engine takes from it is
#   SHOW_DROP  a lowered platform's top is this far under the floor (out of reach of what rests there)
#   SHOW_RISE  each platform's rise: about dur s, never faster than vmax units/s
#   SHOW_CAM   the camera before the button (show.py draws the same): it looks at 'at' from 'd' away, pitched by 'pitch'
#              (rad, negative looks down), yawed 'yaw' from the player's facing, with a focal length (the view's
#              perspective) of 'f' px. timeline.json's default is css-physics's camera (gen3d.py: PERSP 1500 on a 900 px
#              view, TILT -28 deg, CAM_TY 95, CAM_DIST -260) on this 960 px view: f = 1500 * 960 / 900, backed off by
#              960 / 630 (css-physics's page shows its view in an arena about 630 px wide on a 960 px window), turned
#   SHOW_ROOM  the tray before the button: half width, half depth, height (css-physics's: gen3d.py WX, WZ, CEIL)
if SHOW:
    import timeline as _timeline
    try:
        _TL = _timeline.load()
    except _timeline.TimelineError as _e:     # (a typo in timeline.json: its message, not a traceback)
        sys.exit(f'timeline: {_e}')
    SHOW_DROP = _TL['platforms']['drop']
    SHOW_RISE = dict(dur=_TL['platforms']['dur'], vmax=_TL['platforms']['vmax'])
    SHOW_CAM = _TL['start_camera']
    SHOW_ROOM = {k: _TL['tray'][k] for k in ('wx', 'wz', 'ceil')}
else:
    SHOW_DROP = 40
SHOW_RANGE = 5000.0     # the pick's reach from the overview camera
# Runtime blocks (RTB=n, the playtest page: make out/playtest.html): n block slots whose geometry the page reads from
# #INI (--iB<k>on, --iB<k>x0 … z1, --iB<k>p: the level editor's #INI sets them, so a pasted level's blocks apply on
# reset), instead of numbers written into the engine. PLATS0: the level's blocks, numbers (the start values, and what
# the build bakes and the tools read); PLATS becomes the slots' values (cssgraph inputs) once the program exists. A
# slot that's off is a small block far below the floor, so the physics needs no flag for it. What a build decides from
# the geometry is decided per pass instead (every top and side may take a portal: --lp* codes), or dropped: the
# blocks' baked shadows, face culling, hiding what's behind a portal on a block in its window.
RTB = int(os.environ.get('RTB', 0))
RTB_SLOTS = int(os.environ.get('RTB_SLOTS', 3))     # each body's platform slots (the most blocks it's near at once)
PLATS0 = [dict(pt) for pt in PLATS]
if RTB:
    assert len(PLATS0) <= RTB, f'gen.py: the level has {len(PLATS0)} blocks, more than RTB={RTB}'
    PLATS = [dict(pt) for pt in PLATS0] + [dict(x=0, z=0, hx=1, hz=1, top=-1990, bot=-2000) for _ in range(RTB - len(PLATS0))]
# Test geometry (harness only: tools/plats.js and the cost A/Bs). XPLATS=n adds n pillars hanging under the ceiling on
# a grid 260 apart (out of every body's reach: what a platform costs), XPAIR=1 two blocks 20 apart near the front wall,
# 40 and 90 high (a body on one against the other: two slots), XSTAIR=1 a stair of four steps along the right wall
# (a body near four)
XGEOM = not RTB and any(os.environ.get(k) for k in ('XPLATS', 'XBLOCKS', 'XPAIR', 'XSTAIR'))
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
DRAWN = [(k, fc) for k in range(RTB) for fc in 'tulrbf'] if RTB else _level.drawn(PLATS, WX, WZ, CEIL)
for k, pt in enumerate([] if RTB else PLATS):
    PLANES[f'U{k}'] = ((0, -1, 0), (pt['x'], -pt['top'], pt['z']))
for k, sd in ([] if RTB else DRAWN):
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
AIRC = 0.03             # in the air, the walk steers the velocity this much per step (and not at all with no key held)
# input: the root scroller is R = YP * SROWS px each way; the page starts at its middle, a multiple of YP
YP = 3600               # scroll px a period of --yaw and --wk. A latch takes the scroll since the last pass for the shorter way round, so a held
                        # arrow may scroll up to half a period in one frame: 45 repeats of 40 px, 1.5 s of a keyboard's 30 a second, 0.7 s of
                        # a Mac's fastest. (--wk's was 400 px in Chrome until 2026-12, 1600 in Firefox: a frame of 170 ms with the up arrow
                        # held turned the walk round, and at 3-6 fps it went to and fro; smoke's `slow`)
WKP = 400               # --wk over a period (a unit is 9 px; the latch's eps, 0.05: 0.45 px)
# the mouse (no pointer lock in CSS): the cursor is visible and aims (the ray through it); hovering the screen's outer
# zones turns the view: ZX view px at the left and right turn it (up to SPIN rad/s at the edge), ZY at the top and
# bottom tilt it (up to PSPIN, between PMIN and PMAX). The pointer's place is no part of the look, so leaving the
# window just stops a turn. (It was: the look followed the pointer, and moving the mouse to turn took it off screen.)
ZX, ZY = 400, 220     # (the dead zone in the middle: 160 x 100 view px)
SPIN, PSPIN = 2.4, 1.2
# touch screens (@media (pointer: coarse): --tm 1; sticks.py has the page's side). Two sticks, a finger each: the left walks
# and strafes, the right turns at up to TSPIN rad/s and pitches at up to TPITCHV rad/s; let go, a stick springs back and
# pushes nothing. A tap on the view aims through the tapped point and presses; fire presses, aimed at the centre (the
# aim stays with whichever was last); swap cycles the guns.
TSPIN, TPITCHV = 2.8, 1.4
PMIN, PMAX = -1.31, 0.7          # rad: 75 degrees down (low enough to put a floor portal under your feet), 40 up
# Through a portal the camera keeps exactly the view the window showed: its whole orientation carried through (rolled,
# pitched past PMIN/PMAX out of a floor or ceiling portal) and the eye where the portal put it, off its place above the
# player's centre; then the roll, the pitch past the limits and the eye's offset ease back, by exp(-t / REORIENT)
# (Portal's reorientation: the look direction is kept while the view rolls upright). Per step: until 2026-12-23 it was
# 0.18, applied on every pass, two a frame at 60 fps, which is this
REORIENT = float(os.environ.get('REORIENT', 0.09))
# The arrow keys only reach CSS as scrolling, and a held key only as keydown events: one, then nothing for the OS's
# repeat delay (250-600 ms), then repeats; and only the last key pressed repeats. The scroll is therefore read as
# events, and each axis keeps a latch (registers on #LT): a run of scrolling sets the direction; a run shorter than
# RUNMIN (one press scrolls 40 px over ~150 ms) is a press that may become a hold, kept for BRIDGE from its start;
# once repeats keep the scroll moving, the latch lets go when the scroll has stood still for RELEASE and for three frames
# (67 ms at 60 fps, 100 at 30, 250 at 12: a slow frame can come without a scroll while the arrow is down). Speed ramps up
# from R0 over RAMP s, so a tap (which can't be told from a hold for BRIDGE) moves less. Space on the focused page holds the button
# :active and does nothing. Enter clicks the page's button, which toggles a popover
# (--jt): a flip is the next gun. The wheel over the game scrolls the gun wheel (--gw, 0-3 a period of three snapped
# slots): a slot's step is the next or the previous gun.
RUNMIN, BRIDGE, RELEASE = 0.25, 0.65, 0.06
# speed: full once repeats confirm a hold (the run outlasted RUNMIN); before that min(cap, r0 + t / ramp), t from the
# press, so a tap (which can't be told from a hold for BRIDGE) walks ~90 units
# (only the last arrow pressed repeats, so the OS gives no diagonals: pressing a second arrow ends the first's repeats)
LATCH = {'W': dict(src='wk', per=WKP, eps=0.05, r0=0.3, ramp=0.5, cap=0.6),       # up/down: walk
         'X': dict(src='yaw', per=2 * math.pi, eps=0.0005, r0=0.3, ramp=0.5, cap=0.6)}  # left/right: strafe (the root's inline scroll)
# Chrome lays out in physical px and clamps a length at 2^25 (LayoutUnit): the range times the screen's scale (devicePixelRatio,
# the browser's zoom included) has to stay under it, up to SCALE_MAX (a 2x screen at 300%), viewport included. Clamped, the range is
# no whole number of periods, so the middle isn't 0: with 5556 rows (20,001,600 px) on a 2x screen --wk and --yaw jumped
# from 0 (the first pass, no timeline yet) to 180 and 0.98, which the latches took for the down and right arrows: a step
# back and to the right at load. (+-2,793,600 px: ~39 min of one arrow held, at 30 repeats of 40 px a second.)
SROWS = 1552
SCR = YP * SROWS        # the scroll range
SCALE_MAX = 6
assert SCR // 2 % YP == 0
assert SCR * SCALE_MAX + 7680 < 2 ** 25     # (7680: the viewport, physical px)
# Firefox: its own range (ui.css, @supports not (scroll-initial-target)), 448 rows (+-806400 px; ~17 min of one arrow
# held, at Firefox's ~760 px/s). Firefox clamps a length at 2^30 / 60 = 17895697 px and then leaves the body out of
# the scrollable overflow (the range ended at #origin: only left and up), and its timelines lose precision with the
# iterations: at the middle --wk read 0.21 (4444 rows), 0.065 (888), 0.0008 (444) against the latch's eps 0.05, and
# the latch took the snap to the middle (after the first pass, at scroll 0) for a press: a walk at load.
SROWS_FF = 448
SCR_FF = YP * SROWS_FF
assert SCR_FF // 2 % YP == 0
# tractor gun
HOLD = 110.0            # held body's centre: this far beyond its radius along the aim ray
RANGE = 800.0           # pick range from the eye
LAUNCH = 1500.0         # launch speed
TR_K, TR_C, TR_AMAX = 900.0, 50.0, 30000.0
# rift gun: portal ellipse half-width (along its t axis) and half-height (b axis)
PW, PH = 50.0, 80.0
MUZZLE = (290.0, 196.0)  # the gun's muzzle on the screen, view px from the centre (ui.css draws the gun there)
PDEEP = 90.0            # a body behind a portal's plane by up to this much is still crossing it
# A portal on a wall (or on a block's side) whose bottom would be within PSNAP above the ground under it (the floor, or
# the top of a platform against that wall: the ledge) snaps down onto it. The player walks into a wall portal only
# with its centre (22 up) inside the hole: a lip of 22 or more under the hole stops it for good (there's no jump), and
# even 10 leaves it a gap of +-26 to aim for instead of +-34. PSNAP is about the player's height.
PSNAP = 48.0
# A portal keeps PMARG clear of a surface it meets at an inside corner (the room's walls and ceiling, a block standing
# against its surface): two portals touching in a corner each have their window (0.6 off its surface) and rim reach past
# the other's plane, and Chrome's 3D sorting splits them there: its software compositor draws pieces of a split window
# as nothing (the bare wall in a slab of it: `bugs/`). It isn't what erased windows in a corner on a GPU: that was the
# windows' masks (the windows' CSS, below). Not the floor under a wall portal (snapped onto it): there the windows
# don't meet, a floor portal being PMARG clear of the wall.
PMARG = 2.0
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
PTOPS = [k for k, pt in enumerate(PLATS) if RTB or pt['hx'] >= PW and pt['hz'] >= PH]
PSIDE_OF = {_k: list('lrbf') for _k in range(RTB)}       # (RTB: every side, gated per pass on its --lp code)
for _k, _sd in ([] if RTB else DRAWN):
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
for _k in ([] if RTB else PBLK):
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


NSL = [RTB_SLOTS if RTB else _depth(_grown(near_m(i))) if PLATS else 0 for i in range(N)]
NSLOT = max(NSL)
SLOTS = tuple('abcdefgh'[:NSLOT])
assert len(SLOTS) == NSLOT, 'gen.py: more than 8 platforms within reach of one point'
SL = lambda i: SLOTS[:NSL[i]]       # body i's slots
PLANE_GROUPS += tuple(f'P{s_}' for s_ in SLOTS)


# the scene: every body's start state, the portals' and the player's facing. The player starts facing -z.
SCENES = {LV.name: LV.START}
SCENE_NAMES = list(SCENES)

# a body's registers (its orientation as solver/orient.py stores it: the quaternion is rebuilt where it's read)
FIELDS = ['x', 'y', 'z', *orient.FIELDS, 'vx', 'vy', 'vz', 'wx', 'wy', 'wz']
RANGES = dict(x=(-WX - 200, WX + 200), y=(-CEIL - 360, 200), z=(-WZ - 200, WZ + 200), **orient.RANGES,
              vx=(-5000, 5000), vy=(-5000, 5000), vz=(-5000, 5000), wx=(-150, 150), wy=(-150, 150), wz=(-150, 150))


g = Gen()


eqi = lambda x, k: f'(1 - min(1, abs({x} - {k})))'     # 1 if the integer x is k


# ---- time and input ---------------------------------------------------------------
# The clock and the time bank are css-physics's (#LT). The input comes from the page: --att (the pointer is
# pressed), --sx/--sy (the pointer, view px from the centre), --wk (the root scroller's sawtooth timeline,
# on #LC: the arrow keys; --yaw, the left and right ones), --kbh, --mph (Space or the pointer is
# down, or was a moment ago), --jt (the popover Enter toggles), --gw (the gun wheel), --rst (reset is pressed). #LT
# makes --fW, --fX (walk, strafe) and --wsk (Enter or the wheel picked a gun: its
# index + 1) of them.
g.reg('now', inherits=False)
for c in ['gy', 'sx', 'sy', 'rst', 'yt', 'fW', 'fX', 'wsk', 'ptd', 'tm', 'wsel', 'fch', 'wch']:
    g.reg(c)
# the readings of the scrollers and of the touch sensors: animated on #LC and read on #LT inside it alone, so not inherited
# (from .ptr, above the readers and the view, they restyled all of them on every frame the page scrolled or a finger moved)
TOUCH_IN = sticks.STICKS['A'] + sticks.STICKS['B'] + [sticks.PRESS] + sticks.VIEW     # (VIEW: the last tap, --sx and --sy)
for c in ['yaw', 'wk', 'gw'] + [c for c, *_ in TOUCH_IN]:
    g.reg(c, inherits=False)
# the presses and the hover: ui.css sets them on #LC, --att on #LS, and #LT takes them (the show's drag reads --att further down)
for c in ['kbh', 'mph', 'nz']:
    g.reg(c, inherits=False)
g.reg('jt', inherits=False, syntax='<integer>')
g.reg('att', inherits=SHOW)
for i in range(N):
    for fl in FIELDS:
        g.reg(f'i{fl}{i}')
        g.reg(f'{fl.upper()}{i}')
TP, DB = g.reg('TP', inherits=False), g.reg('DB', inherits=False)
# the keyboard and wheel (#LT): the popover and the wheel's slot as seen (QS = popover + 2 x (slot + 1); the slot part 0
# until the first live pass writes it), and per latch axis the scroll seen (K), the direction (S), the last scroll (L), the run's start (R)
LREGS = ['TF', 'QS'] + [f'{v}{a}' for a in LATCH for v in 'KSLR'] + ['BT', 'TH']
for _n in LREGS:
    g.reg(_n, inherits=False)
    g.reg('N' + _n, inherits=False)
g.reg('NAP', inherits=False)     # (written from #LT too: the press seen, the turn)
g.reg('NYT', inherits=False)
# (what the last reader reads back for the player's wake and #LS takes from it: not inherited, or they restyle the whole engine
# below #LS. TH, the move stick pushed, is worked out on #LT.)
for _n in ('SWl', 'SXl', 'THl'):
    g.reg(_n, inherits=False)
for _n in ('jxA', 'jyA', 'jxB', 'jyB'):
    g.reg(_n, inherits=False)     # (#LT: the sticks' pushes, -1 to 1; read there only)
for _n in ('raw', 'avail', 'consE', 'NTP', 'NDB') + tuple(f'l{v}{a}' for a in 'WX' for v in 'dnrc'):
    g.reg(_n, inherits=False)
live = g.reg('live', inherits=False, syntax='<integer>')
g.reg('wt', inherits=False, syntax='<integer>')     # (... #LT's own)
g.reg('go', syntax='<integer>')     # (this pass writes registers: the lock on #LM and #L1, "Passes that write nothing")
g.reg('any', syntax='<integer>')
g.reg('mix', syntax='<integer>')
g.reg('anyrd', syntax='<integer>')
# game state flags (#LS, #LT): GIr held body + 1, GTr the portal it's seen through (0 none, 1 A, 2 B), pe press edge, pk pick pass, ln launch pass,
# psa/psb portal A/B shot pass, pp both portals placed, hd holding, WPr the weapon
for _n in ('GIr', 'GTr', 'APr', 'WPr', 'pe', 'pk', 'ln', 'psa', 'psb', 'ps', 'pp', 'hd', 'sA', 'sB'):
    g.reg(_n, syntax='<integer>')
# the portals' frames: t (in-plane, the ellipse's width), b (in-plane, its height), n (into the room)
PFR = [f'{P}{v}{c}' for P in 'AB' for v in 'tbn' for c in 'xyz']
for _n in PFR:
    g.reg(_n)
for P in 'AB':
    for k in range(1, 7):
        g.reg(f'o{P}{k}', syntax='<integer>')   # portal P is on surface k
    g.reg(f'g{P}', syntax='<integer>')          # ... on platform g - 1 (0: the room)
# global registers (read back on #LR1 …)
GLOB = ['GI', 'GT', 'AP', 'WP', 'YT', 'YP', 'PT', 'RL', 'OX', 'OY', 'OZ', 'PAs', 'PAx', 'PAy', 'PAz', 'PBs', 'PBx', 'PBy', 'PBz', 'PAn', 'PBn', 'PAg', 'PBg', 'PAd', 'PBd']
for _n in GLOB:
    g.reg(_n)
    g.reg('i' + _n)
for _n in ('GZ', 'NGZ'):      # (a spare register, where the bodies' would start halfway through a cell: REGS)
    g.reg(_n)
if SHOW:        # (the show's inputs and registers, above)
    for _n in ('iv', 'lk', 'rx') + tuple(f'pgo{k}' for k in range(len(PLATS))):
        g.reg(_n)
    g.reg('lvx', syntax='<integer>')
    for _n in ['GD'] + [f'PD{k}' for k in range(len(PLATS))]:
        GLOB.append(_n)
        g.reg(_n)
        g.reg('i' + _n)
PD0 = [pt['top'] + SHOW_DROP for pt in PLATS]     # (the show: each platform's start drop)
rdk = (lambda k: br.prop(f'PD{k}')) if SHOW else (lambda k: 0)     # (platform k lowered by: br is set below)
ptop = lambda k: PLATS[k]['top'] - rdk(k) if SHOW else PLATS[k]['top']
pbot = lambda k: PLATS[k]['bot'] - rdk(k) if SHOW else PLATS[k]['bot']
unlocked = lambda: (1 - br.prop('lk')) if SHOW else 1
# the one setting that isn't css-physics's: a still step moves a quarter as far (any higher and the lab's stack wakes itself
# for ever, css-physics/experiments/sleep/README.md)
SLEEP_DX = at_step(float(os.environ.get('SLEEP_DX', 0.03)))
register_body_flags(g, N)     # (sleep counter and flags; the gates AW, AS: rigid3d.py)
h = f(STEP)
L0, L1, LC, L2, LF = 0, 1, 1, 2, 3

cur = {i: {fl: V(f'{fl.upper()}{i}') for fl in FIELDS} for i in range(N)}   # (and the quaternion, below)
CUR = cur      # (cur is reused below for the portal shot's position)

B = {}
M = model(globals())     # (what the solver's stages read)
br = Bridge.of(M)
p = br.program
if SHOW:        # (the room grows from css-physics's tray: the walls' and the ceiling's planes follow --rx)
    _rx = br.prop('rx')
    M.WX = SHOW_ROOM['wx'] + (WX - SHOW_ROOM['wx']) * _rx
    M.WZ = SHOW_ROOM['wz'] + (WZ - SHOW_ROOM['wz']) * _rx
    M.PLANES = dict(PLANES, C=((0, 1, 0), (0, -(SHOW_ROOM['ceil'] + (CEIL - SHOW_ROOM['ceil']) * _rx), 0)))
# RTB: the slots' values, inherited from #INI ("Runtime blocks" below writes them from --iB…): centre, half extents,
# top and bottom heights, and the codes of the faces that may take a portal (--lpt<k> the top, --lpx<k> its x sides,
# --lpz<k> its z sides: 0 off, 1 no, 2 yes; --lpu<k> 1 for a bottom off the floor). PFIT[k][face]: 1 where it may.
PFIT = {}
if RTB:
    for _k in range(RTB):
        for _n in ('x', 'z', 'hx', 'hz', 'top', 'bot'):
            g.reg(f'lb{_n}{_k}', init='0' if _n not in ('top', 'bot') else '-2000')
        for _n in 'txzu':
            g.reg(f'lp{_n}{_k}', syntax='<integer>')
    PLATS[:] = [{n: p.input(f'lb{n}{k}') for n in ('x', 'z', 'hx', 'hz', 'top', 'bot')} for k in range(RTB)]
    for _k in range(RTB):
        _c = {a: p.input(f'lp{a}{_k}', INTEGER) for a in 'txz'}
        _is2 = lambda x: 1 - cg.min_(1, cg.abs_(x - 2))
        PFIT[_k] = dict(t=_is2(_c['t']), l=_is2(_c['x']), r=_is2(_c['x']), b=_is2(_c['z']), f=_is2(_c['z']))
# RTB: a body taken out of the level (the editor's #INI --iO<i>on: 0, as --lof<i>: 1): parked outside the room by its
# #INI start state, never awake, moving or restless (solver/flags.py: it never steps or wakes a neighbour), never
# picked by the tractor, not drawn. The player can't be taken out.
OFF = {}
if RTB:
    for _i in range(N):
        if _i != PLAYER:
            g.reg(f'lof{_i}', syntax='<integer>')
            OFF[_i] = p.input(f'lof{_i}', INTEGER)

# ---- #LS and #LT (solver/flags.py): the state read back, the game's flags, sleep and wake, the time budget -------
flags.stages(br)
with p.stage('LS'):
    att, tm = br.flag('att'), br.prop('tm')
    GIr, GTr, APr, WPr = (flags.let(br, n + 'r', cg.round_(br.prop(n)), INTEGER) for n in ('GI', 'GT', 'AP', 'WP'))
    flags.let(br, 'hd', cg.sign(GIr), FLAG)          # holding a body
    # the pass a press acts on, the first (AP: the passes it has been seen on, #LT)
    flags.let(br, 'pe', att * (1 - cg.min_(1, APr)), FLAG)
    flags.let(br, 'yt', br.prop('YT') + br.prop('YP'))     # the yaw: the arrows' turn and the portals'


def wakes(i):
    """what wakes body i: reset, the tractor, and for the player walking (an arrow's latch); on touch the move
    stick out of its dead zone"""
    out = [br.flag('rst'), 1 - cg.min_(1, cg.abs_(br.prop('GI') - (i + 1)))]
    if SHOW:        # (a platform rising: triggered and not up yet; the room growing)
        out.append(cg.max_(*(br.flag(f'pgo{k}') * (br.prop(f'PD{k}') - 0.05 > 0) for k in range(len(PLATS)))))
        out.append((br.prop('rx') > 0) * (0.999 - br.prop('rx') > 0))
    if i == PLAYER:
        out.append(cg.sign(cg.abs_(cg.round_(br.prop('SWl'))) + cg.abs_(cg.round_(br.prop('SXl')))
                           + tm * (br.prop('THl') - 0.5 > 0)))
    return out


flags.read_back(br, N, FIELDS, SLEEP_K, wakes, off=OFF or None)
live = flags.step_flags(br, N, STEP, due=DUE)
if SHOW:        # (live, inherited: the platforms' rise at LF moves a step on live passes only)
    with p.stage('LT'):
        flags.let(br, 'lvx', live, FLAG)
with p.stage('LT'):
    # the press acts once (pe; fch: a touch press, below): pick or launch with the tractor (weapon 0), a portal shot
    # with the rift guns
    press = live * cg.min_(1, br.prop('pe') + p.prop('fch'))
    hd = br.prop('hd')
    flags.let(br, 'pk', press * (1 - hd) * (1 - cg.min_(1, cg.abs_(WPr))), FLAG)
    flags.let(br, 'ln', press * hd * (1 - cg.min_(1, cg.abs_(WPr))), FLAG)
    psa = flags.let(br, 'psa', press * (1 - cg.min_(1, cg.abs_(WPr - 1))), FLAG)
    psb = flags.let(br, 'psb', press * (1 - cg.min_(1, cg.abs_(WPr - 2))), FLAG)
    flags.let(br, 'ps', psa + psb, FLAG)
    # the cursor in the screen's side zones (-1..1), and in the top and bottom ones, but not over the weapon bar (nz)
    sx, sy = br.prop('sx'), br.prop('sy')
    zone_x = cg.sign(sx) * cg.clamp(0, (cg.abs_(sx) - (VIEW_W / 2 - ZX)) / (ZX - 10), 1)
    zone_y = cg.sign(sy) * cg.clamp(0, (cg.abs_(sy) - (VIEW_H / 2 - ZY)) / (ZY - 10), 1) * (1 - br.prop('nz'))

    def locks(turns, more=0):
        # go: this pass writes registers: it steps, or a press sets one whether it steps or not (reset; a gun's tile, touch). With
        # everything asleep and the view still the locks stay open: there they save 3 elements of 21, and each one that comes or
        # goes has Blink rebuild the compositor's layer list (PaintArtifactCompositor::Update), 0.4 ms a frame for a picture that
        # stands still. wt: ... #LT's own registers: the clock moved (--raw: 3e-15 at the same time, or up to a register's
        # rounding, 1.6e-6), or a second step in one frame; and until they are first read back (DB -1)
        rest = (1 - br.prop('any')) * (1 - turns)
        flags.let(br, 'go', cg.sign(live + br.flag('rst') + br.prop('wsel') + rest), FLAG)
        flags.let(br, 'wt', cg.sign((br.prop('raw') - 0.00001 > 0) + live + (-br.prop('DB') - 0.5 > 0) + rest + more), FLAG)

    in_zone = cg.sign(cg.abs_(zone_x) + cg.abs_(zone_y))
    locks(in_zone)

# ---- the input (#LT): the keyboard and the gun wheel, the arrows' latches, the look; the touch sticks and
# presses (computed only on a touch screen: elsewhere they keep their start values, and the flags read are 0)
COARSE = '(pointer: coarse)'
now = br.prop('now')
# seconds from b to a, both times of the clock, which wraps after 100 s (CLOCK). A time read back a hair later than it was written is none
# ago, not 100 s (as in solver/clock.py): Firefox lays out in 1/60 px, and in a frame's second pass there the latch let a held arrow go
after = lambda a, b: cg.mod(a - b + 100.00001, 100) - 0.00001
since = lambda t: after(now, t)
upd = lambda new, old: live * new + (1 - live) * old   # a register's next value: new on a live pass, else kept
rnd = cg.round_
stick = lambda v: cg.sign(v) * cg.clamp(0, (cg.abs_(v) - sticks.DEAD) / (sticks.FULL - sticks.DEAD), 1)    # px: a dead zone and reach
kbh, mph, jt, gw = (br.prop(n) for n in ('kbh', 'mph', 'jt', 'gw'))   # (kbh, mph: ui.css, held 0.12 and 0.3 s past a release)
with p.stage('LT'):
    # the popover and the wheel's slot as last seen (QS = popover + 2 (slot + 1))
    qs = rnd(br.prop('QS'))
    popover_was, slot_was = cg.mod(qs, 2), rnd(qs / 2, 1, 'down')
    flags.let(br, 'NQS', upd(jt + 2 * (cg.mod(rnd(gw), 3) + 1), qs))
    # (each register's start value, the desktop's: 0)
    for P in 'AB':
        for n in ('jx', 'jy'):
            flags.let(br, n + P, 0)
    for n in ('fch', 'wch'):
        flags.let(br, n, 0)
    # The sticks: the finger's place in px from the stick's middle, from the sensor it's on (th: px per device px from p,
    # less than 0 from q, 0 with no finger: in the same pass as the place, or a landing pushed the last touch's way for a
    # pass), within the disc's travel, to pushes
    with p.media(COARSE):
        for P in 'AB':
            on = {'p': cg.max_(0, br.prop(f'th{P}')), 'q': cg.max_(0, -br.prop(f'th{P}'))}
            dx = 2 * sum((br.prop(f'kx{i}{P}') - sticks.X0) * on[i] for i in 'pq')
            dy = sum((rnd(br.prop(f'ky{i}{P}'), 1, 'down') - sticks.Y0) * on[i] for i in 'pq')
            within = sticks.REACH / cg.max_(sticks.REACH, cg.hypot(dx, dy))
            jx = flags.let(br, f'jx{P}', stick(dx * within))
            jy = flags.let(br, f'jy{P}', stick(dy * within))
            pushed = cg.sign(cg.abs_(jx) + cg.abs_(jy))
            if P == 'A':     # (the player's touch wake, read back for #LS: written on any pass)
                wake = flags.let(br, 'NTH', pushed)
        locks((1 - tm) * in_zone + tm * pushed, cg.abs_(wake - br.prop('TH')) - 0.5 > 0)     # (B, the look stick)
        # the presses: fire, swap and the view each have a bit that every press flips (thP), so a press is a bit that isn't as
        # last seen (BT, written on live passes): none is lost between two passes, and a finger that rests presses once
        bits, seen = rnd(br.prop('thP')), rnd(br.prop('BT'))
        bit = lambda v, k: cg.mod(rnd(v / 2 ** k, 1, 'down'), 2)
        flipped = lambda k: cg.abs_(bit(bits, k) - bit(seen, k))
        flags.let(br, 'fch', live * cg.max_(flipped(0), flipped(2)))
        flags.let(br, 'wch', live * flipped(1))
        flags.let(br, 'NBT', upd(bits, seen))

    # the next gun: Enter, or a step of the gun wheel. Enter clicks the page's button, which toggles the popover (jt): a
    # flip since the last live pass is a click since, unless Space or the pointer is down or was within 0.12 or 0.3 s
    # (their release clicks the button too; kbh and mph hold their press that long, ui.css). The wheel: its slot
    # (round(gw), 0-2 in a period of three) against the one seen (1 + it; 0 until the first live pass, which is no
    # step); a step down is the next gun, up the previous one. wsk: the gun + 1, on the live pass that sees it.
    enter = (1 - tm) * cg.abs_(jt - popover_was) * (1 - kbh) * (1 - mph)
    step_ = cg.sign(slot_was) * (cg.mod(rnd(gw) - slot_was + 5, 3) - 1) + enter
    flags.let(br, 'wsk', unlocked() * live * cg.sign(cg.abs_(step_)) * (cg.mod(WPr + step_ + 3, 3) + 1))
    # the last two frames' times: in a frame's first pass (in the second --raw, the time since TP, is 0) TP is the frame
    # before's and TF the one's before that
    first = br.prop('raw') - 0.00001 > 0
    flags.let(br, 'NTF', first * br.prop('TP') + (1 - first) * br.prop('TF'))
    # the arrow keys' latches: the scroll since the last live pass, as events (see RUNMIN above): a run starts (or
    # turns round), and ends after RELEASE s and three frames without scroll if it lasted RUNMIN, or BRIDGE s after it
    # started. (Three frames: until 2026-12-24 one frame longer than RELEASE was enough, and at 12 fps a third of the held
    # walks fell to a third of their speed on the way.)
    latched = {}
    for a, la in LATCH.items():
        K, S, L, R = (br.prop(f'{v}{a}') for v in 'KSLR')
        source, per = br.prop(la['src']), la['per']
        d = cg.mod(source - K + per / 2, per) - per / 2
        held_dir = rnd(S)
        m = flags.let(br, f'ld{a}', (d - la['eps'] > 0) - (-d - la['eps'] > 0))
        starts = flags.let(br, f'ln{a}', cg.abs_(m) * cg.sign(cg.abs_(m - held_dir)))
        ends = flags.let(br, f'lr{a}', (1 - cg.abs_(m)) * cg.abs_(held_dir) * first * (since(L) - RELEASE > 0)
                         * (since(L) - since(br.prop('TF')) - 0.001 > 0) * cg.max_(after(L, R) - RUNMIN > 0, since(R) - BRIDGE > 0))
        flags.let(br, f'NK{a}', upd(source, K))
        flags.let(br, f'NS{a}', upd(starts * m + (1 - starts) * (1 - ends) * held_dir, held_dir))
        flags.let(br, f'NL{a}', upd(cg.abs_(m) * now + (1 - cg.abs_(m)) * L, L))
        flags.let(br, f'NR{a}', upd(starts * now + (1 - starts) * R, R))
    for a, la in LATCH.items():
        L, R = br.prop(f'L{a}'), br.prop(f'R{a}')
        confirmed = flags.let(br, f'lc{a}', after(L, R) - RUNMIN > 0)
        latched[a] = confirmed + (1 - confirmed) * cg.min_(la['cap'], la['r0'] + since(R) / la['ramp'])   # the ramp
    flags.let(br, 'fW', unlocked() * cg.clamp(-1, -rnd(br.prop('SW')) * latched['W'] - tm * br.prop('jyA'), 1))
    flags.let(br, 'fX', unlocked() * cg.clamp(-1, rnd(br.prop('SX')) * latched['X'] + tm * br.prop('jxA'), 1))
    # the press seen (AP: the live passes it has been seen on, up to 3) and the turn. A press acts on its first live
    # pass (AP 0). On touch the screen's zones don't turn (a tap stays where it was): the look stick turns and tilts.
    flags.let(br, 'NAP', live * att * cg.min_(APr + 1, 3) + (1 - live) * APr)
    turn = (1 - tm) * zone_x * (SPIN * STEP) + tm * br.prop('jxB') * (TSPIN * STEP)
    flags.let(br, 'NYT', (1 - br.flag('rst')) * cg.mod(br.prop('YT') + unlocked() * live * turn + 6.283185, 6.283185) + br.flag('rst') * br.prop('iYT'))
    # the top and bottom zones tilt; on touch the look stick
    flags.let(br, 'ptd', unlocked() * live * (-(1 - tm) * zone_y * (PSPIN * STEP)
                                 - tm * br.prop('jyB') * (TPITCHV * STEP)))

# ---- the eye and the aim ray (L0) --------------------------------------------------
# camera: .look is rotateX(pitch) about the eye, .cam translateZ(PERSP) rotateY(yaw) translate3d(-eye), the eye at the
# player's centre raised by EYE; yaw = YT + YP (yt), pitch = PT. The aim is the ray through the cursor (sx, sy: view px
# from the centre), the camera-space direction (sx, sy, -PERSP): undo rotateX, then rotateY
# (the quaternion: expressions of the registers, rebuilt where they're read, under that reader's gate: solver/orient.py)
state = {i: {fl: br.prop(f'{fl.upper()}{i}') for fl in FIELDS} for i in range(N)}
for i in range(N):
    state[i].update(zip(('qw', 'qx', 'qy', 'qz'), orient.register_quat(br, i)))
    cur[i].update((k, state[i][k]) for k in ('qw', 'qx', 'qy', 'qz'))
inp = br.prop
# (the eye stays EYEC below the ceiling: out of a ceiling portal it would be up to EYE above it, outside the room, a
# textured plane a few px from it, which Chrome renders stretched and shifted for the moment it takes to fall clear)
EYEC = 4.0
with br.level(L0):
    cyw, syw = p.let('cyw', cg.cos(inp('yt'))), p.let('syw', cg.sin(inp('yt')))
    cp_, sp_ = p.let('cph', cg.cos(inp('PT'))), p.let('sph', cg.sin(inp('PT')))
    # the roll (RL, rotateZ outermost: the view is Rz(RL) Rx(PT) Ry(yt)): a screen point is unrolled first
    cr_, sr_ = p.let('cro', cg.cos(inp('RL'))), p.let('sro', cg.sin(inp('RL')))
    me = state[PLAYER]
    eye = p.let3('ro', Vec3(me['x'] + inp('OX'), cg.max_(me['y'] - EYE + inp('OY'), -CEIL + EYEC), me['z'] + inp('OZ')))
    if SHOW:
        # (before the button the aim is the overview camera's: show.css draws the room from there. Its pitch and yaw
        # (from the player's start facing) and where it stands, the point it looks at backed off along its forward)
        iv = inp('iv')
        _a, _b = SHOW_CAM['pitch'], SCENES[LV.name]['yo'] + SHOW_CAM['yaw']
        _o = [SHOW_CAM['at'][0] - SHOW_CAM['d'] * math.cos(_a) * math.sin(_b),
              SHOW_CAM['at'][1] + SHOW_CAM['d'] * math.sin(_a), SHOW_CAM['at'][2] + SHOW_CAM['d'] * math.cos(_a) * math.cos(_b)]
        mixv = lambda c, live_: iv * round(c, 9) + (1 - iv) * live_
        cyw, syw = p.let('vcyw', mixv(math.cos(_b), cyw)), p.let('vsyw', mixv(math.sin(_b), syw))
        cp_, sp_ = p.let('vcph', mixv(math.cos(_a), cp_)), p.let('vsph', mixv(math.sin(_a), sp_))
        cr_, sr_ = p.let('vcro', mixv(1, cr_)), p.let('vsro', (1 - iv) * sr_)
        eye = p.let3('vro', Vec3(*(mixv(_o[k], eye[k]) for k in range(3))))
    # (touch: through the last tap on the view, or the centre once fire was pressed: #LT's touch block)
    ax_, ay_ = inp('sx'), inp('sy')
    sxr = p.let('sxr', ax_ * cr_ + ay_ * sr_)
    syr = p.let('syr', ay_ * cr_ - ax_ * sr_)
    foc = (iv * SHOW_CAM['f'] + (1 - iv) * PERSP) if SHOW else PERSP     # (the focal length: the show's camera's before the button)
    rz1 = p.let('rz1', -syr * sp_ - foc * cp_)
    aim = p.let3('rd', Vec3(sxr * cyw - rz1 * syw, syr * cp_ - foc * sp_, sxr * syw + rz1 * cyw))
    aim_len = p.let('rdl', cg.norm(aim))
    aim_unit = p.let3('rn', aim / aim_len)

# ---- predict + rotation matrices + broadphase (L0) ------------------------------
damp = 1 - LIN_DAMP * STEP
gravity = Vec3(0, inp('gy'), 0)
for i, b in enumerate(BODIES):
    c = state[i]
    v, w, at = (Vec3(*(c[k + a] for a in 'xyz')) for k in ('v', 'w', ''))
    awake = br.prop(f'ac{i}')
    with br.level(L0), p.when(awake):
        if i == PLAYER:
            # walking: the velocity eases toward the walk along the facing, so the two steps of a frame move the same
            # in sum. Flung faster than walking (a portal exit), the player keeps the momentum and steers only a little
            # until it has slowed down. In the air (a fall, a portal's exit) it keeps its velocity and the walk only
            # steers it (AIRC). (forward fW, -1...1)
            fW, fX = inp('fW'), inp('fX')
            pace = WALKV / cg.max_(1, cg.hypot(fW, fX))
            walk_x = p.let('wvx', (fW * syw + fX * cyw) * pace)
            walk_z = p.let('wvz', (fX * syw - fW * cyw) * pace)
            # on the ground: on the floor, on a platform's top, or resting on a body below (near it, above its centre,
            # not moving up or down much); from the current state, so the flag needn't wait for this step's contacts
            rr = b['r']
            on = [c['y'] + (rr + 4) > 0]
            on += [p.prop(f'zs{s_}g{i}', FLAG) for s_ in SL(i)]     # (on a slot's platform's top: plat_face())
            for j, bj in enumerate(BODIES):
                if j != i:
                    cj = state[j]
                    on.append((rr + bj['R'] + 4 - cg.norm(at - Vec3(cj['x'], cj['y'], cj['z'])) > 0)
                              * (cj['y'] - c['y'] - 5 > 0) * (60 - cg.abs_(c['vy']) > 0))
            ground = p.let('gnd', cg.min_(1, cg.sum_(on)), kind=FLAG)
            speed = cg.hypot(c['vx'], c['vz'])
            ease = p.let('wka', ground * (0.5 - 0.48 * cg.clamp(0, (speed - 450) / 200, 1))
                         + (1 - ground) * AIRC * cg.sign(cg.abs_(fW) + cg.abs_(fX)))
            vel = p.let3(f'u{i}', Vec3((c['vx'] + (walk_x - c['vx']) * ease) * damp,
                                       (c['vy'] + inp('gy') * STEP) * damp,
                                       (c['vz'] + (walk_z - c['vz']) * ease) * damp))
            om = ZERO3
        else:
            vel = p.let3(f'u{i}', (v + gravity * STEP) * damp)
    if i != PLAYER:
        # held by the tractor: the spring's acceleration instead of gravity; the press that lets go launches it
        launch = inp('ln')
        with br.level(L0), p.when(br.prop('GIr'), i + 1, overrides=True):
            p.let3(f'u{i}', (v + Vec3(*(p.prop(f'ga{a}') for a in 'xyz')) * STEP) * damp * (1 - launch)
                   + Vec3(*(p.prop(f'gl{a}') for a in 'xyz')) * (launch * LAUNCH))     # (ga, gl: the tractor's)
        with br.level(L0), p.when(awake):
            om = p.let3(f'o{i}', w * (1 - ANG_DAMP * STEP))
        with br.level(L0), p.when(br.prop('GIr'), i + 1, overrides=True):
            p.let3(f'o{i}', w * (1 - (ANG_DAMP + 10) * STEP))
    with br.level(L0):
        with p.when(awake):
            pos = p.let3(f'p{i}', at + vel * STEP)
        with p.when(awake, 0):
            p.let3(f'p{i}', at)
    q, col = predict_orientation(M, i, c, om)
    B[i] = dict(v=vel, o=om, p=pos, q=q, **({'col': col} if col else {}))

# (text for the string code below, until it is ported too)


# ---- portal holes (L0): a body inside a portal's ellipse doesn't touch that portal's plane ----------------
def held(i):
    """1 while body i is held by the tractor"""
    return is_int(inp('GIr'), i + 1)


def in_ellipse(u, v):
    """1 if (u, v) in a portal's frame is inside its ellipse"""
    return 1 - cg.pow_(u / PW, 2) - cg.pow_(v / PH, 2) > 0


def hole(i, pl):
    """1 while body i's (predicted) centre is inside a portal on the plane group pl and both portals are placed (awake bodies)"""
    pos = B[i]['p']
    terms = []
    for P in 'AB':
        d = pos - portal_centre(P)
        on = lambda k: inp(f'o{P}{k}')
        if pl in 'FC':      # the floor, the ceiling
            terms.append(on(1 if pl == 'F' else 2) * in_ellipse(d.x, d.z))
        elif pl == 'X':     # the wall facing -x, the one facing +x
            terms.append((on(3) * cg.max_(0, -cg.sign(pos.x)) + on(4) * cg.max_(0, cg.sign(pos.x))) * in_ellipse(d.z, d.y))
        else:
            terms.append((on(5) * cg.max_(0, -cg.sign(pos.z)) + on(6) * cg.max_(0, cg.sign(pos.z))) * in_ellipse(d.x, d.y))
    # (gated on the body being awake, like the plane flag that reads it, not on pp alone: computed for every body
    # while both portals were placed, it was 40 props of pow() on every pass with everything asleep but the player)
    with br.level(L0), p.when(br.prop(f'ac{i}')):
        return p.let(f'ho{i}{pl}', inp('pp') * cg.min_(1, cg.sum_(terms)), kind=FLAG)


_pf = {}


# ---- platform slots ------------------------------------------------------------------------------------------
# A body is near platform k while its centre is within the block grown by its bounding radius + NEARM (one step's
# travel and more, at the speeds bodies reach): only then can it touch it this step. On #LW (#LM with ZNAMES, though
# solver/flags.py calls #LM a stage with no declarations; above #L0, from the state read back on #LS, so #L0's rules
# can select on it), for each awake body: sla<i> the highest-numbered platform
# it is near (1-based; 0 none), slb<i> the highest below that, and so on (NSLOT slots). #L0 then declares each slot's
# face props from a rule per platform (gated on sl<s><i> = k), the platform's numbers written in: a platform costs a
# term per slot prop and a rule test per slot and body, instead of a plane group per body (~50 props, rules).
# A level with many blocks (more than ZMIN) names each slot's platform for #L0 (slot_names). (Tried and dropped:
# cutting the floor into a grid of cells and testing only the blocks near a body's cell, picked by a nested if() on
# the cell: #LW got dearer, not cheaper. Chrome substitutes every var() in every branch of an if(), taken or not, and
# each block's near test (3 var()s) sat in the branches of every cell it reaches: more var()s than testing all 41
# blocks.)
ZMIN = int(os.environ.get('ZMIN', 8))
ZNAMES = len(PLATS) > ZMIN and os.environ.get('ZNAMES', '1') == '1'     # (ZNAMES=0: the style() rules)
for i in range(N):
    c, m = state[i], near_m(i)
    near = [(pt['hx'] + m - cg.abs_(c['x'] - pt['x']) > 0) * (pt['hz'] + m - cg.abs_(c['z'] - pt['z']) > 0)
            * ((pt['top'] - pt['bot']) / 2 + m - cg.abs_(c['y'] + (ptop(k) + pbot(k)) / 2) > 0) for k, pt in enumerate(PLATS)]
    # (slot a: the highest-numbered platform it's near; each next slot the highest below the slot before)
    above = None
    # (with slot names on #LM, #LW's parent, so that Firefox's fallback for slot_names' if() (ffcompat's parent kind:
    # a rule per platform, gated by style() on the parent) names them in the same pass; Chrome: the same, one element up)
    with p.stage('LM' if ZNAMES else 'LW'), p.when(br.prop(f'ac{i}')):
        for s_ in SL(i):
            below = (lambda k: 1) if above is None else (lambda k, q=above: q - (k + 1) > 0)
            above = flags.let(br, f'sl{s_}{i}', cg.max_(0, *((k + 1) * near[k] * below(k) for k in range(len(PLATS)))), INTEGER)


def slot_names(i):
    """(ZNAMES: #LW also names body i's slots' platforms, y<i><s><k>, a container name it carries (--A<i>), so that
    #L0's rule for platform k in that slot is a name test (~0.2 us) instead of a name and a style() test (~1 us, while
    the body is awake): an if() over the platforms, 0 (none near: the usual) first; its branches hold no var(), so
    substituting them is cheap. (rooms, all bodies moving: #LW + #L0 from 41-43% of a pass to 37-41%))"""
    out = [f"--yn{s_}{i}:if(style(--sl{s_}{i}: 0): q; {'; '.join(f'style(--sl{s_}{i}: {k + 1}): y{i}{s_}{k + 1}' for k in range(len(PLATS)))}; else: q)"
           for s_ in SL(i)]
    return ';'.join(out + [f"--A{i}:b{i} {' '.join(f'var(--yn{s_}{i})' for s_ in SL(i))}"])


def plat_face(i, s_):
    """slot s_'s face that body i is at (props on L0, one rule per platform: gated on sl<s_><i> = k + 1): its normal,
    its depth d0 = n . (P0 - p) and whether it holds the body (h): the top while the centre is over it and above it, or
    was as the step began (so a body below passes up through a ledge and lands on it, and one falling fast doesn't pass
    down through it), else the side the centre is furthest out past (an x side or a z side), while the centre is below
    the top, above the bottom (bottom - R), within the face's extent plus half the body's radius, and no more than PDS
    inside the block. With no platform in the slot no rule applies: every prop is 0 (a 0 normal, d0 0, not held). The
    player's ground flag on the slot's top (g, for gnd) too."""
    if (i, s_) in _pf:
        return _pf[(i, s_)]
    pos, R = B[i]['p'], BODIES[i]['R']
    name = lambda n: f'zs{s_}{n}{i}'
    for k, pt in enumerate(PLATS):
        with br.level(L0), p.when(br.prop(f'sl{s_}{i}'), k + 1):
            T_, U_ = ptop(k), pbot(k)     # (the top's and the bottom's heights)
            dx, dz = pos.x - pt['x'], pos.z - pt['z']
            ox = p.let(name('x'), cg.abs_(dx) - pt['hx'])     # how far out past the x sides, the z sides
            oz = p.let(name('z'), cg.abs_(dz) - pt['hz'])
            # (falling faster than its radius a step, 1,320 px/s for the player at RATE 60, it's past the top when first seen)
            above = cg.min_(pos.y, state[i]['y'])
            top = p.let(name('t'), (-ox > 0) * (-oz > 0) * (-T_ + 2 - above > 0), kind=FLAG)
            x_side = p.let(name('s'), ox - oz > 0, kind=FLAG)
            normal = Vec3(p.let(name('a0'), (1 - top) * x_side * cg.sign(dx), kind=NUMBER),
                          p.let(name('a1'), -top, kind=NUMBER),
                          p.let(name('a2'), (1 - top) * (1 - x_side) * cg.sign(dz), kind=NUMBER))
            d0 = p.let(name('d'), top * (T_ + pos.y) - (1 - top) * (x_side * ox + (1 - x_side) * oz))
            either = lambda on_x, on_z: x_side * on_x + (1 - x_side) * on_z
            side = ((1 - top) * (pos.y + (T_ - 2) > 0) * (-U_ + R - pos.y > 0)
                    * either(0.5 * R - oz > 0, 0.5 * R - ox > 0) * either(ox + PDS > 0, oz + PDS > 0))
            holds = p.let(name('h'), top + side, kind=FLAG)
            if i == PLAYER:
                # on the ground: on this platform's top (from the current state, as gnd's other terms)
                c, rr = state[i], BODIES[i]['r']
                p.let(name('g'), (pt['hx'] - cg.abs_(c['x'] - pt['x']) > 0) * (pt['hz'] - cg.abs_(c['z'] - pt['z']) > 0)
                      * (4 - cg.abs_(c['y'] + (T_ + rr)) > 0), kind=FLAG)
    _pf[(i, s_)] = (normal, d0, holds, top)
    return _pf[(i, s_)]


for i in range(N):
    for s_ in SL(i):
        g.reg(f'sl{s_}{i}', syntax='<integer>')


def plat_ball(i, s_):
    """the same for a ball (not the player): the block's nearest point to its centre, so a corner holds it as an edge or a
    face does; from below it, only sideways. A centre inside the block goes out as the player does (plat_face)."""
    pos, r = B[i]['p'], BODIES[i]['r']
    name = lambda n: f'zs{s_}{n}{i}'
    for k, pt in enumerate(PLATS):
        with br.level(L0), p.when(br.prop(f'sl{s_}{i}'), k + 1):
            T_, U_ = ptop(k), pbot(k)
            dx, dz = pos.x - pt['x'], pos.z - pt['z']
            ex = p.let(name('x'), dx - cg.clamp(-1 * pt['hx'], dx, pt['hx']))      # from the nearest point to the centre
            ez = p.let(name('z'), dz - cg.clamp(-1 * pt['hz'], dz, pt['hz']))
            up = cg.min_(0, pos.y + T_)
            across = p.let(name('u'), cg.hypot(ex, ez))
            top = p.let(name('t'), (1 - cg.sign(across)) * (-T_ + 2 - cg.min_(pos.y, state[i]['y']) > 0), kind=FLAG)
            far = p.let(name('v'), cg.hypot(across, up, cg.max_(0, pos.y + U_)))
            beside = p.let(name('o'), cg.sign(across), kind=FLAG)
            ox, oz = cg.abs_(dx) - pt['hx'], cg.abs_(dz) - pt['hz']       # (inside: the nearest side, if it's near)
            x_side = p.let(name('s'), ox - oz > 0, kind=FLAG)
            inside = 1 - beside - top
            length = p.let(name('l'), cg.max_(cg.hypot(across, up), 0.000001))
            normal = Vec3(p.let(name('a0'), beside * ex / length + inside * x_side * cg.sign(dx), kind=NUMBER),
                          p.let(name('a1'), beside * up / length - top, kind=NUMBER),
                          p.let(name('a2'), beside * ez / length + inside * (1 - x_side) * cg.sign(dz), kind=NUMBER))
            d0 = p.let(name('d'), top * (T_ + pos.y) - beside * far - inside * cg.max_(ox, oz))
            holds = p.let(name('h'), cg.max_(top, beside, (-U_ - pos.y > 0) * (cg.max_(ox, oz) + PDS > 0)), kind=FLAG)
    _pf[(i, s_)] = (normal, d0, holds, top)


def plat_box(i, s_):
    """the same for a box: two boxes' separating axes, the block's sides and the body's own faces. The one they overlap least
    along is the contact's normal: the top while the body's centre is over it, a side, or a face of the body's that an edge
    or a corner of the block is under. And the block's part of the contact patch (Narrowphase.plane_box: where the body may
    be held), from the body's centre: the whole face, or the edge or the corner."""
    pos, half = B[i]['p'], BODIES[i]['h']
    axes = [br.read3(a) for a in B[i]['col']]
    name = lambda n: f'zs{s_}{n}{i}'
    for k, pt in enumerate(PLATS):
        with br.level(L0), p.when(br.prop(f'sl{s_}{i}'), k + 1):
            T_, U_ = ptop(k), pbot(k)
            H = (pt['hx'], 0.5 * (T_ - U_), pt['hz'])
            to = Vec3(*(p.let(name(f'c{c}'), v) for c, v in zip('xyz', (pt['x'] - pos.x, -0.5 * (T_ + U_) - pos.y, pt['z'] - pos.z))))
            r = [p.let(name(f'r{c}'), cg.sum_(h * cg.abs_(a[u]) for h, a in zip(half, axes))) for u, c in enumerate('xyz')]
            # how far they overlap along the block's axes (the top: what is below it), and along the body's own
            vx = p.let(name('x'), H[0] + r[0] - cg.abs_(to.x))
            vz = p.let(name('z'), H[2] + r[2] - cg.abs_(to.z))
            vy = p.let(name('y'), r[1] + pos.y + T_)
            at = [p.let(name(f'm{j}'), cg.dot(a, to)) for j, a in enumerate(axes)]
            own = [p.let(name(f'w{j}'), h + cg.sum_(hu * cg.abs_(c) for hu, c in zip(H, a)) - cg.abs_(m)) for j, (h, a, m) in enumerate(zip(half, axes, at))]
            over = (H[0] - cg.abs_(to.x) > 0) * (H[2] - cg.abs_(to.z) > 0)
            over = p.let(name('u'), over, kind=FLAG)
            high = p.let(name('v'), -T_ + 2 - cg.min_(pos.y, state[i]['y']) > 0, kind=FLAG)
            top = p.let(name('t'), high * cg.max_(over, cg.min_(vx, vz) - vy > 0), kind=FLAG)
            x_side = p.let(name('s'), vz - vx > 0, kind=FLAG)
            least = p.let(name('l'), top * vy + (1 - top) * cg.min_(vx, vz))
            f0 = p.let(name('f0'), cg.min_(own[1], own[2]) - own[0] > 0, kind=FLAG)
            f1 = p.let(name('f1'), (1 - f0) * (own[2] - own[1] > 0), kind=FLAG)
            f = (f0, f1, 1 - f0 - f1)
            mine = Vec3(*(p.let(name(f'n{c}'), -1 * cg.sum_(fj * cg.sign(m) * a[u] for fj, m, a in zip(f, at, axes))) for u, c in enumerate('xyz')))
            w = p.let(name('w'), cg.min_(*own))
            edge = p.let(name('e'), (1 - over) * (least - w - 0.5 > 0) * (0.1 - mine.y > 0), kind=FLAG)
            normal = Vec3(p.let(name('a0'), edge * mine.x - (1 - edge) * (1 - top) * x_side * cg.sign(to.x), kind=NUMBER),
                          p.let(name('a1'), edge * mine.y - (1 - edge) * top, kind=NUMBER),
                          p.let(name('a2'), edge * mine.z - (1 - edge) * (1 - top) * (1 - x_side) * cg.sign(to.z), kind=NUMBER))
            d0 = p.let(name('d'), edge * (w - cg.sum_(fj * h for fj, h in zip(f, half)))
                       + (1 - edge) * (top * (pos.y + T_) + (1 - top) * (x_side * (vx - r[0]) + (1 - x_side) * (vz - r[2]))))
            near = cg.max_(cg.abs_(to.x) - H[0], cg.abs_(to.z) - H[2]) + PDS > 0
            holds = p.let(name('h'), (cg.min_(vx, vz, vy, w, r[1] - U_ - pos.y) > 0) * cg.max_(top, near), kind=FLAG)
            s_u = [cg.min_(1, 10 * cg.abs_(c)) for c in normal]
            place = Vec3(*(p.let(name(f'p{c}'), t + cg.sign(n) * hu * su) for c, t, n, hu, su in zip('xyz', to, normal, H, s_u)))
            size = Vec3(*(p.let(name(f'q{c}'), hu * (1 - su)) for c, hu, su in zip('xyz', H, s_u)))
            block = [p.let(name(f'k{c}'), hu, kind=NUMBER, keep=True) for c, hu in zip('xyz', H)]
    # (two edges can part them where no face does, by up to 20 px: worked out where the rest says they touch)
    block = tuple(p.prop(name(f'k{c}'), NUMBER) for c in 'xyz')
    gap = Narrowphase.edge_gap(SimpleNamespace(half=half), SimpleNamespace(half=block), axes, at)
    _pf[(i, s_)] = (normal, d0, holds, top, place, size, gap)


def plat_contact(i, s_):
    """slot s_'s contact with body i: (normal, depth, held, on top[, the block's patch: its centre, its half sizes])"""
    if (i, s_) not in _pf and i != PLAYER and EDGES:
        (plat_box if BODIES[i]['k'] == 'box' else plat_ball)(i, s_)
    return _pf[(i, s_)] if (i, s_) in _pf else plat_face(i, s_)


EDGES = os.environ.get('EDGES', '1') == '1'
M.DYN = {f'P{s_}': (lambda i, s_=s_: (lambda c: c[:2] + c[4:])(plat_contact(i, s_)) if s_ in SL(i) else None) for s_ in SLOTS}     # (None: no such slot)


def plat_hole(i, s_):
    """1 while body i's (predicted) centre is over a portal on its slot s_'s platform's top (both portals placed): the
    top doesn't hold it there. With portals on blocks' sides (PSIDE_OF): over a portal on the slot's face, whichever it
    is (the face's normal is the portal's, the centre inside its ellipse in its own frame)"""
    pos = B[i]['p']
    same = lambda P: 1 - cg.min_(1, cg.abs_(inp(f'g{P}') - br.prop(f'sl{s_}{i}')))
    if not PSIDE_OF:
        terms = [same(P) * in_ellipse(pos.x - inp(f'P{P}x'), pos.z - inp(f'P{P}z')) for P in 'AB']
    else:
        normal = plat_contact(i, s_)[0]
        terms = [same(P) * (cg.dot(normal, frame(P, 'n')) - 0.5 > 0)
                 * in_ellipse(*(cg.dot(pos - portal_centre(P), frame(P, v)) for v in 'tb')) for P in 'AB']
    return inp('pp') * cg.min_(1, cg.sum_(terms))


def plane_mask(i, pl):
    if pl in RIMG:
        return None
    if SHOW and i == PLAYER and pl in ('X', 'Z'):     # (the show: outside the tray, no walls until the room is whole)
        return cg.max_(hole(i, pl), 0.999 - br.prop('rx') > 0)
    if pl in ('F', 'C', 'X', 'Z'):
        return hole(i, pl)
    holds, top = plat_contact(i, pl[1:])[2:4]
    if PSIDE_OF:        # (the hole on whichever face the slot is at: plat_hole checks the face)
        return 1 - holds * (1 - plat_hole(i, pl[1:]))
    return 1 - holds * (1 - top * plat_hole(i, pl[1:]))


# ---- portal maps --------------------------------------------------------------------------------------------
# Through portal P to Q: a point with coordinates (a, b, c) in P's frame (t, b, n about its centre) goes to
# cQ - a tQ + b bQ - c nQ (the teleport's map, the rotation by 180 degrees about b between the two frames).
PORT = (('A', 'B', 1, 2), ('B', 'A', 2, 1))      # (P, Q, P's GT code, Q's)


def portal_centre(P):
    return Vec3(*(inp(f'P{P}{c}') for c in 'xyz'))


def frame(P, v):
    """portal P's frame vector v: t (in-plane, the ellipse's width), b (its height), n (into the room)"""
    return Vec3(*(inp(f'{P}{v}{c}') for c in 'xyz'))


def carry_dir(Q, a, b, c):
    """a direction with components (a, b, c) in a portal's frame, out of the other portal Q (the teleport's map)"""
    return frame(Q, 't') * -a + frame(Q, 'b') * b - frame(Q, 'n') * c


def carry(P, Q, pt):
    """the point pt carried through portal P to Q"""
    rel = pt - portal_centre(P)
    return portal_centre(Q) + carry_dir(Q, *(cg.dot(rel, frame(P, v)) for v in 'tbn'))


# ---- portal rims (L0 flags, contacts in the plane batch) ----------------------------------------------------------
# The surface around a portal's hole is solid, and so is the hole's edge. While a body's centre is inside a portal's ellipse (where the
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


def is_int(x, k):
    """1 if the integer x is k"""
    return 1 - cg.min_(1, cg.abs_(x - k))


def rim_near(i):
    """body i's L0 rim flag (centre inside a placed portal's ellipse, near its plane) and which portal (1: A, 0: B)"""
    if i not in _rn:
        pos, R = B[i]['p'], BODIES[i]['R']
        near = []
        with br.level(L0), p.when(br.prop(f'ac{i}')):
            for P in 'AB':
                a, b_, c = (p.let(f'rm{v}{P}{i}', cg.dot(pos - portal_centre(P), frame(P, v))) for v in 'tbn')
                near.append(p.let(f'rmk{P}{i}', inp('pp') * in_ellipse(a, b_) * (R + RIMM - cg.abs_(c) > 0), kind=FLAG))
            _rn[i] = (p.let(f'rmf{i}', cg.min_(1, near[0] + near[1]), kind=FLAG), near[0])
    return _rn[i]


_rs = {}


def rim_sel(i, LP):
    """the nearer portal's quantities for body i (LP, while its rim flag is on): the centre's (a, b, c) in its frame,
    its frame (t, b, n), and for a box each axis k's components along them"""
    if i not in _rs:
        near, sA = rim_near(i)
        sel = lambda ea, eb: sA * ea + (1 - sA) * eb
        S = {'sA': sA}
        with br.level(LP), p.when(near):
            for v in 'tbn':
                S[v] = p.let(f'rs{v}{i}', sel(br.prop(f'rm{v}A{i}'), br.prop(f'rm{v}B{i}')))
            for v in 'tbn':
                S[v + 'v'] = Vec3(*(p.let(f'rs{v}{c}{i}', sel(inp(f'A{v}{c}'), inp(f'B{v}{c}'))) for c in 'xyz'))
            if BODIES[i]['k'] == 'box':
                for v in 'tbn':
                    S['c' + v] = [p.let(f'rc{v}{k}{i}', cg.dot(axis, S[v + 'v'])) for k, axis in enumerate(B[i]['col'])]
        _rs[i] = S
    return _rs[i]


_rw = {}


def rim_wall(i, LP):
    """1 if body i's nearer portal is on a wall (its rim gives way near the floor: RIMF)"""
    if i not in _rw:
        S = rim_sel(i, LP)
        with br.level(LP), p.when(rim_near(i)[0]):
            _rw[i] = p.let(f'rmw{i}', 1 - cg.abs_(S['nv'].y))
    return _rw[i]


def rim_flag(i):
    return None if i == PLAYER else rim_near(i)[0]


def rim_contacts(i, LP, gate):
    return ([rim_H(i, LP, gate)] if BODIES[i]['k'] == 'box' else []) + [rim_R(i, LP, gate, 1), rim_R(i, LP, gate, -1)]


def rim_H(i, LP, gate):
    S = rim_sel(i, LP)
    half, axes, pos = BODIES[i]['h'], B[i]['col'], B[i]['p']
    a, b_, c = S['t'], S['b'], S['n']
    with br.level(LP), p.when(br.prop(gate)):
        let = lambda n, e, kind=None: p.let(f'rh{n}{i}', e, kind=kind)
        side = let('s', 1 - 2 * (-c > 0))       # the centre's side: +1 in front
        D = let('D', RIMD + 1.5 * STEP * cg.abs_(cg.dot(B[i]['v'], S['nv'])))
        # on a platform's top, its footprint (the selected portal's platform; none on the room's surfaces); only the
        # blocks a portal can be on (PBLK); on a side, the block's footprint again: the corners that reach into it
        blocks = [PLATS[k] for k in PBLK]
        on = [is_int(S['sA'] * inp('gA') + (1 - S['sA']) * inp('gB'), k + 1) for k in PBLK]
        on_any = let('pg', cg.sum_(on))
        fx = let('px', cg.sum_(o * pt['x'] for o, pt in zip(on, blocks)))
        fz = let('pz', cg.sum_(o * pt['z'] for o, pt in zip(on, blocks)))
        fhx = let('hx', cg.sum_(o * pt['hx'] for o, pt in zip(on, blocks)) + (1 - on_any) * 100000)
        fhz = let('hz', cg.sum_(o * pt['hz'] for o, pt in zip(on, blocks)) + (1 - on_any) * 100000)
    wall = rim_wall(i, LP)
    with br.level(LP), p.when(br.prop(gate)):
        pens, weights = [], []
        for j, signs in enumerate(CORN):
            sc = [s_ * h for s_, h in zip(signs, half)]
            corner = pos + sum_vec(axis * s for axis, s in zip(axes, sc))
            aj = a + cg.sum_(s * x for s, x in zip(sc, S['ct']))
            bj = b_ + cg.sum_(s * x for s, x in zip(sc, S['cb']))
            pen = let(f'q{j}', -side * (c + cg.sum_(s * x for s, x in zip(sc, S['cn']))))
            act = let(f'a{j}', (cg.pow_(aj / PW, 2) + cg.pow_(bj / PH, 2) - 1 > 0) * (pen > 0) * (D - pen > 0)
                      * (fhx - cg.abs_(corner.x - fx) > 0) * (fhz - cg.abs_(corner.z - fz) > 0)
                      * (1 - wall * (corner.y + RIMF > 0)), kind=FLAG)
            pens.append(act * pen)
            weights.append(let(f'w{j}', act * (PATCHC + pen)))
        depth = let('d', cg.max_(*pens))
        total = let('W', cg.max_(cg.sum_(weights), 0.000001))
    Sk = [cg.sum_(signs[k] * w for signs, w in zip(CORN, weights)) for k in range(3)]
    offset = sum_vec(axes[k] * (half[k] * Sk[k]) for k in range(3)) / total
    return depth, S['nv'] * side, offset


def rim_R(i, LP, gate, side):
    """the rim point nearest the centre (side 1) or opposite it (side -1, through the middle: a body lying across the
    hole rests on both), against the body: (depth, normal, offset)"""
    S = rim_sel(i, LP)
    tag = 'p' if side > 0 else 'm'
    a, b_, c = S['t'], S['b'], S['n']
    pos = B[i]['p']
    with br.level(LP), p.when(br.prop(gate)):
        let = lambda n, e, kind=None: p.let(f'rr{tag}{n}{i}', e, kind=kind)
        if side > 0:
            # (a hair along t keeps the middle from projecting onto itself: from there the nearest rim point is (PW, 0))
            rho = p.let(f'rro{i}', cg.max_(cg.hypot((a + 0.001) / PW, b_ / PH), 0.000001))
            qa, qb = p.let(f'rrqa{i}', (a + 0.001) / rho), p.let(f'rrqb{i}', b_ / rho)
        else:
            qa, qb = -br.prop(f'rrqa{i}'), -br.prop(f'rrqb{i}')
        da, db = let('a', qa - a), let('b', qb - b_)
        # the rim point relative to the centre: da t + db b - c n
        d = Vec3(*(let(f'v{cc}', da * S['tv'][k] + db * S['bv'][k] - c * S['nv'][k]) for k, cc in enumerate('xyz')))
        if BODIES[i]['k'] == 'box':
            half, axes = BODIES[i]['h'], B[i]['col']
            loc = [let(f'l{k}', da * S['ct'][k] + db * S['cb'][k] - c * S['cn'][k]) for k in range(3)]
            pen = [half[k] - cg.abs_(loc[k]) for k in range(3)]
            fx = let('fx', cg.min_(pen[1], pen[2]) - pen[0] > 0, kind=NUMBER)
            fy = let('fy', (1 - fx) * (pen[2] - pen[1] > 0), kind=NUMBER)
            face = (fx, fy, 1 - fx - fy)
            depth = let('d', cg.min_(*pen))
            n = Vec3(*(let(f'n{cc}', cg.sum_(-face[k] * cg.sign(loc[k]) * axes[k][m] for k in range(3)))
                       for m, cc in enumerate('xyz')))
        else:
            dist = let('r', cg.max_(cg.norm(Vec3(da, db, c)), 0.000001))
            depth = BODIES[i]['r'] - dist
            n = -d / dist
        # Where the rim meets another surface the body touches (a wall portal's bottom on the floor), both would push
        # the same way from the same state, and their pushes add up (the plane batch sums a body's groups): the body
        # hopped and never slept. The rim gives way by how much its normal agrees with each room plane in touch.
        planes = {'F': Vec3(0, -1, 0), 'C': Vec3(0, 1, 0), 'X': Vec3(-cg.sign(pos.x), 0, 0), 'Z': Vec3(0, 0, -cg.sign(pos.z))}
        give = 1
        for q, nq in planes.items():
            give = give * (1 - br.prop(f'nw{i}{q}') * cg.max_(0, cg.dot(n, nq)))
    low = 1 - rim_wall(i, LP) * (pos.y + d.y + RIMF > 0)
    with br.level(LP), p.when(br.prop(gate)):
        return p.let(f'rr{tag}k{i}', give * low * depth), n, d


M.CUSTOM = {'R': (rim_flag, rim_contacts)}
# (a body keeps only the speed it moved by: solver/state.py. Here a cube can lean on a ledge and a wall, and never slept.
# Not in css-physics: 1-5% of a step, and what its stacks gain by it isn't worth that; docs/HISTORY.md there)
M.KEEPS = 1.5

# (rigid3d.py: plane and pair flags, the holes and the platforms masking plane contacts, the rims; digests)
groups = broadphase(M, plane_mask, PLANE_GROUPS + RIMG)


def by_portal(here, through_a, through_b):
    """here, or as seen through portal A or B (the held body's GTr: 0, 1, 2)"""
    GTr = inp('GTr')
    return here * is_int(GTr, 0) + through_a * is_int(GTr, 1) + through_b * is_int(GTr, 2)


MISS = 1000000000

# ---- tractor gun (L0) ---------------------------------------------------------------
# Picking (pk: the first live pass of a press with weapon 0 and nothing held) ray-casts every body but the player
# once, as css-physics's pick does, and latches the nearest hit within RANGE (GI = index + 1; 0: nothing).
picking = br.prop('pk')
hits, axes = ray_cast(M, eye, aim, ('pk', 1), skip={PLAYER})
# Reaching through a portal: the ray meets portal P's plane from its front at tP, inside its ellipse (both portals
# placed), and goes on through it: a second ray, from the eye carried through P to the other portal Q in the carried
# direction (the same length, so its t's are the first ray's), is cast again (its own props, the boxes' axes reused).
# The nearer hit of the two takes the pick; one on the second ray is held through that portal (GT). A body halfway
# through a portal is seen in four parts, each on one ray: on the first, in front of P (itself) and behind P (seen as
# its ghost in P's window); on the second, behind Q (its ghost sticking out of P) and in front of Q (seen through P's
# window). So a hit behind a portal's plane counts only for a body near that portal (its centre inside an ellipse,
# within its radius of the plane: anything else behind a plane is under a platform). (Started at Q's plane, the second
# ray couldn't pick a body resting halfway through a portal: it started inside it.)
with br.level(L0), p.when(picking):
    near = {}
    for i, b in enumerate(BODIES):
        if i != PLAYER:
            rel = [Vec3(*(state[i][a_] for a_ in 'xyz')) - portal_centre(P) for P in 'AB']
            near[i] = p.let(f'gnr{i}', inp('pp') * cg.min_(1, cg.sum_(
                in_ellipse(cg.dot(r, frame(P, 't')), cg.dot(r, frame(P, 'b'))) * (b['R'] + 2 - cg.abs_(cg.dot(r, frame(P, 'n'))) > 0)
                for P, r in zip('AB', rel))), kind=FLAG)
    through, eyes, dirs = [], [], []
    for P, Q, _, _ in PORT:
        nP = frame(P, 'n')
        dn = p.let(f'rq{P}d', cg.dot(aim, nP))
        tt = p.let(f'rq{P}t', cg.dot(portal_centre(P) - eye, nP) / cg.min_(-0.000001, dn))
        rel = eye + aim * tt - portal_centre(P)
        u, v = p.let(f'rq{P}u', cg.dot(rel, frame(P, 't'))), p.let(f'rq{P}v', cg.dot(rel, frame(P, 'b')))
        ok = p.let(f'rq{P}k', inp('pp') * (-dn > 0) * (tt > 0) * in_ellipse(u, v), kind=FLAG)
        through.append(p.let(f'rq{P}h', ok * tt + (1 - ok) * MISS))
        # the eye carried through P: the hit carried, backed off along the carried direction by the first ray's length
        dirs.append(carry_dir(Q, cg.dot(aim, frame(P, 't')), cg.dot(aim, frame(P, 'b')), dn))
        eyes.append(portal_centre(Q) + carry_dir(Q, u, v, 0) - dirs[-1] * tt)
    t_portal = p.let('rqt', cg.min_(*through))
    via_a = p.let('rqa', through[1] - through[0] > 0, kind=FLAG)        # (A is the nearer)
    via_any = p.let('rqy', 100000000 - t_portal > 0, kind=FLAG)        # (the ray goes through a portal)
    eye2 = p.let3('rqo', eyes[0] * via_a + eyes[1] * (1 - via_a))
    aim2 = p.let3('rqe', dirs[0] * via_a + dirs[1] * (1 - via_a))
hits2, _ = ray_cast(M, eye2, aim2, ('pk', 1), skip={PLAYER}, prefix='hq', axes=axes)
with br.level(L0), p.when(picking):
    # behind P's plane on the first ray, behind Q's on the second: only bodies near a portal
    t1 = {i: p.let(f'gtv{i}', t + (1 - near[i]) * (t - t_portal > 0) * MISS + (OFF[i] * MISS if i in OFF else 0)) for i, t in hits.items()}
    t2 = {i: p.let(f'rqv{i}', t + (1 - via_any * (1 - (1 - near[i]) * (t_portal - t > 0))) * MISS + (OFF[i] * MISS if i in OFF else 0))
          for i, t in hits2.items()}
    nearest, nearest2 = p.let('gtm', cg.min_(*t1.values())), p.let('rqm', cg.min_(*t2.values()))
    second = p.let('rqf', nearest - nearest2 > 0, kind=FLAG)     # the second ray's hit is the nearer
    reach = (inp('iv') * SHOW_RANGE + (1 - inp('iv')) * RANGE) if SHOW else RANGE
    hit1, hit2 = reach / aim_len - nearest > 0, reach / aim_len - nearest2 > 0
    pick1 = hit1 * cg.sum_((i + 1) * (nearest + 0.000001 - t > 0) for i, t in t1.items())
    pick2 = hit2 * cg.sum_((i + 1) * (nearest2 + 0.000001 - t > 0) for i, t in t2.items())
    p.let('gpick', (1 - second) * pick1 + second * pick2, kind=NUMBER)
    p.let('gpgt', second * hit2 * cg.sign(pick2) * (2 - via_a), kind=NUMBER)
# Holding (hd): the held body's state, declared by the one block whose index matches (css-physics's hold blocks)
for i, b in enumerate(BODIES):
    if i != PLAYER:
        c = state[i]
        with br.level(L0), p.when(br.prop('GIr'), i + 1):
            hold = {name: p.let(name, x, kind=NUMBER, keep=True) for name, x in
                    zip(('gpx', 'gpy', 'gpz', 'gvx', 'gvy', 'gvz', 'ghr'),
                        (c['x'], c['y'], c['z'], c['vx'], c['vy'], c['vz'], round(b['R'] + HOLD, 9)))}
with br.level(L0), p.when(br.prop('hd')):
    held_at, held_v = Vec3(hold['gpx'], hold['gpy'], hold['gpz']), Vec3(hold['gvx'], hold['gvy'], hold['gvz'])
    # held through portal P (GT): the aim point carried through P (pull it back out of the portal and the body comes
    # back through the other); the body itself is then seen through P, at its position carried back through Q
    # (the show's drag, before the button: at the distance it was picked from, GD)
    aim_at = eye + aim_unit * ((inp('iv') * inp('GD') + (1 - inp('iv')) * hold['ghr']) if SHOW else hold['ghr'])
    target = p.let3('gtg', by_portal(aim_at, carry('A', 'B', aim_at), carry('B', 'A', aim_at)))
    p.let3('ga', Vec3(*(cg.clamp(-TR_AMAX, TR_K * (t - x) - TR_C * v, TR_AMAX) for t, x, v in zip(target, held_at, held_v))))
    # the launch: along the aim, carried through that portal too
    p.let3('gl', by_portal(aim_unit, *(carry_dir(Q, *(cg.dot(aim_unit, frame(P, v)) for v in 'tbn')) for P, Q in (('A', 'B'), ('B', 'A')))))
    # the beam: the held body projected onto the screen (the same transform as .cam)
    rel = p.let3('gsn', by_portal(held_at, carry('B', 'A', held_at), carry('A', 'B', held_at))) - eye
    x1 = rel.x * cyw + rel.z * syw
    z1 = -rel.x * syw + rel.z * cyw
    y2 = rel.y * cp_ - z1 * sp_
    z2 = p.let('gz2', rel.y * sp_ + z1 * cp_)
    p.let('Ngsx', (x1 * cr_ - y2 * sr_) * PERSP / cg.max_(1, -z2))
    p.let('Ngsy', (x1 * sr_ + y2 * cr_) * PERSP / cg.max_(1, -z2))


# ---- rift gun (L0): the ray against the room's planes --------------------------------------------------
# (ps: the first live pass of a press with weapon 1 or 2.) The ray meets the plane of each axis it points
# towards; the nearest of the three is the surface hit (1 floor, 2 ceiling, 3/4 the walls at x = -+WX, 5/6
# at z = -+WZ). The centre is clamped so the ellipse stays whole on its surface (a wall portal at most touches
# the floor).
shot = br.prop('ps')     # (the props up to pbk, whether the shot lands, are computed on the shot's pass only)


def safe(d):
    """d, kept away from 0 with its sign (0 counts as positive)"""
    return cg.max_(cg.abs_(d), 0.000001) * (cg.sign(d) + 1 - cg.abs_(cg.sign(d)))


with br.level(L0), p.when(shot):
    ceil_y = p.let('pyp', -CEIL * (1 - (aim.y > 0)))
    tX = p.let('ptx', (cg.sign(aim.x) * WX - eye.x) / safe(aim.x))
    tY = p.let('pty', (ceil_y - eye.y) / safe(aim.y))
    tZ = p.let('ptz', (cg.sign(aim.z) * WZ - eye.z) / safe(aim.z))
    tM = p.let('ptm', cg.min_(tX, tY, tZ))
    ux = p.let('pux', tM + 0.000001 - tX > 0, kind=FLAG)
    uy = p.let('puy', (1 - ux) * (tM + 0.000001 - tY > 0), kind=FLAG)
    uz = 1 - ux - uy
    hit_at = eye + aim * tM
    surface = p.let('phs', ux * (3.5 + 0.5 * cg.sign(aim.x)) + uy * (1.5 - 0.5 * cg.sign(aim.y))
                    + uz * (5.5 + 0.5 * cg.sign(aim.z)), kind=NUMBER)
    reach_z = WZ - ux * PW - uy * PH - PMARG
    spot = {0: p.let('phx', ux * cg.sign(aim.x) * WX + (1 - ux) * cg.clamp(-WX + PW + PMARG, hit_at.x, WX - PW - PMARG)),
            1: p.let('phy', uy * ceil_y + (1 - uy) * cg.clamp(-CEIL + PH + PMARG, hit_at.y, -PH)
                     * (1 - (hit_at.y + PH + PSNAP > 0)) + (1 - uy) * (hit_at.y + PH + PSNAP > 0) * -PH),     # (PSNAP)
            2: p.let('phz', uz * cg.sign(aim.z) * WZ + (1 - uz) * cg.clamp(-reach_z, hit_at.z, reach_z))}

    # Platforms: the ray's slab test against each one's box (as the tractor's against a box's). If the nearest
    # platform it enters is nearer than the room's surface, the shot lands there: on its top, if the ray enters through
    # the top and the portal fits on it (PW along x, PH along z: not the ledge), or on a side the level marks for
    # portals (PSIDE_OF); anywhere else on a platform it's blocked (pbk: no portal, and no opening replayed). A portal
    # on a platform's top is a floor portal (surface 1), on a side the surface of the room wall facing the same way
    # (PSURF), with P?g = the platform + 1 (0: the room).
    # (Per axis the slab's entry and exit: with i = 1 / d and r = o / d, the two planes lo and hi are hit at lo i - r and
    # hi i - r, the entry the smaller: lo i + (hi - lo) min(0, i) - r, the exit lo i + (hi - lo) max(0, i) - r. Those four
    # per axis are computed once, so a platform costs its entry (the latest axis entry), its exit and the hit: 3 props.)
    inv = [p.let(f'piv{c}', 1 / safe(aim[a])) for a, c in enumerate('xyz')]
    rel = [p.let(f'pro{c}', eye[a] * inv[a]) for a, c in enumerate('xyz')]
    nearer = [p.let(f'pgn{c}', cg.min_(0, inv[a])) for a, c in enumerate('xyz')]
    farther = [p.let(f'pgf{c}', cg.max_(0, inv[a])) for a, c in enumerate('xyz')]
    slab = lambda a, lo, hi, m: lo * inv[a] + (hi - lo) * m[a] - rel[a]
    t_plat, entries = [], []
    for k, pt in enumerate(PLATS):
        lo, hi = (pt['x'] - pt['hx'], -pt['top'], pt['z'] - pt['hz']), (pt['x'] + pt['hx'], -pt['bot'], pt['z'] + pt['hz'])
        entry = [slab(a, lo[a], hi[a], nearer) for a in range(3)]
        tn = p.let(f'pl{k}n', cg.max_(*entry))
        tf = p.let(f'pl{k}f', cg.min_(*(slab(a, lo[a], hi[a], farther) for a in range(3))))
        hit = (tf - tn > 0) * (tn > 0)
        t_plat.append(p.let(f'pl{k}t', hit * tn + (1 - hit) * MISS))
        entries.append(entry)
    t_nearest = p.let('plt', cg.min_(*t_plat) if t_plat else MISS)     # (a level may have no blocks)
    in_front = p.let('pfr', tM - t_nearest > 0, kind=FLAG)
    plat_at = eye + aim * t_nearest
    on_block, at_x, at_y, at_z, at_g, at_s = [], [], [], [], [], []
    for k in PBLK:
        pt = PLATS[k]
        nearest = p.let(f'pl{k}q', t_nearest + 0.000001 - t_plat[k] > 0, kind=FLAG)
        if k in PTOPS:      # (enters through the top: the y slab's entry is the latest)
            top = p.let(f'pl{k}u', nearest * (entries[k][1] + 0.000001 - cg.max_(entries[k][0], entries[k][2]) > 0)
                        * (aim.y > 0) * PFIT.get(k, {}).get('t', 1), kind=FLAG)
            on_block.append(top)
            at_x.append(top * cg.clamp(pt['x'] - pt['hx'] + PW, plat_at.x, pt['x'] + pt['hx'] - PW))
            at_y.append(top * -pt['top'])
            at_z.append(top * cg.clamp(pt['z'] - pt['hz'] + PH, plat_at.z, pt['z'] + pt['hz'] - PH))
            at_g.append(top * (k + 1))
            at_s.append(top)
        # a side that takes portals (the block's "portal" flag): entered through it (that axis's slab entry is the
        # latest, the ray going into it), the portal centred where the ray hits, clamped to stay whole on the face
        for sd in PSIDE_OF.get(k, ()):
            ax, sg = PSIDES[sd]
            others = [entries[k][a] for a in range(3) if a != ax]
            on_side = p.let(f'pl{k}s{sd}', nearest * (entries[k][ax] + 0.000001 - cg.max_(*others) > 0) * (-sg * aim[ax] > 0)
                            * PFIT.get(k, {}).get(sd, 1), kind=FLAG)
            on_block.append(on_side)
            ua = 2 - ax                             # (the face's horizontal axis: z on an x side, x on a z side)
            uc, uh = (pt['z'], pt['hz']) if ax == 0 else (pt['x'], pt['hx'])
            face = (pt['x'] + sg * pt['hx']) if ax == 0 else (pt['z'] + sg * pt['hz'])
            along = on_side * cg.clamp(uc - uh + PW, plat_at[ua], uc + uh - PW)
            (at_x if ax == 0 else at_z).append(on_side * face)
            (at_z if ax == 0 else at_x).append(along)
            # (a block standing on the floor: within PSNAP of its foot the portal snaps down to it)
            low = (0.5 - cg.abs_(pt['bot']) > 0) if RTB else (1 if pt['bot'] == 0 else 0)
            low = low * (plat_at.y + pt['bot'] + PH + PSNAP > 0)
            at_y.append(on_side * ((1 - low) * cg.clamp(-pt['top'] + PH, plat_at.y, -pt['bot'] - PH) + low * (-pt['bot'] - PH)))
            at_g.append(on_side * (k + 1))
            at_s.append(on_side * PSURF[sd])
# A portal on a room surface is never cut off either: the clamps above keep it on its surface (no sinking into the
# floor), and where a platform stands on that surface (on the floor, up to the ceiling, or against a wall: the ledge) the portal slides
# out of its way, to the nearest edge of the platform's footprint grown by the portal's half-size; if it still overlaps
# one (the step and the block are close) or left its surface, the shot is blocked.
OBST = []          # (surface, u axis, v axis, u0, u1, v0, v1[, flag]): the footprint in the surface's in-plane axes
for pt in ([] if RTB else PLATS):
    rg = {0: (pt['x'] - pt['hx'], pt['x'] + pt['hx']), 1: (-pt['top'], -pt['bot']), 2: (pt['z'] - pt['hz'], pt['z'] + pt['hz'])}
    if pt['bot'] == 0:
        OBST.append((1, 0, 2, *rg[0], *rg[2]))
    if pt['top'] >= CEIL - 1:
        OBST.append((2, 0, 2, *rg[0], *rg[2]))
    if rg[0][0] <= -WX + 1:
        OBST.append((3, 2, 1, *rg[2], *rg[1]))
    if rg[0][1] >= WX - 1:
        OBST.append((4, 2, 1, *rg[2], *rg[1]))
    if rg[2][0] <= -WZ + 1:
        OBST.append((5, 0, 1, *rg[0], *rg[1]))
    if rg[2][1] >= WZ - 1:
        OBST.append((6, 0, 1, *rg[0], *rg[1]))
for pt in (PLATS if RTB else []):  # (RTB: every slot on every surface, flagged per pass: on the floor, at the ceiling, against a wall)
    rg = {0: (pt['x'] - pt['hx'], pt['x'] + pt['hx']), 1: (-pt['top'], -pt['bot']), 2: (pt['z'] - pt['hz'], pt['z'] + pt['hz'])}
    OBST.append((1, 0, 2, *rg[0], *rg[2], 0.5 - cg.abs_(pt['bot']) > 0))
    OBST.append((2, 0, 2, *rg[0], *rg[2], pt['top'] - (CEIL - 1) > 0))
    OBST.append((3, 2, 1, *rg[2], *rg[1], -WX + 1 - rg[0][0] > 0))
    OBST.append((4, 2, 1, *rg[2], *rg[1], rg[0][1] - (WX - 1) > 0))
    OBST.append((5, 0, 1, *rg[0], *rg[1], -WZ + 1 - rg[2][0] > 0))
    OBST.append((6, 0, 1, *rg[0], *rg[1], rg[2][1] - (WZ - 1) > 0))
HALF = {0: PW, 1: PH, 2: PH}       # the portal's half-size along x (t), y (b) and, on the floor, z (b)


def in_box(pt, surface, box):
    """1 if pt is on the surface inside an obstacle's grown footprint"""
    s_, ui, vi, a, b, c, d, *fl = box
    return (fl[0] if fl else 1) * is_int(surface, s_) * (pt[ui] - a > 0) * (b - pt[ui] > 0) * (pt[vi] - c > 0) * (d - pt[vi] > 0)


# A portal on a block's face (a top, or a side that takes portals) is kept clear of the other blocks against that face
# (a block standing on the top; one standing against the side: the stair's step against a wall), as a room surface's
# portal is of OBST: on a side, a portal whose bottom lands within PSNAP above such a block's top rests on it (the
# ledge); then two rounds out of any such block's footprint (grown by the portal's half-size) to its nearest edge; still
# over one, or off the face, the shot is blocked. (Without it a portal on a wall's side overlapped the step against it,
# and the player walked out of it into the step and was sent back and forth between the portals.)
# Which blocks: those against a face that takes portals (worked out at build; RTB: every slot, its touch tested per pass).
def _touching(j):
    """1 if block j (numbers) stands against a face of another block that takes portals"""
    q = PLATS[j]
    lo_j, hi_j = (q['x'] - q['hx'], -q['top'], q['z'] - q['hz']), (q['x'] + q['hx'], -q['bot'], q['z'] + q['hz'])
    for k in PBLK:
        if k == j:
            continue
        pt = PLATS[k]
        lo, hi = (pt['x'] - pt['hx'], -pt['top'], pt['z'] - pt['hz']), (pt['x'] + pt['hx'], -pt['bot'], pt['z'] + pt['hz'])
        for fc in (['t'] if k in PTOPS else []) + list(PSIDE_OF.get(k, ())):
            a, sg = _FPLANE[fc]
            face = hi[a] if sg > 0 else lo[a]
            near = lo_j[a] if sg > 0 else hi_j[a]
            if abs(near - face) < 1 and all(lo_j[b] < hi[b] and hi_j[b] > lo[b] for b in range(3) if b != a):
                return True
    return False


BOBST = list(range(len(PLATS))) if RTB else [j for j in range(len(PLATS)) if _touching(j)]


def block_obstacles(C, on_plat, cs, cgg, isX, isF, bounds):
    """the portal's centre C on a block's face kept clear of the blocks against that face: (C, blocked flag, a function
    giving 1 if a point is over one of them)"""
    if not BOBST:
        return C, 0, lambda pt: 0
    ulo, uhi, vlo, vhi = bounds
    is1, is3, is4, is5, is6 = (is_int(cs, k) for k in (1, 3, 4, 5, 6))
    fco = p.let('pkf', is1 * C[1] + (is3 + is4) * C[0] + (is5 + is6) * C[2])      # the face's plane along its normal
    U = lambda P_: isX * P_[2] + (1 - isX) * P_[0]
    V_ = lambda P_: isF * P_[2] + (1 - isF) * P_[1]
    # each block's footprint on the face's plane, grown by the portal's half-size and PMARG (not over a block's top on a
    # side: the ledge), as props (read by the ledge test, both
    # rounds and the lookups: inlined, they were ~60 KB of calc per pass while a rift gun was selected, 1.12x the
    # walking pass); a block not against the face gets an empty box
    grown = []
    for j in BOBST:
        q = PLATS[j]
        lo, hi = (q['x'] - q['hx'], -q['top'], q['z'] - q['hz']), (q['x'] + q['hx'], -q['bot'], q['z'] + q['hz'])
        near = is1 * hi[1] + is3 * lo[0] + is4 * hi[0] + is5 * lo[2] + is6 * hi[2]
        off = 100000 * (1 - p.let(f'pkt{j}', on_plat * (1 - is_int(cgg, j + 1)) * (1 - cg.abs_(near - fco) > 0), kind=FLAG))
        grown.append(tuple(p.let(f'pkg{j}{n}', e) for n, e in (('a', U(lo) - PW - PMARG + off), ('b', U(hi) + PW + PMARG - off),
                                                                 ('c', V_(lo) - PH - isF * PMARG + off), ('d', V_(hi) + PH + PMARG - off))))
    u, v = p.let('pku', U(C)), p.let('pkw', V_(C))
    # the ledge (a side only): the bottom within PSNAP above a block's top (its grown box's top + PH), the centre over
    # it (inside the grown box's u range shrunk by PW)
    rest = [(1 - isF) * (u - (a + PW + PMARG) > 0) * ((b - PW - PMARG) - u > 0) * (v - (c - PSNAP) > 0) * (c - v >= 0) for a, b, c, d in grown]
    snap_on = p.let('pks', cg.min_(1, cg.sum_(rest)), kind=FLAG)
    v = p.let('pkv', (1 - snap_on) * v + cg.sum_(e * (c - 0.01) for e, (a, b, c, d) in zip(rest, grown)))
    inside = lambda uu, vv: [(uu - a > 0) * (b - uu > 0) * (vv - c > 0) * (d - vv > 0) for a, b, c, d in grown]
    for r in range(2):
        first = cg.min_(1000, *(j + 1 + (1 - e) * 1000 for j, e in enumerate(inside(u, v))))
        which = p.let(f'pkj{r}', first * (999 - first > 0), kind=INTEGER)
        A_, B_, C_, D_ = (p.let(f'pkb{r}{"abcd"[col]}', cg.sum_(is_int(which, j + 1) * g[col] for j, g in enumerate(grown))) for col in range(4))
        dl, dr, dc, dd = (p.let(f'pk{r}{n}', e) for n, e in (('l', u - A_), ('r', B_ - u), ('c', v - C_), ('d', D_ - v)))
        m = p.let(f'pk{r}m', cg.min_(dl, dr, dc, dd))
        sl = p.let(f'pk{r}L', m + 0.0001 - dl > 0, kind=FLAG)
        sr = p.let(f'pk{r}R', (1 - sl) * (m + 0.0001 - dr > 0), kind=FLAG)
        sc = p.let(f'pk{r}C', (1 - sl) * (1 - sr) * (m + 0.0001 - dc > 0), kind=FLAG)
        sd = 1 - sl - sr - sc
        u = p.let(f'pk{r}u', u + cg.sign(which) * (sr * (dr + 0.01) - sl * (dl + 0.01)))
        v = p.let(f'pk{r}v', v + cg.sign(which) * (sd * (dd + 0.01) - sc * (dc + 0.01)))
    off = (ulo - 0.5 - u > 0) + (u - (uhi + 0.5) > 0) + (vlo - 0.5 - v > 0) + (v - (vhi + 0.5) > 0)
    blocked = p.let('pkk', on_plat * cg.min_(1, off + cg.sum_(inside(u, v))), kind=FLAG)
    # back to x, y, z (the normal's coordinate unchanged)
    out = (p.let('pkx', isX * C[0] + (1 - isX) * u), p.let('pky', isF * C[1] + (1 - isF) * v),
           p.let('pkz', isX * u + isF * v + (1 - isX - isF) * C[2]))
    return out, blocked, lambda pt: cg.sum_(inside(U(pt), V_(pt)))


with br.level(L0), p.when(shot):
    # (grown by PMARG too, but not over the top on a wall: that's the ledge a wall portal snaps onto, as onto the floor)
    boxes = [(s_, ui, vi, u0 - PW - PMARG, u1 + PW + PMARG, v0 - HALF[vi] - (vi != 1) * PMARG, v1 + HALF[vi] + PMARG, *fl)
             for s_, ui, vi, u0, u1, v0, v1, *fl in OBST]
    # Two rounds, each: the first footprint (grown) the centre is in (poj<r>: its index + 1, 0 none), and out of it to
    # its nearest edge, its bounds looked up by poj (an if(): a branch per footprint, a quarter of a prop's cost).
    # (Two rounds push the centre out of two footprints, as many as overlap anywhere here: what's still overlapped after
    # them is blocked.)
    floor_like = p.let('pfF', is_int(surface, 1) + is_int(surface, 2), kind=FLAG)    # floor or ceiling: u = x, v = z
    x_wall = p.let('pfX', is_int(surface, 3) + is_int(surface, 4), kind=FLAG)       # a wall at x = +-WX: u = z, v = y (else u = x, v = y)
    # on a wall, a portal whose centre is over a platform against it (the ledge) and whose bottom is within PSNAP
    # above its top snaps down onto it (the floor's snap is phy's); just above, so the rounds below leave it there
    walls = [bx for bx in OBST if bx[0] >= 3]
    if walls:
        u_ = x_wall * spot[2] + (1 - x_wall) * spot[0]
        rest = [(fl[0] if fl else 1) * is_int(surface, s_) * (u_ - a > 0) * (b - u_ > 0)
                * (spot[1] - (c - PH - PSNAP) > 0) * (c - PH - spot[1] >= 0) for s_, ui, vi, a, b, c, d, *fl in walls]
        snap_on = p.let('psn', cg.min_(1, cg.sum_(rest)), kind=FLAG)
        spot = {0: spot[0], 2: spot[2],
                1: p.let('psy', (1 - snap_on) * spot[1] + cg.sum_(e * (bx[5] - PH - 0.01) for e, bx in zip(rest, walls)))}
    for r in range(2 if boxes else 0):
        X_, Y_, Z_ = spot[0], spot[1], spot[2]
        inside_j = [in_box(spot, surface, box) for box in boxes]
        first = cg.min_(1000, *(j + 1 + (1 - e) * 1000 for j, e in enumerate(inside_j)))
        which = p.let(f'poj{r}', first * (999 - first > 0), kind=INTEGER, keep=True)    # (keep: lookup() reads it by name)
        # (RTB: the bounds aren't numbers: a sum of tests instead of the lookup)
        A_, B_, C_, D_ = (p.let(f'pob{r}{"abcd"[col]}', cg.sum_(is_int(which, j + 1) * bx[3 + col] for j, bx in enumerate(boxes)) if RTB
                                else cg.lookup(which, {j + 1: bx[3 + col] for j, bx in enumerate(boxes)}))
                          for col in range(4))
        u = x_wall * Z_ + (1 - x_wall) * X_
        v = floor_like * Z_ + (1 - floor_like) * Y_
        dl, dr, dc, dd = (p.let(f'po{r}{n}', e) for n, e in (('l', u - A_), ('r', B_ - u), ('c', v - C_), ('d', D_ - v)))
        m = p.let(f'po{r}m', cg.min_(dl, dr, dc, dd))
        sl = p.let(f'po{r}L', m + 0.0001 - dl > 0, kind=FLAG)
        sr = p.let(f'po{r}R', (1 - sl) * (m + 0.0001 - dr > 0), kind=FLAG)
        sc = p.let(f'po{r}C', (1 - sl) * (1 - sr) * (m + 0.0001 - dc > 0), kind=FLAG)
        sd = 1 - sl - sr - sc
        u2 = p.let(f'po{r}u', u + cg.sign(which) * (sr * (dr + 0.01) - sl * (dl + 0.01)))
        v2 = p.let(f'po{r}v', v + cg.sign(which) * (sd * (dd + 0.01) - sc * (dc + 0.01)))
        spot = {0: p.let(f'po{r}x', (1 - x_wall) * u2 + x_wall * X_),
                1: p.let(f'po{r}y', floor_like * Y_ + (1 - floor_like) * v2),
                2: p.let(f'po{r}z', x_wall * u2 + floor_like * v2 + (1 - x_wall - floor_like) * Z_)}
    room_spot = Vec3(*(p.let(f'pr{c}', spot[k]) for k, c in enumerate('xyz')))
    X_, Y_, Z_ = room_spot
    out = lambda e, lim: cg.abs_(e) - (lim + 0.5) > 0
    out_y = (-CEIL + PH - 0.5 - Y_ > 0) + (Y_ - (-PH + 0.5) > 0)
    off_surface = uy * (out(X_, WX - PW) + out(Z_, WZ - PH)) + ux * (out(Z_, WZ - PW) + out_y) + uz * (out(X_, WX - PW) + out_y)
    room_blocked = p.let('prf', cg.min_(1, off_surface + cg.sum_(in_box(room_spot, surface, box) for box in boxes)), kind=FLAG)
    on_plat = p.let('pgo', in_front * cg.min_(1, cg.sum_(on_block)), kind=FLAG)
    # the portal as shot so far: on a platform's top or side, or on the room's surface
    cs = p.let('pcs', on_plat * cg.sum_(at_s) + (1 - on_plat) * surface)
    cgg = p.let('pcg', on_plat * cg.sum_(at_g))
    isX = p.let('pxX', is_int(cs, 3) + is_int(cs, 4), kind=FLAG)
    isF = p.let('pxF', 1 - isX - is_int(cs, 5) - is_int(cs, 6), kind=FLAG)
    # the surface's bounds for the centre (the room's, or the block's: its top's (u = x, v = z) or, on a side that
    # takes portals, that face's (u = z on an x side, x on a z side; v = y), by the surface: isF a top, isX an x side,
    # else a z side)
    room = 1 - cg.sign(cgg)

    def plat(on_top, on_x=None, on_z=None):
        terms = []
        for k in PBLK:
            pt = PLATS[k]
            e = on_top(pt)
            if PSIDE_OF.get(k):
                e = isF * e + isX * on_x(pt) + (1 - isF - isX) * on_z(pt)
            terms.append(is_int(cgg, k + 1) * e)
        return cg.sum_(terms)
    ulo = p.let('pbu0', room * (isX * (-WZ + PW + PMARG) + (1 - isX) * (-WX + PW + PMARG))
                + plat(lambda pt: pt['x'] - pt['hx'] + PW, lambda pt: pt['z'] - pt['hz'] + PW, lambda pt: pt['x'] - pt['hx'] + PW))
    uhi = p.let('pbu1', room * (isX * (WZ - PW - PMARG) + (1 - isX) * (WX - PW - PMARG))
                + plat(lambda pt: pt['x'] + pt['hx'] - PW, lambda pt: pt['z'] + pt['hz'] - PW, lambda pt: pt['x'] + pt['hx'] - PW))
    vlo = p.let('pbv0', room * (isF * (-WZ + PH + PMARG) + (1 - isF) * (-CEIL + PH + PMARG))
                + plat(lambda pt: pt['z'] - pt['hz'] + PH, lambda pt: -pt['top'] + PH, lambda pt: -pt['top'] + PH))
    vhi = p.let('pbv1', room * (isF * (WZ - PH - PMARG) + (1 - isF) * -PH)
                + plat(lambda pt: pt['z'] + pt['hz'] - PH, lambda pt: -pt['bot'] - PH, lambda pt: -pt['bot'] - PH))
    CP0 = tuple(p.let(f'pka{c}', cg.sum_(vals)) for c, vals in (('x', at_x), ('y', at_y), ('z', at_z)))
    CP0, block_blocked, block_over = block_obstacles(CP0, on_plat, cs, cgg, isX, isF, (ulo, uhi, vlo, vhi))
    CP = tuple(p.let(f'pc{c}', on_plat * CP0[k] + (1 - on_plat) * room_spot[k]) for k, c in enumerate('xyz'))
    # Clear of the other portal: on the same surface (and platform), two such ellipses overlap while their centres
    # are less than 2 apart in units of the half-axes (PW along t, PH along b). The new one is pushed straight away
    # from the other until they touch (RSEP), then clamped to its surface; if the clamp on one axis brought it back, it
    # slides along the other one instead (to the side); if it still overlaps, or now overlaps a platform, the shot is
    # blocked.
    RSEP = 2.02
    other = {c: p.let(f'po{c}', is_int(inp('WPr'), 1) * inp(f'PB{c}') + is_int(inp('WPr'), 2) * inp(f'PA{c}'))
             for c in 'sxyzg'}
    U = lambda P_: isX * P_[2] + (1 - isX) * P_[0]     # the surface's in-plane axes
    V_ = lambda P_: isF * P_[2] + (1 - isF) * P_[1]
    other_at = (other['x'], other['y'], other['z'])
    uq, vq = p.let('pqu', U(other_at)), p.let('pqv', V_(other_at))
    du = p.let('pdu', (U(CP) - uq) / PW)
    dv = p.let('pdv', (V_(CP) - vq) / PH)
    rr = p.let('pdr', cg.hypot(du, dv))
    same = cg.sign(cg.round_(other['s'])) * is_int(cg.round_(other['s']), cs) * is_int(cg.round_(other['g']), cgg)
    overlap = p.let('pov', same * (RSEP - 0.02 - rr > 0), kind=FLAG)
    sgn = lambda e: cg.sign(e) + 1 - cg.abs_(cg.sign(e))
    kk = RSEP / cg.max_(rr, 0.000001)
    tiny = 0.001 - rr > 0         # (on top of it: pushed along t)
    u1 = p.let('pu1', uq + ((1 - tiny) * du * kk + tiny * RSEP) * PW)
    v1 = p.let('pv1', vq + (1 - tiny) * dv * kk * PH)
    u2, v2 = p.let('pu2', cg.clamp(ulo, u1, uhi)), p.let('pv2', cg.clamp(vlo, v1, vhi))
    du2, dv2 = (u2 - uq) / PW, (v2 - vq) / PH
    v_clamped = p.let('pvc', cg.abs_(v2 - v1) - 0.01 > 0, kind=FLAG)     # the clamp moved v: slide along u
    # (the slide goes the aim's way, or the other way if that leaves the surface: a narrow block side with the other
    # portal on the floor, aimed level with it, slid down into the floor and was blocked though there was room above)
    def slide(q, d, s_, lo, hi):
        a = q + sgn(d) * s_
        fits = (a - (lo - 0.5) > 0) * ((hi + 0.5) - a > 0)
        return cg.clamp(lo, fits * a + (1 - fits) * (q - sgn(d) * s_), hi)
    u3 = p.let('pu3', v_clamped * slide(uq, du2, p.let('psu', cg.sqrt(cg.max_(0, RSEP * RSEP - cg.pow_(dv2, 2))) * PW), ulo, uhi)
               + (1 - v_clamped) * u2)
    v3 = p.let('pv3', (1 - v_clamped) * slide(vq, dv2, p.let('psv', cg.sqrt(cg.max_(0, RSEP * RSEP - cg.pow_(du2, 2))) * PH), vlo, vhi)
               + v_clamped * v2)
    # back to x, y, z: on a floor (or top) u = x, v = z; on a wall at x = +-WX u = z, v = y; at z = +-WZ u = x, v = y
    moved = (p.let('ppx', isX * CP[0] + (1 - isX) * u3),
             p.let('ppy', isF * CP[1] + (1 - isF) * v3),
             p.let('ppz', isX * u3 + isF * v3 + (1 - isX - isF) * CP[2]))
    still_over = cg.sum_(room * in_box(moved, cs, box) for box in boxes) + block_over(moved)
    blocked = p.let('pob', overlap * cg.min_(1, (RSEP - 0.03 - cg.hypot((u3 - uq) / PW, (v3 - vq) / PH) > 0) + still_over),
                    kind=FLAG)
    p.let('pbk', cg.min_(1, in_front * (1 - on_plat) + (1 - in_front) * room_blocked + blocked + block_blocked), kind=FLAG)
# the portal as shot
with br.level(L0), p.when(shot):
    p.let('pfs', cs)
    for k, c in enumerate('xyz'):
        p.let(f'pf{c}', overlap * moved[k] + (1 - overlap) * CP[k])
    p.let('pfg', cgg, keep=True)     # (keep: NP?g, NP?d read them by name; they're constants when no block takes portals)
    # how far behind the portal's plane a body may be and still cross it (and, the player, feel the other room's
    # gravity): PDEEP, or on a block the block's thickness there (a body behind a thin wall, in the next room, isn't
    # in the portal)
    _mn = cg.min_ if RTB else min      # (RTB: the block's values aren't numbers)
    p.let('pfd', room * PDEEP + plat(lambda pt: _mn(PDEEP, pt['top'] - pt['bot']), lambda pt: _mn(PDEEP, 2 * pt['hx']),
                                     lambda pt: _mn(PDEEP, 2 * pt['hz'])), keep=True)


# Gauss-Seidel schedule (rigid3d.py): the planes first, then round-robin pair rounds, each batch its own level
M.sched = schedule(M)
LB, SCHED, PLANE_LEV, PAIR_LEV = M.sched.LB, M.sched.SCHED, M.sched.PLANE_LEV, M.sched.PAIR_LEV

# ---- narrowphase, touch flags, the solve, the final state (rigid3d.py) --------------------------------------
M.groups = groups
_solve = M.solve = contacts(M)
NBT, LF, LFIN = _solve.NBT, _solve.LF, _solve.LFIN
new = final_state(M)


# ---- next state (LF) and the portals (LP) -------------------------------------------------------------------
# The player's velocity is the solver's like any body's; its spin is dropped (it never rolls). The final velocities,
# spin and orientation are props here: the teleport on LP maps them.
# Gravity through a portal: the part of a body that is through portal P is in the other room, where gravity pulls
# along that room's down; carried back through P it is M^-1 down (M: P's map, a rotation). A body with a fraction f
# through (its centre's depth over its extent along P's normal, the centre inside the ellipse) gets (1 - f) of the
# gravity here and f of that one: out of a wall portal it is pulled sideways; between two floor portals the part
# through pulls up, so a box dropped into one bobs and comes to rest half in each (with full gravity to the plane it
# lost height every crossing and ended hopping between the portals every few frames). While it straddles, the velocity along the normal is damped by PDAMP (1/s, most at f = 0.5): the bob dies
# down in a few seconds; a fast fall passes through with little loss.
# The player too, by its centre, though it crosses by its eye (EYE above): into a floor portal its centre goes EYE
# through before the crossing, and with this room's gravity all the way there it came out of the other floor portal
# with 2 EYE of height to spare, gaining every pass (between two floor portals it rose to the ceiling). Its fraction runs down to PDEEP (the crossing's band) and it gets only the change along P's normal (the
# work over those EYE): out of a floor portal into a wall one the other room's down lies along the hole, and the
# player sank sideways and stalled short of the crossing. Damped only where gravity along the normal reverses (two
# portals facing up): through a wall pair, or a floor and a wall one, it keeps its speed.
PDAMP = 3.0
pp, gy, rst = inp('pp'), inp('gy'), br.flag('rst')
# (the player's band behind portal P: PDEEP, but on a block no deeper than its thickness + the player's radius: behind
# a thin wall, in the next room, the player isn't in the portal)
band = lambda P: cg.min_(PDEEP, inp(f'P{P}d') + (BODIES[PLAYER]['r'] - 2))
with br.level(LF), p.when(pp):      # M^-1 (0, 1, 0) = -tQy tP + bQy bP - nQy nP: the other room's down, carried back
    down_through = {P: Vec3(*(p.let(f'mg{P}{c}', -inp(f'{Q}ty') * inp(f'{P}t{c}') + inp(f'{Q}by') * inp(f'{P}b{c}')
                                    - inp(f'{Q}ny') * inp(f'{P}n{c}')) for c in 'xyz'))
                    for P, Q in (('A', 'B'), ('B', 'A'))}
RP = {}     # each body's final centre in each portal's frame
for i, b in enumerate(BODIES):
    final = Vec3(*(br.prop(f's{i}{a}') for a in 'xyz'))
    with br.level(LF), p.when(br.prop(f'ac{i}')):
        for P in 'AB':
            RP[(i, P)] = tuple(p.let(f'r{P}{v}{i}', cg.dot(final - portal_centre(P), frame(P, v))) for v in 'tbn')
for i, b in enumerate(BODIES):
    awake = br.prop(f'ac{i}')
    v_raw = Vec3(*(new[(i, 'v' + a)] for a in 'xyz'))
    with br.level(LF), p.when(awake):
        for a in 'xyz':
            new[(i, 'v' + a)] = p.let(f'fv{i}{a}', new[(i, 'v' + a)])
            new[(i, 'w' + a)] = cg.expr.ZERO if i == PLAYER else p.let(f'fw{i}{a}', new[(i, 'w' + a)])
    if i == PLAYER:     # (its flag: the centre inside a placed portal's ellipse, from R in front to PDEEP behind)
        terms = []
        for P in 'AB':
            a_, b_, c_ = (cg.dot(B[i]['p'] - portal_centre(P), frame(P, v)) for v in 'tbn')
            terms.append(in_ellipse(a_, b_) * (b['r'] - c_ > 0) * (c_ + band(P) > 0))
        with br.level(L0), p.when(awake):
            straddles = p.let(f'pgf{i}', pp * cg.min_(1, cg.sum_(terms)), kind=FLAG)
    else:
        straddles = br.prop(f'rmf{i}')
    dv = [[], [], []]
    with br.level(LF), p.when(straddles):
        for P in 'AB':
            ca, cb, cc = RP[(i, P)]
            nP = frame(P, 'n')
            if b['k'] == 'box':
                ext = p.let(f'pe{P}{i}', cg.sum_(h * cg.abs_(cg.dot(axis, nP)) for h, axis in zip(b['h'], B[i]['col'])))
            else:
                ext = p.let(f'pe{P}{i}', b['r'], keep=True)
            low = band(P) if i == PLAYER else ext + 1
            fP = p.let(f'pf{P}{i}', pp * in_ellipse(ca, cb) * (cc + low > 0) * cg.clamp(0, (ext - cc) / (2 * ext), 1))
            vn = p.let(f'pv{P}{i}', cg.dot(v_raw, nP))
            if i == PLAYER:     # (along P's normal only, damped only where the two rooms' gravity there is opposite)
                mgn = p.let(f'pm{P}{i}', cg.dot(down_through[P], nP))
                for k in range(3):
                    dv[k].append((fP * (mgn - nP.y) * gy * STEP - 4 * PDAMP * STEP * cg.max_(0, -mgn * nP.y) * fP * (1 - fP) * vn) * nP[k])
                continue
            for k in range(3):
                dv[k].append(fP * (down_through[P][k] - (1 if k == 1 else 0)) * gy * STEP - 4 * PDAMP * STEP * fP * (1 - fP) * vn * nP[k])
    with br.level(LF), p.when(straddles, overrides=True):
        for k, a in enumerate('xyz'):
            p.let(f'fv{i}{a}', v_raw[k] + cg.sum_(dv[k]) if i == PLAYER else
                  v_raw[k] + (1 - inp('hd') * held(i)) * cg.sum_(dv[k]))
    with br.level(LF), p.when(awake):
        for k in 'wxyz':
            new[(i, 'q' + k)] = p.let(f'fq{i}{k}', new[(i, 'q' + k)])

# (rigid3d.py: N* and the sleep counter; a rift shot wakes everything: what rests where a portal opens falls in)
body_writeback(M, new, LF, FIELDS, SLEEP_K, wake='ps')


def quat_mul(a, b):
    a1, b1, c1, d1 = a
    a2, b2, c2, d2 = b
    return (a1 * a2 - b1 * b2 - c1 * c2 - d1 * d2, a1 * b2 + b1 * a2 + c1 * d2 - d1 * c2,
            a1 * c2 - b1 * d2 + c1 * a2 + d1 * b2, a1 * d2 + b1 * c2 - c1 * b2 + d1 * a2)


# Crossing: body i's centre is behind portal P's plane (by less than PDEEP) and inside its ellipse, both portals
# are placed (held or not: GT keeps track of a held one). It goes to the other portal Q by the rotation that maps P's frame (t, b, n) onto
# (-t, b, -n) of Q's: through the wall at P, out of the wall at Q, the same way up.
LP = LF + 1
# the rotation's quaternion: q_Q * (0, 0, 1, 0) * conj(q_P), from each surface frame's quaternion (on #LR1)
turn = {}
with br.level(LF), p.when(pp):
    for P, Q in (('A', 'B'), ('B', 'A')):
        qp, qq = (tuple(inp(f'q{X}{k}') for k in 'wxyz') for X in (P, Q))
        turn[P] = tuple(p.let(f'qr{P}{k}', e) for k, e in zip('wxyz', quat_mul(qq, (qp[2], -qp[3], qp[0], qp[1]))))
for i, b in enumerate(BODIES):
    awake = br.prop(f'ac{i}')
    final = Vec3(*(br.prop(f's{i}{a}') for a in 'xyz'))
    for P, Q in (('A', 'B'), ('B', 'A')):
        ca, cb, cc = RP[(i, P)]
        # (crossing: within PNEAR in front of the plane or PDEEP behind it, moving into it: out of the other portal a
        # body arrives up to PNEAR behind that one, moving out, and doesn't cross back). The player crosses when its
        # eye does (EYE above the centre, plus the offset easing back from the last crossing): into a floor portal the
        # centre is EYE through by then, into a ceiling one EYE short of it; the view then goes on unbroken
        with br.level(LF), p.when(awake):
            xa, xb, xc = ca, cb, cc
            if i == PLAYER:
                eye_rel = final + Vec3(inp('OX'), inp('OY') - EYE, inp('OZ')) - portal_centre(P)
                xa, xb, xc = (p.let(f'e{P}{v}', cg.dot(eye_rel, frame(P, v))) for v in 'tbn')
            vn = cg.dot(Vec3(*(br.prop(f'fv{i}{a}') for a in 'xyz')), frame(P, 'n'))
            crossing = p.let(f'tp{P}{i}', (1 - rst) * pp * ((PNEAR if i == PLAYER else -PHYST) - xc > 0) * (xc + inp(f'P{P}d') > 0)
                             * (-vn > 0) * in_ellipse(xa, xb), kind=FLAG)
        with br.level(LP), p.when(crossing):
            out_at = portal_centre(Q) + carry_dir(Q, ca, cb, cc)
            for k, a in enumerate('xyz'):
                p.let(f'N{a}{i}', out_at[k], kind=ANY, keep=True)
            for kind in 'vw':
                if kind == 'w' and i == PLAYER:
                    continue
                vec = Vec3(*(br.prop(f'f{kind}{i}{a}') for a in 'xyz'))
                out_v = carry_dir(Q, *(cg.dot(vec, frame(P, v)) for v in 'tbn'))
                for k, a in enumerate('xyz'):
                    p.let(f'N{kind}{a}{i}', out_v[k], kind=ANY, keep=True)
            qn = quat_mul(turn[P], tuple(br.prop(f'fq{i}{k}') for k in 'wxyz'))   # (unit length)
            for fl, e in zip(orient.FIELDS, orient.from_quat(p, f'tq{P}{i}', qn, 1)):
                p.let(f'N{fl}{i}', e, kind=ANY, keep=True)
# the globals
GIr, GTr, WPr, launch, holding, picking = (inp(n) for n in ('GIr', 'GTr', 'WPr', 'ln', 'hd', 'pk'))
with br.level(LF):
    # (the show's drag, before the button: the body is let go when the button comes up, with the speed it has)
    p.let('NGI', (1 - rst) * GIr * (1 - launch) * is_int(WPr, 0) * ((1 - inp('iv') * (1 - inp('att'))) if SHOW else 1))
with br.level(LF), p.when(picking, overrides=True):
    p.let('NGI', (1 - rst) * br.prop('gpick'))
if SHOW:        # PD<k>: a step of the rise per live pass once it's triggered, eased in and out by where it is
    for k in range(len(PLATS)):
        V = round(min(SHOW_RISE['vmax'], PD0[k] / (0.68 * SHOW_RISE['dur'])) * STEP, 9)
        PDk = inp(f'PD{k}')
        with br.level(LF):
            p.let(f'NPD{k}', cg.max_(0, PDk - inp(f'pgo{k}') * inp('lvx') * V * (0.12 + 0.88 * cg.sin(math.pi * (1 - PDk / PD0[k])))))
if SHOW:        # GD: the hit's distance from the camera at the pick (and the body's rough radius: it's held by its centre)
    with br.level(LF):
        p.let('NGD', (1 - rst) * inp('GD'))
    with br.level(LF), p.when(picking, overrides=True):
        p.let('NGD', (1 - rst) * (br.prop('gtm') * br.prop('rdl') + 25))
# GT: kept while the body is held; the pick sets it; the held body through portal P (code p, the other's o): seen
# through P, or back on this side if it was seen through the other; the player through P: a body seen through P is on
# this side now, one on this side is seen through the other
keeps = (1 - rst) * (1 - launch) * is_int(WPr, 0) * holding
with br.level(LF):
    p.let('NGT', keeps * GTr)
with br.level(LF), p.when(picking, overrides=True):
    p.let('NGT', (1 - rst) * br.prop('gpgt'))
for P, Q, cp, cq in PORT:
    for i in range(N):
        if i != PLAYER:
            with br.level(LP), p.when(br.prop(f'tp{P}{i}')):
                p.let('NGT', keeps * (held(i) * cp * (1 - is_int(GTr, cq)) + (1 - held(i)) * GTr))
    with br.level(LP), p.when(br.prop(f'tp{P}{PLAYER}')):
        p.let('NGT', keeps * cq * (1 - is_int(GTr, cp)))
with br.level(LF):
    # the weapon: Space or the wheel stepped it (wsk: the gun + 1, #LT); the bar shows it, its tiles aren't buttons
    # (touch: the top bar's tiles, the swap button: the next gun)
    stepped = unlocked() * cg.max_(inp('wsk'), inp('wsel'), inp('wch') * (cg.mod(WPr + 1, 3) + 1))
    p.let('NWP', cg.sign(stepped) * (stepped - 1) + (1 - cg.sign(stepped)) * WPr)
    # the yaw is YT (the arrow keys' turn, #LT) + YP (the turns the portals gave the player, here)
    p.let('NYP', (1 - rst) * inp('YP'))
    # the pitch: the top and bottom zones' tilt (ptd, #LT, on live passes); past PMIN or PMAX (out of a portal) it
    # eases back; the roll and the eye's offset ease to 0 (and stop below a threshold, so the camera comes to rest)
    DK = round(math.exp(-STEP / REORIENT), 9)
    pitch = inp('PT') + inp('ptd')
    pitch_in = cg.clamp(PMIN, pitch, PMAX)
    p.let('NPT', (1 - rst) * (pitch_in + (pitch - pitch_in) * DK * (cg.abs_(pitch - pitch_in) - 0.002 > 0)) + rst * inp('iPT'))
    p.let('NRL', (1 - rst) * inp('RL') * DK * (cg.abs_(inp('RL')) - 0.002 > 0))
    offset = Vec3(inp('OX'), inp('OY'), inp('OZ'))
    off_on = cg.abs_(offset.x) + cg.abs_(offset.y) + cg.abs_(offset.z) - 0.05 > 0
    for k, a in enumerate('XYZ'):
        p.let(f'NO{a}', (1 - rst) * offset[k] * DK * off_on)
# Through portal P the camera's axes map by the portal's rotation M (t, b, n of P onto -t, b, -n of Q), as the velocity
# does: the view after the crossing is exactly the one the window showed. Its rows (camera right, down, back in the
# world, with y down): back = (-cp sy, sp, cp cy); down = sr (cy, 0, sy) + cr (sp sy, cp, -sp cy). Out of them: the
# pitch from the forward f' = M (-back), the yaw from f's heading (from the camera's up u' = M (-down) where f' is
# vertical: a 1e-4 blend, exact enough elsewhere), the roll as the angle from the upright camera's up to u' about f'.
# The eye's offset: the eye is EYE above the centre, and M turns that offset too: O' = M O + EYE (y - M y).
forward = Vec3(cp_ * syw, -sp_, -cp_ * cyw)
down = Vec3(sr_ * cyw + cr_ * sp_ * syw, cr_ * cp_, sr_ * syw - cr_ * sp_ * cyw)
for P, Q in (('A', 'B'), ('B', 'A')):
    turned = lambda vec: carry_dir(Q, *(cg.dot(vec, frame(P, v)) for v in 'tbn'))
    with br.level(LP), p.when(br.prop(f'tp{P}{PLAYER}')):
        F = p.let3(f'kf{P}', turned(forward))
        U = -p.let3(f'kd{P}', turned(down))
        hx = p.let(f'kh{P}x', F.x + 0.0001 * F.y * U.x)
        hz = p.let(f'kh{P}z', F.z + 0.0001 * F.y * U.z)
        hl = cg.max_(0.000000001, cg.hypot(hx, hz))
        sy2, cy2 = p.let(f'ks{P}', hx / hl), p.let(f'kc{P}', -hz / hl)
        sp2, cp2 = -F.y, cg.hypot(F.x, F.z)
        p.let('NPT', cg.atan2(sp2, cp2))
        p.let('NYP', cg.mod(cg.atan2(sy2, cy2) - inp('YT') + 12.566371, 6.283185))
        p.let('NRL', cg.atan2(-(U.x * cy2 + U.z * sy2), -sp2 * sy2 * U.x - cp2 * U.y + sp2 * cy2 * U.z))
        up_turned, off_turned = turned(Vec3(0, 1, 0)), turned(offset)
        for k, a in enumerate('XYZ'):
            p.let(f'NO{a}', off_turned[k] + EYE * ((1 if a == 'Y' else 0) - up_turned[k]))
blocked = br.prop('pbk')
# (declared on a shot and on reset alone, as the bodies' are while they're simulated: elsewhere a register keeps its value,
# and the portals' cells are locked, .celp)
for P in 'AB':
    shot_P = inp(f'ps{P.lower()}')
    for c in 'sxyzgd':
        with br.level(LF), p.when(shot_P):
            p.let(f'NP{P}{c}', br.prop(f'pf{c}') * (1 - blocked) + inp(f'P{P}{c}') * blocked, kind=ANY, keep=True)
        with br.level(LF), p.when(rst, overrides=True):
            p.let(f'NP{P}{c}', inp(f'iP{P}{c}'), kind=ANY)
    # P{P}n flips on each shot of portal P (psa/psb is one live pass): the page restarts the portal's opening and its
    # ripple by switching between two animation names on it
    with br.level(LF), p.when(shot_P):     # (not on a shot that didn't land)
        p.let(f'NP{P}n', blocked * inp(f'P{P}n') + (1 - blocked) * (1 - inp(f'P{P}n')), kind=ANY, keep=True)
    with br.level(LF), p.when(rst, overrides=True):
        p.let(f'NP{P}n', 0, kind=ANY, keep=True)
g.levels = max(g.levels, LP + 1)     # (LP holds only alternative declarations)
NLEV = g.levels
LFIN = NLEV - 1
assert LFIN == LP, (LFIN, LP)

# --now runs from 1 to 101 s, not from 0. Below 1 its six digits are finer than what a register keeps (1/64 px: 1.6 us), so a
# time just written could read back a hair later than now, and "seconds since" it (mod 100) were 100. In a page's first second,
# and in the first of every 100, an arrow's press was then let go at once (lost until the keyboard repeated it), and the pass
# after a step took 100 s for elapsed and stepped again (up to twice the speed).
CLOCK, TIME = (1, 101), (0, 102)     # (its range; a time register's, whose ends no time reaches)
# (the first NLT are written and read on #LT: the clock and the latches)
REGS = [('TP', 'NTP', *TIME), ('TF', 'NTF', *TIME), ('DB', 'NDB', 0, 0.1)]
REGS += [('QS', 'NQS', 0, 8)]
for a, la in LATCH.items():
    # (K: a unit past both ends of the scroll's period. At exactly 400, the end of its range, the read-back stuck there
    # while a held arrow scrolled on, and half a period later the latch took it for the other arrow: a few steps backwards)
    REGS += [(f'K{a}', f'NK{a}', -1, la['per'] + 1), (f'S{a}', f'NS{a}', -2, 2), (f'L{a}', f'NL{a}', *TIME), (f'R{a}', f'NR{a}', *TIME)]
REGS += [('BT', 'NBT', -1, 9)]     # the touch presses as last seen
REGS += [('TH', 'NTH', 0, 1)]     # the move stick out of its dead zone: the player's touch wake, read back for #LS
assert not len(REGS) % 2     # (#LT's registers fill whole register cells, two each)
NLA = len(REGS)     # (read back on #LC, for #LT; the rest on the readers)
# the registers only a touch screen uses (the buttons, the move stick's wake): read back only under (pointer: coarse),
# so on a desktop #LT doesn't animate them, and its touch declarations aren't computed every pass
TOUCH_REGS = {'BT', 'TH'}
REGS += [('AP', 'NAP', 0, 5), ('YT', 'NYT', -1, 7.5)]
NLT = len(REGS)
# (the portals' fill cells of their own, 14 registers: a group that is locked but for a shot)
for P in 'AB':
    # (the centre's ranges are the bodies', sized to the level's room; g: the block it's on + 1)
    REGS += [(f'P{P}s', f'NP{P}s', 0, 8), (f'P{P}x', f'NP{P}x', *RANGES['x']), (f'P{P}y', f'NP{P}y', *RANGES['y']), (f'P{P}z', f'NP{P}z', *RANGES['z']),
             (f'P{P}n', f'NP{P}n', 0, 2), (f'P{P}g', f'NP{P}g', 0, len(PLATS) + 2), (f'P{P}d', f'NP{P}d', 0, PDEEP + 10)]
REGS += ([('GD', 'NGD', 0, 6000)] + [(f'PD{k}', f'NPD{k}', 0, PD0[k] + 2) for k in range(len(PLATS))] if SHOW else [])
REGS += [('GI', 'NGI', 0, N + 1), ('GT', 'NGT', 0, 3), ('WP', 'NWP', 0, 4), ('YP', 'NYP', -1, 7.5), ('PT', 'NPT', -1.65, 1.65), ('RL', 'NRL', -3.2, 3.2),
         ('OX', 'NOX', -150, 150), ('OY', 'NOY', -150, 150), ('OZ', 'NOZ', -150, 150)]
if (len(REGS) + N) % 2:     # (the bodies' start a cell, after their N sleep counters: a spare that never moves)
    REGS += [('GZ', 'NGZ', 0, 1)]
REGS += body_registers(N, FIELDS, RANGES, SLEEP_K)

# ---- shade from the platforms (registers SH<i>) ------------------------------------------------------------
# The baked light's counterpart for bodies, which move: --ls, the light at a body's centre. A platform off the floor
# shades a body whose centre is below its bottom: coverage per axis ramps over a penumbra that widens with the depth
# below (the bake's lobe), times a ramp over the first 8 units below; L = BAMB + (1 - BAMB) * the product of
# (1 - coverage), in steps of 1/16. Computed here, once per awake body and pass, into a register the body's wrappers
# animate --ls from (a term per floating platform; as a product on the wrappers themselves it was recomputed in every
# scene copy, and on a sphere's disc wrapper at every move of the eye: ~0.14 ms per floating platform per walking pass).
BAMB = 0.45
SHADE = os.environ.get('BODYSHADE', '1') != '0' and (RTB or any(pt['bot'] > 0 for pt in PLATS))
SHADED = [i for i in range(N) if i != PLAYER] if SHADE else []


def shade(x, y, z, num=False):
    """the light at (x, y, z): cssgraph values in, or (num) numbers"""
    if num:
        clamp, big, mag, rnd = (lambda lo, v, hi: min(hi, max(lo, v))), max, abs, (lambda v: round(v * 16) / 16)
    else:
        clamp, big, mag, rnd = cg.clamp, cg.max_, cg.abs_, (lambda v: cg.round_(v, 0.0625))
    light = 1
    for k, pt in enumerate(PLATS0 if num and RTB else PLATS):
        if RTB or pt['bot'] > 0:      # (RTB: every slot; one on the floor, or off below it, shades nothing above it)
            h = y + (pt['bot'] if num else pbot(k))
            w = big(8, 0.44 * h + 8)
            cover = lambda c, hw, v: clamp(0, 0.5 + (hw - mag(v - c)) / w, 1)
            light = light * (1 - clamp(0, h / 8, 1) * cover(pt['x'], pt['hx'], x) * cover(pt['z'], pt['hz'], z))
    return rnd(BAMB + (1 - BAMB) * light)


for i in SHADED:
    g.reg(f'SH{i}')
    g.reg(f'iSH{i}')
    REGS.append((f'SH{i}', f'NSH{i}', 0, 1))
    with br.level(L0), p.when(br.prop(f'ac{i}')):
        p.let(f'NSH{i}', shade(*(state[i][a] for a in 'xyz')), kind=ANY, keep=True)

# ---- lowering: dead values, inlining, minimal inheritance, shared names (rigid3d.py, cssgraph) ----------
sheet = lower_model(M)
# the engine's rules: each level's in cascade order, then the input overrides (reset last; rigid3d.engine_rules)
LATE = {'GIr': (1.2, 'Tractor: the held body'), 'pk': (1.5, 'Tractor: the pick'), 'psa': (1.6, 'Rift: the portal shot'),
        'psb': (1.6, 'Rift: the portal shot'), 'ps': (1.7, 'Rift: a shot wakes every body'),
        'rst': (3, 'Reset (last in the cascade)')}
_query = gate_query(sheet)


def slot_query(gate, stage):
    """(a platform slot's rule on #L0 tests its body's container name, which #LW carries while the body is awake (an
    asleep body's rules are rejected by the absent name, at a quarter of a style() test's cost), or with ZNAMES the
    name of the slot's platform: slot_names)"""
    m = level_of(stage) == 0 and re.match(r'sl([a-h])(\d+)$', gate.prop.name)
    if not m:
        return _query(gate, stage)
    return f'y{m.group(2)}{m.group(1)}{int(gate.value)}' if ZNAMES else f'b{m.group(2)} {_query(gate, stage)}'


_step, _late = engine_rules(sheet, slot_query, LATE)
_step.update({lev: _step.get(lev, []) for lev in range(NLEV)})

# The min preset draws the bodies unshaded and computes nothing for it (ui.css "Quality presets"): each NSH<i> leaves its
# body's awake rule on #L0 for a rule of its own that doesn't match while #qmin is checked (and the read-backs, the
# register cells and the render drop it there too: "Quality min: …" below). Leaving min, --rq (a pulse on #ts0) holds
# the rule on for every body, asleep or not, so one that moved, or slept, during min comes back with its own shade,
# not a stale one.
if SHADE:
    def _decl_end(s, at):
        """the end of the declaration value starting at s[at] (a ; or } at paren depth 0)"""
        depth = 0
        for j in range(at, len(s)):
            c = s[j]
            depth += (c == '(') - (c == ')')
            if depth == 0 and c in ';}':
                return j
        raise AssertionError('unterminated declaration')
    _nsh = []
    for k_, r_ in enumerate(_step[0]):
        for m_ in list(re.finditer(r'--NSH(\d+):', r_)):
            m_ = re.search(rf'--NSH{m_.group(1)}:', r_)
            e_ = _decl_end(r_, m_.end())
            q_ = re.match(r'@container (style\([^{}]*\))\{#L0\{', r_)
            assert q_, f'NSH{m_.group(1)}: expected in a style()-gated #L0 rule: {r_[:80]}'
            _nsh.append(f'@container {q_.group(1)} or style(--rq: 1){{#qmin:not(:checked)~#app #L0{{{r_[m_.start():e_]}}}}}')
            r_ = r_[:m_.start()] + r_[e_ + (r_[e_] == ';'):]
            r_ = r_.replace(';}', '}')
        _step[0][k_] = r_
    assert len(_nsh) == len(SHADED), (len(_nsh), SHADED)      # (one declaration each, in one gated rule: nothing else sets it)
    assert not any(re.search(r'--NSH\d+:', r_) for lev in _step for r_ in _step[lev])
    _step[0] += _nsh

# ---- emit ----------------------------------------------------------------------------
# (registered here, declared on #LR1 from the portal registers: the surface frames and their quaternions)
QF = {1: (0.707107, 0.707107, 0, 0), 2: (0, 0, 0.707107, 0.707107), 3: (0.707107, 0, 0.707107, 0),
      4: (0.707107, 0, -0.707107, 0), 5: (1, 0, 0, 0), 6: (0, 0, 1, 0)}
FRAMES = {1: ((1, 0, 0), (0, 0, 1), (0, -1, 0)), 2: ((-1, 0, 0), (0, 0, 1), (0, 1, 0)), 3: ((0, 0, -1), (0, 1, 0), (1, 0, 0)),
          4: ((0, 0, 1), (0, 1, 0), (-1, 0, 0)), 5: ((1, 0, 0), (0, 1, 0), (0, 0, 1)), 6: ((-1, 0, 0), (0, 1, 0), (0, 0, -1))}
for P in 'AB':
    for k in 'wxyz':
        g.reg(f'q{P}{k}')


def decode(sv, table):
    """js-minus-js's dispatch: one if() on a small integer code (here a portal's surface) picks a constant"""
    arms = [f'style(--{sv}: {k}): {f(v)}' for k, v in table.items() if v != 0]
    return f'if({"; ".join(arms)}; else: 0)' if arms else '0'


def portal_decls(src):
    """--sA/--sB, both frames, the on-surface flags and pp from the portal surface values --{src}As/--{src}Bs
    (#LR1 reads the registers, .prt the render copies)"""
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
w(lbl.section('Clock and register keyframes', '--now counts 1 to 101 every 100 s; one keyframes rule per register maps its view timeline onto its value range'))
out.extend(register_keyframes(REGS, CLOCK))
_sl = [ri for ri, r in enumerate(REGS) if r[0] in ('SW', 'SX', 'TH')]
for ri in _sl:
    w(f'@keyframes s{ri}{{from{{--{REGS[ri][0]}l:{f(REGS[ri][2])}}}to{{--{REGS[ri][0]}l:{f(REGS[ri][3])}}}}}')
# The read-backs run on nested readers above #LS (#LR1 …, cssgraph.readback), by what moves together: an element restyles
# when one of its registers moves, and then works out all of its read-backs, and, being animated, its declarations twice (Blink
# runs the cascade again over an element whose animations set custom properties). So
#   - #LR1: what changes only with a shot, a press or the show: the portals, with their frames (portal_decls: ~50 if()s)
#   - then the bodies but the player (their shades and sleep counters too), over as many readers as they need: Chrome's per-frame
#     animation work on one element grows as (moving read-backs) x (read-backs on it)
#   - the last: the player and the view, which move on nearly every pass
# and #LS, below them, has the program's flags alone and no animation. (Until 2026-12-23 two readers, the registers in order,
# the second #LS itself: walking restyled both, the portals' frames twice a pass.)
# Each read-back goes with its start value (the scene's), which must sit on the element that runs it: below it would
# override the value inherited. The s<ri> copies are non-inherited (only #LS reads them: it takes them with an explicit
# inherit); TH's only on a touch screen.
_start = {n_: f'var(--i{n_}, 0)' for n_ in GLOB}
_start.update({f'SH{i}': f'var(--iSH{i}, 1)' for i in SHADED})
_start.update({f'{fl.upper()}{i}': f'var(--i{fl}{i})' for i in range(N) for fl in FIELDS})
_start.update({f'SC{i}': f'var(--isc{i}, 0)' for i in range(N)})
READS = [Readback(f'q{ri}', f'--t{ri}', prop=REGS[ri][0], start=_start.get(REGS[ri][0]), inherited=g.props[REGS[ri][0]][1])
         for ri in range(NLA, len(REGS))]
assert set(_start) <= {r.prop for r in READS}, set(_start) - {r.prop for r in READS}     # (every start value has its read-back)
assert all(r.inherited for r in READS)
_slt = {ri for ri in _sl if REGS[ri][0] == 'TH'}
_lread = lambda touch: [Readback(f's{ri}', f'--t{ri}', prop=REGS[ri][0] + 'l', inherited=False) for ri in _sl if touch or ri not in _slt]
_VIEWREG = {'AP', 'YT', 'YP', 'PT', 'RL', 'OX', 'OY', 'OZ'}
_bodyreg = {f'{n_}{i}': i for i in range(N) for n_ in [*(fl.upper() for fl in FIELDS), 'SC', 'SH']}
_mine = lambda r: r.prop in _VIEWREG or _bodyreg.get(r.prop) == PLAYER
_others = [r for r in READS if r.prop in _bodyreg and not _mine(r)]
_groups = [[r for r in READS if r.prop not in _bodyreg and not _mine(r)], *spread(_others, reader_count(len(_others))), [r for r in READS if _mine(r)] + _lread(False)]
assert sorted(r.animation for grp in _groups for r in grp if r.inherited) == sorted(r.animation for r in READS)
NREAD = len(_groups)
w(lbl.section('State read-back (#LR1 …)', f'{len(READS)} register read-backs over {NREAD} nested elements, by what moves together: the portals (and their frames), '
              'the other bodies, the player and the view'))
for k, grp in enumerate(_groups):
    w(f'#LR{k + 1}{{{declarations(grp)}' + (portal_decls('P') + ';' + ''.join(
        f'--q{P}{ax}:{decode(f"s{P}", {s_: q_[ki] for s_, q_ in QF.items()})};' for P in 'AB' for ki, ax in enumerate('wxyz')) if k == 0 else '') + '}')
_rd = lambda grp: f'animation-name:{",".join(r.animation for r in grp)};animation-timeline:{",".join(r.timeline for r in grp)}'
_touch = [r for r in _groups[-1] if r.inherited] + _lread(True)
w(f'@media (pointer: coarse){{#LR{NREAD}{{{_rd(_touch)}}}}}')
if SHADE:
    # min: no shade read-backs (the reader's list without them: its other read-backs keep running; SH<i> is then its
    # start value under them, which nothing in min reads)
    _shp = {f'SH{i}' for i in SHADED}
    w(lbl.group('Quality min: no shade read-backs'))
    assert not any(r.prop in _shp for r in _groups[-1])     # (the player has none: the touch list above stands)
    for k, grp in enumerate(_groups):
        if any(r.prop in _shp for r in grp):
            w(f'#qmin:checked~#app #LR{k + 1}{{{_rd([r for r in grp if r.prop not in _shp])}}}')
    # leaving min: a pulse of --rq (inherited down to #LW, which #L0's NSH rules query) for a few passes; on #ts0, the
    # outermost timeline-scope wrapper, which nothing else animates (the show animates .eng)
    w('@keyframes rq{from,to{--rq:1}}:is(#qlo,#qmed,#qhi):checked~#app #ts0{animation:rq .5s}')
# What an element takes from its parent of values that aren't inherited: an explicit inherit, and in WebKit an inherited copy
# (every version, trunk of 2026-12 too, keeps what the inherit gave first, or from 27.3 on what a calc() on the same element made of
# it: bugs.webkit.org 325900, 321094. No arrow walked). _COPIES: (media, parent, child, names), the rules below #LT
_COPIES = []


def take(child, parent, names, media='all'):
    _COPIES.append((media, parent, child, names))
    return ''.join(f'--{n_}:inherit;' for n_ in names)


w(lbl.section('State and flags (#LS)', 'the game\'s flags, the sleep and wake flags'))
w('#LS{' + take('#LS', f'#LR{NREAD}', [r.prop for r in _lread(True)]) + '}')
out.extend(_step['LS'])     # (solver/flags.py)
# The animations that move on every frame are on an element of their own, #LC: the clock, the arrows' scroll, the gun wheel, the
# pointer, #LT's registers. #LT inside it has the declarations: on an element whose animations set custom properties
# Blink works every declaration out twice. It takes the values with an explicit inherit; the pointer's (--sx, --sy) go on down, to
# the aim ray on #L0.
_lt = range(NLA)
_ltd = [r for r in _lt if REGS[r][0] not in TOUCH_REGS]
# (keyframes, timeline, iterations, Firefox's iterations: ui.css has the scrollers, build.py fills the counts in)
_YAW = ('yawk', 'scroll(root inline)', '__SROWS__', '__SROWSF__')
_WALK, _WHEEL = ('wkk', 'scroll(root block)', '__SROWS__', '__SROWSF__'), ('gwk', '--gwt', '__GWN__', '__GWN__')
_POINTER = [('pmx', '--pmx', 1, 1), ('pmy', '--pmy', 1, 1)]


def lc_animation(regs, inputs, readings=()):
    """#LC's lists: the clock, the registers' read-backs, the inputs (by scroll position), a touch screen's readings; and
    the iterations in Firefox (its scroll range is another)"""
    an = ([('clk', '100s', 'auto', 'infinite', 'infinite', 'normal')] + [(f'q{r}', 'auto', f'--t{r}', 1, 1, 'normal') for r in regs]
          + [(k, 'auto', t, n, nf, 'normal') for k, t, n, nf in inputs] + [(k, 'auto', t, n, n, 'contain') for _, k, t, n in readings])
    col = lambda i: ','.join(str(x[i]) for x in an)
    return (f'animation-name:{col(0)};animation-duration:{col(1)};animation-timeline:{col(2)};animation-iteration-count:{col(3)}'
            + (f';animation-range:{col(5)}' if readings else ''), f'animation-iteration-count:{col(4)}')


w(lbl.section('Clock and input (#LC)', 'every animation that moves on every frame: the clock, the scrollers, the pointer, the clock\'s and the latches\' registers'))
_an, _anf = lc_animation(_ltd, [_YAW, _WALK, _WHEEL, *_POINTER])
_ant, _antf = lc_animation(_lt, [_WALK, _WHEEL], TOUCH_IN)
# (the registers' start values, under their keyframes; the input's values are the program's: "the input (#LT)" above)
QNOW = 'var(--jt) + 2 * (mod(round(var(--gw)), 3) + 1)'
w(f'#LC{{{_an};animation-timing-function:linear;animation-fill-mode:both;{take('#LC', '#LS', ['att'])}--TP:var(--now);--TF:var(--now);--DB:-1;--QS:calc({QNOW});--TH:0;--BT:0;'
  + ''.join(f"--K{a}:var(--{la['src']});--S{a}:0;--L{a}:0;--R{a}:0;" for a, la in LATCH.items()) + '}')
w(f'@supports not (scroll-initial-target: nearest){{#LC{{{_anf}}}}}')
w(lbl.group('A touch screen: the sticks and the presses, no turning by the arrows'))
w(f'@media (pointer: coarse){{#LC{{{_ant}}}@supports not (scroll-initial-target: nearest){{#LC{{{_antf}}}}}}}')
w(lbl.section('Time budget (#LT)', 'the time bank: whether this pass advances time by one step; the passes a press acts on; the arrows\' latches'))
w('#LT{' + take('#LT', '#LC', ['now', 'yaw', 'wk', 'gw', 'att', 'jt', 'kbh', 'mph', 'nz'] + [REGS[r][0] for r in _ltd]) + '}')
out.extend(_step['LT'])     # (the time budget, the step's flags and the input: solver/flags.py, above)
w(lbl.group('#LT on a touch screen'))
_x, _y = sticks.xy('V')     # (the last tap, view px from the centre: 0 once fire was pressed)
w('@media (pointer: coarse){#LT{' + take('#LT', '#LC', [REGS[r][0] for r in _lt if r not in _ltd] + [c for c, *_ in TOUCH_IN], '(pointer: coarse)')
  + f'--sx:calc(({_x}) / (100cqw / {VIEW_W}px));--sy:calc(({_y}) / (100cqw / {VIEW_W}px))}}}}')
w(lbl.group('WebKit: inherited copies of what #LS, #LC and #LT take (#LM sends them no further)'))
assert not any('Q' + n_ in g.props for *_, names in _COPIES for n_ in names)
_copied = set()
for media in dict.fromkeys(c_[0] for c_ in _COPIES):
    _wk = []
    for _, parent, child, names in (c_ for c_ in _COPIES if c_[0] == media):
        # (--att comes by two steps: the copy made at the first one goes on down)
        _wk += [f'{parent}{{' + ''.join(f'--Q{n_}:var(--{n_});' for n_ in names if n_ not in _copied) + '}', f'{child}{{' + ''.join(f'--{n_}:var(--Q{n_});' for n_ in names) + '}']
        _copied |= set(names)
    w(f'@supports (-webkit-backdrop-filter: none){{@media {media}{{' + ''.join(_wk) + '#LM{' + ''.join(f'--Q{n_}:0;' for n_ in dict.fromkeys(n_ for c_ in _COPIES if c_[0] == media for n_ in c_[3])) + '}}}')
# Below #LT everything works out the registers' next values, which change only on a pass that writes them (--go: it steps,
# or reset or a gun's tile is pressed). The other passes, the second of every frame (it reads the registers back, for the
# view) and every pass of every other frame on a 120 Hz screen, have nothing to do there: the levels and the register
# cells are locked (content-visibility: hidden), so Blink neither styles nor lays them out. The cells keep their boxes, which their view
# timelines go on reading. They also aren't written again from the read-back's 6 digits, a hair off, which moved a cell
# or two on every second pass and restyled the readers above in the next frame's first. The tractor's beam is drawn from
# #L0: while a body is held #LM stays open and the lock is #L1's. (contain: strict either way: a lock contains, and the
# containing block mustn't come and go with it. The clock's and the latches' registers are #LT's own, .regs.rt, outside: they
# start the clock on a load.) Firefox: no lock (not tried there). #LT is contained too (layout size), so a lock that comes or
# goes is laid out from there (16 boxes) and not from the page's root (28, and the root scroller's own work: Chrome gave it its
# start position again in there, scroll-initial-target, when the main thread had scrolled it: the first arrow walked backwards).
# #LT's own registers change with the clock: written on a frame's first pass, locked on its second (--wt).
w(lbl.section('Passes that write nothing (#LM, #L1, .rt)', 'the levels and the register cells are locked: not styled, not laid out'))
w('@supports (scroll-initial-target: nearest){#LT{contain:layout size}#LM,#L1,.rt{contain:strict;content-visibility:hidden}@container style(--wt: 1){.rt{content-visibility:visible}}'
  '@container style(--go: 1){#LM,#L1{content-visibility:visible}}@container style(--hd: 1){#LM{content-visibility:visible}}}')
w(lbl.section('Platform slots (#LW)', 'the platforms each awake body is near, for #L0\'s slot rules; its container names'))
if ZNAMES:       # (an asleep body's names: none (q); an awake one's from its rule below, later in the sheet)
    w('#LW{' + ''.join(f'--A{i}:q;' for i in range(N)) + f"--AN:q {' '.join(f'var(--A{i})' for i in range(N))};container-name:var(--AN)}}")
out.extend(_step.get('LM', []) + _step.get('LW', []))     # (the slots: "platform slots" above; on #LM with ZNAMES)
if ZNAMES:
    for i in range(N):
        w(f'@container style(--ac{i}: 1){{#LW{{{slot_names(i)}}}}}')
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
_grp = None
for (key, title), text in _late:
    if key != _grp:
        _grp = key
        w(lbl.group(title))
    w(text)
w(lbl.section('Container names (named gates)', 'body i\'s rules name container bi, which the levels carry only while it is awake or near an awake body'))
w(container_names(N))
w(','.join(f'#L{l}' for l in range(NLEV)) + '{container-name:var(--AN)}#L1{--sx:0;--sy:0}')


def scene_decls(sn):
    """every body's start state (bodies resting on the floor start asleep), the portals and the facing"""
    sc = SCENES[sn]

    d = [f'--i{fl}{i}:{f(val)}' for i in range(N) for fl, val in zip(FIELDS, orient.register_state(canon(sc['bodies'][i])))]
    d += [f'--isc{i}:{SLEEP_K + 1 if i != PLAYER and on_floor(sc["bodies"][i], BODIES[i]) else 0}' for i in range(N)]
    d += [f'--iSH{i}:{f(shade(*sc["bodies"][i][:3], num=True))}' for i in SHADED]
    for P, (s_, x_, y_, z_) in zip('AB', sc['portals']):
        d += [f'--iP{P}s:{s_}', f'--iP{P}x:{f(x_)}', f'--iP{P}y:{f(y_)}', f'--iP{P}z:{f(z_)}', f'--iP{P}n:0', f'--iP{P}g:0', f'--iP{P}d:{f(PDEEP)}']
    if SHOW:
        d += [f'--iPD{k}:{f(v)}' for k, v in enumerate(PD0)]
    d.append(f"--iYT:{f(sc['yo'])};--iYP:0;--iPT:{f(math.radians(PITCH))};--iRL:0;--iOX:0;--iOY:0;--iOZ:0")
    for k in range(RTB):     # (RTB: the level's blocks, as the level editor's #INI writes them: on, the corners (y up), portal sides)
        pt = PLATS0[k] if k < len(PLATS0) else None
        v = dict(on=0, x0=0, y0=0, z0=0, x1=0, y1=0, z1=0, p=0) if pt is None else dict(
            on=1, x0=pt['x'] - pt['hx'], y0=pt['bot'], z0=pt['z'] - pt['hz'], x1=pt['x'] + pt['hx'], y1=pt['top'],
            z1=pt['z'] + pt['hz'], p=int(bool(pt.get('portal'))))
        d += [f'--iB{k}{n}:{f(x)}' for n, x in v.items()]
    d += [f'--iO{i}on:1' for i in OFF]      # (RTB: every body in; the editor writes 0 for one it took out)
    return ';'.join(d)


def rtb_decls():
    """RTB: the slots' values from the raw #INI ones (y up, corners) into the engine's (PLATS: centre, half extents,
    heights; a slot that's off: a small block 2000 below the floor), and the faces' codes (0 off, 1 not for portals, 2
    for portals: a top a portal fits on, a side of a block with portal sides on that's a portal wide and tall)"""
    d = []
    for k in range(RTB):
        on, x0, y0, z0, x1, y1, z1, pp = (f'var(--iB{k}{n})' for n in ('on', 'x0', 'y0', 'z0', 'x1', 'y1', 'z1', 'p'))
        ge = lambda a, b: f'sign(max(0, {a} - {f(b)} + 0.5))'          # a >= b, for whole numbers
        d += [f'--lbx{k}:calc({on} * ({x0} + {x1}) / 2)', f'--lbz{k}:calc({on} * ({z0} + {z1}) / 2)',
              f'--lbhx{k}:calc({on} * ({x1} - {x0}) / 2 + 1 - {on})', f'--lbhz{k}:calc({on} * ({z1} - {z0}) / 2 + 1 - {on})',
              f'--lbtop{k}:calc({on} * {y1} - 1990 * (1 - {on}))', f'--lbbot{k}:calc({on} * {y0} - 2000 * (1 - {on}))',
              f'--lpt{k}:calc({on} * (1 + {ge(f"({x1} - {x0})", 2 * PW)} * {ge(f"({z1} - {z0})", 2 * PH)}))',
              f'--lpx{k}:calc({on} * (1 + {pp} * {ge(f"({z1} - {z0})", 2 * PW)} * {ge(f"({y1} - {y0})", 2 * PH)}))',
              f'--lpz{k}:calc({on} * (1 + {pp} * {ge(f"({x1} - {x0})", 2 * PW)} * {ge(f"({y1} - {y0})", 2 * PH)}))',
              f'--lpu{k}:calc({on} * {ge(y0, 1)})']
    d += [f'--lof{i}:calc(1 - var(--iO{i}on))' for i in OFF]
    return ';'.join(d)


w(lbl.section('Scene start state (#INI)', 'every body\'s start state, the portals and the facing; reset returns to it'))
w(f'#INI{{{scene_decls(SCENE_NAMES[0])}}}')
if RTB:
    w(lbl.section('Runtime blocks (RTB)', 'the slots\' values from #INI\'s --iB…: a pasted level\'s #INI changes the blocks'))
    w(f'#INI{{{rtb_decls()}}}')


_rc, NREGEL, NTS = register_css(g, REGS, HS, lbl)
out.extend(_rc)
if SHADE:
    # min: a register cell that holds only shade registers isn't laid out (its view timelines go inactive; nothing
    # reads them in min). A cell shared with another register stays: its shade half then holds still.
    _shc = [k for k in range(NREGEL) if all(REGS[ri][0].startswith('SH') for ri in (2 * k, 2 * k + 1) if ri < len(REGS))]
    if _shc:
        out.append(lbl.group('Quality min: the shade registers\' cells not laid out'))
        out.append(','.join(f'#qmin:checked~#app #r{k}' for k in _shc) + '{display:none}')
PHYS_CSS = '\n'.join(out)

# ---- render ----------------------------------------------------------------------------
# The scene is drawn three times: from the eye, and inside each portal's window as seen out of the other portal.
# Every copy's bodies animate their own pose from the registers' timelines (classes, not ids, for that reason).
render_css, body_html, disc_html = [], [], []
render_css.append(lbl.section('Bodies', 'each body\'s wrapper animates its pose from the registers\' timelines (css-physics); boxes get six faces, spheres a disc facing the eye'))
# the player drawn as a rover (rover.py)
import rover as _rover
ROVER_HTML, _rv_faces = _rover.build()
# Balls with materials (BALLMAT=0 builds the plain shaded discs): the level's --material, or else the k-th textured
# ball (the player not counted) gets BALL_MATERIALS[k % 4], whose textures
# and tints are ui.css's .mt<k>
BALLMAT = os.environ.get('BALLMAT', '1') != '0'
BALL_MATERIALS = ('leather', 'felt', 'marble', 'oak')
BALLS = []
BALL_CUBE = ''.join(f'<b class="q q{k}"></b>' for k in range(3))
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
    if i == PLAYER:
        # the player: a rover (rover.py), not a sphere: no disc, no rotation from the quaternion
        render_css.append(f'.w{i}{{--r:{f(b["r"])}}}')
        inner = ROVER_HTML
    elif b['k'] == 'box':
        _fc, faces = box_faces(i, b, '.')
        render_css.extend(_fc)
        inner = f'<div class="bd bx b{i}">{faces}</div>'
    else:
        render_css.append(f'.w{i},.d{i}{{--r:{f(b["r"])}}}')
        # a ball (not the player) has a material: its disc holds a cube turned by the
        # body's quaternion, textured (ui.css .mt<k>), masked to the circle; no rings (held: ui.css's tint)
        _mat = b.get('mat', BALL_MATERIALS[len(BALLS) % len(BALL_MATERIALS)])
        tx = BALLMAT and _mat != 'none'
        mt = f' tx mt{BALL_MATERIALS.index(_mat)}' if tx else ''
        if tx:
            BALLS.append(i)
        inner = f'<div class="bd sp b{i}{" tx" if tx else ""}"><i class="eq"></i><i class="eq eq2"></i></div>'
        # the disc faces the eye, so it follows the camera every frame: it has a wrapper of its own (position only),
        # so that the box wrappers and their faces never restyle when only the eye moved
        dri = ([RIDX[f'{fl}{i}'] for fl in 'XYZ'] + ([RIDX[f'{fl.upper()}{i}'] for fl in orient.FIELDS] if tx else [])
               + [_gi] + ([RIDX[f'SH{i}']] if i in SHADED else []))
        render_css.append(f'.d{i}{{animation-name:{",".join(f"v{r}" for r in dri)};animation-timeline:{",".join(f"--t{r}" for r in dri)};'
                          f'--Rx:var(--ix{i});--Ry:var(--iy{i});--Rz:var(--iz{i});'
                          + (''.join(f'--{rp}:var(--i{fl}{i});' for fl, rp in zip(orient.FIELDS, ('Ri', 'Rj', 'Rk'))) if tx else '')
                          + f'--c:{b["col"]};--sel:calc(1 - min(1, abs(var(--Rg) - {i + 1})))}}')
        disc_html.append((f'<div class="dw d{i}">',
                          f'<i class="disc{mt}">' + (BALL_CUBE if tx else '') + '</i>'))
        render_css.append(f'.d{i}{{--gr:{f(b["R"])}}}')
    render_css.append(shadow_size(i, b, '.'))
    body_html.append((f'<div class="bw w{i}{" me" if i == PLAYER else ""}"><i class="sh s{i}"></i>', inner))
    render_css.append(f'.w{i}{{--gr:{f(b["R"])}}}')
if BALLS:
    render_css.append(lbl.group('Balls with materials: the cube in the disc, its faces towards the eye drawn flat (ui.css: their looks)'))
    # The ball's cube seen from the eye, projected orthographically onto the disc: a face is a parallelogram, a 2D
    # matrix() on the disc. Of each axis's two faces at most one is turned to the eye, so three elements draw the cube,
    # one per axis, each on its axis's side towards the eye (it changes sides edge-on, where it has no area), and the
    # faces turned to the eye never overlap (a convex body): nothing needs sorting. Each is a layer of its own (ui.css
    # will-change), rastered once: the compositor moves it. (Painted into the disc, the faces re-rastered it every frame
    # the ball or the eye moved: several times the plain discs' raster time.) (A 3D cube in the disc, as css-physics's
    # materials style drew its balls (gone since 2026-12-23), lost its depth sort once the disc clipped it, with overflow, a mask or
    # clip-path alike: the back face drew over the top one.)
    # On the disc, which restyles with the eye anyway: u, the unit vector to the eye, and uh its horizontal length. G,
    # the world in the disc's frame, has rows (uz, 0, -ux) / uh, (-uy ux, uh², -uy uz) / uh, u; R is the body's
    # rotation (from the pose's 3 values, css-physics's fx3d.ROTATION renamed); M = G R, whose columns are the body's
    # axes on the disc: x, y in its plane, z towards the eye. All registered, non-inherited: only what reads them
    # restyles (experiments/ballcost.js measures it).
    import fx3d as _fx
    _sq = ('ww', '00', '01', '02', '10', '11', '12', '20', '21', '22')
    _rot = _fx.ROTATION.replace('--Rw', '--sqww')
    for _n in _sq[1:]:
        _rot = _rot.replace(f'--r{_n}:', f'--sq{_n}:').replace(f'var(--r{_n})', f'var(--sq{_n})')
    _m = _m_names = [f'm{a}{j}' for a in 'xyz' for j in range(3)]
    render_css.append(''.join(f"@property --{_n}{{syntax:'<number>';inherits:false;initial-value:0}}"
                              for _n in [f'sq{n}' for n in _sq] + _m + ['ux', 'uy', 'uz', 'uh', 'ud']))
    _d = {a: f'(var(--ve{a}) - var(--R{a}))' for a in 'xyz'}
    _uh = 'max(var(--uh), 0.0001)'
    render_css.append('.disc.tx{--Ri:inherit;--Rj:inherit;--Rk:inherit;'
                      f'--ud:hypot(calc{_d["x"]}, calc{_d["y"]}, calc{_d["z"]});'
                      + ''.join(f'--u{a}:calc({_d[a]} / var(--ud));' for a in 'xyz') + '--uh:hypot(var(--ux), var(--uz));' + _rot + ';'
                      + ''.join(f'--mx{j}:calc((var(--uz) * var(--sq0{j}) - var(--ux) * var(--sq2{j})) / {_uh});'
                                f'--my{j}:calc(var(--uh) * var(--sq1{j}) - var(--uy) * (var(--ux) * var(--sq0{j}) + var(--uz) * var(--sq2{j})) / {_uh});'
                                f'--mz{j}:calc(var(--ux) * var(--sq0{j}) + var(--uy) * var(--sq1{j}) + var(--uz) * var(--sq2{j}));'
                                for j in range(3)) + '}')
    # face q<j>: axis j's side towards the eye (s, the sign of M's z in column j), its own x and y along columns u, v
    _rho = f'var(--r) * {os.environ.get("DSS", "3")}'     # (the disc's layout scale: build.py DSS)
    for _j, (_u, _v) in enumerate(((2, 1), (0, 2), (0, 1))):
        render_css.append(f'.tx>.q{_j}{{' + ''.join(f'--m{a}{k}:inherit;' for a in 'xy' for k in range(3)) + f'--mz{_j}:inherit;'
                          f'transform:matrix(var(--mx{_u}),var(--my{_u}),var(--mx{_v}),var(--my{_v}),'
                          f'calc({_rho} * sign(var(--mz{_j})) * var(--mx{_j})),calc({_rho} * sign(var(--mz{_j})) * var(--my{_j})))}}')
if OFF:
    render_css.append(lbl.group('RTB: a body taken out of the level (--lof) is not drawn'))
    # (important: the portal windows' copies set display themselves, by --bk; a style query of the parent, which
    # inherits --lof from #INI, so only an off body's copies match)
    render_css.append(''.join(f'@container style(--lof{i}: 1){{.bw.w{i},.dw.d{i}{{display:none!important}}}}' for i in OFF))
render_css.append(lbl.group('The player: a rover (rover.py): turret to the view, chassis easing after it, omni wheels'))
render_css.append(_rover.render_css(RIDX, REGS, f))
render_css.append(_rv_faces)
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
    _bx0 = _bx
    _bx = _bx.replace(' * 100%),#07080a)', ' * var(--ls) * 100%),#07080a)')
    assert _bx.count('var(--ls)') == 6
render_css += [_bx, _bxf]
if SHADE:
    # min: no shade (ui.css "Quality presets"): the wrappers without the shade's animation (--ls stays 1), the faces'
    # and discs' colours as an unshaded build has them (the shaded ones are then never computed)
    render_css.append(lbl.group('Quality min: bodies unshaded'))
    for _sel in ('w', 'd'):
        for _m in re.finditer(rf'(?<![\w-])\.{_sel}(\d+)\{{animation-name:([^;]*);animation-timeline:([^;]*);', '\n'.join(render_css)):
            i = int(_m.group(1))
            if i not in SHADED:
                continue
            _ri = RIDX[f'SH{i}']
            _an = [a for a in _m.group(2).split(',') if a != f'v{_ri}']
            _at = [a for a in _m.group(3).split(',') if a != f'--t{_ri}']
            assert len(_an) == len(_at) == len(_m.group(2).split(',')) - 1, _m.group(0)
            render_css.append(f'#qmin:checked~#app .{_sel}{i}{{animation-name:{",".join(_an)};animation-timeline:{",".join(_at)}}}')
    _k0 = re.match(r'\.bx\{--cs:[^;]*;(.*)\}$', _bx0)
    assert _k0 and 'var(--ls)' not in _k0.group(1), _bx0[:200]
    render_css.append(f'#qmin:checked~#app .bw>.bx{{{_k0.group(1)}}}#qmin:checked~#app .dw{{--cl:var(--c)}}')
if BALLS:
    # low and min draw the balls as plain discs (ui.css "Quality presets": .tx>.q hidden), so none of the cube's work:
    # the disc's matrix (every value initial, so the declarations that compute it lose the cascade and are never
    # evaluated: it restyles every frame the eye moves) and the wrapper's orientation read-backs (min: the shade's too,
    # as "Quality min: bodies unshaded" drops it; same specificity, later)
    render_css.append(lbl.group('Quality low and min: plain balls (no cube matrix, no orientation read)'))
    _css = '\n'.join(render_css)
    for i in BALLS:
        _m = re.search(rf'(?<![\w-])\.d{i}\{{animation-name:([^;]*);animation-timeline:([^;]*);', _css)
        _q = {RIDX[f'{fl}{i}'] for fl in ('OA', 'OB', 'OC')}
        for _p, _d in (('qlo', _q), ('qmin', _q | ({RIDX[f'SH{i}']} if i in SHADED else set()))):
            _an = [a for a in _m.group(1).split(',') if int(a[1:]) not in _d]
            _at = [a for a in _m.group(2).split(',') if int(a[3:]) not in _d]
            assert len(_an) == len(_at) == len(_m.group(1).split(',')) - len(_d), _m.group(0)
            render_css.append(f'#{_p}:checked~#app .d{i}{{animation-name:{",".join(_an)};animation-timeline:{",".join(_at)}}}')
    render_css.append(':is(#qlo,#qmin):checked~#app .disc.tx{' + ''.join(f'--{_n}:initial;' for _n in ['ohs', 'oqx', 'oqy', 'oqz'] + [f'sq{n}' for n in _sq] + _m_names
                                                                         + ['ux', 'uy', 'uz', 'uh', 'ud']) + '}')

# The window is a render surface (overflow: hidden around 3D content), and Chrome rasterizes a surface whose path to
# the screen has perspective at the device scale, whatever its size on the screen (cc EffectTree::
# UpdateSurfaceContentsScale: ComputeTransform2dScaleComponents falls back to the device scale under perspective). So
# the window is laid out K times its size and scaled back by 1/K: K follows the eye's distance to the portal and the
# view's scale on the page, rounded to a power of 2 (a step relayouts the window and re-rasters all in it), up to WMAX.
WSS, WMAX = float(os.environ.get('WSS', 0.6)), int(os.environ.get('WMAX', 4))
LOD, LOD_D = int(os.environ.get('LOD', 2)), 150     # the lighter copies (portal_html)
# Up close the visible part of a window is a small piece of it, magnified far beyond any K the whole window can afford.
# So K's budget counts only the part of the portal's plane on the screen (Chrome draws no more of the window than that):
# each corner of the view (WCM larger, for the look's 80 ms easing) is cast onto the plane, and the part is the box
# around the four hits, inside the ellipse's box; where corners' rays miss the plane, the box runs out to the portal's
# edge on that side (below). K is then the eye's need (WSS) within a pixel budget for the box: WMAX squared times the
# whole window's area at a 1280 px page (so the whole window still gets at most WMAX there), up to KMAX. The quality presets scale the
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
CAMV = [('X0', 'exr', 0), ('Y0', 'eyc', 0), ('Z0', 'ezr', 0), ('YT', 'yo', 0), ('YP', 'yp', 0), ('PT', 'cpt', 0), ('WP', 'cwp', 1),
        ('RL', 'crr', 0), ('OX', 'cox', 0), ('OY', 'coy', 0), ('OZ', 'coz', 0)] + \
       [(f'P{P}{c}', f'c{P}{c}', 1) for P in 'AB' for c in 'sxyzng'] + \
       ([(f'PD{k}', f'cpd{k}', 1) for k in range(len(PLATS))] if SHOW else [])     # (the show's platforms, drawn from their registers)
render_css.append(lbl.section('Camera and portals', 'the eye, the portals and the weapon from the registers; first-person camera; the portals\' windows'))
for rn, prop, inh in CAMV:
    ri = RIDX[rn]
    render_css.append(f'@property --{prop}{{syntax:\'<number>\';inherits:{"true" if inh else "false"};initial-value:0}}')
    render_css.append(f'@keyframes c{ri}{{from{{--{prop}:{f(REGS[ri][2])}}}to{{--{prop}:{f(REGS[ri][3])}}}}}')
for prop in (('ex', 'ey', 'ez', 'vcr', 'vsr', 'vex', 'vey', 'vez', 'xt', 'xb', 'xn', 'vyt', 'K', 'wx0', 'wx1', 'wy0', 'wy1', 'Ww', 'Wh', 'whit', 'wany', 'wmix',
             'vcy', 'vsy', 'vcp', 'vsp', 'wrx', 'wry', 'wrz') + tuple(f'wq{c}{v}' for c in range(4) for v in 'xyztbhnuv') +
             tuple(f'e{e}{v}' for e in range(4) for v in ('m', 'dt', 'db', 'ht', 'hb', 'ct', 'cb')) + ('wot', 'wob', 'wdt', 'wdb')):
    # (every value the eye's windows compute per frame: not inherited, or the whole copy in the window restyles each frame;
    # --wr* were left unregistered on 2026-12-07 and did that)
    render_css.append(f'@property --{prop}{{syntax:\'<number>\';inherits:false;initial-value:0}}')
render_css.append("@property --wpr{syntax:'<integer>';inherits:true;initial-value:0}")
render_css.append("@property --wof{syntax:'<integer>';inherits:false;initial-value:0}")
render_css.append("@property --ebh{syntax:'<integer>';inherits:false;initial-value:0}@property --wnr{syntax:'<integer>';inherits:false;initial-value:0}")
render_css.append("@property --pbh{syntax:'<integer>';inherits:false;initial-value:0}")
render_css.append('@container style(--ebh: 1){.cam>.pt>.win,.cam>.pt>.rim,.cam>.pt>.fill{visibility:hidden}}')
render_css.append("@property --nA{syntax:'<integer>';inherits:true;initial-value:0}@property --nB{syntax:'<integer>';inherits:true;initial-value:0}"
                  "@property --np{syntax:'<integer>';inherits:true;initial-value:0}@property --nq{syntax:'<integer>';inherits:true;initial-value:0}")
# (.prt, around .view: what changes only with a shot or a gun, and what's worked out from it, the portals' frames; .view: the
# eye, which moves on every frame: on one element, being animated, it had the frames worked out twice a frame)
def view_reads(inherited):
    ris = [RIDX[rn] for rn, _, inh in CAMV if inh == inherited]
    return (f'animation-name:{",".join(f"c{r}" for r in ris)};animation-timeline:{",".join(f"--t{r}" for r in ris)};'
            'animation-duration:auto;animation-timing-function:linear;animation-fill-mode:both;'
            + ''.join(f'--{prop}:var(--i{rn}, 0);' for rn, prop, inh in CAMV if rn in GLOB and inh == inherited))


render_css.append(f'.prt{{{view_reads(1)}--wpr:calc(round(var(--cwp)));--nA:calc(round(var(--cAn)));--nB:calc(round(var(--cBn)));' + portal_decls('c') + '}'
                  f'.view{{{view_reads(0)}--exr:var(--ix{PLAYER});--eyc:var(--iy{PLAYER});--ezr:var(--iz{PLAYER})}}')
EYEI = '--ex:inherit;--ey:inherit;--ez:inherit;'
VEI = '--vex:inherit;--vey:inherit;--vez:inherit;'
_EOI = '--exr:inherit;--eyc:inherit;--ezr:inherit;--cox:inherit;--coy:inherit;--coz:inherit;--yo:inherit;--yp:inherit;--cpt:inherit;--crr:inherit;'
render_css.append(f'.look{{{_EOI}'
                  f'transform:translateZ({f(PERSP)}px) rotateZ(calc(var(--crr) * 1rad)) rotateX(calc(var(--cpt) * 1rad)) translateZ({f(-PERSP)}px)}}')
# The eye just out of a portal: the crossing maps an eye up to PNEAR in front of A's plane to up to PNEAR behind B's,
# so for the pass that crosses (a frame, longer on a slow machine) the camera was outside the room, behind the surface
# it came out of. Wherever the view grazes that surface (out of a floor portal looking level, out of a wall after a
# floor portal, a wall at an angle) part of the screen looked past it: black, or the backs of faces (the surface and
# whatever is behind it are culled from there), "walls, floors or ceilings disappearing for a split second".
# While the eye is in that band behind a portal's plane (EYEB) and over its hole, it's drawn EYEP in front
# of the surface instead: past the window's plane (0.6) by its perspective's floor (1), as the eye always is going in.
# A step forward of at most EYEB + EYEP for a pass, then it walks on. (The ceiling's EYEC is the same guard for the
# eye above a ceiling portal's centre.) Only the camera: the engine's eye (the aim ray, the crossing) is unchanged.
EYEB, EYEP = PNEAR + 0.5, 1.6
render_css.append(''.join(f"@property --{p_}{{syntax:'<number>';inherits:false;initial-value:0}}" for p_ in ('ex0', 'ey0', 'ez0', 'ehA', 'ehB')))
_e0 = ['var(--ex0)', 'var(--ey0)', 'var(--ez0)']
_eh = []
for P in 'AB':
    rel_ = [f'({_e0[k]} - var(--c{P}{c}))' for k, c in enumerate('xyz')]
    dv_ = lambda v: ' + '.join(f'{rel_[k]} * var(--{P}{v}{c})' for k, c in enumerate('xyz'))
    _eh.append(f'--eh{P}:calc(sign(var(--s{P})) * sign(max(0, {dv_("n")} + {f(EYEB)})) * sign(max(0, {f(PW + 10)} - abs({dv_("t")}))) * '
               f'sign(max(0, {f(PH + 10)} - abs({dv_("b")}))) * max(0, {f(EYEP)} - ({dv_("n")})))')
render_css.append(f'.cam{{{_EOI}--ex0:calc(var(--exr) + var(--cox));--ez0:calc(var(--ezr) + var(--coz));'
                  f'--ey0:max(calc(var(--eyc) - {f(EYE)} + var(--coy)), {f(-CEIL + EYEC)});' + ';'.join(_eh) + ';' +
                  ''.join(f'--e{c}:calc({_e0[k]} + var(--ehA) * var(--An{c}) + var(--ehB) * var(--Bn{c}));' for k, c in enumerate('xyz')) +
                  '--vyt:calc(var(--yo) + var(--yp));--vex:var(--ex);--vey:var(--ey);--vez:var(--ez);'
                  f'transform:translateZ({f(PERSP)}px) rotateY(calc(var(--vyt) * 1rad)) '
                  'translate3d(calc(var(--ex) * -1px),calc(var(--ey) * -1px),calc(var(--ez) * -1px))}')
render_css.append(f'.cam>.pt,.cam>.pt>.win{{{EYEI}--vyt:inherit;--cpt:inherit;--crr:inherit}}.vc{{--xt:inherit;--xb:inherit;--xn:inherit;--K:inherit}}'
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
    render_css.append(f'.cam>.p{P}{{--ebh:calc(sign(max(0, -0.5 - ({dots["n"]}))));'
                      f'--wnr:calc(sign(max(0, {f(PERSP * WSS / 1.4)} * (100cqw / {VIEW_W}px) + {f(math.hypot(PW, PH))} - hypot({", ".join(rel)}))))}}')
    # the window's box: the part of the portal's plane on the screen (WCM), for K's pixel budget (WSS) and the culling
    U = f'(100cqw / {VIEW_W}px)'
    yaw, pitch = '(var(--vyt))', '(var(--cpt))'      # (the camera's: the view's yaw, the zones' pitch)
    wd = [f'--xt:calc({dots["t"]});--xb:calc({dots["b"]});--xn:calc({dots["n"]})']
    ws = []      # (the slant's values: below)
    wc = [f'--vcy:cos(calc({yaw} * 1rad));--vsy:sin(calc({yaw} * 1rad));--vcp:cos(calc({pitch} * 1rad));--vsp:sin(calc({pitch} * 1rad));'
          '--vcr:cos(calc(var(--crr) * 1rad));--vsr:sin(calc(var(--crr) * 1rad))']
    for c, (X, Y) in enumerate([(-1, -1), (1, -1), (-1, 1), (1, 1)]):
        X, Y = f(X * VIEW_W / 2 * WCM), f(Y * VIEW_H / 2 * WCM)
        X, Y = f'({X} * var(--vcr) + {Y} * var(--vsr))', f'({Y} * var(--vcr) - {X} * var(--vsr))'     # (unrolled)
        # the corner's ray in the world: the camera's rotation undone (pitch, then yaw) on (X, Y, -PERSP)
        z1 = f'({Y} * -1 * var(--vsp) - {f(PERSP)} * var(--vcp))'
        wc.append(f'--wq{c}y:calc({Y} * var(--vcp) - {f(PERSP)} * var(--vsp));'
                  f'--wq{c}x:calc({X} * var(--vcy) - {z1} * var(--vsy));--wq{c}z:calc({X} * var(--vsy) + {z1} * var(--vcy))')
        dn = ' + '.join(f'var(--wq{c}{a}) * {nP[k]}' for k, a in enumerate('xyz'))
        dv = lambda v: ' + '.join(f'var(--wq{c}{a}) * {T(P, v)[k]}' for k, a in enumerate('xyz'))
        wc.append(f'--wq{c}h:calc(sign(max(0, -1 * ({dn}) - 1)));'
                  f'--wq{c}t:calc(var(--xt) + var(--xn) * ({dv("t")}) / max(1, -1 * ({dn})));'
                  f'--wq{c}b:calc(var(--xb) + var(--xn) * ({dv("b")}) / max(1, -1 * ({dn})))')
        # (for the slant below: the ray along the plane's normal (n), t (u) and b (v))
        ws.append(f'--wq{c}n:calc({dn});--wq{c}u:calc({dv("t")});--wq{c}v:calc({dv("b")})')
    # Some corners' rays miss the plane (a portal seen at a slant, up close: going in, or just out of the other one
    # beside it in a corner): the part of the plane on the screen is then unbounded, but only away from the hits.
    # Each side of the view whose corners i, j split (one hits, the other misses: e{e}m) is a plane through the eye
    # that meets the portal's plane in a line from the hit corner's point (e{e}ht, e{e}hb) out to the horizon, along
    # the side's ray parallel to the plane: i + l (j - i) with l = i.n / (i.n - j.n), so (t, b) along
    # (i.n j.t - i.t j.n, i.n j.b - i.b j.n) times the sign of i.n - j.n, h_j - h_i (e{e}dt, e{e}db). The hits form
    # an unbroken run of corners, so two sides split, and what's on the screen is the hits' hull plus the cone
    # between those two lines. Its box within the portal's: the hits; each line run to the portal's edge across its
    # heading (e{e}ct at b = +-PH, e{e}cb at t = +-PW: past the portal's box if it leaves through the other edge
    # first, which the clamp takes back; not back past its start, a hit outside the box); and where the two lines
    # head opposite ways across an axis, the cone holds the direction along the other axis between them (sign: their
    # cross product), and the box runs out that way (W_BIG). A missed corner or an unsplit side counts for nothing.
    # With every corner missing nothing of the plane is on the screen (--wof). (Until 2026-12-16 any miss made the
    # window whole: walking into a portal at a slant, the whole window was rastered at K 4 and filled the screen, a
    # blur of big pixels.) Those ~45 values per window cost ~8% of a walking pass with the two portals in view, so
    # they're declared only while the portal is near enough for its window to get a K above 1 (--wnr on the portal,
    # within PERSP WSS / 1.4 of its edge, the eye's need at 1.4 rounding to 2: a container query); further off the
    # box is the hits' when all four hit, and the whole window's when some miss, as before.
    W_BIG, EDGES = 1000, ((0, 1), (1, 3), (3, 2), (2, 0))
    qs = lambda v: ', '.join(f'var(--wq{c}{v})' for c in range(4))
    ws.append('--wmix:calc(var(--wany) * (1 - var(--whit)))')
    for e, (i_, j_) in enumerate(EDGES):
        hi, hj = f'var(--wq{i_}h)', f'var(--wq{j_}h)'
        cx = lambda a: f'(var(--wq{i_}n) * var(--wq{j_}{a}) - var(--wq{i_}{a}) * var(--wq{j_}n))'
        ws.append(f'--e{e}m:abs({hi} - {hj});--e{e}dt:calc({cx("u")} * ({hj} - {hi}));--e{e}db:calc({cx("v")} * ({hj} - {hi}));'
                  f'--e{e}ht:calc({hi} * var(--wq{i_}t) + {hj} * var(--wq{j_}t));--e{e}hb:calc({hi} * var(--wq{i_}b) + {hj} * var(--wq{j_}b))')
        # (the line's heading across the other axis, +-1, a 0 taken as -1 with a tiny step, so a line along an axis
        # runs out far along it)
        for v, o, R in (('t', 'b', PH), ('b', 't', PW)):
            sg = f'(2 * sign(max(0, var(--e{e}d{o}))) - 1)'
            ws.append(f'--e{e}c{v}:calc(var(--e{e}h{v}) + var(--e{e}d{v}) * max(0, ({f(R)} * {sg} - var(--e{e}h{o})) / ({sg} * max(1, abs(var(--e{e}d{o}))))))')
    pairs = [(e1, e2) for e1 in range(4) for e2 in range(e1 + 1, 4)]
    for v, o in (('t', 'b'), ('b', 't')):
        # (wo{v}: the lines head opposite ways in o; wd{v}: then the sign of v along the cone's direction between them)
        so = [f'sign(var(--e{e}d{o}))' for e in range(4)]
        crs = ' + '.join(f'(var(--e{e1}dt) * var(--e{e2}db) - var(--e{e1}db) * var(--e{e2}dt)) * sign(var(--e{e1}d{o}))' for e1, e2 in pairs)
        ws.append(f'--wo{v}:calc(max(0, max({", ".join(so)})) * max(0, -1 * min({", ".join(so)})));'
                  f'--wd{v}:calc({"-1 * " if v == "t" else ""}sign({crs}))')
    def wbox(v, lo, slant):      # the box's low (lo) or high side in t (v = 't') or b, before the margin and the clamp
        sen, far = (f(W_BIG), f(-W_BIG)) if lo else (f(-W_BIG), f(W_BIG))       # (what counts for nothing; far out)
        terms = [f'var(--wq{c}h) * var(--wq{c}{v}) + (1 - var(--wq{c}h)) * {sen}' for c in range(4)]
        if slant:
            terms += [f'var(--e{e}m) * var(--e{e}c{v}) + (1 - var(--e{e}m)) * {sen}' for e in range(4)]
            terms.append(f'{sen} + ({far} - {sen}) * var(--wo{v}) * max(0, {"-1 * " if lo else ""}var(--wd{v}))')
        return f'{"min" if lo else "max"}({", ".join(terms)})'
    def wboxes(slant):
        cut = '(var(--whit) + var(--wmix))' if slant else 'var(--whit)'
        return (f'--wx0:calc({cut} * round(down, clamp({f(-PW)}, {wbox("t", 1, slant)} - 2, {f(PW)}), 1) + (1 - {cut}) * {f(-PW)});'
                f'--wx1:calc({cut} * round(up, clamp({f(-PW)}, {wbox("t", 0, slant)} + 2, {f(PW)}), 1) + (1 - {cut}) * {f(PW)});'
                f'--wy0:calc({cut} * round(down, clamp({f(-PH)}, {wbox("b", 1, slant)} - 2, {f(PH)}), 1) + (1 - {cut}) * {f(-PH)});'
                f'--wy1:calc({cut} * round(up, clamp({f(-PH)}, {wbox("b", 0, slant)} + 2, {f(PH)}), 1) + (1 - {cut}) * {f(PH)})')
    ws.append(wboxes(True))
    wc.append(f'--whit:min({qs("h")});--wany:max({qs("h")});' + wboxes(False) + ';'
              '--Ww:max(0, var(--wx1) - var(--wx0));--Wh:max(0, var(--wy1) - var(--wy0));'
              f'--K:clamp(1, pow(2, round(log(min({f(PERSP * WSS)} * {U} / max(1, hypot(var(--xn), max(0, abs(var(--xt)) - {f(PW)}), max(0, abs(var(--xb)) - {f(PH)}))), '
              f'sqrt({f(WAREA)} * var(--qwa, 1) * {U} * {U} / max(1, var(--Ww) * var(--Wh)))), 2))), {KMAX})')
    # The window is laid out as a circle, 2 PH K wide, and its transform squashes it into the ellipse (.vc, the room in
    # it, is stretched back by PH / PW). Never an ellipse, nor a clip-path: Chrome cuts equal circular corners in the
    # shader, but anything else with a mask layer, a second texture that multiplies what's behind it, padded on each side by two
    # screen pixels measured where the page's top left pixel falls on the window's plane (blink AdjustMaskLayerGeometry).
    # Beside a corner that pixel looks almost along the portal's wall: the padding ran up to 1000 px and changed every
    # frame, so the whole mask was rasterized again every frame, and wherever a tile of it was late the window was
    # erased: grey or bare wall in straight-edged pieces, two portals in a corner on a Retina Mac (until 2026-12-22;
    # bugs/chrome-perspective-clip-mask-size.html; tools/winmask.js). So it isn't cut to its box either (a cut ellipse
    # needs a clip-path): Chrome draws only the part on the screen anyway.
    wd.append(f'left:calc({f(-PH)} * var(--K) * 1px);top:calc({f(-PH)} * var(--K) * 1px);'
              f'width:calc({f(2 * PH)} * var(--K) * 1px);height:calc({f(2 * PH)} * var(--K) * 1px);'
              f'transform:scale(calc({f(PW / PH)} / var(--K)),calc(1 / var(--K)));'
              'perspective:calc(max(1, var(--xn) - 0.6) * var(--K) * 1px);'
              f'perspective-origin:calc((var(--xt) * {f(PH / PW)} + {f(PH)}) * var(--K) * 1px) calc((var(--xb) + {f(PH)}) * var(--K) * 1px)')
    # Off screen (--wof): the window's box on the screen is empty (outside the ellipse's box), or no corner's ray
    # hits the plane (the view turned away from it: no part of it nearer than hundreds of times the eye's distance),
    # or the eye is behind the plane, or the portal's centre is more than a portal behind the camera. Then the
    # window's contents aren't styled at all (content-visibility: hidden skips its copy of the room and the windows
    # within it, keeping their state): the copies were over a third of a walking pass, restyled every frame whether
    # the portal was in view or not (rooms, high: 68 units walked a second, 200 with no windows at all).
    fw = ('(var(--vcp) * var(--vsy))', '(-1 * var(--vsp))', '(-1 * var(--vcp) * var(--vcy))')     # (the view's direction)
    fd = lambda v: ' + '.join(f'{T(P, v)[k]} * {fw[k]}' for k in range(3))
    zc = f"(-1 * (var(--xt) * ({fd('t')}) + var(--xb) * ({fd('b')}) + var(--xn) * ({fd('n')})))"
    # (and outside the view's frustum, WCM wide: by more than the portal's radius from one of the four planes through
    # the eye and two neighbouring corners' rays, their inward normals cross(q0, q2) left, cross(q3, q1) right,
    # cross(q1, q0) top, cross(q2, q3) bottom; the portal's centre from the eye is -(xt t + xb b + xn n))
    rel = [f"(-1 * (var(--xt) * {T(P, 't')[k]} + var(--xb) * {T(P, 'b')[k]} + var(--xn) * {T(P, 'n')[k]}))" for k in range(3)]
    wc.append(';'.join(f'--wr{"xyz"[k]}:calc({rel[k]})' for k in range(3)))
    qv = lambda c: [f'var(--wq{c}{a})' for a in 'xyz']
    cr = lambda u, v: [f'({u[1]} * {v[2]} - {u[2]} * {v[1]})', f'({u[2]} * {v[0]} - {u[0]} * {v[2]})', f'({u[0]} * {v[1]} - {u[1]} * {v[0]})']
    outs = []
    for a_, b_ in ((0, 2), (3, 1), (1, 0), (2, 3)):
        n_ = cr(qv(a_), qv(b_))
        outs.append(f"sign(max(0, -1 * ({' + '.join(f'var(--wr{c}) * {n_[k]}' for k, c in enumerate('xyz'))}) - {f(PH + 4)} * hypot({', '.join(n_)})))")
    wc.append(f"--wof:calc(min(1, sign(max(0, -0.5 - var(--xn))) + sign(max(0, -100 - {zc})) + (1 - var(--wany)) + var(--wany) * (1 - sign(var(--Ww) * var(--Wh))) + {' + '.join(outs)}));"
              'content-visibility:if(style(--wof: 1): hidden; else: visible)')
    render_css.append(f'.p{P}>.win{{{";".join(wd)}}}.cam>.p{P}>.win{{{";".join(wc)}}}'
                      f'@container style(--wnr: 1){{.cam>.p{P}>.win{{{";".join(ws)}}}}}')
    tQ, bQ, nQ = T(Q, 't'), T(Q, 'b'), T(Q, 'n')
    dotc = lambda v: ' + '.join(f'{v[k]} * {cQ[k]}' for k in range(3))
    mv = []
    for k in range(3):
        mv += [f'calc(-1 * {tQ[k]})', bQ[k], f'calc(-1 * {nQ[k]})', '0']
    mv += [f'calc({dotc(tQ)} + {f(PW)})', f'calc(-1 * ({dotc(bQ)}) + {f(PH)})', f'calc({dotc(nQ)})', '1']
    # the eye seen from inside the copy (for the spheres' discs): Q's centre - xt tQ + xb bQ - xn nQ
    ve = [f'calc({cQ[k]} - var(--xt) * {tQ[k]} + var(--xb) * {bQ[k]} - var(--xn) * {nQ[k]})' for k in range(3)]
    render_css.append(f'.p{P}>.win>.lo>.discs{{' + ''.join(f'--ve{a}:calc({cQ[k]} - {LOD_D} * {nQ[k]});' for k, a in enumerate('xyz')) + '}')
    render_css.append(f'.p{P}>.win>.vc{{transform:scale3d(calc({f(PH / PW)} * var(--K)), var(--K), var(--K)) matrix3d({",".join(mv)});--vex:{ve[0]};--vey:{ve[1]};--vez:{ve[2]}}}')
    # in this window: the wall of the portal it looks out of is the window itself, and that portal too
    render_css.append(f'.p{P} .vc .p{Q}{{display:none}}')
    # ... and P itself while it lies behind Q's plane (portals on the two sides of a wall): it would come out in front of
    # its own window, and its window within (drawn whole at K 1: a coarse copy of the view) would cover the view
    dPQ = ' + '.join(f'({cP[k]} - {cQ[k]}) * var(--{Q}n{c})' for k, c in enumerate('xyz'))
    render_css.append(f'.p{P}>.win>.vc{{--pbh:calc(sign(max(0, -0.5 - ({dPQ}))))}}'
                      f'@container style(--pbh: 1){{.p{P}>.win>.vc>.p{P}{{display:none}}}}')
    for k in range(1, 7):
        render_css.append(f'@container style(--s{Q}: {k}) and style(--g{Q}: 0){{.p{P} .vc .k{k}{{display:none}}}}')
    # ... and on a block: that face, and every face wholly behind its plane (BEHIND): the window's copy is placed so
    # that Q's plane lies on P's, so what's behind Q (the block itself, the floor under a top, the next room behind a
    # wall) would come out in front of P's window and cover it (the room's surfaces have nothing behind them)
    if RTB:
        if P == 'A':     # (registered, so the calc below is a number the faces' style() tests can match)
            render_css.append(''.join(f"@property --bh{n_}{{syntax:'<integer>';inherits:true;initial-value:0}}"
                                      for n_ in [f'k{k}' for k in range(1, 7)] + [f'pq{j}{fc}' for j in range(RTB) for fc in 'tulrbf']))
        # (RTB: the blocks are known only at runtime, so the same test per pass, on the copy's .room: a face is behind
        # when its farthest point along Q's normal is within 0.5 of Q's plane, Q on a block. Every flag is written here,
        # so a copy within a copy (its own rule, by the child chain) doesn't add the outer copy's)
        nQ = T(Q, 'n')
        cn = ' + '.join(f'{cQ[i]} * {nQ[i]}' for i in range(3))
        far = lambda bx: ' + '.join(f'{nQ[i]} * {lo}' if lo == hi else f'max({nQ[i]} * {lo}, {nQ[i]} * {hi})'
                                    for i, (lo, hi) in enumerate(bx))
        beh = lambda bx: f'calc(sign(var(--g{Q})) * sign(max(0, 0.5 - ({far(bx)}) + {cn})))'
        bl = [f'--bh{n_[1:]}:{beh(tuple((f(a), f(b)) for a, b in bx))}' for n_, bx in _ROOMF.items()]
        for j in range(RTB):
            V_ = lambda n: f'var(--lb{n}{j})'
            X0, X1 = f'({V_("x")} - {V_("hx")})', f'({V_("x")} + {V_("hx")})'
            Z0, Z1 = f'({V_("z")} - {V_("hz")})', f'({V_("z")} + {V_("hz")})'
            Y0, Y1 = f'(-1 * {V_("top")})', f'(-1 * {V_("bot")})'
            for fc, bx in (('t', ((X0, X1), (Y0, Y0), (Z0, Z1))), ('u', ((X0, X1), (Y1, Y1), (Z0, Z1))),
                           ('l', ((X0, X0), (Y0, Y1), (Z0, Z1))), ('r', ((X1, X1), (Y0, Y1), (Z0, Z1))),
                           ('b', ((X0, X1), (Y0, Y1), (Z0, Z0))), ('f', ((X0, X1), (Y0, Y1), (Z1, Z1)))):
                bl.append(f'--bhpq{j}{fc}:{beh(bx)}')
        render_css.append(f'.p{P}>.win>.vc>.room{{{";".join(bl)}}}')
    for k in ([] if RTB else PBLK):
        for sd, s_ in ([('t', 1)] if k in PTOPS else []) + [(sd, PSURF[sd]) for sd in PSIDE_OF.get(k, ())]:
            # (as flags on the copy's .room, --bh<face>, each face hiding itself on its own: a rule on the faces with
            # :is(<those faces>) was tried, list and all, on every face restyled, every pass)
            fl = [f'.pq{k}{sd}'] + BEHIND.get((k, sd), [])     # (RTB: nothing worked out behind)
            render_css.append(f'@container style(--g{Q}: {k + 1}) and style(--s{Q}: {s_}){{.p{P} .vc>.room{{' +
                              ''.join(f'--bh{x[1:]}:1;' for x in fl) + '}}')
    render_css.append(f'@container style(--s{P}: 0){{.p{P}{{display:none}}}}')
render_css.append('@container style(--pp: 0){.pt>.win{display:none}}')     # (alone, a portal is its lid: ui.css .fill)
# a window within a window: its eye is the copy's (the eye mapped through the outer portal: --vex...), and it is drawn
# whole at K 1 (the box and the supersampling follow the real camera's rays, which a copy doesn't have)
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
if RTB:      # every face of every slot, placed from its values; a top and a side twice, as steel and as a panel that takes
    # portals (.po), one shown by its code (static backgrounds: an image chosen through a var() repaints every restyle)
    V_ = lambda n, k: f'var(--lb{n}{k})'
    for k in range(RTB):
        x, z, hx, hz, top, bot = (V_(n, k) for n in ('x', 'z', 'hx', 'hz', 'top', 'bot'))
        hh, my = f'({top} - {bot})', f'(-0.5 * ({top} + {bot}))'
        px = lambda e: f'calc(({e}) * 1px)'
        faces = [('t', 'tp', f'2 * {hx}', f'2 * {hz}', f'translate3d({px(x)},{px("-1 * " + top)},{px(z)}) rotateX(90deg)', 't'),
                 ('u', 'bt', f'2 * {hx}', f'2 * {hz}', f'translate3d({px(x)},{px("-1 * " + bot)},{px(z)}) rotateX(-90deg)', 'u')]
        for sd, rot, dx, dz, wd in (('l', 'rotateY(-90deg)', f'-1 * {hx}', '0', f'2 * {hz}'), ('r', 'rotateY(90deg)', hx, '0', f'2 * {hz}'),
                                    ('b', 'rotateY(180deg)', '0', f'-1 * {hz}', f'2 * {hx}'), ('f', '', '0', hz, f'2 * {hx}')):
            faces.append((sd, 'sd', wd, hh, f'translate3d({px(x + " + " + dx)},{px(my)},{px(z + " + " + dz)}) {rot}'.strip(), 'x' if sd in 'lr' else 'z'))
        for fc, kind, wd, ht, tr, code in faces:
            render_css.append(f'.pq{k}{fc}{{width:{px(wd)};height:{px(ht)};margin:{px(f"-0.5 * {ht}")} 0 0 {px(f"-0.5 * {wd}")};transform:{tr};'
                              f'display:if(style(--bhpq{k}{fc}: 1): none; style(--lp{code}{k}: 1): block; else: none)}}')
            _plh.append(f'<i class="pq {kind} pq{k}{fc}"></i>')
            if fc != 'u':
                render_css.append(f'.pq{k}{fc}.po{{display:if(style(--bhpq{k}{fc}: 1): none; style(--lp{code}{k}: 2): block; else: none)}}')
                _plh.append(f'<i class="pq {kind} po pq{k}{fc}"></i>')
for k, pt in enumerate([] if RTB else PLATS):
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
        if SHOW:    # (lowered by its register PD<k> (.view: --cpd<k>) until it has risen)
            tr = f'translateY(calc(var(--cpd{k}) * 1px)) {tr}'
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
        # (the place too is 0 on a face without the portal: a shot then leaves its background as it was. Placed there at
        # strength 0, every wall in every copy of the room was rasterized again on every shot, ~100 ms of the opening)
        dec.append(f"--on{P}:{on};--sp{P}:calc(var(--on{P}) * {f(SPILL * 100)}%);--sx{P}:calc(({px(P)}) * var(--on{P}) * 1px);--sy{P}:calc(({py(P)}) * var(--on{P}) * 1px)")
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
    if RTB:
        _spill(f'.pq{k}t', 1, k + 1, lambda P, k=k: f'{cv("x")(P)} - var(--lbx{k}) + var(--lbhx{k})',
               lambda P, k=k: f'{cv("z")(P)} - var(--lbz{k}) + var(--lbhz{k})', 2.6 * PW, 2.1 * PH)
        continue
    _spill(f'.pq{k}t', 1, k + 1, lambda P, pt=pt: f'{cv("x")(P)} - {f(pt["x"] - pt["hx"])}',
           lambda P, pt=pt: f'{cv("z")(P)} - {f(pt["z"] - pt["hz"])}', 2.6 * PW, 2.1 * PH)
# a side that takes portals (PSIDE_OF): placed as the room's wall facing the same way (box x along the face as the
# wall's, box y down from the block's top)
for k, sds in PSIDE_OF.items():
    pt = PLATS[k]
    if RTB:      # (the corners as expressions)
        x0, x1, z0, z1, tp_ = (f'(var(--lbx{k}) - var(--lbhx{k}))', f'(var(--lbx{k}) + var(--lbhx{k}))',
                               f'(var(--lbz{k}) - var(--lbhz{k}))', f'(var(--lbz{k}) + var(--lbhz{k}))', f'var(--lbtop{k})')
    else:
        x0, x1, z0, z1, tp_ = (f(v) for v in (pt['x'] - pt['hx'], pt['x'] + pt['hx'], pt['z'] - pt['hz'], pt['z'] + pt['hz'], pt['top']))
    bx = {'l': lambda P, z0=z0: f'{cv("z")(P)} - {z0}', 'r': lambda P, z1=z1: f'{z1} - {cv("z")(P)}',
          'b': lambda P, x1=x1: f'{x1} - {cv("x")(P)}', 'f': lambda P, x0=x0: f'{cv("x")(P)} - {x0}'}
    for sd in sds:
        _spill(f'.pq{k}{sd}', PSURF[sd], k + 1, bx[sd], lambda P, tp_=tp_: f'{cv("y")(P)} + {tp_}', 2.6 * PW, 2.1 * PH)
render_css.append('.wl::before,.pq.tp::before,.pq.sd.po::before{content:"";position:absolute;inset:0;pointer-events:none;background:'
                  'radial-gradient(var(--srx) var(--sry) at var(--sxA) var(--syA),color-mix(in srgb,var(--ta) var(--spA),transparent) 38%,transparent),'
                  'radial-gradient(var(--srx) var(--sry) at var(--sxB) var(--syB),color-mix(in srgb,var(--tb) var(--spB),transparent) 38%,transparent)}')
# Face culling (a level with more than ZMIN blocks; cull.py): the floor is cut into cells, and each cell's set of the
# block faces that can be seen from anywhere in it (any eye height; grown by a portal's size) is computed at build. The
# eye's cell (--ecel, on .cam from the eye; inherited, so it restyles the scene only when it changes) hides the rest in
# the eye's view (visibility: hidden: the face's layer isn't drawn, and showing it again is cheap); a window's copy is
# the view out of its far portal Q, so it hides what the cell just in front of Q can't see (--qcQ). (Rooms' 168 faces:
# 35-105 seen from a cell, median 68: the compositor drew every face of every room in every copy, every frame.)
CULL = ZNAMES and not XGEOM and not RTB and os.environ.get('CULL', '1') == '1'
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
    # per restyle). (A rule per cell on the faces, .pq:is(<the cell's hidden faces>), was dear: the faces restyle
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
render_css.append(''.join(f'.pq{k}{fc}{{display:if(style(--bhpq{k}{fc}: 1): none; else: block)}}' for k, fc in ([] if RTB else DRAWN)) +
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
    # (declared only while both are: a wrapper is animated, so works it out twice, on every frame for the balls')
    render_css.append(f'@container style(--pp: 1){{{GSEL}{{--gs{P}:calc(sign(max(0, 1 - pow(({d["t"]}) / {f(PW)}, 2) - pow(({d["b"]}) / {f(PH)}, 2))) * '
                      f'sign(max(0, var(--gr) - abs({d["n"]}))))}}}}')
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
    _glit.append(f'--k{fi}:color-mix(in oklab,var(--cs) calc((0.42 + 0.58 * max(0, {lam})){" * var(--ls)" if SHADE else ""} * 100%),#07080a)')
render_css.append('.gm>.bx{--lgx:inherit;--lgy:inherit;--lgz:inherit;' + ';'.join(_glit) + '}')
if SHADE:   # (min: unshaded, as the body's own faces: "Quality min: bodies unshaded")
    render_css.append('#qmin:checked~#app .gm>.bx{' + ';'.join(_glit).replace(' * var(--ls)', '') + '}')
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
# (and the balls are plain discs: no cube, no texture)
BODIES_LO = re.sub(r'<i class="sh s\d+"></i>', '', bodies_html('')).replace(BALL_CUBE, '')
BODIES_LO = re.sub(r'<i class="disc tx mt\d+">', '<i class="disc">', BODIES_LO)


def portal_html(P, level, main=False):
    lo = REC - level + 1 >= LOD     # (the copy in this portal's window: the eye's portals' copies are the 1st)
    inner = (f'<div class="win"><div class="vc{" lo" if lo else ""}">{ROOM_HTML}{BODIES_LO if lo else bodies_html(P)}'
             f'{portal_html("A", level - 1)}{portal_html("B", level - 1)}</div></div>'
             if level > 0 else '')
    # (the lid, .fill, over the window: a plain disc in a copy. The ripple, a backdrop filter, only in the eye's view)
    lid = '<i class="fill">' + ('<i class="bk"></i><i class="ir"><i class="v1"></i><i class="v2"></i></i><i class="eye"></i>' if main else '') + '</i>'
    # (two elements in the same place: what changes on every frame is worked out on the window's, and an element whose own values
    # change has all its children restyled if one takes them with an inherit: the lid, the rim and the ripple were, finished
    # animations and all, 6 of the ~35 elements a frame with the two portals in view)
    pt = f'<div class="pt p{P}{"" if level else " pd"}">'
    return ((f'{pt}{inner}</div>' if inner else '') + f'{pt}{lid}<i class="rim"></i>{"<i class=rip></i>" if main else ""}</div>')


SCENE_HTML = ROOM_HTML + BODIES_HTML + portal_html('A', REC, True) + portal_html('B', REC, True)

# the HUD inside the view (it reads the weapon): the gun, the weapon bar
HUD_HTML = ('<div class="hud"><i class="zh zhl"></i><i class="zh zhr"></i><i class="zh zht"></i><i class="zh zhb"></i>'
            '<div class="gun"><i class="g1"></i><i class="g2"></i><i class="g3"></i><i class="g4"></i></div>'
            '<div class="bar"><i class="wp0">tractor</i><i class="wp1">rift</i><i class="wp2">rift</i><i class="wpr">reset</i></div>'
            '<i class="xh"></i></div>')

NRT = (NLT + 1) // 2
assert NLT % 2 == 0
# The register cells in groups, each locked on the passes that don't write it: each body's (.cel0, .cel1, ...: written while it is
# simulated), the portals' (.celp: by a shot); reset writes them all. The rest are the globals', the sleep counters'
# and the shades' (two bodies' to a cell). A group has its own scroller, inside the lock: a hidden one keeps its scroller's size with
# its cells' places, so what the timelines say stands still whatever happens meanwhile. (With one for all, a page zoomed, or moved
# to a screen of another density, laid that scroller out and not the locked cells: every portal and body somewhere else at once)
_owner = {f'{fl.upper()}{i}': i for i in range(N) for fl in FIELDS} | {r[0]: 'p' for r in REGS if re.fullmatch('P[AB][a-z]', r[0])}
_cell = {k: {_owner.get(r[0]) for r in REGS[2 * k:2 * k + 2]} for k in range(NRT, NREGEL)}
_cells = lambda ks: ''.join(f'<i id="r{k}"></i>' for k in ks)
_writes = {'p': '--ps', **{i: f'--ac{i}' for i in range(N)}}
_scroller = lambda ks: f'<div class="sc">{_cells(ks)}</div>'
reg_html = _scroller(k for k, o in _cell.items() if len(o) > 1 or None in o)
reg_html += ''.join(f'<div class="cel cel{o}">{_scroller(k for k, c in _cell.items() if c == {o})}</div>' for o in _writes)
render_css.append(lbl.section('Register cells asleep (.celp, .cel0, .cel1, ...)', 'registers that keep their values: their cells are locked, as the levels are on a pass that writes nothing'))
render_css.append('.cel{position:absolute;left:0;top:0;width:0;height:0}@supports (scroll-initial-target: nearest){.cel{contain:strict;content-visibility:hidden}' +
                  ''.join(f'@container style({n}: 1) or style(--rst: 1){{.cel{o}{{content-visibility:visible}}}}' for o, n in _writes.items()) + '}')
reg_rt = f'<div class="regs rt">{_scroller(range(NRT))}</div>'
render_css.append('.rt,.rt *{' + ''.join(f'--{rn}:inherit;' for rn, *_ in [(r[1],) for r in REGS[:NLT]]) + '}')
ENG_HTML = ('<div class="eng" id="ENG"><div class="ini" id="INI">' +
            ''.join(f'<div class="lv" id="ts{s_}">' for s_ in range(NTS)) +
            ''.join(f'<div class="lv" id="LR{k}">' for k in range(1, NREAD + 1)) + '<div class="lv" id="LS"><div class="lv" id="LC"><div class="lv" id="LT">' + reg_rt +
            '<div class="lv" id="LM"><div class="lv" id="LW">' +
            ''.join(f'<div class="lv" id="L{l}">' + ('<i class="beam"></i>' if l == 0 else '') for l in range(NLEV)) +
            '<div class="regs">' + reg_html + '</div>' +
            '</div>' * (NLEV + 5 + NREAD) +
            f'<div class="prt"><div class="view"><div class="look"><div class="cam">{SCENE_HTML}</div></div>{HUD_HTML}</div></div>' +
            '</div>' * NTS + '</div></div>')
ENG_CSS = PHYS_CSS + '\n' + '\n'.join(render_css)
# A page property must not reuse an engine name: the later @property wins. The windows' corners were --q0x … --q3z
# (2026-11-29 to 2026-12-16), registered not inherited, which are also bodies 0–3's predicted quaternion: the solver's
# final state read their x, y, z as 0, so those bodies' orientation reset to upright on every step.
_regs = {}
for _m in re.finditer(r'@property (--[\w-]+)(\{[^}]*\})', ENG_CSS):
    if _regs.setdefault(_m.group(1), _m.group(2)) != _m.group(2):
        raise SystemExit(f'gen.py: {_m.group(1)} registered twice, differently ({_regs[_m.group(1)]} and {_m.group(2)}): rename one')

frag = dict(N=N, css=ENG_CSS, html=ENG_HTML, nprops=sum(len(r.decls) for r in sheet.rules), nlev=NLEV, nreg=len(REGS),
            bodyinfo=[dict(k=b['k'], h=b.get('h'), r=b.get('r')) for b in BODIES],
            regs=[r[0] for r in REGS],
            consts=dict(RATE=round(1 / STEP, 6), SLEEP_K=SLEEP_K, SLEEP_DX=SLEEP_DX, WALKV=WALKV, VW=VIEW_W, VH=VIEW_H, HS=HS, PERSP=f(PERSP), PITCH=f(PITCH), ZX=ZX, ZY=ZY, EYE=f(EYE), WX=WX, WZ=WZ, CEIL=CEIL,
                        PW=f(PW), PH=f(PH), PSNAP=f(PSNAP), EYEB=f(EYEB), EYEP=f(EYEP), YP=YP, WKP=WKP, SROWS=SROWS, SCR=SCR, SROWS_FF=SROWS_FF, SCR_FF=SCR_FF, GRAV=f(GRAV),
                        **(dict(SHOW_CAM=SHOW_CAM, SHOW_ROOM=SHOW_ROOM, YO=SCENES[LV.name]['yo'], EYEC=EYEC, PD0=PD0) if SHOW else {})),
            plats=PLATS0 if RTB else PLATS, drawn=DRAWN, rtb=RTB, level=dict(name=LV.name, path=os.path.abspath(LEVEL), test=XGEOM))
dst = sys.argv[1] if len(sys.argv) > 1 else 'engine.json'
open(dst, 'w').write(json.dumps(frag))
print(f'{dst}: N={N} {sum(len(r.decls) for r in sheet.rules)} props ({sum(len(r.decls) for r in sheet.rules if r.gate is None)} ungated), {len(groups)} groups, '
      f'{NLEV} levels, {len(REGS)} registers, level {LV.name}: {len(PLATS)} platforms in {'/'.join(map(str, NSL))} slots ({len(DRAWN)} faces drawn), css {len(ENG_CSS) // 1024} KB', file=sys.stderr)
