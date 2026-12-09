#!/usr/bin/env python3
"""riftlab level editor, with no JavaScript: `python3 editor/gen.py out/editor.html` (`make editor`; editor/README.md).

An isometric, drag-and-drop editor after Portal 2's Perpetual Testing Initiative, in CSS: the room is CSS 3D, pieces
are dragged in from a palette, and the page shows the level's JSON (levels/README.md's format) as live text to select
and copy into levels/<name>.json. How it works:

- Drag: pressing a piece makes it :active; while it is, the grid cell under the pointer is :hover (what's dragged lets
  the pointer through to the cells under it). Rules read both (`#in:has(.b3 .hm:active):has(.fl .c7:hover)`) and set
  the piece's registered properties from the cell. A block's knobs read a grid laid from its corner (footprint) or a
  ruler of height bands standing at it (height, lift), so they never depend on another stored value.
- Memory: every stored value is a registered custom property with `transition: <prop> 0s 999999s`. While a drag sets
  it its delay is 0s and it follows the pointer; when the drag ends its declared value goes back, and the transition
  toward that waits 999999 s: the value stays where it was dropped (a latch).
- Two rules for latches, both from Chrome's transitions:
  - A latch can't be set back to its declared value while it's held away from it (the held transition already ends
    there, so nothing changes). So each latch is declared UNSET (-999), a value no drag sets, and everything reads
    --D<name>, which is the start value while the latch is UNSET.
  - A latch must never read another latch on its own element: Chrome works out a transition's values without the
    element's running transitions, so the other latch reads as its start value there (drag b = 9 - a with a held at
    5: 4 while dragging, 9 once released). Latches on ancestors are fine: they're inherited whole. So the state is in
    three nested layers, each reading only those above it: L1 (portals, facing, the selection, block sizes and
    heights), L2 (block positions: centring the footprint on the pointer needs the size), L3 (bodies: they land on
    block tops, whose cells need the blocks' positions and heights).
- Speed (a drag restyles on every pointer move): every :has() argument walks its anchor's whole subtree, so the
  anchor, #in, holds only the room, palette and inspector (~3000 elements; its numbers are counters), and the JSON
  panel is outside it in #out, with its own copy of the state from the same rules (`#in:has(...) ~ #out`). The --D
  properties aren't inherited (carry() hands them to the elements that read them), and drag modes that switch
  pointer-events live on .scene and .pal: a `#in:has(...) .tp i` rule would restyle every cell on every move.
- Output: each number in the JSON and Game CSS panels is real text, four digit cells of ten spans each, one shown by
  `if(style(--d0: 3))` from the value; hidden spans aren't copied, so selecting a panel copies plain text.
- The Game CSS is the engine's #INI{} start state (the game's level CSS box takes it; reset starts from it): bodies,
  portals and facing in the engine's frame, with gen.py's asleep counter and shade(). Blocks are constants in the
  engine, so it can't carry them; and the bodies are a fixed set, so their engine indices never change.

The state lives only in the page: a reload starts over (the JSON is the save file). The room is the lab's,
1120 x 1120 x 440; blocks snap to 40 across and 20 up, at most 10 blocks; the player, 4 cubes and 3 balls.
"""
import math, os, re, sys

# the engine's start-state constants, read from src/gen.py so the Game CSS can't drift from what the build writes
# (tools/editor.js checks the Game CSS against the #INI gen.py writes for the same JSON)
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
INS = 250                # the inspector's height (px): the JSON panel sits under it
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
# block types: palette tile, name in the JSON, (w, d, h) in cells and steps, bottom (steps up), portal sides
TYPES = [('Block', 'block', (2, 2, 4), 0, 0), ('Step', 'step', (4, 4, 3), 0, 0),
         ('Platform', 'platform', (4, 5, 1), 6, 0), ('Wall', 'wall', (6, 1, NL), 0, 1)]

# the starting level (the lab's layout, on the grid): block (x, z, w, d, y, h, type, portal), body (x, z, level)
START_BLOCKS = {0: (4, 8, 4, 4, 0, 3, 1, 0), 1: (1, 2, 5, 5, 0, 6, 0, 0), 2: (8, 0, 12, 3, 10, 1, 2, 0),
                3: (19, 15, 4, 4, 7, 1, 2, 0)}
START_BODIES = {0: (14, 23, 0), 1: (11, 10, 0), 2: (13, 10, 0), 3: (11, 12, 0), 4: (13, 12, 0), 5: (17, 6, 0), 6: (6, 18, 0), 7: (22, 10, 0)}
START_PORTALS = [(3, 7, 1), (5, 10, 1)]       # (surface, u, v): a wall's u counts 80-unit cells, the floor's 40

# ---------------------------------------------------------------------------------------------------------------
# registered properties
# ---------------------------------------------------------------------------------------------------------------
props = []          # (name, syntax, inherits, initial)
latched = {1: [], 2: [], 3: []}     # layer -> [(name, start value)]: held by the 999999 s transition
LAYER = {1: ('', ' ~ #out'), 2: (' #l2', ' ~ #out #o2'), 3: (' #l3', ' ~ #out #o3')}   # (#in's copy, #out's)


def reg(name, inherits=True, init=0, syntax='<integer>'):
    props.append((name, syntax, inherits, init))


def latch(name, start, layer):
    reg(name, False, UNSET)
    reg('--D' + name[2:], False, start)     # what everything reads: the latch, or its start value while unset (passed down by `inherit`, carry())
    latched[layer].append((name, start))


for k in range(NB):
    x, z, w, d, y, h, t, p = START_BLOCKS.get(k, (0, 0, 2, 2, 0, 4, 0, 0))
    for nm, v in (('on', 1 if k in START_BLOCKS else 0), ('w', w), ('d', d), ('y', y), ('h', h), ('t', t), ('p', p)):
        latch(f'--b{k}{nm}', v, 1)
    latch(f'--b{k}x', x, 2)
    latch(f'--b{k}z', z, 2)
for k in range(NO):
    x, z, l = START_BODIES.get(k, (14, 14, 0))
    for nm, v in (('x', x), ('z', z), ('l', l)):
        latch(f'--o{k}{nm}', v, 3)
for i, (s, u, v) in enumerate(START_PORTALS):
    for nm, val in (('s', s), ('u', u), ('v', v)):
        latch(f'--p{i}{nm}', val, 1)
