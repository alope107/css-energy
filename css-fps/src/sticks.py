"""The touch controls (docs/ARCHITECTURE.md §2 "Touch"): two sticks that spring back when let go, fire, swap, the tool
bar's tiles, and taps on the view, each with a finger of its own: what one finger does never reaches another's control.
gen.py reads the constants and the readings (its touch input, on #LT and .ptr), build.py the HTML and CSS.

How a finger is read, whether it is down (a latch), where it is (a sensor) and both in one pass (a cell):
../../shared/py/fingers.py, which css-physics's dragging is made of too. What the sticks add:

In pairs. Everything a finger presses is two elements (p and q) that take turns: once one is pressed, the next finger
gets the other. So a press is a change of a latch the two flip (FLIP): it can't fall between two frames, however slow the
page or short the tap. And a thumb whose contact flickers, up and down again within a frame, lands on the other sensor,
where its landing and the first one's lift can't tie: the stick goes on. A second finger, or the palm, on a stick in use
is no such landing: a cover lies over the sensors, with a hole that follows the thumb.

No finger pans: touch-action is none everywhere. Chrome's limit on a first finger it hasn't seen within 1 s:
ARCHITECTURE §2."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'shared', 'py'))
import fingers
from fingers import X0, Y0, animation, dpx, f, latch, held as HELD       # (gen.py reads X0, Y0)

DISC = 54               # px: the disc's radius (108 px across, ~17 mm on a phone: it has to show around a thumb)
REACH = 64              # px: how far from the middle the disc goes (it stops there, the thumb can go on)
RIM = 86                # px: the rim's radius (outside the disc at rest, and past a thumb on every side but the push's)
HIT = 108               # px: a finger that lands this near the middle has the stick
HOLE = 45               # px: ... or, while another is on it, only this near that one (each way): the same thumb, back again
DEAD, FULL = 8, 58      # px from the middle, each axis: no push up to DEAD, all of it from FULL
BTN = 64                # px: the fire and swap buttons
EDGE = 'max(100px, 3vw + 84px)'     # a stick's middle from the screen's side ...
LIFT = 'max(100px, 1vh + 96px)'     # ... and from its bottom

# The cells (timeline, lo, hi, px per 1): what the latches say, with the sliders' readings.
# A pair's cell (A, B: the sticks, V: the view) says which of the two sensors to read, and the scale: CSS px per device px
# from p, less than 0 from q; 0: from neither (a stick let go; the view, once fire was pressed: the aim is the centre).
CELLS = {**{P: (f'--td{P}', -3, 3, 1000) for P in 'ABV'},
         'P': ('--tpb', -1, 9, 20)}         # the presses: fire 1, swap 2, the view 4: each flips with every press


FLIP = lambda P: latch(P, f'p{P}.touchstart', f'q{P}.touchstart')        # (on: p was pressed last, so q is next)
# (the tiles: a level the engine must see on some pass, so kept 0.3 s past the lift, a frame at 3 fps, or to the next press of
# another tile or swap)
TILES = ('tq0', 'tq1', 'tq2', 'tqr')
LONG = lambda i: latch(i, f'{i}.touchstart', ';'.join([f'{i}.touchend+0.3s', f'{i}.touchcancel+0.3s'] + [f'{o}.touchstart' for o in (*TILES, 'pS', 'qS') if o != i]))


def latches():
    """before #app: the rules are .on<name>~#app, .on<name>~.tc"""
    return ''.join([FLIP(P) for P in 'ABVFS'] + [HELD(i) for i in ('pA', 'qA', 'pB', 'qB')]
                   + [latch('W', 'pV.touchstart;qV.touchstart', 'pF.touchstart;qF.touchstart', ' restart="whenNotActive"')]     # (the view, not fire, was pressed last)
                   + [LONG(i) for i in TILES])


def sensors(P, label):
    return ''.join(fingers.sensor(i + P, label, f'sn{i}') for i in 'pq')


def view_html():
    """in the gun wheel's scroller, over the pointer grid, under the quality picker: taps on the view, the tool bar's tiles"""
    return ('<div class="tc tcv"><i class="tch"></i><div class="tcw"><div class="vs">' + f'<b class="vh">{sensors("V", "aim and fire")}</b>'
            '<i class="vm"></i>' + ''.join(f'<i class="tq" id="{i}"></i>' for i in TILES) + '</div></div></div>')


