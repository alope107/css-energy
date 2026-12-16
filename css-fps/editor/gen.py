#!/usr/bin/env python3
"""{ Cascade } level editor, with no JavaScript: `python3 editor/gen.py out/editor.html` (`make editor`; editor/README.md).

An isometric, drag-and-drop editor after Portal 2's Perpetual Testing Initiative, in CSS: the room is CSS 3D, pieces
are dragged in from a palette, and the page shows the level's CSS (levels/README.md's format) as live text to select
and copy into levels/<name>.css, or into the playtest page's level CSS box. How it works:

- Drag: pressing a piece makes it :active; while it is, the grid cell under the pointer is :hover (what's dragged lets
  the pointer through to the cells under it). Hand-written :has() rules turn that into a few integer inputs on #in and
  #out: what's pressed (--kind, --slot), what's under the pointer (--tgt) and its cell (--cu, --cv, --hh), the view
  (--rot). Everything else is a cssgraph program (shared/py/cssgraph, as src/gen.py's values are) computed from them:
  which latch each drag sets and to what, the generic values each piece's elements draw from, the numbers. A block's
  knobs read a grid laid from its corner (footprint) or a ruler of height bands standing at it (height, lift), so they
  never depend on another stored value.
- Touch (@media (pointer: coarse), --tch): a finger can't drag (its move gives no :active or :hover), but a tap makes
  what it hits :active for ~150 ms and leaves it :hover. So there it's tap, then tap: a tap on a piece selects it (as a
  click does), and a tap on a cell (its :active, not :hover, is the target: --tgt, --cu, --cv) moves the selected
  piece there. The floor's deselect and the palette's drop-to-remove are mouse-only; a palette tap adds the block in the
  middle. Block tops have their own grid of cells outside the face (.f.tp), taking taps only while a body is
  selected, so a tap there doesn't press the block. The steppers (the selected block's position and sizes) are buttons, one per
  value, the value's - and + only showing: a latch can't add one to itself.
- Memory: every stored value is a registered custom property with `transition: <prop> 0s 999999s`. While a drag sets
  it (its set flag, computed on #in from the inputs, is 1: the program gates the latch's value on it, and trans() its
  delay) its delay is 0s and it follows the pointer; when the drag ends its declared value goes back, and the transition
  toward that waits 999999 s: the value stays where it was dropped (a latch).
- Two rules for latches, both from Chrome's transitions:
  - A latch can't be set back to its declared value while it's held away from it (the held transition already ends
    there, so nothing changes). So each latch is declared UNSET (-999), a value no drag sets, and everything reads
    --D<name>, which is the start value while the latch is UNSET.
  - A latch must never read another latch on its own element: Chrome works out a transition's values without the
    element's running transitions, so the other latch reads as its start value there (drag b = 9 - a with a held at
    5: 4 while dragging, 9 once released). Latches on ancestors are fine: they're inherited whole. So the state is in
    four nested layers (#l0-#l3, #o0-#o3: a cssgraph gate queries the parent, where the set flags are), each reading only those above it: L0 (the selection: a
    tap moves the selected piece, so every other latch's set flag may read it, computed on L0), L1 (portals, facing, block sizes and
    heights), L2 (block positions: centring the footprint on the pointer needs the size), L3 (bodies: they land on
    block tops, whose cells need the blocks' positions and heights).
- Speed (a drag restyles on every pointer move): every :has() argument walks its anchor's whole subtree, so the
  anchor, #in, holds only the room, palette and inspector (~3000 elements; its numbers are counters), the arguments
  are generic (~160: .c7 is column 7 of whichever grid is hovered), and the Level CSS panel is outside #in in #out, with its
  own copy of the inputs from the same rules (`#in:has(...) ~ #out`). The --D properties aren't inherited
  (let(inherits=False): carry() hands them to the elements that read them), and drag modes that switch
  pointer-events live on .scene and .pal: a `#in:has(...) .tp i` rule would restyle every cell on every move.
- Output: each number in the Level CSS panel is real text, four digit cells of ten spans each, one shown by
  `if(style(--d0: 3))` from the value; hidden spans aren't copied, so selecting the panel copies plain text.
- The Level CSS is the level's lv-* rules (what the build reads) and then the engine's #INI{} start state (what the
  playtest page's level CSS box applies; reset starts from it; the build ignores it): bodies, portals and facing in the engine's
  frame, with gen.py's asleep counter and shade(), and every block slot (--iB<k>on, corners, portal flag). The playtest
  page (src/gen.py RTB, out/playtest.html, /playtest) reads its blocks from the --iB lines (a built level's are
  constants in its engine); the bodies are a fixed set, so their engine indices never change.
- The view turns by 90 degrees the shorter way round: what's transitioned is the angle's cosine and sine (--rc, --rs)
  and --rotd is their atan2(), so 315 -> 45 goes through 0, not back through 180.

The state lives only in the page: a reload starts over (the Level CSS is the save file). The room is the lab's,
1120 x 1120 x 440; blocks snap to 40 across and 20 up, at most 10 blocks; the player, 4 cubes and 3 balls.
"""
import base64, math, os, re, sys, urllib.parse

# the engine's start-state constants, read from src/gen.py so the #INI can't drift from what the build writes
# (tools/editor.js checks the panel's #INI against the #INI gen.py writes for the same level)
_GEN = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'gen.py')).read()


def _const(pat):
    m = re.search(pat, _GEN)
    assert m, f'editor/gen.py: src/gen.py has no {pat!r}'
    return m.group(1)


SLEEP_K = int(_const(r"SLEEP_K = int\(os\.environ\.get\('SLEEP_K', (\d+)\)\)"))   # a body resting on the floor starts asleep: --isc SLEEP_K + 1
BAMB = float(_const(r'\nBAMB = ([\d.]+)'))                                    # shade(): the light under a platform, at least

S = 0.5                  # px per game unit
C = 40                   # grid cell (game units)
N = 28                   # cells across the room: 1120 / 40
LV = 20                  # height step (game units)
NL = 22                  # height steps to the ceiling: 440 / 20
HALF = N * C // 2        # 560: the walls are at +-560
MAXF = 14                # the largest footprint, in cells (560 units)
WC = N // 2             # a wall's hover cells across (80 units each: portals are 100 wide)
HDR = 52                 # the header's height (px)
INS = 314                # the inspector's height (px): the Level CSS panel sits under it
TC = MAXF // 2           # a block top's hover cells across (80 units: where bodies land)
NB = 10                  # block slots
CUBES = [1, 2, 3, 4]     # body slots: cubes, then balls (0 is the player)
BALLS = [5, 6, 7]
NO = 1 + len(CUBES) + len(BALLS)
BIG = '999999s'
UNSET = -999           # every latch's own value until a drag sets it (see trans())
CPX = C * S              # a cell on screen: 20 px
LPX = LV * S             # a height step on screen: 10 px
RPX = HALF * S           # half the room on screen: 280 px
WALLS = {3: 'wall-x', 4: 'wall+x', 5: 'wall-z', 6: 'wall+z'}
BODY_COL = {1: '#f2b134', 2: '#ed6a5a', 3: '#7bd389', 4: '#9b8cff', 5: '#5aa9e6', 6: '#ff8fb1', 7: '#ff9f43'}
# the portals' colours: the game's rims (src/build.py, `for P, col, mid, core in`), A then B
PCOL = re.findall(r"\('[AB]', '(#[0-9a-f]{6})'", open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'build.py')).read())
assert len(PCOL) == 2, 'editor/gen.py: src/build.py has no portal rim colours'
# the { Cascade } logo (../cascade-logo), still: its resting pose (no animation, and its keyframes dropped)
# the tab's icon: the logo's two portals (../cascade-logo/favicon.svg), as src/build.py puts it in the game's pages
FAVICON = 'data:image/svg+xml,' + urllib.parse.quote(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'cascade-logo', 'favicon.svg')).read().strip(), safe=' /=:.,-')
LOGO = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'cascade-logo', 'cascade-logo-transparent.svg')).read()
while '@keyframes' in LOGO:
    i = LOGO.index('@keyframes')
    j, depth = LOGO.index('{', i), 0
    for j in range(j, len(LOGO)):
        depth += {'{': 1, '}': -1}.get(LOGO[j], 0)
        if depth == 0:
            break
    LOGO = LOGO[:i] + LOGO[j + 1:]
LOGO = LOGO.replace('</style>', '*{animation:none!important}</style>', 1).replace('viewBox="0 0 1000 340" width="1000" height="340"', 'viewBox="70 12 860 316"', 1)
assert 'viewBox="70 12' in LOGO   # (cropped to the braces' glow)
# block types: palette tile, name in the level, (w, d, h) in cells and steps, bottom (steps up), portal sides
TYPES = [('Block', 'block', (2, 2, 4), 0, 0), ('Step', 'step', (4, 4, 3), 0, 0),
         ('Platform', 'platform', (4, 5, 1), 6, 0), ('Wall', 'wall', (6, 1, NL), 0, 1)]
# the inspector's steppers: (value, label, lowest, highest, game units per step, offset shown): the position (the
# block's min corner on the floor), then the sizes
STEPS = [('x', 'X', 0, N - 1, C, -HALF), ('z', 'Z', 0, N - 1, C, -HALF), ('w', 'Width', 1, MAXF, C, 0),
         ('d', 'Depth', 1, MAXF, C, 0), ('h', 'Height', 1, NL, LV, 0), ('y', 'Bottom', 0, NL - 1, LV, 0)]

# the starting level (the lab's layout, on the grid): block (x, z, w, d, y, h, type, portal), body (x, z, level)
START_BLOCKS = {0: (4, 8, 4, 4, 0, 3, 1, 0), 1: (1, 2, 5, 5, 0, 6, 0, 0), 2: (8, 0, 12, 3, 10, 1, 2, 0),
                3: (19, 15, 4, 4, 7, 1, 2, 0)}
START_BODIES = {0: (14, 23, 0), 1: (11, 10, 0), 2: (13, 10, 0), 3: (11, 12, 0), 4: (13, 12, 0), 5: (17, 6, 0), 6: (6, 18, 0), 7: (22, 10, 0)}
START_PORTALS = [(3, 7, 1), (5, 10, 1)]       # (surface, u, v): a wall's u counts 80-unit cells, the floor's 40

# ---------------------------------------------------------------------------------------------------------------
# the computation, on cssgraph (../../shared/py/cssgraph), as gen.py's own values are
# ---------------------------------------------------------------------------------------------------------------
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'shared', 'py'))
import cssgraph as cg                                   # noqa: E402
from cssgraph import FLAG, INTEGER, NUMBER              # noqa: E402
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import rover                                            # noqa: E402  (the player, as the game draws it)
ROVER_HTML, ROVER_CSS = rover.build()
ROVER_HTML = '<div class="rvp">' + re.sub(r'<i class="rf rv\d+ rtr"></i>', '', ROVER_HTML) + '</div>'   # (no treads)