latch('--yaw', 0, 1)
latch('--sel', -1, 1)
# what's under the pointer during a drag: surface (1 floor, 3-6 walls), cell, height (steps) of what it lands on;
# --hh the ruler's band, --fi/--fj the footprint grid's cell. (Block tops set --hu/--hv/--hy again on #l3.)
for nm in ('--hs', '--hu', '--hv', '--hy', '--hh', '--fi', '--fj'):
    reg(nm, False)
# a slot's own values, under generic names (each slot's elements copy them from the layers' properties)
for nm in ('--x', '--z', '--w', '--d', '--y', '--h', '--t', '--p', '--on', '--k', '--more', '--isel', '--tf', '--lf', '--ff',
           '--ox', '--oz', '--ol', '--oon', '--half', '--ps', '--pu', '--pv', '--pX', '--pY', '--pZ'):
    reg(nm)
for nm in ('--v', '--a', '--d0', '--d1', '--d2', '--d3'):
    reg(nm)
reg('--rotd', True, '45deg', '<angle>')
reg('--k16')         # the Game CSS: a body's shade (gen.py shade()) in sixteenths
for nm in ('--md', '--mb', '--mf', '--mr', '--mk'):     # dragging: anything, a body, the footprint knob, a ruler knob, any knob
    reg(nm)
ALL = {n for lay in latched.values() for n, _ in lay}

# ---------------------------------------------------------------------------------------------------------------
# rules
# ---------------------------------------------------------------------------------------------------------------
rules = []


def rule(selector, layer, **decl):
    """while selector (on #app) holds, set latched properties of that layer: each gets its delay var set to 0s"""
    body = []
    for k, v in decl.items():
        name = '--' + k
        assert name in ALL and any(n == name for n, _ in latched[layer]), name
        body.append(f'{name}:{v};--L{k}:0s')
    rules.append(','.join(selector + x for x in LAYER[layer]) + f"{{{';'.join(body)}}}")


def both(selector, decl, layer=1):
    """a plain rule (no latches) on both copies of a layer"""
    rules.append(','.join(selector + x for x in LAYER[layer]) + '{' + decl + '}')


A = '#in'
DRAG = f'{A}:has(.dr:active)'
FLOOR = ':has(.fl i:hover)'                # blocks land on the floor (raise them with the lift knob)
SUP = ':has(.fl i:hover,.tp i:hover)'      # bodies land on the floor or a block's top
PSUP = ':has(.fl i:hover,.w i:hover)'      # start portals go on the floor or a wall
BODYDRAG = ':is(' + ','.join(f'.o{k}' for k in range(NO)) + '):active'
yeff = lambda k: f'min(var(--b{k}y), {NL} - var(--b{k}h))'             # a block's bottom, under the ceiling
weff = lambda k, a: f'min(var(--b{k}{a}), {N} - var(--b{k}{"x" if a == "w" else "z"}))'

# --- what's under the pointer (only while something is dragged, so hovering costs nothing otherwise) ---
for i in range(N):
    both(f'{DRAG}:has(.fl .r{i}>i:hover)', f'--hv:{i}')
    both(f'{DRAG}:has(.fl .c{i}:hover)', f'--hu:{i}')