def html():
    """after #app: the sticks, the buttons, the cells"""
    stick = lambda P, label: (f'<div class="sk sk{P}"><div class="skh"><b class="skb">{sensors(P, label)}<i class="skv"></i></b></div>'
                              '<i class="ski skg"></i><i class="ski skd"></i></div>')
    button = lambda B, label: f'<div class="tb tb{B}" role="button" aria-label="{label}"><i class="tbi" id="p{B}"></i><i class="tbi snq" id="q{B}"></i></div>'
    return ('<div class="tc tcs"><i class="tch"></i><div class="tcw">\n' + stick('A', 'move') + '\n' + stick('B', 'look') + '\n' + button('F', 'fire') + button('S', 'swap tool')
            + '\n' + fingers.cells(CELLS) + '</div></div>')


# The readings: (property, keyframes, timeline, iterations), for gen.py's lists on #LT (the sticks and the presses) and
# .ptr (the view), and for the discs and the tap's ring here
def cell(c):
    return fingers.cell(c, CELLS[c][0])


def reads(P):
    return fingers.places('p' + P) + fingers.places('q' + P) + [cell(P)]


STICKS, VIEW, PRESS = {P: reads(P) for P in 'AB'}, reads('V'), cell('P')
SENSORS = [i + P for P in 'ABV' for i in 'pq']
SCOPE = [f'--tu{i}' for i in SENSORS] + [c[0] for c in CELLS.values()]


def props():
    """registered properties and keyframes (outside @media)"""
    out = []     # (the readings themselves, --kxpA … --thP, are registered by gen.py)
    for i in SENSORS:
        out += fingers.place_keyframes(i)
    out += fingers.cell_keyframes(CELLS)
    out += [f"@property --sk{n}{{syntax:'<number>';inherits:false;initial-value:0}}" for n in 'pqkxyo']
    out += ['@keyframes tfl0{from{opacity:1}to{opacity:0}}@keyframes tfl1{from{opacity:1}to{opacity:0}}']
    return '\n'.join(out)


def xy(P):
    """the finger's place from the middle of the pair P, CSS px (0 while the pair's cell is 0)"""
    on = {'p': f'max(0, var(--th{P}))', 'q': f'max(0, -1 * var(--th{P}))'}
    return (' + '.join(f'(var(--kx{i}{P}) - {f(X0)}) * 2 * {on[i]}' for i in 'pq'),
            ' + '.join(f'(round(down, var(--ky{i}{P}), 1) - {f(Y0)}) * {on[i]}' for i in 'pq'))


def view_read(vw, *first):
    """.ptr's declarations on a touch screen: the `first` readings (the walk and the gun wheel, as in ui.css: their range is
    normal), and the last tap as --sx and --sy, view px from the centre (0 once fire was pressed)"""
    x, y = xy('V')
    lists = animation([*first, *VIEW]).replace('range:contain', f'range:{"normal," * len(first)}{",".join(["contain"] * len(VIEW))}')
    return f'{lists};--sx:calc(({x}) / (100cqw / {vw}px));--sy:calc(({y}) / (100cqw / {vw}px))'