# The hand-written :has() rules below report what's happening as a few integers on #in and #out (the inputs); the
# program computes everything else from them. What's pressed: its kind and its slot (and which facing button).
K_FACE, K_MOVE, K_HEIGHT, K_FOOT, K_LIFT = 1, 2, 3, 4, 5      # a block's face, and its knobs ✥ ▲ ◢ ⇕
K_PAL = 6                                               # 6-9: a palette handle, block type 0-3
K_BODY, K_PORTAL, K_PON, K_POFF, K_RM, K_YAW, K_FLOOR = 10, 11, 12, 13, 14, 15, 16
K_SW, K_SD, K_SH, K_SY = 17, 18, 19, 20                 # the selected block's steppers: width, depth, height, lift (to --aj)
K_SX, K_SZ = 21, 22                                     # and its position
K_BADD, K_ORM = 23, 24                                  # a body's palette handle (adds it), a body's Remove button
# what's under the pointer during a drag (and the cell in that grid: --cu its column, --cv its row)
T_FLOOR, T_PAL, T_FG, T_RUL, T_TOP = 1, 2, 7, 8, 10    # 3-6: the walls (WALLS); 10+k: block k's top
# --sel: what's selected, 0 none, 1+k block k, 101+k body k, 201+i portal i (codes under 256: a style() query
# never matches a calc()-computed <integer> above 255, bugs/README.md)

p = cg.Program()
kind, slot, aj, tgt, cu, cv, hh, rot = (p.input(n, INTEGER) for n in ('kind', 'slot', 'aj', 'tgt', 'cu', 'cv', 'hh', 'rot'))
# --tch: 1 on a touch screen (@media (hover: none)). Touch has no drags (a finger's move gives no :active or :hover), so
# there a tap on a cell (:active) is the target: tgt, cu, cv come from the tapped cell, and it moves the selected piece
tch = p.input('tch', FLAG)
kis = lambda k: cg.equal(kind, k)
floor_, pal, fgh, rulh = (cg.equal(tgt, t) for t in (T_FLOOR, T_PAL, T_FG, T_RUL))
wall, top = (tgt >= 3) & (tgt <= 6), tgt >= T_TOP
sup, psup = floor_ | top, floor_ | wall          # what a body lands on; what a start portal goes on
LATCHED = {1: [], 2: [], 3: []}                  # layer -> [(name, start, set flag)]
SETS = {}                                        # a set flag per distinct condition (several values share one)
D = {}                                           # name -> what reads its --D property
GEN = {}                                         # the generic names each piece's elements read (--x …)
LAYERS = {0: ('l0', '#l0,#o0'), 1: ('l1', '#l1,#o1'), 2: ('l2', '#l2,#o2'), 3: ('l3', '#l3,#o3')}
LATCHED[0] = []


def set_flag(cond, st='in'):
    """the flag that a latch's set rule is gated on, a stage above: on #in and #out from the inputs, or on L0 (st='l0')
    when it reads the selection (a tap moves the selected piece)"""
    if cond not in SETS:
        with p.stage(st):
            SETS[cond] = p.let(f'S{len(SETS)}', cond, kind=FLAG)
            p.export(SETS[cond])              # (the latch's transition-delay reads it too, on the latch's element)
    return SETS[cond]


def latch(name, start, layer, cond=None, value=None, fst='in'):
    """--<name>: UNSET, and value where cond holds (gated on its set flag, a stage above: fst); --D<name> reads it,
    start while it's UNSET. Held by a transition (trans()): it keeps the last value cond gave it."""
    st, sel = LAYERS[layer]
    flag = set_flag(cond, fst) if cond is not None else None
    with p.stage(st, sel):
        raw = p.let(name, UNSET, kind=INTEGER, keep=True)
        if flag is not None:
            with p.when(flag, overrides=True):
                p.let(name, value, kind=INTEGER)
        # not inherited, though later stages read it: carry() hands it to the few elements that do. A change of an
        # inherited property restyles every element under it, and these change on every move of a drag: 26 ms a move
        # as they are, 33-35 inherited
        D[name] = p.let('D' + name, cg.where(cg.equal(raw, UNSET), start, raw), kind=INTEGER, keep=True, inherits=False)
    LATCHED[layer].append((name, start, flag))
    return D[name]


def gen(name, value, kind=INTEGER):
    """a generic value (--x, --isel …) in the current stage, read by hand-written CSS"""
    GEN[name] = p.let(name, value, kind=kind, keep=True)
    p.export(GEN[name])
    return GEN[name]


# --- #in, #out: toward the viewer, per view (45 + 90 rot degrees: the signs of its sine and cosine) ---
with p.stage('in', '#in,#out'):
    sr = p.let('sr', cg.lookup(rot, {0: 1, 1: 1, 2: -1, 3: -1}), kind=INTEGER)
    cr = p.let('cr', cg.lookup(rot, {0: 1, 1: -1, 2: -1, 3: 1}), kind=INTEGER)

# --- L0: the selection (from the inputs alone). Its own layer, above the rest: on touch a tap moves the selected piece,
# so every other latch's set flag may read it (computed on L0, a stage above them) ---
blockpress = (kind >= K_FACE) & (kind <= K_LIFT)
palany = (kind >= K_PAL) & (kind <= K_PAL + 3)
binned = (palany | kis(K_MOVE)) & pal
bodyadd = kis(K_BADD) & (sup | tch)                   # a body from the palette onto the floor or a top (touch: tapped)
binb = kis(K_BODY) & pal & (slot >= 1)                # a body dragged onto the palette: removed (not the player)
cleared = binned | kis(K_RM) | kis(K_FLOOR) | kis(K_ORM) | binb
latch('sel', 0, 0, blockpress | kis(K_BODY) | kis(K_PORTAL) | kis(K_RM) | kis(K_FLOOR) | kis(K_ORM) | bodyadd |
      (palany & (floor_ | pal | tch)),
      cg.where(cleared, 0, cg.where(blockpress | palany, 1 + slot, cg.where(kis(K_BODY) | kis(K_BADD), 101 + slot, 201 + slot))))
SEL = D['sel']
tap = tch & (tgt >= 1)                           # touch: a cell tapped (the selected piece goes there)

# --- L1: block sizes, types, portal sides; portals; facing (from the inputs, and the selection) ---
TW = {K_PAL + t: ty[2][0] for t, ty in enumerate(TYPES)}
TD = {K_PAL + t: ty[2][1] for t, ty in enumerate(TYPES)}
TH = {K_PAL + t: ty[2][2] for t, ty in enumerate(TYPES)}
TY = {K_PAL + t: ty[3] for t, ty in enumerate(TYPES)}
BLK = {}
for k in range(NB):
    x, z, w, d, y, h, t, pp = START_BLOCKS.get(k, (0, 0, 2, 2, 0, 4, 0, 0))
    sk = cg.equal(slot, k)
    drop = palany & sk & (floor_ | tch)                      # a palette handle of this slot over the floor (touch: tapped)
    sb = cg.equal(SEL, 1 + k)                                # this block is selected (its steppers, a tap's move)
    mv = kis(K_MOVE) & sk
    pon, poff = kis(K_PON) & sk, kis(K_POFF) & sk
    BLK[k] = dict(drop=drop, mv=mv, sb=sb)
    latch(f'b{k}on', int(k in START_BLOCKS), 1, drop | ((palany & sk | mv) & pal) | (kis(K_RM) & sk), drop)
    latch(f'b{k}t', t, 1, drop, kind - K_PAL)
    latch(f'b{k}p', pp, 1, drop | pon | poff, cg.where(drop, kis(K_PAL + 3), pon))
    foot = kis(K_FOOT) & sk & fgh                            # the footprint grid's cell: the far corner
    # each size also from its stepper (the selected block's: the + and - buttons are the values one up and one down)
    for a, v0, kd, cond, val, T in (('w', w, K_SW, foot, cu + 1, TW), ('d', d, K_SD, foot, cv + 1, TD),
                                    ('h', h, K_SH, kis(K_HEIGHT) & sk & rulh, cg.clamp(1, hh, NL), TH),
                                    ('y', y, K_SY, kis(K_LIFT) & sk & rulh, cg.clamp(0, hh, NL - 1), TY)):
        step = kis(kd) & sb
        latch(f'b{k}{a}', v0, 1, drop | cond | step, cg.where(drop, cg.lookup(kind, T), cg.where(kis(kd), aj, val)), 'l0')
for k in range(1, NO):                                       # the bodies (not the player): in, or removed
    sk = cg.equal(slot, k)
    add = kis(K_BADD) & sk & (sup | tch)
    latch(f'o{k}on', 1, 1, add | (kis(K_ORM) & sk) | (kis(K_BODY) & sk & pal), add)
for i, (s_, u, v) in enumerate(START_PORTALS):
    drag = (kis(K_PORTAL) & cg.equal(slot, i) | tap & cg.equal(SEL, 201 + i)) & psup
    latch(f'p{i}s', s_, 1, drag, cg.where(floor_, 1, tgt), 'l0')
    latch(f'p{i}u', u, 1, drag, cu, 'l0')
    latch(f'p{i}v', v, 1, drag, cv, 'l0')
latch('yaw', 0, 1, kis(K_YAW), aj)

yeff = lambda k: cg.min_(D[f'b{k}y'], NL - D[f'b{k}h'])           # a block's bottom, under the ceiling
weff = lambda k, a: cg.min_(D[f'b{k}{a}'], N - D[f'b{k}{"x" if a == "w" else "z"}'])