both(f'{DRAG}:has(.fl i:hover)', f'--hs:1;--hy:0')
for s in WALLS:
    both(f'{DRAG}:has(.w{s} i:hover)', f'--hs:{s}')
    for i in range(WC):
        both(f'{DRAG}:has(.w{s} .c{i}:hover)', f'--hu:{i}')
    for r in range(NL // 2):
        both(f'{DRAG}:has(.w{s} .r{r}>i:hover)', f'--hv:{r}')
for i in range(NL + 1):
    both(f'{DRAG}:has(.rul .s{i}:hover)', f'--hh:{i}')
for i in range(MAXF):
    both(f'{DRAG}:has(.fg .r{i}>i:hover)', f'--fi:{i}')
    both(f'{DRAG}:has(.fg .c{i}:hover)', f'--fj:{i}')
# block tops, for bodies: on #l3, where the blocks' positions (#l2) and heights (#app) are inherited
for k in range(NB):
    both(f'{DRAG}:has(.b{k} .tp i:hover)', f'--hy:calc({yeff(k)} + var(--b{k}h))', 3)
    for i in range(TC):
        both(f'{DRAG}:has(.b{k} .tp .r{i}>i:hover)', f'--hv:calc(var(--b{k}z) + {2 * i})', 3)
        both(f'{DRAG}:has(.b{k} .tp .c{i}:hover)', f'--hu:calc(var(--b{k}x) + {2 * i})', 3)

# --- blocks ---
for k in range(NB):
    b = f'b{k}'
    pal = ','.join(f'.pb{k}-{ti}:active' for ti in range(len(TYPES)))
    for ti, (_, _, (tw, td, th), y0, tp) in enumerate(TYPES):
        c = f'{A}:has(.pb{k}-{ti}:active)'
        rule(c + FLOOR, 1, **{f'{b}on': 1, f'{b}t': ti, f'{b}p': tp, f'{b}w': tw, f'{b}d': td, f'{b}h': th, f'{b}y': y0, 'sel': k})
        rule(c + FLOOR, 2, **{f'{b}x': f'clamp(0, var(--hu) - {tw // 2}, {N - tw})', f'{b}z': f'clamp(0, var(--hv) - {td // 2}, {N - td})'})
        rule(c + ':has(.pal:hover)', 1, **{f'{b}on': 0, 'sel': -1})
    # move (the ✥ knob at the base: clicking a face only selects): the footprint centred on the floor cell under the
    # pointer, plus the parallax of the base's height (a point h px up is drawn over the floor 1.73 h px further back)
    mv = f'{A}:has(.{b} .hm:active)'
    par = lambda f: f'round({0.866 * LPX / CPX * 2:.4f} * {yeff(k)} * {f}(var(--rotd)))'
    rule(mv + FLOOR, 2, **{f'{b}x': f'clamp(0, var(--hu) + {par("sin")} - round(down, var(--{b}w) / 2), {N} - min(var(--{b}w), {N}))',
                           f'{b}z': f'clamp(0, var(--hv) + {par("cos")} - round(down, var(--{b}d) / 2), {N} - min(var(--{b}d), {N}))'})
    rule(mv + ':has(.pal:hover)', 1, **{f'{b}on': 0, 'sel': -1})
    # the knobs: a grid laid from the block's corner (footprint), a ruler standing at the block (height, lift)
    rule(f'{A}:has(.{b} .hc:active):has(.fg i:hover)', 1, **{f'{b}w': 'calc(var(--fj) + 1)', f'{b}d': 'calc(var(--fi) + 1)'})
    rule(f'{A}:has(.{b} .hh:active):has(.rul .s:hover)', 1, **{f'{b}h': f'clamp(1, var(--hh), {NL})'})
    rule(f'{A}:has(.{b} .hl:active):has(.rul .s:hover)', 1, **{f'{b}y': f'clamp(0, var(--hh), {NL - 1})'})
    X0 = f'calc({-RPX}px + {CPX}px * var(--{b}x))'
    Z0 = f'calc({-RPX}px + {CPX}px * var(--{b}z))'
    rules.append(f'{A}:has(.{b} .hc:active) .fg{{--gx:{X0};--gz:{Z0};--gy:calc({LPX}px * ({yeff(k)} + var(--{b}h)))}}')
    rules.append(f'{A}:has(.{b} :is(.hh,.hl):active) .rul{{--rx:calc({X0} + {CPX / 2}px * {weff(k, "w")});'
                 f'--rz:calc({Z0} + {CPX / 2}px * {weff(k, "d")})}}')
    rules.append(f'{A}:has(.{b} .hh:active) .rul{{--ry:calc({LPX}px * {yeff(k)})}}')
    # the inspector's buttons
    rule(f'{A}:has(.{b}pon:active)', 1, **{f'{b}p': 1})
    rule(f'{A}:has(.{b}poff:active)', 1, **{f'{b}p': 0})
    rule(f'{A}:has(.{b}del:active)', 1, **{f'{b}on': 0, 'sel': -1})
    rule(f'{A}:has(.{b} .dr:active)', 1, sel=k)
    # the slot's own values, for its block, palette handles, JSON line and inspector
    more = ', '.join(f'var(--b{j}on)' for j in range(k + 1, NB)) or '0'
    rules.append(f'.s{k}{{--k:{k};--on:var(--{b}on);--x:var(--{b}x);--z:var(--{b}z);--w:{weff(k, "w")};--d:{weff(k, "d")};'
                 f'--y:{yeff(k)};--h:var(--{b}h);--t:var(--{b}t);--p:var(--{b}p);--more:max({more}, 0)}}')

# --- bodies (#l3) ---
for k in range(NO):
    # (a body is grabbed at its middle, about a cell of parallax above what it stands on: one cell toward the viewer)
    sets = {f'o{k}x': f'clamp(0, var(--hu) + round(sin(var(--rotd))), {N - 1})', f'o{k}z': f'clamp(0, var(--hv) + round(cos(var(--rotd))), {N - 1})',
            f'o{k}l': 'var(--hy)'}
    rule(f'{A}:has(.o{k}:active){SUP}', 3, **sets)
    rule(f'{A}:has(.o{k}:active)', 1, sel=100 + k)
    half = 22 if k == 0 or k in BALLS else 25
    rules.append(f'.q{k}{{--k:{100 + k};--oon:1;--ox:var(--o{k}x);--oz:var(--o{k}z);--ol:var(--o{k}l);--half:{half};--more:{int(k < NO - 1)}}}')
for j in range(8):
    rule(f'{A}:has(.yw{j}:active)', 1, yaw=j)

# --- portals ---
for i in range(2):
    rule(f'{A}:has(.pt{i}:active){PSUP}', 1, **{f'p{i}s': 'var(--hs)', f'p{i}u': 'var(--hu)', f'p{i}v': 'var(--hv)'})
    rule(f'{A}:has(.pt{i}:active)', 1, sel=200 + i)
    rules.append(f'.g{i}{{--k:{200 + i};--ps:var(--p{i}s);--pu:var(--p{i}u);--pv:var(--p{i}v)}}')
rule(f'{A}:has(.fl:active):not(:has(.dr:active))', 1, sel=-1)

# --- view rotation (radios: they're not dragged) ---
for r in range(4):
    both(f'{A}:has(#r{r}:checked)', f'--rotd:{45 + 90 * r}deg')
    rules.append(f'{A}:has(#r{r}:checked) .vt .vr{r}{{display:inline-grid}}')

# --- what lets the pointer through during a drag: modes on .scene and .pal, read with if() ---
# (not `#app:has(...) .tp i` rules: Chrome invalidates every element such a rule could match whenever anything in
# #app's :has() changes, the cell under the pointer included: all ~5000 cells restyled on every move, 140 ms.)
# The piece being moved stays under the pointer and keeps taking it: while the pointer is over it no cell is hovered,
# so nothing changes (a click never moves it); past its edge the cell under the pointer is hovered and it hops there.
for k in range(NO):
    rules.append(f'{A}:has(.o{k}:active) .o{k}{{pointer-events:auto!important}}')
rules.append(f'{A}:has(.hm:active) .hm{{pointer-events:auto!important}}')
MODES = {'md': '.dr:active', 'mb': BODYDRAG, 'mf': '.hc:active', 'mr': ':is(.hh,.hl):active', 'mk': ':is(.hc,.hh,.hl):active'}
for m, c in MODES.items():
    rules.append(f'{A}:has({c}) .scene,{A}:has({c}) .pal{{--{m}:1}}')

# the transitions that hold everything (and the view's turn), one list per layer
def trans(layer, extra=''):
    """a layer's latches: declared UNSET, their --D properties, and the transitions that hold them"""
    names = [n for n, _ in latched[layer]]
    tp = ', '.join(names) + (', --rotd' if extra else '')
    td = ', '.join('0s' for _ in names) + (', .4s' if extra else '')
    tdl = ', '.join(f'var(--L{n[2:]}, {BIG})' for n in names) + (', 0s' if extra else '')
    start = ';'.join(f'{n}:{UNSET};--D{n[2:]}:if(style( {n}:{UNSET}):{v};else:var( {n}))' for n, v in latched[layer])  # (the space: kept by the --D rewrite below)
    return f'{start};transition-property:{tp};transition-duration:{td};transition-delay:{tdl}'


def carry():
    """--D properties aren't inherited: a change would restyle every element of the page (~12k: 13 us each, 160 ms a
    pointer move). The layers and the few elements that read them take them with `inherit`; the rest never restyle"""
    up = lambda lays: ';'.join(f'--D{n[2:]}:inherit' for L in lays for n, _ in latched[L])
    out = [f'#l2,#o2{{{up([1])}}}', f'#l3,#o3{{{up([1, 2])}}}']
    carriers = ['.vp', '.scene', '.pal', '.tile', '.side', '.ins', '.jw', 'pre', '.fg', '.rul', '.cmp', '.cmp span', '.yaw',
                '.ins>.none', '.n.yw', '.ywr'] + [f'.s{k}' for k in range(NB)] + [f'.q{k}' for k in range(NO)] + ['.g0', '.g1']
    out.append(','.join(carriers) + '{' + up([1, 2, 3]) + '}')
    return out


free = lambda ks, nm: 'max(' + ', '.join(f'1 - var(--{nm}{j}on)' for j in ks) + ')'

# ---------------------------------------------------------------------------------------------------------------
# CSS
# ---------------------------------------------------------------------------------------------------------------
M = lambda u, v, n: f'matrix3d({u[0]},{u[1]},{u[2]},0,{v[0]},{v[1]},{v[2]},0,{n[0]},{n[1]},{n[2]},0,0,0,0,1)'
# face orientations: local x -> u, local y -> v, front -> n (outward); CSS axes: x = world x, y = world z, z = up
FACE = {'t': None, 'u': M((1, 0, 0), (0, -1, 0), (0, 0, -1)), 'r': M((0, -1, 0), (0, 0, -1), (1, 0, 0)),
        'l': M((0, 1, 0), (0, 0, -1), (-1, 0, 0)), 'fz': M((1, 0, 0), (0, 0, -1), (0, 1, 0)),
        'bz': M((-1, 0, 0), (0, 0, -1), (0, -1, 0))}
BILL = 'rotateZ(calc(-1 * var(--rotd))) rotateX(-60deg)'      # faces the screen

css = []
for name, syntax, inh, init in props:
    css.append(f"@property {name}{{syntax:'{syntax}';inherits:{'true' if inh else 'false'};initial-value:{init}}}")
css.append(f'''
/* PTI's look: white panels take portals, dark steel doesn't; a dark void around the chamber */
:root{{--lite:linear-gradient(#a3a9ae 1px,transparent 1px) 0 0/40px 40px,linear-gradient(90deg,#a3a9ae 1px,transparent 1px) 0 0/40px 40px,#ecebe7;
  --dark:linear-gradient(#2a2e33 1px,transparent 1px) 0 0/40px 40px,linear-gradient(90deg,#2a2e33 1px,transparent 1px) 0 0/40px 40px,#4c535b;
  --ink:#1c2127;--mute:#69727b;--line:#d0d4d8;--panel:#f3f4f5;--blue:#2f9bff;--orange:#ff8a1f}}
*{{box-sizing:border-box}}
html,body{{margin:0;height:100%;background:#15191e;font:13px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--ink);overflow:hidden}}
#app{{position:relative;height:100%;user-select:none;-webkit-user-select:none}}
/* #in: the room, palette and inspector, and the anchor of every :has() (kept small: each :has() walks it);
   #out: the JSON, with its own copy of the state from the same rules (`#in:has(...) ~ #out`) */
#in{{{trans(1, True)};height:100%}}
#out{{{trans(1)};position:absolute;right:0;top:{46 + INS}px;bottom:0;width:360px;display:flex;flex-direction:column}}
#l2{{{trans(2)};--hu:inherit;--hv:inherit;height:100%}}
#o2{{{trans(2)};--hu:inherit;--hv:inherit;flex:1;min-height:0;display:flex;flex-direction:column}}
#l3{{{trans(3)};--hu:inherit;--hv:inherit;--hy:inherit;display:grid;grid-template:46px 1fr/100px 1fr 360px;height:100%}}
#o3{{{trans(3)};--hu:inherit;--hv:inherit;--hy:inherit;flex:1;min-height:0;display:flex;flex-direction:column}}
#in>input{{position:absolute;opacity:0;pointer-events:none}}
header{{grid-column:1/-1;display:flex;align-items:center;gap:14px;padding:0 14px;background:var(--panel);border-bottom:1px solid var(--line)}}
header b{{font-weight:700;display:flex;align-items:center;gap:7px}}
header b i{{width:10px;height:16px;border-radius:50%;border:2.5px solid var(--blue);display:inline-block}}
header b i+i{{border-color:var(--orange);margin-left:-4px}}
header span{{color:var(--mute)}}
header em{{font-style:normal;margin-left:auto;color:var(--mute);font-size:12px}}
.pal{{background:var(--panel);border-right:1px solid var(--line);padding:8px 8px;display:flex;flex-direction:column;gap:2px;overflow:hidden}}
.pal h4{{margin:6px 0 2px;font-size:10px;letter-spacing:.08em;text-transform:uppercase;color:var(--mute);text-align:center}}
.tile{{position:relative;height:62px;border-radius:8px;display:grid;place-items:center;align-content:center;gap:1px;font-size:11px;color:#39414a}}
.tile:hover{{background:#fff;box-shadow:0 0 0 1px var(--line)}}
.tile svg{{width:50px;height:36px}}
.tile.full{{opacity:.35}}
.ph{{position:absolute;inset:0;z-index:calc(60 - var(--k));cursor:grab;
  pointer-events:if(style(--md:1):none;style(--on:1):none;else:auto);visibility:if(style(--on:1):hidden;else:visible)}}
.pnote{{margin:10px 2px;font-size:10.5px;line-height:1.35;color:var(--mute);text-align:center}}
.pal .bin{{margin-top:auto;text-align:center;color:var(--mute);font-size:11px;padding:8px 2px;border:1.5px dashed #c3c8cd;border-radius:8px}}
.pal .bin{{border-color:if(style(--md:1):#d9433b;else:#c3c8cd);color:if(style(--md:1):#d9433b;else:var(--mute));background:if(style(--md:1):#fdecea;else:none)}}

/* the room: a CSS 3D scene, isometric (no perspective) */
.vp{{position:relative;overflow:hidden}}
.scene{{position:absolute;left:50%;top:56%;transform-style:preserve-3d;transform:rotateX(60deg) rotateZ(var(--rotd))}}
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
.tp i{{pointer-events:if(style(--mb:1):auto;style(--md:1):none;else:auto)}}
.w .g>div>i{{width:{2 * CPX}px}} .w .g>div>i:hover{{background:#2f9bff33}}

/* blocks (and cubes): six faces from the slot's x, z, w, d, y, h */
.bk{{position:absolute;left:0;top:0;visibility:if(style(--on:1):visible;else:hidden);
  --X0:calc({-RPX}px + {CPX}px * var(--x));--Z0:calc({-RPX}px + {CPX}px * var(--z));--W:calc({CPX}px * var(--w));
  --D:calc({CPX}px * var(--d));--Y0:calc({LPX}px * var(--y));--Y1:calc({LPX}px * (var(--y) + var(--h)));--Hh:calc({LPX}px * var(--h));
  --tf:calc(clamp(0, var(--w) - 2, 1) * clamp(0, var(--d) - 3, 1));
  --lf:calc(var(--p) * clamp(0, var(--d) - 2, 1) * clamp(0, var(--h) - 7, 1));
  --ff:calc(var(--p) * clamp(0, var(--w) - 2, 1) * clamp(0, var(--h) - 7, 1));
  --isel:calc(1 - min(1, abs(var(--sel) - var(--k))))}}
.f{{cursor:pointer}}
.f.t{{width:var(--W);height:var(--D);transform:translate3d(var(--X0),var(--Z0),var(--Y1));overflow:hidden}}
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
.bk .f.t{{outline:if(style(--isel:1):2px solid #ffd84a;else:1px solid #0003)}}
.tp{{display:flex;flex-direction:column}}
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
  transform:translate3d(var(--rx,0px),var(--rz,0px),var(--ry,0px)) rotateZ(calc(-1 * var(--rotd))) rotateX(90deg) translateY(-300px)}}
.rul .s{{flex:none;height:{LPX}px;pointer-events:if(style(--mr:1):auto;else:none)}}
.rul .s0{{height:{300 + LPX / 2}px}}
.rul .s{NL}{{height:600px}}

/* the footprint knob's grid: laid from the block's corner at its top, one cell per footprint size */
.fg{{position:absolute;left:0;top:0;width:{MAXF * CPX}px;height:{MAXF * CPX}px;transform-origin:0 0;pointer-events:none;
  transform:translate3d(var(--gx,0px),var(--gz,0px),calc(var(--gy,0px) + 1px))}}
.fg>div{{display:flex}} .fg i{{flex:none;width:{CPX}px;height:{CPX}px;pointer-events:if(style(--mf:1):auto;else:none);box-shadow:if(style(--mf:1):inset 0 0 0 .5px #2f9bff55;else:none)}} .fg i:hover{{background:#2f9bff66}}

/* bodies: cubes are small blocks, balls and the player face the screen */
.ob3{{position:absolute;left:0;top:0;visibility:if(style(--oon:1):visible;else:hidden);
  --OX:calc({-RPX + CPX / 2}px + {CPX}px * var(--ox));--OZ:calc({-RPX + CPX / 2}px + {CPX}px * var(--oz));--OY:calc({LPX}px * var(--ol));
  --isel:calc(1 - min(1, abs(var(--sel) - var(--k))))}}
.ob3.cube{{--X0:calc(var(--OX) - 12.5px);--Z0:calc(var(--OZ) - 12.5px);--W:25px;--D:25px;--Y0:var(--OY);--Y1:calc(var(--OY) + 25px);--Hh:25px}}
.ob3.cube .f.t{{outline:if(style(--isel:1):2px solid #ffd84a;else:1px solid #0002)}}
.ball{{position:absolute;left:0;top:0;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;cursor:grab;
  background:radial-gradient(circle at 35% 32%,#fff9,var(--col) 52%,var(--col));
  transform:translate3d(var(--OX),var(--OZ),calc(var(--OY) + 11px)) {BILL};
  box-shadow:if(style(--isel:1):0 0 0 2px #ffd84a;else:none)}}
.shd{{position:absolute;left:0;top:0;width:24px;height:24px;margin:-12px 0 0 -12px;border-radius:50%;background:#0003;pointer-events:none;
  transform:translate3d(var(--OX),var(--OZ),calc(var(--OY) + .5px))}}
.yaw{{position:absolute;left:0;top:0;width:0;height:0;pointer-events:none;transform:translate3d(var(--OX),var(--OZ),1px) rotateZ(calc(var(--yaw) * 45deg))}}
.yaw::before{{content:"";position:absolute;left:-7px;top:-44px;border:7px solid transparent;border-bottom:14px solid var(--blue);border-top:0}}
.yaw::after{{content:"";position:absolute;left:-1.5px;top:-30px;width:3px;height:20px;background:var(--blue)}}

/* portals: 100 x 160 ellipses on the floor or a wall */
.pt{{position:absolute;left:0;top:0;transform-origin:0 0;width:{2 * 50 * S}px;height:{2 * 80 * S}px;border-radius:50%;cursor:grab;backface-visibility:visible;
  border:3.5px solid var(--pc);background:color-mix(in srgb,var(--pc) 40%,transparent);
  --pX:if(style(--ps:3):{-HALF};style(--ps:4):{HALF};style(--ps:1):clamp(-510, -540 + 40 * var(--pu), 510);else:clamp(-510, -520 + 80 * var(--pu), 510));
  --pZ:if(style(--ps:5):{-HALF};style(--ps:6):{HALF};style(--ps:1):clamp(-480, -540 + 40 * var(--pv), 480);else:clamp(-510, -520 + 80 * var(--pu), 510));
  --pY:if(style(--ps:1):0;else:clamp(80, 40 * var(--pv) + 20, 360));
  --isel:calc(1 - min(1, abs(var(--sel) - var(--k))));
  outline:if(style(--isel:1):2px solid #ffd84a;else:none);outline-offset:3px;
  transform:translate3d(calc({S}px * var(--pX)),calc({S}px * var(--pZ)),calc({S}px * var(--pY)))
    if(style(--ps:1):translateZ(1px);style(--ps:3):translateX(1px) {FACE['l']};style(--ps:4):translateX(-1px) {FACE['l']};
       style(--ps:5):translateY(1px) {FACE['fz']};else:translateY(-1px) {FACE['fz']}) translate(-50%,-50%)}}
.pt0{{--pc:var(--blue)}} .pt1{{--pc:var(--orange)}}
.g0,.g1{{--pX:if(style(--ps:3):{-HALF};style(--ps:4):{HALF};style(--ps:1):clamp(-510, -540 + 40 * var(--pu), 510);else:clamp(-510, -520 + 80 * var(--pu), 510));
  --pZ:if(style(--ps:5):{-HALF};style(--ps:6):{HALF};style(--ps:1):clamp(-480, -540 + 40 * var(--pv), 480);else:clamp(-510, -520 + 80 * var(--pu), 510));
  --pY:if(style(--ps:1):0;else:clamp(80, 40 * var(--pv) + 20, 360))}}

.vt{{position:absolute;right:12px;top:12px;display:flex;gap:4px}}
.vt label{{display:none;place-items:center;width:34px;height:30px;border-radius:6px;background:#f3f4f5e8;border:1px solid var(--line);cursor:pointer;font-size:15px}}
.hint{{position:absolute;left:50%;bottom:12px;transform:translateX(-50%);background:#101317d0;color:#d6dbe0;padding:6px 14px;border-radius:999px;font-size:12px;white-space:nowrap;pointer-events:none}}
.hint b{{color:#fff}}

/* the side panel: what's selected, and the JSON */
.side{{background:var(--panel);border-left:1px solid var(--line);display:flex;flex-direction:column;min-height:0}}
.side section{{padding:10px 14px;border-bottom:1px solid var(--line)}}
.side .ins{{height:{INS}px;overflow:auto}}
.side h3,.jw h3{{margin:0 0 6px;font-size:11px;letter-spacing:.07em;text-transform:uppercase;color:var(--mute)}}
.ins>div{{display:none}}
.ins>.none{{display:if(style(--sel:-1):block;else:none)}}
.ins>.is{{display:if(style(--isel:1):block;else:none);--isel:calc(1 - min(1, abs(var(--sel) - var(--k))))}}
.ins p{{margin:4px 0;color:var(--mute)}}
.ins big{{font-size:15px;font-weight:600;color:var(--ink)}}
.btn{{display:inline-block;padding:5px 10px;border:1px solid var(--line);border-radius:6px;background:#fff;cursor:pointer;margin:6px 6px 0 0}}
.btn:hover{{border-color:#9aa3ab}} .btn:active{{background:#e6e8ea}}
.pon{{display:if(style(--p:1):none;else:inline-block)}} .poff{{display:if(style(--p:1):inline-block;else:none)}}
.cmp{{display:grid;grid-template-columns:repeat(3,34px);gap:4px;margin-top:6px}}
.cmp span{{height:30px;display:grid;place-items:center;border:1px solid var(--line);border-radius:6px;background:#fff;cursor:pointer}}
.cmp span.c{{border:0;background:none;color:var(--mute);font-size:11px;cursor:default}}
''')
for j in range(8):
    css.append(f'.cmp .yw{j}{{background:if(style(--yaw:{j}):var(--blue);else:#fff);color:if(style(--yaw:{j}):#fff;else:inherit)}}')
css.append(f'''
.jw{{flex:1;min-height:0;display:flex;flex-direction:column;padding:10px 14px;background:var(--panel);border-left:1px solid var(--line)}}
.jw h3 span{{text-transform:none;letter-spacing:0;font-weight:400}}
pre{{flex:1;min-height:0;overflow:auto;margin:0;padding:10px 12px;background:#fff;border:1px solid var(--line);border-radius:8px;
  font:11.5px/1.5 ui-monospace,Menlo,Consolas,monospace;user-select:all;-webkit-user-select:all;cursor:copy;white-space:pre-wrap;overflow-wrap:anywhere}}
pre:hover{{border-color:var(--blue)}}
.jl{{display:if(style(--on:1):inline;else:none)}}
.jo{{display:if(style(--oon:1):inline;else:none)}}
.cm{{display:if(style(--more:1):inline;else:none)}}
.jp{{display:if(style(--p:1):inline;else:none)}}
.jt{{display:none}}
''')
for ti in range(len(TYPES)):
    css.append(f'.jt{ti}{{display:if(style(--t:{ti}):inline;else:none)}}')
for s, nm in [(1, 'floor')] + list(WALLS.items()):
    css.append(f'.js{s}{{display:if(style(--ps:{s}):inline;else:none)}}')
# numbers: the value -> four digit cells of ten spans, one shown
css.append('.n{--a:abs(var(--v));--d0:mod(var(--a),10);--d1:mod(round(down,var(--a)/10),10);'
           '--d2:mod(round(down,var(--a)/100),10);--d3:mod(round(down,var(--a)/1000),10)}')
css.append('pre u,.ins u{text-decoration:none}.n u{display:none}.n .p0{display:inline}')
css.append('.n .m{display:if(style(--v<0):inline;else:none)}')
css.append('.n .p3{display:if(style(--a<1000):none;else:inline)}.n .p2{display:if(style(--a<100):none;else:inline)}'
           '.n .p1{display:if(style(--a<10):none;else:inline)}')
for p in range(4):
    css.append(''.join(f'.n .p{p}>.k{d}{{display:if(style(--d{p}:{d}):inline;else:none)}}' for d in range(10)))
NUMV = {
    'bx0': f'calc({-HALF} + {C} * var(--x))', 'by0': f'calc({LV} * var(--y))', 'bz0': f'calc({-HALF} + {C} * var(--z))',
    'bx1': f'calc({-HALF} + {C} * (var(--x) + var(--w)))', 'by1': f'calc({LV} * (var(--y) + var(--h)))',
    'bz1': f'calc({-HALF} + {C} * (var(--z) + var(--d)))',
    'bw': f'calc({C} * var(--w))', 'bd': f'calc({C} * var(--d))', 'bh': f'calc({LV} * var(--h))',
    'ox': f'calc({-HALF + C // 2} + {C} * var(--ox))', 'oy': f'calc({LV} * var(--ol) + var(--half))',
    'oz': f'calc({-HALF + C // 2} + {C} * var(--oz))',
    'px': 'var(--pX)', 'py': 'var(--pY)', 'pz': 'var(--pZ)',
    'yw': 'calc(45 * var(--yaw) - 360 * clamp(0, var(--yaw) - 4, 1))',
    # the Game CSS: the engine's frame (y down), its asleep counter
    'oyn': f'calc(-1 * ({LV} * var(--ol) + var(--half)))', 'osc': f'calc({SLEEP_K + 1} * (1 - min(1, var(--ol))))',
    'pss': 'var(--ps)', 'pyn': 'calc(-1 * var(--pY))',
}
css.append(''.join(f'.n.{c},.c.{c}{{--v:{v}}}' for c, v in NUMV.items()))
css.append('.c{counter-reset:v var(--v);font-weight:600;color:var(--ink)}.c::after{content:counter(v)}')
# the Game CSS's shade: gen.py shade(): under each floating block, coverage per axis over a penumbra widening with the
# depth below, times a ramp over the first 8 units; BAMB + (1 - BAMB) * the product, in sixteenths
def shade_css():
    cy, cx, cz = f'({LV} * var(--ol) + var(--half))', f'({-HALF + C // 2} + {C} * var(--ox))', f'({-HALF + C // 2} + {C} * var(--oz))'
    terms = []
    for j in range(NB):
        h = f'({LV} * {yeff(j)} - {cy})'
        wd = f'max(8, 0.44 * {h} + 8)'
        cov = lambda c, a, wa: (f'clamp(0, 0.5 + ({C // 2} * {weff(j, wa)} - abs({c} - ({-HALF} + {C} * (var(--b{j}{a}) + {weff(j, wa)} / 2)))) / {wd}, 1)')
        terms.append(f'(1 - var(--b{j}on) * min(1, {yeff(j)}) * clamp(0, {h} / 8, 1) * {cov(cx, "x", "w")} * {cov(cz, "z", "d")})')
    return f'.gk{{--k16:round(16 * ({BAMB} + {1 - BAMB:.4f} * {" * ".join(terms)}))}}'


css.append(shade_css())
css.append('.shs{display:none}' + ''.join(f'.shs{n}{{display:if(style(--k16:{n}):inline;else:none)}}' for n in range(17)))
css.append('.ywr{display:none}' + ''.join(f'.ywr{j}{{display:if(style(--yaw:{j}):inline;else:none)}}' for j in range(8)))
css.append('#fmtc:checked~.jw .pj,.pc{display:none}#fmtc:checked~.jw .pc{display:block}'
           '.tabs label{cursor:pointer;padding:2px 8px;border-radius:5px;color:var(--mute)}'
           '#fmtj:checked~.jw .tabs .tj,#fmtc:checked~.jw .tabs .tc{background:#fff;color:var(--ink);box-shadow:0 0 0 1px var(--line)}'
           '#o3>input{position:absolute;opacity:0;pointer-events:none}')
css.append('\n'.join(rules))
css += carry()
css.append('.tile.tb{opacity:calc(.3 + .7 * ' + free(range(NB), 'b') + ')}')
# every read of a latch goes through its --D property (the declarations in trans() keep `var( --x)`: the space)
import re
LRE = re.compile(r'(?<=var\()--(?=(?:b\d+(?:on|x|z|w|d|y|h|t|p)|o\d+(?:on|x|z|l)|p\d+[suv]|yaw|sel)[,)])')
SRE = re.compile(r'(?<=style\()--(?=(?:yaw|sel)\s*:)')
css = [SRE.sub('--D', LRE.sub('--D', c)) for c in css]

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
h.append('<div id="app"><div id="in">')
h += [f'<input type="radio" name="rot" id="r{r}"{" checked" if r == 0 else ""}>' for r in range(4)]
h.append('<div id="l2"><div id="l3">')
h.append('<header><b><i></i><i></i>riftlab editor</b><span>no JavaScript: drag, then copy the JSON into '
         'css-fps/levels/&lt;name&gt;.json and run make out/&lt;name&gt;.html</span><em>a reload starts over</em></header>')
# palette
h.append('<aside class="pal"><h4>Blocks</h4>')
icons = [iso_svg(80, 80, 80, '#e9e9e6'), iso_svg(160, 160, 60, '#e9e9e6'), iso_svg(160, 200, 24, '#e9e9e6', 30),
         iso_svg(200, 30, 220, '#e9e9e6')]
for ti, (label, *_r) in enumerate(TYPES):
    h.append(f'<div class="tile tb">{icons[ti]}{label}' +
             ''.join(f'<div class="ph dr s{k} pb{k}-{ti}" title="Drag into the room"></div>' for k in range(NB)) + '</div>')
h.append('<p class="pnote">The player, 4 cubes and 3 balls are always in the room: drag them where they start.</p>')
h.append('<div class="bin">Drop a block here to remove it</div></aside>')

# the room
h.append('<main class="vp"><div class="scene">')
h.append(f'<div class="fl"><div class="g">{grid(N, N, lambda i: i, lambda j: j)}</div></div>')
# walls: cell classes are world indices along the wall, row classes the height band (40 units) from the floor
wall_cols = {3: lambda j: WC - 1 - j, 4: lambda j: j, 5: lambda j: j, 6: lambda j: WC - 1 - j}
for s in WALLS:
    h.append(f'<div class="w w{s}"><div class="g">{grid(NL // 2, WC, lambda i: NL // 2 - 1 - i, wall_cols[s])}</div></div>')
TOP = grid(TC, TC, lambda i: i, lambda j: j)
for k in range(NB):
    h.append(f'<div class="bk s{k} b{k}">'
             f'<div class="f t mv dr"><div class="tp">{TOP}</div></div>'
             + ''.join(f'<div class="f {fc} mv dr"></div>' for fc in ('u', 'r', 'l', 'fz', 'bz')) +
             '<i class="kn hh dr" title="Height">▲</i><i class="kn hc dr" title="Footprint">◢</i>'
             '<i class="kn hl dr" title="Lift">⇕</i><i class="kn hm dr" title="Move (drag to the bin to remove)">✥</i></div>')
for k in range(NO):
    col = '#c9d1d9' if k == 0 else BODY_COL[k]
    if k in CUBES:
        h.append(f'<div class="ob3 cube q{k} o{k} dr" style="--col:{col}">' +
                 ''.join(f'<div class="f {fc}"></div>' for fc in ('t', 'r', 'l', 'fz', 'bz')) + '</div>')
    else:
        h.append(f'<div class="ob3 q{k}" style="--col:{col}"><i class="shd"></i>{"<i class=yaw></i>" if k == 0 else ""}'
                 f'<i class="ball o{k} dr"></i></div>')
for i in range(2):
    h.append(f'<i class="pt pt{i} g{i} dr" title="Portal {"AB"[i]}"></i>')
h.append('<div class="fg">' + ''.join(f'<div class="r{i}">' + ''.join(f'<i class="c{j}"></i>' for j in range(MAXF)) + '</div>' for i in range(MAXF)) + '</div>')
h.append('<div class="rul">' + ''.join(f'<i class="s s{i}"></i>' for i in range(NL + 1)) + '</div>')
h.append('</div><div class="vt">' + ''.join(
    f'<label for="r{(r + 3) % 4}" class="vr{r}" title="Turn the view">⟲</label><label for="r{(r + 1) % 4}" class="vr{r}" title="Turn the view">⟳</label>'
    for r in range(4)) + '</div>')
h.append('<div class="hint"><b>Drag</b> pieces in and around · click a block for its knobs: '
         '<b>✥</b> move <b>▲</b> height <b>◢</b> footprint <b>⇕</b> lift · drop on the bin to remove</div></main>')

# side panel: inspector
h.append('<aside class="side"><section class="ins"><h3>Selected</h3><div class="none"><p>Nothing: click a block, body or portal.</p></div>')
for k in range(NB):
    h.append(f'<div class="is s{k}"><big>Block {k + 1}</big> <span>' +
             ''.join(f'<span class="jt jt{ti}">· {TYPES[ti][1]}</span>' for ti in range(len(TYPES))) +
             f'</span><p>{cnt("bw")} × {cnt("bd")} wide, {cnt("bh")} tall, bottom at {cnt("by0")}</p>'
             f'<p>Light panels take portals: a top 100 × 160 or more; sides only with portal sides on, 100 wide and 160 tall.</p>'
             f'<span class="btn pon b{k}pon">Portal sides: off</span><span class="btn poff b{k}poff">Portal sides: on</span>'
             f'<span class="btn b{k}del">Remove</span></div>')
for k in range(NO):
    kind = 'Player start' if k == 0 else ('Cube' if k in CUBES else 'Ball')
    extra = ('<p>Facing (yaw): 0 looks along −z, away from the start view.</p><div class="cmp">'
             + '<span class="yw7">↖</span><span class="yw0">↑</span><span class="yw1">↗</span>'
             '<span class="yw6">←</span><span class="c">yaw</span><span class="yw2">→</span>'
             '<span class="yw5">↙</span><span class="yw4">↓</span><span class="yw3">↘</span></div>') if k == 0 else \
        f'<p>At {cnt("ox")}, {cnt("oy")}, {cnt("oz")}.</p>'
    h.append(f'<div class="is q{k}"><big>{kind}</big>{extra}</div>')
for i in range(2):
    h.append(f'<div class="is g{i}"><big>Portal {"AB"[i]}</big><p>Drag it across the floor and the walls; it keeps its '
             f'100 × 160 ellipse inside the surface.</p></div>')

# side panel: the JSON (one string; the <pre> keeps every character)
J = ['{\n', '  "name": "Editor level",\n', f'  "room": {{"width": {2 * HALF}, "depth": {2 * HALF}, "height": {NL * LV}}},\n',
     '  "blocks": [\n']
for k in range(NB):
    names = ''.join(f'<u class="jt jt{ti}">{TYPES[ti][1]}</u>' for ti in range(len(TYPES)))
    J.append(f'<u class="jl s{k}">    {{"name": "{names} {k + 1}", "min": [{num("bx0")}, {num("by0")}, {num("bz0")}], '
             f'"max": [{num("bx1")}, {num("by1")}, {num("bz1")}]<u class="jp">, "portal": true</u>}}<u class="cm">,</u>\n</u>')
J.append('  ],\n  "bodies": [\n')
for k in range(NO):
    col = '#c9d1d9' if k == 0 else BODY_COL[k]
    at = f'"at": [{num("ox")}, {num("oy")}, {num("oz")}]'
    if k == 0:
        body = f'{{"name": "player", "kind": "sphere", "radius": 22, "color": "{col}", "density": 4, {at}}}'
    elif k in CUBES:
        body = f'{{"name": "box", "kind": "box", "size": [50, 50, 50], "color": "{col}", {at}}}'
    else:
        body = f'{{"name": "ball", "kind": "sphere", "radius": 22, "color": "{col}", {at}}}'
    J.append(f'<u class="{"" if k == 0 else "jo "}q{k}">    {body}<u class="cm">,</u>\n</u>')
J.append('  ],\n  "portals": [\n')
for i in range(2):
    surf = ''.join(f'<u class="jt js{s}">{nm}</u>' for s, nm in [(1, 'floor')] + list(WALLS.items()))
    J.append(f'<u class="g{i}">    {{"surface": "{surf}", "at": [{num("px")}, {num("py")}, {num("pz")}]}}{"," if i == 0 else ""}\n</u>')
J.append(f'  ],\n  "yaw": {num("yw")}\n}}\n')
G = ['/* riftlab start state, from the level editor. In the game, open "level CSS" (top left), paste this, press reset.\n'
     '   For a level built from this editor\'s JSON: the bodies, the portals and the facing (blocks need a rebuild). */\n#INI{\n']
for k in range(NO):
    q = ''.join(f'--iq{c}{k}:{int(c == "w")};' for c in 'wxyz')
    sc = '0' if k == 0 else num('osc')
    sh = '' if k == 0 else '--iSH' + str(k) + ':' + ''.join(f'<u class="shs shs{n}">{n / 16:g}</u>' for n in range(17)) + ';'
    G.append(f'<u class="gk q{k}">--ix{k}:{num("ox")};--iy{k}:{num("oyn")};--iz{k}:{num("oz")};{q}--isc{k}:{sc};{sh}\n</u>')
for i in range(2):
    P = 'AB'[i]
    G.append(f'<u class="g{i}">--iP{P}s:{num("pss")};--iP{P}x:{num("px")};--iP{P}y:{num("pyn")};--iP{P}z:{num("pz")};\n</u>')
YAW = [0, 45, 90, 135, 180, -135, -90, -45]
# (no newline after the last brace: pasted into the game's box, a trailing newline becomes an empty <div>)
G.append('--iYT:' + ''.join(f'<u class="ywr ywr{j}">{round(math.radians(YAW[j]), 4):g}</u>' for j in range(8)) + '\n}')
h.append('</section></aside></div></div></div><div id="out"><div id="o2"><div id="o3">'
         '<input type="radio" name="fmt" id="fmtj" checked><input type="radio" name="fmt" id="fmtc">'
         '<div class="jw"><h3 class="tabs"><label for="fmtj" class="tj">Level JSON</label><label for="fmtc" class="tc">Game CSS</label>'
         '<span>· click it to select all, then copy</span></h3><pre class="pj">' + ''.join(J) + '</pre><pre class="pc">' + ''.join(G) + '</pre></div>')
h.append('</div></div></div></div>')

page = ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1"><title>riftlab level editor</title>'
        '<meta name="claude:search" content="A level editor with no JavaScript for a first-person portal physics game, after '
        'Portal 2\'s Perpetual Testing Initiative editor. Drag blocks, cubes, balls and portals into an isometric CSS 3D test '
        'chamber, resize blocks with knobs, and copy the level JSON from a live panel. Light panels take portals, dark steel '
        'does not.">\n<style>\n' + '\n'.join(css) + '\n</style></head><body>' + ''.join(h) + '</body></html>\n')
out = sys.argv[1] if len(sys.argv) > 1 else 'out/editor.html'
open(out, 'w').write(page)
print(f'{out}: {len(page) // 1024} KB, {len(rules)} rules, {len(ALL)} latched properties')