def css(vw, vh, tiles):
    """the rules (inside @media (pointer: coarse)); vw, vh: the view's size, view px; tiles: {name: (x0, x1, y0, y1)}, view px"""
    u = f'calc(min(100vw, 100vh * {vw} / {vh}) / {vw})'       # (a view px, as ui.css .fit sizes the arena)
    far = HIT + HOLE        # (the cover's hole goes as far as past the edge of where a finger may land)
    clear = f'{max(t[3] for t in tiles.values())} * {u} + 8px'      # (below the tool bar, on a page shorter than the picture: sideways)
    hole = ','.join(f'calc(50% {a} {HOLE}px) calc(50% {b} {HOLE}px)' for a, b in ('--', '+-', '++', '-+', '--'))
    mark = lambda c, sign: f'calc({f(-CELLS[c][1] * CELLS[c][3])}px {sign} {dpx(CELLS[c][3])})'
    out = [
        '/* --- device px (src/sticks.py): in .tc\'s child 100cqw is 2^20 of them --- */',
        '.tc{display:grid;grid-template-columns:max-content;position:fixed;left:0;top:0;height:0;pointer-events:none;-webkit-tap-highlight-color:transparent}',
        '.tcs{z-index:3}',
        *fingers.DEVICE_PX,
        *fingers.SENSOR,
        '/* (the pair\'s turns: p, or q over it once p was pressed) */',
        '.snp,#pF,#pS{pointer-events:auto}.snq{pointer-events:none}',
        '.onA~.tc #qA,.onB~.tc #qB,.onV~#app #qV,.onF~.tc #qF,.onS~.tc #qS{pointer-events:auto}',
        *fingers.slider(SENSORS),
        '/* --- the cells: what the latches say, as a mark\'s place --- */',
        *fingers.CELLS,
        *fingers.strips(CELLS),
        # (a stick: the sensor with a finger on it, the one pressed last if both have; the view: the one pressed last, unless fire was since)
        *(f'.onp{P}~.tc .tc{P}>.tcm,.on{P}~.onp{P}~.tc .tc{P}>.tcm{{left:{mark(P, "+")}}}.onq{P}~.tc .tc{P}>.tcm{{left:{mark(P, "-")}}}' for P in 'AB'),
        f'.onW~.tc .tcV>.tcm{{left:{mark("V", "-")}}}.onV~.onW~.tc .tcV>.tcm{{left:{mark("V", "+")}}}',
        f'.tcP>.tcm{{margin-left:calc((var(--tpF, 0) + 2 * var(--tpS, 0) + 4 * var(--tpV, 0)) * {CELLS["P"][3]}px)}}',
        *(f'.on{b}~.tc .tcP{{--tp{b}:1}}' for b in 'FSV'),
        '/* --- the sticks: where a finger may land (a circle, each stick\'s within its half of the screen), covered while one is on it',
        '   but for a hole around that finger. The disc: at the thumb, no further than the rim lets it; let go, it springs back --- */',
        f'.sk{{position:fixed;bottom:{LIFT};width:0;height:0;--skk:min(1, {REACH} / max(1, hypot(var(--skp), var(--skq))));'
        f'--skx:calc(var(--skp) * var(--skk));--sky:calc(var(--skq) * var(--skk));--sko:clamp(0, sign(max(abs(var(--skx)), abs(var(--sky))) - {DEAD}), 1)}}',
        f'.skA{{left:{EDGE}}}.skB{{left:calc(100vw - {EDGE})}}',
        *(f'.sk{P}{{{animation(STICKS[P])};--skp:calc({x});--skq:calc({y})}}' for P in 'AB' for x, y in [xy(P)]),
        '.skh,.skb,.skv{--skp:inherit;--skq:inherit}',
        f'.skh{{position:fixed;top:calc({clear});bottom:0;width:50vw;overflow:clip}}.skA>.skh{{left:0}}.skB>.skh{{right:0}}',
        f'.skb{{position:absolute;bottom:calc({LIFT} - {HIT}px);width:{2 * HIT}px;height:{2 * HIT}px;border-radius:50%;overflow:clip}}',
        f'.skA .skb{{left:calc({EDGE} - {HIT}px)}}.skB .skb{{right:calc({EDGE} - {HIT}px)}}',
        f'.skv{{position:absolute;inset:{-far}px;clip-path:polygon(evenodd,0 0,100% 0,100% 100%,0 100%,0 0,{hole});'
        f'transform:translate({",".join(f"calc(clamp(-{far}, var(--{v}), {far}) * 1px)" for v in ("skp", "skq"))})}}',
        '.onpA~.tc .skA .skv,.onqA~.tc .skA .skv,.onpB~.tc .skB .skv,.onqB~.tc .skB .skv{pointer-events:auto}',
        '.ski{position:absolute;border-radius:50%;box-sizing:border-box;--skx:inherit;--sky:inherit;--sko:inherit;--w:calc(255 - 50 * var(--sko)) calc(255 - 195 * var(--sko))}',
        f'.skg{{inset:{-RIM}px;border:4px solid rgb(255 var(--w)/calc(.3 + .6 * var(--sko)));box-shadow:0 0 14px rgb(255 var(--w)/calc(.6 * var(--sko)));'
        'background:radial-gradient(closest-side,rgb(255 255 255/.12),rgb(255 255 255/.03));transition:border-color .15s,box-shadow .15s}',
        f'.skd{{inset:{-DISC}px;transform:translate(calc(var(--skx) * 1px),calc(var(--sky) * 1px));will-change:transform;'
        'background:rgb(255 var(--w)/.42);border:3px solid rgb(255 var(--w)/.85);box-shadow:0 1px 6px rgb(0 0 0/.35);'
        'transition:transform .18s cubic-bezier(.25,1.5,.5,1),background-color .15s,border-color .15s}',
        ','.join(f'.on{i}{P}~.tc .sk{P} .skd' for P in 'AB' for i in 'pq') + '{transition-property:background-color,border-color}',
        '/* --- fire and swap: left of the look stick (lower on a short page, clear of the tool bar), or above it on a phone held upright --- */',
        f'.tb{{position:fixed;left:calc(100vw - {EDGE} - {HIT + BTN + 8}px);width:{BTN}px;height:{BTN}px;border-radius:50%;overflow:clip;'
        'background:radial-gradient(closest-side,rgb(255 255 255/.16),rgb(255 255 255/.08) 85%,transparent 88%)}',
        '.tbi{position:absolute;inset:0}',
        '.tb::before{content:"";position:absolute;inset:0;background:rgb(255 255 255/.35);opacity:0;animation:tfl0 .25s ease-out}',
        '.onF~.tc .tbF::before,.onS~.tc .tbS::before{animation-name:tfl1}',
        '.tb::after{position:absolute;inset:0;display:grid;place-items:center;font:12px ui-monospace,"SF Mono",Menlo,monospace;color:rgb(255 255 255/.7)}',
        '.tbF::after{content:"fire"}.tbS::after{content:"swap"}',
        *(f'.tb{B}{{bottom:min(max(12px, 4vh) + {up}px, 100% - ({clear}) - {room}px)}}' for B, up, room in (('F', 96, 2 * BTN + 10), ('S', 96 + BTN + 10, BTN))),
        f'@media (orientation: portrait){{.tbF,.tbS{{bottom:calc({LIFT} + {HIT + 8}px)}}.tbF{{left:calc(100vw - {EDGE} - {BTN + 8}px)}}.tbS{{left:calc(100vw - {EDGE} + 8px)}}}}',
        '/* --- the view: its sensors, a ring at the last tap, the tool bar\'s tiles. (Its top: where the picture\'s is, which starts at',
        '   the page\'s when it is the taller: 100vh counts a phone\'s address bar, the page doesn\'t) --- */',
        '.gr{display:none}',
        f'.vs{{--u:{u};position:fixed;left:calc(50% - {vw / 2:g} * var(--u));top:max(0px, calc(50% - {vh / 2:g} * var(--u)));width:calc({vw} * var(--u));height:calc({vh} * var(--u));'
        f'{animation(VIEW)};--vx:calc({xy("V")[0]});--vy:calc({xy("V")[1]})}}',
        '.vh{position:absolute;inset:0;overflow:clip}',
        *(f'#t{q}{{left:calc({x0} * var(--u));width:calc({x1 - x0} * var(--u));top:calc({y0} * var(--u));height:calc({y1 - y0} * var(--u))}}' for q, (x0, x1, y0, y1) in tiles.items()),
        '.tq{position:absolute;pointer-events:auto}',
        '.ontq0~#app{--wsel:1}.ontq1~#app{--wsel:2}.ontq2~#app{--wsel:3}.ontqr~#app{--rst:1}',
        '.vm{position:absolute;left:50%;top:50%;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;border:2px solid rgb(255 255 255/.6);box-sizing:border-box;'
        'visibility:hidden;transform:translate(calc(var(--vx) * 1px),calc(var(--vy) * 1px))}',
        '.onW~#app .vm{visibility:inherit}',
        '.tc{touch-action:none}',       # (an element's is its own and all its ancestors')
    ]
    return '\n  '.join(out)