# --- L2: block positions (centring the footprint on the pointer needs the size, from L1) ---
for k in range(NB):
    x, z, w, d, *_ = START_BLOCKS.get(k, (0, 0, 2, 2, 0, 4, 0, 0))
    drop, mv, sb = BLK[k]['drop'], BLK[k]['mv'], BLK[k]['sb']
    # the ✥ knob is at the base: plus the parallax of the base's height (a point h px up is drawn over the floor
    # 1.73 h px further back: 0.866 cells per step, 0.612 along each axis, toward the viewer)
    for a, c_, sg, wd, T, kd in (('x', x, sr, 'w', TW, K_SX), ('z', z, cr, 'd', TD, K_SZ)):
        size = D[f'b{k}{wd}']
        par = cg.round_(0.6124 * yeff(k) * sg)
        cc = cu if a == 'x' else cv
        moved = cg.clamp(0, cc + par * (1 - tch) - cg.round_(size / 2, 1, 'down'), N - cg.min_(size, N))
        dropped = cg.clamp(0, cg.where(tch, N // 2, cc) - cg.lookup(kind, {k_: v // 2 for k_, v in T.items()}),
                           N - cg.lookup(kind, T))
        tapped = tap & floor_ & sb
        step = kis(kd) & sb                                 # its stepper: the value pressed
        latch(f'b{k}{a}', c_, 2, drop | (mv & floor_) | tapped | step,
              cg.where(drop, dropped, cg.where(kis(kd), cg.clamp(0, aj, N - size), moved)), 'l0')

# --- L3: what a body lands on (a block top's cells need the blocks' positions and heights), then the bodies ---
with p.stage('l3', '#l3,#o3'):
    tops = lambda f: cg.select(tgt, {T_TOP + j: f(j) for j in range(NB)}, 0)
    hu = p.let('hu', cg.where(top, tops(lambda j: D[f'b{j}x'] + 2 * cu), cu), kind=INTEGER)
    hv = p.let('hv', cg.where(top, tops(lambda j: D[f'b{j}z'] + 2 * cv), cv), kind=INTEGER)
    hy = p.let('hy', cg.where(top, tops(lambda j: yeff(j) + D[f'b{j}h']), 0), kind=INTEGER)
for k in range(NO):
    x, z, l = START_BODIES[k]
    sk = cg.equal(slot, k)
    drag = (kis(K_BODY) & sk | tap & cg.equal(SEL, 101 + k)) & sup
    if k:       # added from the palette: where it's dropped (touch: tapped, in the middle of the room)
        drag = drag | kis(K_BADD) & sk & (sup | tch)
    mid = kis(K_BADD) & tch
    latch(f'o{k}x', x, 3, drag, cg.where(mid, N // 2, cg.clamp(0, hu + sr * (1 - tch), N - 1)), 'l0')
    latch(f'o{k}z', z, 3, drag, cg.where(mid, N // 2, cg.clamp(0, hv + cr * (1 - tch), N - 1)), 'l0')
    latch(f'o{k}l', l, 3, drag, cg.where(mid, 0, hy), 'l0')

# --- each piece's elements: generic names, so one set of hand-written rules draws them all ---
for k in range(NB):
    with p.stage(f'slot{k}', f'.s{k}'):
        gen('k', 1 + k)
        for nm in ('on', 'x', 'z', 'h', 't', 'p'):
            gen(nm, D[f'b{k}{nm}'])
        gen('w', weff(k, 'w')); gen('d', weff(k, 'd')); gen('y', yeff(k))
for k in range(NO):
    with p.stage(f'body{k}', f'.q{k}'):
        gen('k', 101 + k); gen('oon', D[f'o{k}on'] if k else 1)
        gen('ox', D[f'o{k}x']); gen('oz', D[f'o{k}z']); gen('ol', D[f'o{k}l'])
        gen('half', 22 if k == 0 or k in BALLS else 25)
for i in range(2):
    with p.stage(f'portal{i}', f'.g{i}'):
        gen('k', 201 + i)
        ps, pu, pv = gen('ps', D[f'p{i}s']), gen('pu', D[f'p{i}u']), gen('pv', D[f'p{i}v'])
        along_floor = lambda c: cg.clamp(-510, -540 + 40 * c, 510)
        along_wall = cg.clamp(-510, -520 + 80 * pu, 510)            # a wall's cells are 80 across
        gen('pX', cg.select(ps, {1: along_floor(pu), 3: -HALF, 4: HALF}, along_wall))
        gen('pZ', cg.select(ps, {1: cg.clamp(-480, -540 + 40 * pv, 480), 5: -HALF, 6: HALF}, along_wall))
        gen('pY', cg.where(cg.equal(ps, 1), 0, cg.clamp(80, 40 * pv + 20, 360)))
x_, w_, d_, h_, p_ = (GEN[n] for n in ('x', 'w', 'd', 'h', 'p'))
# shadows that stack: on block k's top, each block j above it casts one (offset and size in cells, depth below j's bottom
# in steps: 0 when j is off, not above, or resting on it), clipped to the top. Non-inherited, on the top face (the
# grid of hover cells under it doesn't restyle); its shadows take them with `inherit`
for k in range(NB):
    with p.stage(f'shd{k}', f'.b{k}>.f.t'):
        for j in range(NB):
            if j == k:
                continue
            dep = yeff(j) - (yeff(k) + D[f'b{k}h'])
            for nm, v in (('hx', D[f'b{j}x'] - D[f'b{k}x']), ('hz', D[f'b{j}z'] - D[f'b{k}z']), ('hw', weff(j, 'w')),
                          ('hd', weff(j, 'd')), ('hp', cg.where((D[f'b{j}on'] >= 1) & (dep >= 1), dep, 0))):
                p.export(p.let(f'{nm}{j}', v, kind=INTEGER, keep=True, inherits=False))
with p.stage('bk', '.bk'):                     # gen.py's PTOPS / PSIDES: which faces take portals
    gen('tf', (w_ >= 3) & (d_ >= 4), FLAG)
    gen('lf', cg.flag(p_ * ((d_ >= 3) & (h_ >= 8))), FLAG)
    gen('ff', cg.flag(p_ * ((w_ >= 3) & (h_ >= 8))), FLAG)
with p.stage('isel', '.bk,.ob3,.pt,.ins>.is,.ck'):   # the selected piece's
    gen('isel', cg.equal(D['sel'], GEN['k']), FLAG)
with p.stage('tile', '.tile.tb'):
    gen('free', cg.max_(*(1 - D[f'b{j}on'] for j in range(NB))))
with p.stage('tilec', '.tile.tc'):             # a cube or a ball still to add
    gen('frc', cg.max_(*(1 - D[f'o{j}on'] for j in CUBES)))
with p.stage('tilel', '.tile.tl'):
    gen('frl', cg.max_(*(1 - D[f'o{j}on'] for j in BALLS)))
with p.stage('modes', '.scene,.pal'):          # what lets the pointer through during a drag (pointer-events)
    gen('md', (kind >= K_FACE) & (kind <= K_PORTAL) | kis(K_BADD), FLAG)
    gen('mb', kis(K_BODY) | kis(K_BADD), FLAG)
    gen('mf', kis(K_FOOT), FLAG)
    gen('mr', kis(K_HEIGHT) | kis(K_LIFT), FLAG)
    gen('mk', (kind >= K_HEIGHT) & (kind <= K_LIFT), FLAG)
    gen('ms', tch & (SEL >= 101) & (SEL <= 100 + NO), FLAG)   # touch, a body selected: block tops take taps
by_slot = lambda f: cg.select(slot, {k: f(k) for k in range(NB)}, 0)   # the pressed block's
by_sel = lambda f: cg.select(SEL, {1 + k: f(k) for k in range(NB)}, 0)   # the selected block's
with p.stage('stp', '.stp'):                   # the steppers (the selected block's position and sizes, in cells and steps)
    gen('ex', by_sel(lambda k: D[f'b{k}x'])); gen('ez', by_sel(lambda k: D[f'b{k}z']))
    gen('xm', by_sel(lambda k: N - D[f'b{k}w'])); gen('zm', by_sel(lambda k: N - D[f'b{k}d']))   # the most each can be
    gen('ew', by_sel(lambda k: weff(k, 'w'))); gen('ed', by_sel(lambda k: weff(k, 'd')))
    gen('eh', by_sel(lambda k: D[f'b{k}h'])); gen('ey', by_sel(yeff))
    gen('eb', (SEL >= 1) & (SEL <= NB), FLAG)
with p.stage('rul', '.rul'):                   # the ruler (height, lift): standing at the block, from its bottom or the floor
    gen('rx', by_slot(lambda k: -RPX + CPX * (D[f'b{k}x'] + weff(k, 'w') / 2)), NUMBER)
    gen('rz', by_slot(lambda k: -RPX + CPX * (D[f'b{k}z'] + weff(k, 'd') / 2)), NUMBER)
    gen('ry', kis(K_HEIGHT) * by_slot(lambda k: LPX * yeff(k)), NUMBER)
with p.stage('fg', '.fg'):                     # the footprint grid: from the block's corner, at its top
    gen('gx', by_slot(lambda k: -RPX + CPX * D[f'b{k}x']), NUMBER)
    gen('gz', by_slot(lambda k: -RPX + CPX * D[f'b{k}z']), NUMBER)
    gen('gy', by_slot(lambda k: LPX * (yeff(k) + D[f'b{k}h'])), NUMBER)

# --- the numbers the inspector and the Level CSS show (game units; #INI in the engine's frame) ---
z_, y_, t_ = GEN['z'], GEN['y'], GEN['t']
ox, oz, ol, half, pX, pY, pZ = (GEN[n] for n in ('ox', 'oz', 'ol', 'half', 'pX', 'pY', 'pZ'))
NUMV = {
    'bx0': -HALF + C * x_, 'by0': LV * y_, 'bz0': -HALF + C * z_,
    'bx1': -HALF + C * (x_ + w_), 'by1': LV * (y_ + h_), 'bz1': -HALF + C * (z_ + d_),
    'ox': -HALF + C // 2 + C * ox, 'oy': LV * ol + half, 'oz': -HALF + C // 2 + C * oz,
    'px': pX, 'py': pY, 'pz': pZ,
    'yw': 45 * D['yaw'] - 360 * (D['yaw'] >= 5),
    'oyn': -(LV * ol + half), 'osc': (SLEEP_K + 1) * (1 - cg.min_(1, ol)),     # the engine's y (down), its asleep counter
    'pss': GEN['ps'], 'pyn': -pY,
    'bon': GEN['on'], 'bp': GEN['p'],                   # a slot's on and portal flags (the playtest page's --iB…)
}
for c_, v in NUMV.items():
    with p.stage(f'v_{c_}', f'.n.{c_},.c.{c_}'):
        gen('v', v)
with p.stage('digits', '.n'):                  # four digit cells of ten spans each: if(style(--d0: 3)) shows one
    a_ = gen('a', cg.abs_(GEN['v']))
    for i in range(4):
        gen(f'd{i}', cg.mod(cg.round_(a_ / 10 ** i, 1, 'down') if i else a_, 10))
# #INI's shade: gen.py shade(): under each floating block, coverage per axis over a penumbra widening with the
# depth below, times a ramp over the first 8 units; BAMB + (1 - BAMB) * the product, in sixteenths
with p.stage('shade', '.gk'):
    cy, cx, cz = LV * ol + half, -HALF + C // 2 + C * ox, -HALF + C // 2 + C * oz
    light = 1
    for j in range(NB):
        dep = LV * yeff(j) - cy
        pen = cg.max_(8, 0.44 * dep + 8)
        cov = lambda c, a, wa: cg.clamp(0, 0.5 + (C // 2 * weff(j, wa) - cg.abs_(c - (-HALF + C * (D[f'b{j}{a}'] + weff(j, wa) / 2)))) / pen, 1)
        light = light * (1 - D[f'b{j}on'] * cg.min_(1, yeff(j)) * cg.clamp(0, dep / 8, 1) * cov(cx, 'x', 'w') * cov(cz, 'z', 'd'))
    gen('k16', cg.round_(16 * (BAMB + (1 - BAMB) * light)))

SHEET = p.lower()

# ---------------------------------------------------------------------------------------------------------------
# hand-written rules: the inputs, from :has() (cssgraph declares properties: what's :active or :hover is selectors)
# ---------------------------------------------------------------------------------------------------------------
rules = []


MOUSE, TOUCH = '(pointer: fine)', '(pointer: coarse)'   # (as the game's touch rules)


def inp(cond, decl, drag=False, media=None, gate=None):
    """set an input on #in and #out where #in:has(cond); drag: only while something is dragged (hovering costs
    nothing otherwise); gate: only while that is pressed (the same: a failed first :has() skips the rest); media: only
    there (MOUSE, TOUCH). Each distinct :has() argument walks #in's whole subtree on every restyle of #in: few, generic"""
    c = f'#in:has(.dr:active):has({cond})' if drag else f'#in:has({gate}):has({cond})' if gate else f'#in:has({cond})'
    r = f'{c},{c} ~ #out{{{decl}}}'
    rules.append(f'@media {media}{{{r}}}' if media else r)


# what's pressed: later rules win (a knob is .dr too)
# (on touch a tap on the floor moves the selection: there only the inspector's Done clears it, not the floor)
for cls, k_ in (('.mv', K_FACE), ('.hm', K_MOVE), ('.hh', K_HEIGHT), ('.hc', K_FOOT), ('.hl', K_LIFT), ('.bod', K_BODY),
                ('.pt', K_PORTAL), ('.pon', K_PON), ('.poff', K_POFF), ('.rm', K_RM), ('.ywb', K_YAW), ('.dsl', K_FLOOR),
                ('.bh', K_BADD), ('.orm', K_ORM)):
    inp(f'{cls}:active', f'--kind:{k_}')
for cls, k_ in (('.stx', K_SX), ('.stz', K_SZ), ('.stw', K_SW), ('.std', K_SD), ('.sth', K_SH), ('.sty', K_SY)):
    inp(f'{cls}:active', f'--kind:{k_}', gate='.sb:active')     # (a stepper's button pressed)
for cls, k_ in (('.ckb', K_FACE), ('.cko', K_BODY), ('.ckp', K_PORTAL)):
    inp(f'{cls}:active', f'--kind:{k_}', gate='.ck:active')     # (a piece's name pressed)
inp('.fl:active', f'--kind:{K_FLOOR}', media=MOUSE)
for t in range(len(TYPES)):
    inp(f'.ty{t}:active', f'--kind:{K_PAL + t}')
for k in range(NB):
    inp(f'.s{k}:active', f'--slot:{k}')       # a block, its palette handles, its inspector buttons
for k in range(NO):
    inp(f'.q{k}:active', f'--slot:{k}')
for i in range(2):
    inp(f'.g{i}:active', f'--slot:{i}')
for j in range(8):
    inp(f'.yw{j}:active', f'--aj:{j}')
for j in range(max(NL, N - 1) + 1):
    inp(f'.a{j}:active', f'--aj:{j}', gate='.sb:active')    # a stepper's button: the value it sets
# what's under the pointer, and its cell: the same classes on every grid (.c5 is column 5 of whichever)
inp('.fl i:hover', f'--tgt:{T_FLOOR}', True)
inp('.pal:hover', f'--tgt:{T_PAL}', True, MOUSE)    # (a tap on a palette tile adds the block, in the middle)
for s_ in WALLS:
    inp(f'.w{s_} i:hover', f'--tgt:{s_}', True)
inp('.fg i:hover', f'--tgt:{T_FG}', True)
inp('.hs:hover', f'--tgt:{T_RUL}', True)
for k in range(NB):
    inp(f'.b{k} .tp i:hover', f'--tgt:{T_TOP + k}', True)
for i in range(N):
    inp(f'.c{i}:hover', f'--cu:{i}', True)
    inp(f'.r{i}>i:hover', f'--cv:{i}', True)
for i in range(NL + 1):
    inp(f'.hs{i}:hover', f'--hh:{i}', True)
# touch: the tapped cell (:active while the tap lasts, ~150 ms), and --tch
rules.append(f'@media {TOUCH}{{#in,#in ~ #out{{--tch:1}}}}')
inp('.fl i:active', f'--tgt:{T_FLOOR}', media=TOUCH)
for s_ in WALLS:
    inp(f'.w{s_} i:active', f'--tgt:{s_}', media=TOUCH)
for k in range(NB):
    inp(f'.b{k} .tp i:active', f'--tgt:{T_TOP + k}', media=TOUCH)
for i in range(N):
    inp(f'.c{i}:active', f'--cu:{i}', media=TOUCH)
    inp(f'.r{i}>i:active', f'--cv:{i}', media=TOUCH)
for r in range(4):
    inp(f'#r{r}:checked', f'--rot:{r}')
    rules.append(f'#in:has(#r{r}:checked) .vt .vr{r}{{display:inline-grid}}')
# The piece being moved stays under the pointer and keeps taking it: while the pointer is over it no cell is hovered,
# so nothing changes (a click never moves it); past its edge the cell under the pointer is hovered and it hops there.
for k in range(NO):
    rules.append(f'#in:has(.o{k}:active) .o{k}{{pointer-events:auto!important}}')
rules.append('#in:has(.hm:active) .hm{pointer-events:auto!important}')


def trans(layer):
    """the transitions that hold a layer's latches: each waits 999999 s unless its set flag holds (then 0 s)"""
    names = [f'--{n}' for n, _, _ in LATCHED[layer]]
    dl = [f'calc((1 - var(--{f.value.name})) * {BIG})' if f is not None else BIG for _, _, f in LATCHED[layer]]
    return (f'transition-property:{", ".join(names)};transition-duration:{", ".join("0s" for _ in names)};'
            f'transition-delay:{", ".join(dl)}')


def carry():
    """the --D properties, passed down with `inherit` to the layers and the elements that read them (latch())"""
    up = lambda lays: ';'.join(f'--D{n}:inherit' for L in lays for n, _, _ in LATCHED[L])
    out = [f'#l1,#o1{{{up([0])}}}', f'#l2,#o2{{{up([0, 1])}}}', f'#l3,#o3{{{up([0, 1, 2])}}}']
    carriers = ['.bk>.f.t', '.vp', '.scene', '.pal', '.tile', '.side', '.ins', '.jw', 'pre', '.fg', '.rul', '.cmp', '.cmp span', '.yaw',
                '.ins>.none', '.n.yw', '.c.yw', '.ywr'] + [f'.s{k}' for k in range(NB)] + [f'.q{k}' for k in range(NO)] + ['.g0', '.g1']
    out.append(','.join(carriers) + '{' + up([0, 1, 2, 3]) + '}')
    # (only what they read: a carrier restyles whenever a drag changes any of the values it carries)
    out.append('.hint,.dsl{--Dsel:inherit}')
    out.append('.pick,.ck{--Dsel:inherit;' + ';'.join([f'--Db{k}on:inherit' for k in range(NB)] + [f'--Do{k}on:inherit' for k in range(1, NO)]) + '}')   # (a block's name shows while it's in)
    out.append('.stp{--Dsel:inherit;' + ';'.join(f'--Db{k}{a}:inherit' for k in range(NB) for a in 'xzwdhy') + '}')
    return out


# ---------------------------------------------------------------------------------------------------------------
# CSS
# ---------------------------------------------------------------------------------------------------------------
M = lambda u, v, n: f'matrix3d({u[0]},{u[1]},{u[2]},0,{v[0]},{v[1]},{v[2]},0,{n[0]},{n[1]},{n[2]},0,0,0,0,1)'
# face orientations: local x -> u, local y -> v, front -> n (outward); CSS axes: x = world x, y = world z, z = up
FACE = {'t': None, 'u': M((1, 0, 0), (0, -1, 0), (0, 0, -1)), 'r': M((0, -1, 0), (0, 0, -1), (1, 0, 0)),
        'l': M((0, 1, 0), (0, 0, -1), (-1, 0, 0)), 'fz': M((1, 0, 0), (0, 0, -1), (0, 1, 0)),
        'bz': M((-1, 0, 0), (0, 0, -1), (0, -1, 0))}
BILL = 'rotateZ(calc(-1 * var(--rotd))) rotateX(-60deg)'      # faces the screen

css = [cg.stylesheet(SHEET, 'css-fps/editor/gen.py'),
       "@property --rotd{syntax:'<angle>';inherits:true;initial-value:45deg}",
       "@property --rc{syntax:'<number>';inherits:false;initial-value:.7071}",
       "@property --rs{syntax:'<number>';inherits:false;initial-value:.7071}"]
css.append(f'''
/* PTI's look: white panels take portals, dark steel doesn't; a dark void around the chamber */
:root{{--lite:linear-gradient(#a3a9ae 1px,transparent 1px) 0 0/40px 40px,linear-gradient(90deg,#a3a9ae 1px,transparent 1px) 0 0/40px 40px,#ecebe7;
  --dark:linear-gradient(#2a2e33 1px,transparent 1px) 0 0/40px 40px,linear-gradient(90deg,#2a2e33 1px,transparent 1px) 0 0/40px 40px,#4c535b;
  --ink:#1c2127;--mute:#69727b;--line:#d0d4d8;--panel:#f3f4f5;--blue:#2f9bff;--pa:{PCOL[0]};--pb:{PCOL[1]}}}
*{{box-sizing:border-box}}
html,body{{margin:0;height:100%;height:100dvh;background:#15191e;font:13px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--ink);overflow:hidden}}
#app{{position:relative;height:100%;user-select:none;-webkit-user-select:none}}
/* #in: the room, palette and inspector, and the anchor of every :has() (kept small: each :has() walks it);
   #out: the Level CSS, with its own copy of the state from the same rules (`#in:has(...) ~ #out`) */
/* the view's angle, 45 + 90 rot degrees: its cosine and sine are what's transitioned, so a turn takes the shorter way */
#in{{--rc:cos(calc(45deg + 90deg * var(--rot)));--rs:sin(calc(45deg + 90deg * var(--rot)));--rotd:atan2(var(--rs),var(--rc));
  transition:--rc .4s,--rs .4s;height:100%}}
#out{{position:absolute;right:0;top:{HDR + INS}px;bottom:0;width:360px;display:flex;flex-direction:column}}
/* #l1-#l3 and #o1-#o3: the latches, a layer each (a latch's set rule is gated on its parent's flag) */
#l0,#l1,#l2{{height:100%}}
#l0,#o0{{{trans(0)}}} #l1,#o1{{{trans(1)}}} #l2,#o2{{{trans(2)}}} #l3,#o3{{{trans(3)}}}
#l3{{display:grid;grid-template:{HDR}px 1fr/100px 1fr 360px;height:100%}}
#o1,#o2,#o3{{flex:1;min-height:0;display:flex;flex-direction:column}}
#in>input{{position:absolute;opacity:0;pointer-events:none}}
header{{grid-column:1/-1;display:flex;align-items:center;gap:14px;padding:0 14px;background:var(--panel);border-bottom:1px solid var(--line)}}
header img{{height:{HDR - 8}px;display:block}}
.pal{{background:var(--panel);border-right:1px solid var(--line);padding:8px 8px;display:flex;flex-direction:column;gap:2px;overflow:hidden}}
.pal h4{{margin:6px 0 2px;font-size:10px;letter-spacing:.08em;text-transform:uppercase;color:var(--mute);text-align:center}}
.tile{{position:relative;height:62px;border-radius:8px;display:grid;place-items:center;align-content:center;gap:1px;font-size:11px;color:#39414a}}
.tile:hover{{background:#fff;box-shadow:0 0 0 1px var(--line)}}
.tile svg{{width:50px;height:36px}}
.tile.full{{opacity:.35}}
.ph{{position:absolute;inset:0;z-index:calc(60 - var(--k));cursor:grab;
  pointer-events:if(style(--md:1):none;style(--on:1):none;else:auto);visibility:if(style(--on:1):hidden;else:visible)}}
.bh{{position:absolute;inset:0;z-index:calc(160 - var(--k));cursor:grab;
  pointer-events:if(style(--md:1):none;style(--oon:1):none;else:auto);visibility:if(style(--oon:1):hidden;else:visible)}}
.pal .bin{{margin-top:auto;text-align:center;color:var(--mute);font-size:11px;padding:8px 2px;border:1.5px dashed #c3c8cd;border-radius:8px}}
.pal .bin{{border-color:if(style(--md:1):#d9433b;else:#c3c8cd);color:if(style(--md:1):#d9433b;else:var(--mute));background:if(style(--md:1):#fdecea;else:none)}}

/* the room: a CSS 3D scene, isometric (no perspective) */
.vp{{position:relative;overflow:hidden;container-type:size}}
/* the room fits its pane (never above full size): it is 792 x 586 px drawn, its middle 95 px above the scene's origin */
.scene{{--fit:min(1,(100cqw - 16px) / 800px,(100cqh - 16px) / 610px);position:absolute;left:50%;top:calc(50% + 95px * var(--fit));
  transform-style:preserve-3d;transform:scale(var(--fit)) rotateX(60deg) rotateZ(var(--rotd))}}
.bk,.ob3{{transform-style:preserve-3d}}
.f,.fl,.w{{position:absolute;left:0;top:0;transform-origin:0 0;backface-visibility:hidden}}
.fl{{width:{N * CPX}px;height:{N * CPX}px;transform:translate3d({-RPX}px,{-RPX}px,0);background:var(--lite)}}
.w{{width:{N * CPX}px;height:{NL * LPX}px;background:var(--lite);box-shadow:inset 0 0 0 999px #0000001c}}
.w3{{transform:translate3d({-RPX}px,{RPX}px,{NL * LPX}px) {FACE['r']}}}
.w4{{transform:translate3d({RPX}px,{-RPX}px,{NL * LPX}px) {FACE['l']}}}
.w5{{transform:translate3d({-RPX}px,{-RPX}px,{NL * LPX}px) {FACE['fz']};box-shadow:inset 0 0 0 999px #0000000c}}
.w6{{transform:translate3d({RPX}px,{RPX}px,{NL * LPX}px) {FACE['bz']};box-shadow:inset 0 0 0 999px #0000000c}}
.g{{display:flex;flex-direction:column;width:100%;height:100%}}
.g>div{{display:flex;flex:none}}
.g>div>i{{flex:none;width:{CPX}px;height:{CPX}px}}
.fl .g>div>i:hover{{background:if(style(--md:1):#2f9bff88;else:#2f9bff40)}}
.tp>div>i:hover{{background:if(style(--mb:1):#2f9bff66;else:none)}}
.fl,.fl i,.w,.w i{{pointer-events:if(style(--mk:1):none;else:auto)}}
.dr{{pointer-events:if(style(--md:1):none;else:auto)}}
.mv{{pointer-events:if(style(--mb:1):auto;style(--md:1):none;else:auto)}}
.tp i{{pointer-events:if(style(--mb:1):auto;style(--ms:1):auto;else:none)}}
.w .g>div>i{{width:{2 * CPX}px}} .w .g>div>i:hover{{background:#2f9bff33}}

/* blocks (and cubes): six faces from the slot's x, z, w, d, y, h */
.bk{{position:absolute;left:0;top:0;visibility:if(style(--on:1):visible;else:hidden);
  --X0:calc({-RPX}px + {CPX}px * var(--x));--Z0:calc({-RPX}px + {CPX}px * var(--z));--W:calc({CPX}px * var(--w));
  --D:calc({CPX}px * var(--d));--Y0:calc({LPX}px * var(--y));--Y1:calc({LPX}px * (var(--y) + var(--h)));--Hh:calc({LPX}px * var(--h))}}
.f{{cursor:pointer}}
.f.t{{width:var(--W);height:var(--D);transform:translate3d(var(--X0),var(--Z0),var(--Y1));overflow:hidden}}
/* a floating block's shadow, straight below it as the game bakes it: softer and fainter the higher it floats. On the floor
   (.bsh), and on the top of each block under it (.sj<j> in that top, which clips it): shadows overlap and darken */
.bsh{{position:absolute;left:0;top:0;width:var(--W);height:var(--D);transform-origin:0 0;pointer-events:none;
  transform:translate3d(var(--X0),var(--Z0),.6px);display:if(style(--y:0):none;else:block);border-radius:{CPX / 4}px;
  background:#000;opacity:max(.26,calc(.42 - .013 * var(--y)));filter:blur(calc(2px + 1.4px * var(--y)))}}
.sj{{position:absolute;left:0;top:0;pointer-events:none;border-radius:{CPX / 4}px;background:#000;
  width:calc({CPX}px * var(--sw));height:calc({CPX}px * var(--sd));transform:translate(calc({CPX}px * var(--sx)),calc({CPX}px * var(--sz)));
  display:if(style(--sp:0):none;else:block);opacity:max(.26,calc(.42 - .013 * var(--sp)));filter:blur(calc(2px + 1.4px * var(--sp)))}}
.f.u{{width:var(--W);height:var(--D);transform:translate3d(var(--X0),calc(var(--Z0) + var(--D)),var(--Y0)) {FACE['u']}}}
.f.r{{width:var(--D);height:var(--Hh);transform:translate3d(calc(var(--X0) + var(--W)),calc(var(--Z0) + var(--D)),var(--Y1)) {FACE['r']}}}
.f.l{{width:var(--D);height:var(--Hh);transform:translate3d(var(--X0),var(--Z0),var(--Y1)) {FACE['l']}}}
.f.fz{{width:var(--W);height:var(--Hh);transform:translate3d(var(--X0),calc(var(--Z0) + var(--D)),var(--Y1)) {FACE['fz']}}}
.f.bz{{width:var(--W);height:var(--Hh);transform:translate3d(calc(var(--X0) + var(--W)),var(--Z0),var(--Y1)) {FACE['bz']}}}
.bk .f.t{{background:if(style(--tf:1):var(--lite);else:var(--dark))}}
.bk .f.u{{background:var(--dark)}}
.bk :is(.f.r,.f.l){{background:if(style(--lf:1):var(--lite);else:var(--dark))}}
.bk :is(.f.fz,.f.bz){{background:if(style(--ff:1):var(--lite);else:var(--dark))}}
.f.r,.f.l{{box-shadow:inset 0 0 0 999px #00000030}}
.f.fz,.f.bz{{box-shadow:inset 0 0 0 999px #00000018}}
.bk .f{{outline:1px solid #0003;outline-offset:-1px}}
.bk .f.t{{outline:if(style(--isel:1):2px solid #ffd84a;else:1px solid #0003)}} .bk .f.tp{{outline:none}}
.f.tp{{display:flex;flex-direction:column;pointer-events:none;width:var(--W);height:var(--D);overflow:hidden;transform:translate3d(var(--X0),var(--Z0),calc(var(--Y1) + .3px))}}
.tp>div{{display:flex;flex:none}}
.tp>div>i{{flex:none;width:{2 * CPX}px;height:{2 * CPX}px}}
.cube .f{{background:var(--col)!important;outline:1px solid #0002;outline-offset:-1px;cursor:grab}}

/* knobs on the selected block, facing the screen */
.kn{{position:absolute;left:0;top:0;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;display:if(style(--isel:1):grid;else:none);
  place-items:center;font-size:11px;color:#fff;cursor:grab;box-shadow:0 1px 3px #0008,0 0 0 2px #fff;backface-visibility:visible}}
.kn.hh{{background:#3bbf5c;transform:translate3d(calc(var(--X0) + var(--W) / 2),calc(var(--Z0) + var(--D) / 2),var(--Y1)) {BILL} translateZ(2000px) translateY(-18px)}}
.kn.hc{{background:#2f9bff;transform:translate3d(calc(var(--X0) + var(--W)),calc(var(--Z0) + var(--D)),var(--Y1)) {BILL} translateZ(2000px) translate(16px,-4px)}}
.kn.hl{{background:#8a63d2;transform:translate3d(calc(var(--X0) + var(--W)),calc(var(--Z0) + var(--D)),var(--Y0)) {BILL} translateZ(2000px) translate(16px,8px)}}
.kn.hm{{background:#1c2127;font-size:13px;transform:translate3d(calc(var(--X0) + var(--W) / 2),calc(var(--Z0) + var(--D) / 2),var(--Y0)) {BILL} translateZ(2000px) translate(-16px,6px)}}
.rul{{position:absolute;left:0;top:0;width:5000px;margin-left:-2500px;display:flex;flex-direction:column;pointer-events:none;transform-origin:2500px 0;
  transform:translate3d(calc(var(--rx) * 1px),calc(var(--rz) * 1px),calc(var(--ry) * 1px)) rotateZ(calc(-1 * var(--rotd))) rotateX(90deg) translateY(-300px)}}
.hs{{flex:none;height:{LPX}px;pointer-events:if(style(--mr:1):auto;else:none)}}
.hs0{{height:{300 + LPX / 2}px}}
.hs{NL}{{height:600px}}

/* the footprint knob's grid: laid from the block's corner at its top, one cell per footprint size */
.fg{{position:absolute;left:0;top:0;width:{MAXF * CPX}px;height:{MAXF * CPX}px;transform-origin:0 0;pointer-events:none;
  transform:translate3d(calc(var(--gx) * 1px),calc(var(--gz) * 1px),calc(var(--gy) * 1px + 1px))}}
.fg>div{{display:flex}} .fg i{{flex:none;width:{CPX}px;height:{CPX}px;pointer-events:if(style(--mf:1):auto;else:none);box-shadow:if(style(--mf:1):inset 0 0 0 .5px #2f9bff55;else:none)}} .fg i:hover{{background:#2f9bff66}}

/* bodies: cubes are small blocks, balls and the player face the screen */
.ob3{{position:absolute;left:0;top:0;visibility:if(style(--oon:1):visible;else:hidden);
  --OX:calc({-RPX + CPX / 2}px + {CPX}px * var(--ox));--OZ:calc({-RPX + CPX / 2}px + {CPX}px * var(--oz));--OY:calc({LPX}px * var(--ol))}}
.ob3.cube{{--X0:calc(var(--OX) - 12.5px);--Z0:calc(var(--OZ) - 12.5px);--W:25px;--D:25px;--Y0:var(--OY);--Y1:calc(var(--OY) + 25px);--Hh:25px}}
.ob3.cube .f.t{{outline:if(style(--isel:1):2px solid #ffd84a;else:1px solid #0002)}}
.ball{{position:absolute;left:0;top:0;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;cursor:grab;
  background:radial-gradient(circle at 35% 32%,#fff9,var(--col) 52%,var(--col));
  transform:translate3d(var(--OX),var(--OZ),calc(var(--OY) + 11px)) {BILL};
  box-shadow:if(style(--isel:1):0 0 0 2px #ffd84a;else:none)}}
.shd{{position:absolute;left:0;top:0;width:24px;height:24px;margin:-12px 0 0 -12px;border-radius:50%;background:#0003;pointer-events:none;
  transform:translate3d(var(--OX),var(--OZ),calc(var(--OY) + .5px))}}
/* the player: the game's rover (src/rover.py, its faces without the treads), standing on the start, turned to the facing;
   the transparent disc over it takes the pointer */
.rvp{{position:absolute;left:0;top:0;transform-style:preserve-3d;pointer-events:none;--Dyaw:inherit;--cpt:0;--gc:#33f5e2;
  transform:translate3d(var(--OX),var(--OZ),calc(var(--OY) + 11px)) rotateZ(calc(var(--Dyaw) * 45deg)) {FACE['fz']} scale3d({S},{S},{S})}}
.ball.o0{{background:none;width:30px;height:30px;margin:-15px 0 0 -15px}}
.yaw{{position:absolute;left:0;top:0;width:0;height:0;pointer-events:none;transform:translate3d(var(--OX),var(--OZ),1px) rotateZ(calc(var(--Dyaw) * 45deg))}}
.yaw::before{{content:"";position:absolute;left:-7px;top:-44px;border:7px solid transparent;border-bottom:14px solid var(--blue);border-top:0}}
.yaw::after{{content:"";position:absolute;left:-1.5px;top:-30px;width:3px;height:20px;background:var(--blue)}}

/* portals: 100 x 160 ellipses on the floor or a wall */
.pt{{position:absolute;left:0;top:0;transform-origin:0 0;width:{2 * 50 * S}px;height:{2 * 80 * S}px;border-radius:50%;cursor:grab;backface-visibility:visible;
  border:3.5px solid var(--pc);background:color-mix(in srgb,var(--pc) 40%,transparent);
  outline:if(style(--isel:1):2px solid #ffd84a;else:none);outline-offset:3px;
  transform:translate3d(calc({S}px * var(--pX)),calc({S}px * var(--pZ)),calc({S}px * var(--pY)))
    if(style(--ps:1):translateZ(1px);style(--ps:3):translateX(1px) {FACE['l']};style(--ps:4):translateX(-1px) {FACE['l']};
       style(--ps:5):translateY(1px) {FACE['fz']};else:translateY(-1px) {FACE['fz']}) translate(-50%,-50%)}}
.pt0{{--pc:var(--pa)}} .pt1{{--pc:var(--pb)}}

.vt{{position:absolute;right:12px;top:12px;display:flex;gap:6px}}
.vt label{{display:none;place-items:center;width:52px;height:46px;border-radius:9px;background:#f3f4f5e8;border:1px solid var(--line);cursor:pointer;font-size:26px}}
.vt label:hover{{background:#fff}} .vt label:active{{background:#e6e8ea}}

/* the side panel: what's selected, and the Level CSS */
.side{{background:var(--panel);border-left:1px solid var(--line);display:flex;flex-direction:column;min-height:0}}
.side section{{padding:10px 14px;border-bottom:1px solid var(--line)}}
.side .ins{{height:{INS}px;overflow:auto}}
.side h3,.jw h3{{margin:0 0 6px;font-size:11px;letter-spacing:.07em;text-transform:uppercase;color:var(--mute)}}
.ins>div{{display:none}}
.ins>.none{{display:if(style(--Dsel:0):block;else:none)}}
.ins>.is{{display:if(style(--isel:1):block;else:none)}}
.ins p{{margin:4px 0;color:var(--mute)}}
.ins big{{font-size:15px;font-weight:600;color:var(--ink)}}
.btn{{display:inline-block;padding:5px 10px;border:1px solid var(--line);border-radius:6px;background:#fff;cursor:pointer;margin:6px 6px 0 0}}
.btn:hover{{border-color:#9aa3ab}} .btn:active{{background:#e6e8ea}}
.pon{{display:if(style(--p:1):none;else:inline-block)}} .poff{{display:if(style(--p:1):inline-block;else:none)}}
.cmp{{display:grid;grid-template-columns:repeat(3,34px);gap:4px;margin-top:6px}}
.cmp span{{height:30px;display:grid;place-items:center;border:1px solid var(--line);border-radius:6px;background:#fff;cursor:pointer}}
.cmp span.cl{{border:0;background:none;color:var(--mute);font-size:11px;cursor:default}}
/* the selected block's steppers; touch: the pieces by name, and Done */
.ins>.stp{{display:if(style(--eb:1):grid;else:none);grid-template-columns:52px 30px 44px 30px;gap:4px 6px;align-items:center;margin-top:8px}}
.sl{{color:var(--mute)}} .sm{{height:28px;border-radius:6px;box-shadow:inset 0 0 0 1px #e1e4e7}}
.sb{{display:none;place-items:center;border:1px solid var(--line);border-radius:6px;background:#fff;cursor:pointer;font-style:normal;font-size:15px}}
.sb:hover{{border-color:#9aa3ab}} .sb:active{{background:#e6e8ea}}
.sv{{text-align:center;font-weight:600}}
.ins>.pick{{display:none;flex-wrap:wrap;gap:4px;align-items:center;margin-top:10px}}
.pkl{{color:var(--mute);font-size:11px;text-transform:uppercase;letter-spacing:.07em;margin-right:2px}}
.ck{{display:grid;place-items:center;min-width:32px;height:32px;padding:0 4px;border:1px solid var(--line);border-radius:6px;background:#fff;
  font-style:normal;font-size:13px;cursor:pointer;outline:if(style(--isel:1):2px solid #ffd84a;else:none);outline-offset:1px}}
.ckb{{display:if(style(--on:1):grid;else:none)}} .cko{{color:var(--col);font-size:17px;text-shadow:0 0 1px #0006}} .cko.q0{{color:var(--ink);text-shadow:none;font-weight:600;font-size:13px}}
.ckp{{color:#fff;background:var(--pc);border-color:var(--pc);font-weight:600}}
.hint{{display:none;color:var(--mute);margin:8px 0 0}} .dsl{{display:if(style(--Dsel:0):none;else:inline-block)}}
#lc{{position:absolute;opacity:0;pointer-events:none}}
.lct{{display:none;margin-left:auto;padding:5px 10px;border:1px solid var(--line);border-radius:6px;background:#fff;cursor:pointer}}
#lc:checked ~ #in .lct{{background:var(--blue);border-color:var(--blue);color:#fff}}
.lcx{{display:none;float:right;cursor:pointer;font-size:15px;line-height:1;padding:2px 6px;color:var(--ink)}} .lch{{display:none;margin:0 0 6px;color:var(--mute)}}
''')
for j in range(8):
    css.append(f'.cmp .yw{j}{{background:if(style(--Dyaw:{j}):var(--blue);else:#fff);color:if(style(--Dyaw:{j}):#fff;else:inherit)}}')
css.append(f'''
.jw h3 a{{float:right;text-transform:none;letter-spacing:0;color:var(--blue);text-decoration:none}}.jw h3 a:hover{{text-decoration:underline}}
.jw{{flex:1;min-height:0;display:flex;flex-direction:column;padding:10px 14px;background:var(--panel);border-left:1px solid var(--line)}}
pre{{flex:1;min-height:0;overflow:auto;margin:0;padding:10px 12px;background:#fff;border:1px solid var(--line);border-radius:8px;
  font:11.5px/1.5 ui-monospace,Menlo,Consolas,monospace;user-select:all;-webkit-user-select:all;cursor:copy;white-space:pre-wrap}}
pre:hover{{border-color:var(--blue)}}
.jl{{display:if(style(--on:1):inline;else:none)}}
.jo{{display:if(style(--oon:1):inline;else:none)}} .jx{{display:if(style(--oon:1):none;else:inline)}}
.nb{{white-space:nowrap}}
.jp{{display:if(style(--p:1):inline;else:none)}}
.jt{{display:none}}
''')
for ti in range(len(TYPES)):
    css.append(f'.jt{ti}{{display:if(style(--t:{ti}):inline;else:none)}}')
for s, nm in [(1, 'floor')] + list(WALLS.items()):
    css.append(f'.js{s}{{display:if(style(--ps:{s}):inline;else:none)}}')
# numbers: four digit cells of ten spans, one shown (the digits: the program's .n stage)
css.append('pre u,.ins u{text-decoration:none}.n u{display:none}.n .p0{display:inline}')
css.append('.n .m{display:if(style(--v<0):inline;else:none)}')
css.append('.n .p3{display:if(style(--a<1000):none;else:inline)}.n .p2{display:if(style(--a<100):none;else:inline)}'
           '.n .p1{display:if(style(--a<10):none;else:inline)}')
for p in range(4):
    css.append(''.join(f'.n .p{p}>.k{d}{{display:if(style(--d{p}:{d}):inline;else:none)}}' for d in range(10)))
css.append('.c{counter-reset:v var(--v);font-weight:600;color:var(--ink)}.c::after{content:counter(v)}')
css.append('.shs{display:none}' + ''.join(f'.shs{n}{{display:if(style(--k16:{n}):inline;else:none)}}' for n in range(17)))
css.append('.ywr{display:none}' + ''.join(f'.ywr{j}{{display:if(style(--Dyaw:{j}):inline;else:none)}}' for j in range(8)))
css.append('\n'.join(rules))
css += carry()
css.append('/* the rover (src/rover.py) */ .rg,.rf{position:absolute;left:0;top:0;display:block}.rg{transform-style:preserve-3d}'
           '.rf{backface-visibility:hidden}.rk{backface-visibility:visible}' + ROVER_CSS)
css.append('.tile.tb{opacity:calc(.3 + .7 * var(--free))}.tile.tc{opacity:calc(.3 + .7 * var(--frc))}.tile.tl{opacity:calc(.3 + .7 * var(--frl))}')
# (a position's + stops where the block meets the far wall: --xm, --zm)
css.append(''.join(f'.stp .st{a}.a{n}{{display:if({f"style(--{a}m<{n}):none;" if a in "xz" else ""}style(--e{a}:{n + 1}):grid;style(--e{a}:{n - 1}):grid;else:none);'
                   f'grid-column:if(style(--e{a}:{n - 1}):4;else:2)}}'
                   f'.stp .st{a}.a{n}::after{{content:if(style(--e{a}:{n - 1}):"+";else:"−")}}' for a, _, lo, hi, *_ in STEPS for n in range(lo, hi + 1)))
css.append(''.join(f'.v{a}::after{{counter-reset:v calc(var(--e{a}) * {u} + {o});content:counter(v)}}' for a, _, _l, _h, u, o in STEPS))
css.append(''.join(f'.sj{j}{{' + ';'.join(f'--h{a[1]}{j}:inherit;--{a}:var(--h{a[1]}{j})' for a in ('sx', 'sz', 'sw', 'sd', 'sp')) + '}' for j in range(NB)))

# small screens and touch (last, so these win). Touch: the knobs need a drag, so the steppers stand in for them; the
# pieces get names to tap; balls take taps a little past their edge
css.append(f'''
/* narrower desktops: a slimmer side panel */
@media (max-width: 1300px){{
  #l3{{grid-template-columns:88px 1fr 300px}} #out{{width:300px}}
}}
/* portrait phones: the room on top, then the palette as a row, then the inspector; the Level CSS behind a toggle
   (hidden, not display:none: its copy of the state is held by transitions, which do not run in an undisplayed subtree) */
@media (max-width: 900px){{
  /* the room's pane as tall as the room drawn across the width needs, the inspector what it needs (scrolled past that) */
  #l3{{grid-template:40px minmax(calc(100vw * .78),1fr) auto minmax(0,auto)/minmax(0,1fr)}}
  header{{padding:0 10px}} header img{{height:32px}}
  .vp{{grid-row:2}}
  .pal{{grid-row:3;flex-direction:row;align-items:stretch;gap:4px;padding:4px 6px;border-right:0;border-top:1px solid var(--line)}}
  .pal h4{{display:none}} .tile{{flex:1;height:50px}} .tile svg{{width:42px;height:28px}}
  .pal .bin{{margin:0 0 0 auto;display:grid;place-items:center;padding:2px 8px}}
  .side{{grid-row:4;border-left:0;border-top:1px solid var(--line);min-height:0;overflow:auto}}
  .side .ins{{height:auto;overflow:visible;border-bottom:0}}
  .lct,.lcx{{display:inline-block}}
  #out{{visibility:hidden;position:fixed;left:0;right:0;top:auto;bottom:0;width:auto;height:60vh;height:60dvh;z-index:5;box-shadow:0 -6px 24px #0006}}
  #lc:checked ~ #out{{visibility:visible}}
}}
/* phones held sideways, short windows: palette | room | inspector, the logo over the room; the Level CSS as a drawer */
@media (max-height: 620px) and (min-width: 901px){{
  #l3{{grid-template:minmax(0,1fr)/72px minmax(0,1fr) 270px}}
  header{{position:absolute;left:72px;right:270px;top:0;height:36px;padding:0 8px;background:none;border:0;z-index:2;pointer-events:none}}
  header img{{height:30px;padding:2px 6px;border-radius:8px;background:#f3f4f5e0}} header .lct{{pointer-events:auto}}
  .pal{{grid-row:1;padding:4px;gap:2px}} .pal h4{{display:none}} .tile{{height:46px;font-size:10px}} .tile svg{{width:40px;height:26px}}
  .vp,.side{{grid-row:1}} .side{{overflow:auto}} .side .ins{{height:auto;overflow:visible;border-bottom:0}}
  .vt{{top:40px}}
  .lct,.lcx{{display:inline-block}}
  #out{{visibility:hidden;top:0;width:min(440px,75vw);z-index:5;box-shadow:-6px 0 24px #0006}}
  #lc:checked ~ #out{{visibility:visible}}
}}
@media {TOUCH}{{
  .kn{{display:none}} .ins>.pick{{display:flex}} .hint{{display:block}}
  .ball::after{{content:"";position:absolute;inset:-9px;border-radius:50%}}
  .pal .bin{{display:none}} .lch{{display:block}}
}}
''')

# ---------------------------------------------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------------------------------------------
DIG = ''.join(f'<u class="p{p}">' + ''.join(f'<u class="k{d}">{d}</u>' for d in range(10)) + '</u>' for p in (3, 2, 1, 0))


def cnt(cls):
    """a number drawn by a counter: one element, not copyable (the inspector's)"""
    return f'<b class="c {cls}"></b>'


def num(cls):
    return f'<u class="n {cls}"><u class="m">-</u>{DIG}</u>'


def grid(rows, cols, rcls, ccls):
    """rows of cells: row classes rcls(i), cell classes ccls(j), top row first"""
    return ''.join(f'<div class="r{rcls(i)}">' + ''.join(f'<i class="c{ccls(j)}"></i>' for j in range(cols)) + '</div>'
                   for i in range(rows))


def iso_svg(w, d, h, col, lift=0):
    """a small isometric drawing of a box, fitted to 54 x 40"""
    P = lambda x, y, z: ((x - z) * 0.866, (x + z) * 0.5 - y)
    y0, y1 = lift, lift + h
    top = [P(0, y1, 0), P(w, y1, 0), P(w, y1, d), P(0, y1, d)]
    fx = [P(w, y0, 0), P(w, y0, d), P(w, y1, d), P(w, y1, 0)]
    fz = [P(0, y0, d), P(w, y0, d), P(w, y1, d), P(0, y1, d)]
    pts = top + fx + fz + [P(0, 0, d), P(w, 0, 0), P(w, 0, d)]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    span = max(max(xs) - min(xs), (max(ys) - min(ys)) * 54 / 40, 150)
    kk = 48 / span
    ox, oy = 27 - (min(xs) + max(xs)) / 2 * kk, 37 - max(ys) * kk
    f = lambda a: ' '.join(f'{ox + p[0] * kk:.1f},{oy + p[1] * kk:.1f}' for p in a)
    sh = lambda m: '#' + ''.join(f'{int(int(col[i:i + 2], 16) * m):02x}' for i in (1, 3, 5))
    return (f'<svg viewBox="0 0 54 40"><g stroke="#0005" stroke-width=".7" stroke-linejoin="round">'
            f'<polygon points="{f(fz)}" fill="{sh(.8)}"/><polygon points="{f(fx)}" fill="{sh(.62)}"/>'
            f'<polygon points="{f(top)}" fill="{sh(1)}"/></g></svg>')


def ball_svg(col):
    return (f'<svg viewBox="0 0 54 40"><defs><radialGradient id="g{col[1:]}" cx=".35" cy=".32"><stop offset="0" stop-color="#fff" stop-opacity=".75"/>'
            f'<stop offset=".5" stop-color="{col}"/></radialGradient></defs><ellipse cx="27" cy="35" rx="12" ry="3.5" fill="#0002"/>'
            f'<circle cx="27" cy="22" r="12" fill="url(#g{col[1:]})"/></svg>')


h = []
h.append('<div id="app"><input type="checkbox" id="lc"><div id="in">')
h += [f'<input type="radio" name="rot" id="r{r}"{" checked" if r == 0 else ""}>' for r in range(4)]
h.append('<div id="l0"><div id="l1"><div id="l2"><div id="l3">')
h.append(f'<header><img src="data:image/svg+xml;base64,{base64.b64encode(LOGO.encode()).decode()}" alt="{{ Cascade }}">'
         '<label for="lc" class="lct">Level CSS</label></header>')
# palette
h.append('<aside class="pal"><h4>Blocks</h4>')
icons = [iso_svg(80, 80, 80, '#e9e9e6'), iso_svg(160, 160, 60, '#e9e9e6'), iso_svg(160, 200, 24, '#e9e9e6', 30),
         iso_svg(200, 30, 220, '#e9e9e6')]
for ti, (label, *_r) in enumerate(TYPES):
    h.append(f'<div class="tile tb">{icons[ti]}{label}' +
             ''.join(f'<div class="ph dr s{k} ty{ti}" title="Drag into the room"></div>' for k in range(NB)) + '</div>')
h.append('<h4>Bodies</h4>')
h.append('<div class="tile tc">' + iso_svg(60, 60, 60, BODY_COL[CUBES[0]]) + 'Cube' +
         ''.join(f'<div class="bh dr q{k}" title="Drag into the room"></div>' for k in CUBES) + '</div>')
h.append('<div class="tile tl">' + ball_svg(BODY_COL[BALLS[0]]) + 'Ball' +
         ''.join(f'<div class="bh dr q{k}" title="Drag into the room"></div>' for k in BALLS) + '</div>')
h.append('<div class="bin">Remove</div></aside>')

# the room
h.append('<main class="vp"><div class="scene">')
h.append(f'<div class="fl"><div class="g">{grid(N, N, lambda i: i, lambda j: j)}</div></div>')
# walls: cell classes are world indices along the wall, row classes the height band (40 units) from the floor
wall_cols = {3: lambda j: WC - 1 - j, 4: lambda j: j, 5: lambda j: j, 6: lambda j: WC - 1 - j}
for s in WALLS:
    h.append(f'<div class="w w{s}"><div class="g">{grid(NL // 2, WC, lambda i: NL // 2 - 1 - i, wall_cols[s])}</div></div>')
TOP = grid(TC, TC, lambda i: i, lambda j: j)
for k in range(NB):
    h.append(f'<div class="bk s{k} b{k}"><i class="bsh"></i>'
             f'<div class="f t mv dr">' + ''.join(f'<i class="sj sj{j}"></i>' for j in range(NB) if j != k) + '</div>'
             f'<div class="f tp">{TOP}</div>'
             + ''.join(f'<div class="f {fc} mv dr"></div>' for fc in ('u', 'r', 'l', 'fz', 'bz')) +
             '<i class="kn hh dr" title="Height">▲</i><i class="kn hc dr" title="Footprint">◢</i>'
             '<i class="kn hl dr" title="Lift">⇕</i><i class="kn hm dr" title="Move (drag onto Remove to remove)">✥</i></div>')
for k in range(NO):
    col = '#c9d1d9' if k == 0 else BODY_COL[k]
    if k in CUBES:
        h.append(f'<div class="ob3 cube q{k} o{k} bod dr" style="--col:{col}">' +
                 ''.join(f'<div class="f {fc}"></div>' for fc in ('t', 'r', 'l', 'fz', 'bz')) + '</div>')
    else:
        h.append(f'<div class="ob3 q{k}" style="--col:{col}"><i class="shd"></i>{"<i class=yaw></i>" if k == 0 else ""}'
                 f'{ROVER_HTML if k == 0 else ""}<i class="ball o{k} bod dr"></i></div>')
for i in range(2):
    h.append(f'<i class="pt pt{i} g{i} dr" title="Portal {"AB"[i]}"></i>')
h.append('<div class="fg">' + ''.join(f'<div class="r{i}">' + ''.join(f'<i class="c{j}"></i>' for j in range(MAXF)) + '</div>' for i in range(MAXF)) + '</div>')
h.append('<div class="rul">' + ''.join(f'<i class="hs hs{i}"></i>' for i in range(NL + 1)) + '</div>')
h.append('</div><div class="vt">' + ''.join(
    f'<label for="r{(r + 3) % 4}" class="vr{r}" title="Turn the view">⟲</label><label for="r{(r + 1) % 4}" class="vr{r}" title="Turn the view">⟳</label>'
    for r in range(4)) + '</div>')
h.append('</main>')

# side panel: inspector
h.append('<aside class="side"><section class="ins"><h3>Selected</h3><div class="none"><p>Nothing</p></div>')
for k in range(NB):
    h.append(f'<div class="is s{k}"><big>Block {k + 1}</big> <span>' +
             ''.join(f'<span class="jt jt{ti}">· {TYPES[ti][1]}</span>' for ti in range(len(TYPES))) +
             '</span><br>'
             f'<span class="btn pon">Portal sides: off</span><span class="btn poff">Portal sides: on</span>'
             f'<span class="btn rm">Remove</span></div>')
for k in range(NO):
    what = 'Player start' if k == 0 else ('Cube' if k in CUBES else 'Ball')
    extra = ('<div class="cmp">'
             + ''.join(f'<span class="ywb yw{j}">{a}</span>' if j >= 0 else '<span class="cl">yaw</span>'
                     for j, a in ((7, '↖'), (0, '↑'), (1, '↗'), (6, '←'), (-1, ''), (2, '→'), (5, '↙'), (4, '↓'), (3, '↘')))
             + '</div>') if k == 0 else \
        f'<p>At {cnt("ox")}, {cnt("oy")}, {cnt("oz")}.</p><span class="btn orm">Remove</span>'
    h.append(f'<div class="is q{k}"><big>{what}</big>{extra}</div>')
for i in range(2):
    h.append(f'<div class="is g{i}"><big>Portal {"AB"[i]}</big></div>')
# touch: what a tap does, and Done (the floor doesn't deselect), above the steppers (a phone's inspector scrolls)
h.append('<p class="hint">Tap a piece, then where it goes. '
         '<span class="btn dsl">Done</span></p>')
# the selected block's sizes: a button per value, which sets it; the value one down shows as -, the one up as + (in
# its column; the rest are hidden), so a tap sets the value it shows. One button serves as both (each element is walked
# by every :has() on every move of a drag). The number is a counter of the stepper's --e<a>
h.append('<div class="stp">' + ''.join(
    f'<span class="sl" style="grid-row:{r}">{lab}</span><span class="sm" style="grid-area:{r}/2"></span><b class="sv v{a}" style="grid-area:{r}/3"></b>'
    f'<span class="sm" style="grid-area:{r}/4"></span>' + ''.join(f'<i class="sb st{a} a{n}" style="grid-row:{r}"></i>' for n in range(lo, hi + 1))
    for r, (a, lab, lo, hi, *_) in enumerate(STEPS, 1)) + '</div>')
# touch: the pieces by name (balls and cubes are small under a finger)
h.append('<div class="pick"><span class="pkl">Pick</span>' +
         ''.join(f'<i class="ck ckb s{k}">{k + 1}</i>' for k in range(NB)) +
         ''.join(f'<i class="ck cko q{k}" style="--col:{"#c9d1d9" if k == 0 else BODY_COL[k]}">{"P" if k == 0 else ("■" if k in CUBES else "●")}</i>' for k in range(NO)) +
         ''.join(f'<i class="ck ckp g{i}" style="--pc:var(--p{"ab"[i]})">{"AB"[i]}</i>' for i in range(2)) + '</div>')

# side panel: the Level CSS (one string; the <pre> keeps every character): the level's rules (levels/README.md), then
# #INI, the start state the playtest page's level CSS box applies (the build ignores it)
J = ['/* paste into the playtest page\'s level CSS box and press reset */\n',
     f'lv-room {{ --name: "Editor level"; --width: {2 * HALF}; --depth: {2 * HALF}; --height: {NL * LV}; --yaw: {num("yw")}; }}\n\n']
for k in range(NB):
    names = ''.join(f'<u class="jt jt{ti}">{TYPES[ti][1]}</u>' for ti in range(len(TYPES)))
    J.append(f'<u class="jl s{k}">lv-block {{ --name: "{names} {k + 1}"; --min: {num("bx0")} {num("by0")} {num("bz0")}; '
             f'--max: {num("bx1")} {num("by1")} {num("bz1")};<u class="jp"> --portal: 1;</u> }}\n</u>')
J.append('\n')
for k in range(NO):
    col = '#c9d1d9' if k == 0 else BODY_COL[k]
    at = f'--at: {num("ox")} {num("oy")} {num("oz")};'
    if k == 0:
        body = f'--name: "player"; --kind: sphere; --radius: 22; --color: {col}; --density: 4; {at}'
    elif k in CUBES:
        body = f'--name: "box"; --kind: box; --size: 50 50 50; --color: {col}; {at}'
    else:
        body = f'--name: "ball"; --kind: sphere; --radius: 22; --color: {col}; {at}'
    J.append(f'<u class="{"" if k == 0 else "jo "}q{k}">lv-body {{ {body} }}\n</u>')
J.append('\n')
for i in range(2):
    surf = ''.join(f'<u class="jt js{s}">{nm}</u>' for s, nm in [(1, 'floor')] + list(WALLS.items()))
    J.append(f'<u class="g{i}">lv-portal.{"ab"[i]} {{ --surface: {surf}; --at: {num("px")} {num("py")} {num("pz")}; }}\n</u>')
J.append('\n#INI{\n')
for k in range(NO):
    q = ''.join(f'--iq{c}{k}: {int(c == "w")}; ' for c in 'wxyz')
    sc = '0' if k == 0 else num('osc')
    sh = '' if k == 0 else ' --iSH' + str(k) + ': ' + ''.join(f'<u class="shs shs{n}">{n / 16:g}</u>' for n in range(17)) + ';'
    J.append(f'<u class="gk{"" if k == 0 else " jo"} q{k}">--ix{k}: {num("ox")}; --iy{k}: {num("oyn")}; --iz{k}: {num("oz")}; {q}--isc{k}: {sc};{sh}'
             + ('' if k == 0 else f' --iO{k}on: 1;') + '\n</u>')
    if k:       # taken out: off (the playtest page doesn't step, pick or draw it), parked outside the room, asleep
        J.append(f'<u class="gk jx q{k}">--ix{k}: {HALF + 150}; --iy{k}: -100; --iz{k}: {HALF + 150}; {q}--isc{k}: {SLEEP_K + 1}; '
                 f'--iSH{k}: 0; --iO{k}on: 0;\n</u>')
for k in range(NB):     # every block slot, on or off: the playtest page (src/gen.py RTB) reads its blocks from these
    J.append(f'<u class="s{k}">--iB{k}on: {num("bon")}; --iB{k}x0: {num("bx0")}; --iB{k}y0: {num("by0")}; '
             f'--iB{k}z0: {num("bz0")}; --iB{k}x1: {num("bx1")}; --iB{k}y1: {num("by1")}; --iB{k}z1: {num("bz1")}; '
             f'--iB{k}p: {num("bp")};\n</u>')
for i in range(2):
    P = 'AB'[i]
    J.append(f'<u class="g{i}">--iP{P}s: {num("pss")}; --iP{P}x: {num("px")}; --iP{P}y: {num("pyn")}; --iP{P}z: {num("pz")};\n</u>')
YAW = [0, 45, 90, 135, 180, -135, -90, -45]
# (no newline after the last brace: pasted into the game's box, a trailing newline becomes an empty <div>)
J.append('--iYT: ' + ''.join(f'<u class="ywr ywr{j}">{round(math.radians(YAW[j]), 4):g}</u>' for j in range(8)) + '\n}')
h.append('</section></aside></div></div></div></div></div><div id="out"><div id="o0"><div id="o1"><div id="o2"><div id="o3">'
         '<div class="jw"><h3>Level CSS <label for="lc" class="lcx">✕</label><a href="playtest.html" target="_blank">try it: the playtest page ↗</a></h3>'
         '<p class="lch">Long-press it to select it all, then copy.</p><pre>' + re.sub(r'(--[\w-]+:)', r'<u class="nb">\1</u>', ''.join(J)) + '</pre></div>')
h.append('</div></div></div></div></div></div>')

page = ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1"><title>Cascade level editor</title>'
        '<link rel="icon" href="' + FAVICON + '">'
        '<meta name="claude:search" content="A level editor with no JavaScript for a first-person portal physics game, after '
        'Portal 2\'s Perpetual Testing Initiative editor. Drag blocks, cubes, balls and portals into an isometric CSS 3D test '
        'chamber, resize blocks with knobs, and copy the level CSS from a live panel. Light panels take portals, dark steel '
        'does not.">\n<style>\n' + '\n'.join(css) + '\n</style></head><body>' + ''.join(h) + '</body></html>\n')
out = sys.argv[1] if len(sys.argv) > 1 else 'out/editor.html'
open(out, 'w').write(page)
print(f'{out}: {len(page) // 1024} KB, {len(rules)} input rules, {sum(map(len, LATCHED.values()))} latches, {len(SETS)} set flags')
