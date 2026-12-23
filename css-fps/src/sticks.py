"""The touch controls (docs/ARCHITECTURE.md §2 "Touch"): two sticks that spring back when let go, fire, swap, the tool
bar's tiles, and taps on the view, each with a finger of its own: what one finger does never reaches another's control.
gen.py reads the constants and the readings (its touch input, on #LT and .ptr), build.py the HTML and CSS.

Chrome makes one gesture of all the fingers on the screen, so nothing made of gestures (:active, :hover, scrolling)
can tell two thumbs apart, and a scroll gesture takes every finger's touches away. Two things do go by finger:

Down (latches). SMIL's <set> begins and ends on any DOM event of any element, so <set begin="pA.touchstart"
end="pA.touchend"> holds a class on its <svg> exactly while a finger is on #pA: no timer, a still thumb keeps it. SMIL's
clock goes in frames, so two events between two frames tie, and Chrome then takes an end for no end: a touch that came and
went in one frame would have stayed on, the player walking off on its own. So the end is 1 ms later.

In pairs. Everything a finger presses is two elements (p and q) that take turns: once one is pressed, the next finger
gets the other. So a press is a change of a latch the two flip (FLIP): it can't fall between two frames, however slow the
page or short the tap. And a thumb whose contact flickers, up and down again within a frame, lands on the other sensor,
where its landing and the first one's lift can't tie: the stick goes on. (Down, up and down in one frame, on one sensor,
is a tie that reads as up: a move begins the latch too, so it goes on as soon as the thumb moves.) A second finger, or
the palm, on a stick in use is no such landing: a cover lies over the sensors, with a hole that follows the thumb.

Where (sensor). A range input follows its own finger, wherever that goes, but holds one number, and x and y must come
from one touch event. So its track is 4096 * 4096 device px long, laid down the screen at 1/4096 and sheared by a hair:
the place along it is u = x / 2 + 4096 y, for y in whole px. The outer element's offset makes y whole: Blink maps a touch
through one transform after another and keeps the point between two of them in 32-bit floats, and 12 million px away
those are 1 px apart. (The scale by 2, undone inside: a plain translation is added up without them. rotate(0deg): a slider
with a rotation doesn't wait to see which way the finger goes. The 1/128 px: a finger is looked up with a box of 1 px, and
from a y of exactly a half, in LayoutUnits of 1/64, both its ends could round to one number: an empty box, which hits
nothing, one landing in 500. matrix(), not scaleX(): Chrome adds up scales and translations in floats, a matrix in doubles,
where that 1/128 isn't lost.) The reading is the thumb's view timeline played twice:
over the whole track (ky: y and a fraction) and 4096 times (kx: that fraction, as x). In one number it would be lost,
because var() passes numbers on as text, 6 digits of it; so lengths that must be exact are written in cqw, not in variables.

Device px (.tc): a hairline (a border is never thinner than a device px) 2^20 times as wide as it is high sets a grid
column's width, so in the container stretched across it 100cqw is 2^20 device px.

No finger pans: touch-action is none everywhere, so no gesture ever starts and takes the touches away (pointercancel),
and the moves aren't throttled (Chrome sends a page that doesn't block them 5 a second). What is left is Chrome's limit on
Android: a first finger the page hasn't seen within 1 s is cancelled (ARCHITECTURE §2)."""

DISC = 54               # px: the disc's radius (108 px across, ~17 mm on a phone: it has to show around a thumb)
REACH = 64              # px: how far from the middle the disc goes (it stops there, the thumb can go on)
RIM = 86                # px: the rim's radius (outside the disc at rest, and past a thumb on every side but the push's)
HIT = 108               # px: a finger that lands this near the middle has the stick
HOLE = 45               # px: ... or, while another is on it, only this near that one (each way): the same thumb, back again
DEAD, FULL = 8, 58      # px from the middle, each axis: no push up to DEAD, all of it from FULL
BTN = 64                # px: the fire and swap buttons
EDGE = 'max(100px, 3vw + 84px)'     # a stick's middle from the screen's side ...
LIFT = 'max(100px, 1vh + 96px)'     # ... and from its bottom

ROW = 4096              # the track's px per device px of y
X0, Y0 = 2047.25, 2047.5        # kx, floor(ky) with the finger on the sensor's middle (x: half the thumb, in 2 px steps)
# The cells: a 2 px mark in a strip, its place read by a view timeline: what a latch says, with the sliders' readings.
# The strips reach past every value (lo, hi): at the end of its range a read-back is a finished animation, and Chrome
# brings a finished one back a frame late.
# A pair's cell (A, B: the sticks, V: the view) says which of the two sensors to read, and the scale: CSS px per device px
# from p, less than 0 from q; 0: from neither (a stick let go; the view, once fire was pressed: the aim is the centre).
CELLS = {**{P: (f'--td{P}', -3, 3, 1000) for P in 'ABV'},
         'P': ('--tpb', -1, 9, 20)}         # the presses: fire 1, swap 2, the view 4: each flips with every press


def latch(name, begin, end, more=''):
    """an <svg> that has the class on<name> from the event `begin` to the event `end` (ids without a hyphen: SMIL)"""
    return (f'<svg class="tl"><set attributeName="class" to="tl on{name}" begin="{begin}" end="{end}"{more}/></svg>')


HELD = lambda i: latch(i, f'{i}.touchstart;{i}.touchmove', f'{i}.touchend+0.001s;{i}.touchcancel+0.001s', ' restart="whenNotActive"')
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
    return ''.join(f'<b class="sn"><input class="sn{i}" id="{i}{P}" type="range" min="0" max="1" step="any" value=".5" autocomplete="off" tabindex="-1" aria-label="{label}"></b>' for i in 'pq')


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
            + '\n<div class="tcl">' + ''.join(f'<b class="tcc tc{c}"><u class="tcm"></u></b>' for c in CELLS) + '</div></div></div>')


def f(v):
    return f'{v:.6f}'.rstrip('0').rstrip('.')


# The readings: (property, keyframes, timeline, iterations), for gen.py's lists on #LT (the sticks and the presses) and
# .ptr (the view), and for the discs and the tap's ring here
def cell(c):
    return (f'th{c}', f'kth{c}', CELLS[c][0], 1)


def reads(P):
    return [(f'k{v}{i}{P}', f'kk{v}{i}{P}', f'--tu{i}{P}', n) for i in 'pq' for v, n in (('x', ROW), ('y', 1))] + [cell(P)]


STICKS, VIEW, PRESS = {P: reads(P) for P in 'AB'}, reads('V'), cell('P')
SENSORS = [i + P for P in 'ABV' for i in 'pq']
SCOPE = [f'--tu{i}' for i in SENSORS] + [c[0] for c in CELLS.values()]


def animation(rs):
    """animation-* for a list of readings (with range contain)"""
    return (f'animation:{",".join(f"{k} linear both" for _, k, _, _ in rs)};animation-timeline:{",".join(t for _, _, t, _ in rs)};'
            f'animation-iteration-count:{",".join(str(n) for *_, n in rs)};animation-range:contain')


def props():
    """registered properties and keyframes (outside @media)"""
    out = []     # (the readings themselves, --kxpA … --thP, are registered by gen.py)
    for i in SENSORS:
        out += [f'@keyframes kk{v}{i}{{from{{--k{v}{i}:{ROW}}}to{{--k{v}{i}:0}}}}' for v in 'xy']
    out += [f'@keyframes kth{c}{{from{{--th{c}:{f(hi)}}}to{{--th{c}:{f(lo)}}}}}' for c, (_, lo, hi, _) in CELLS.items()]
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
    dpx = lambda n: f'100cqw / {f(1048576 / n)}'        # (n device px, exactly: in .tc)
    u = f'calc(min(100vw, 100vh * {vw} / {vh}) / {vw})'       # (a view px, as ui.css .fit sizes the arena)
    far = HIT + HOLE        # (the cover's hole goes as far as past the edge of where a finger may land)
    clear = f'{max(t[3] for t in tiles.values())} * {u} + 8px'      # (below the tool bar, on a page shorter than the picture: sideways)
    hole = ','.join(f'calc(50% {a} {HOLE}px) calc(50% {b} {HOLE}px)' for a, b in ('--', '+-', '++', '-+', '--'))
    mark = lambda c, sign: f'calc({f(-CELLS[c][1] * CELLS[c][3])}px {sign} {dpx(CELLS[c][3])})'
    out = [
        '/* --- device px (src/sticks.py): in .tc\'s child 100cqw is 2^20 of them --- */',
        '.tc{display:grid;grid-template-columns:max-content;position:fixed;left:0;top:0;height:0;pointer-events:none;-webkit-tap-highlight-color:transparent}',
        '.tcs{z-index:3}',
        '.tch{box-sizing:border-box;border-top:.01px solid transparent;height:0;aspect-ratio:1048576}',
        '.tcw{container-type:inline-size}',
        '/* --- a sensor: a slider round its parent\'s middle, 8192 x 4096 device px, clipped to the parent. Its value is x / 2 + 4096 y --- */',
        f'.sn{{position:absolute;left:50%;top:50%;width:0;height:0;opacity:0;transform-origin:0 0;transform:translate(calc(-{dpx(4096)}),calc(-{dpx(2048)} - 1150cqw)) matrix(2,0,0,1,0,0) translateY(calc({dpx(1 / 128)}))}}',
        f'.sn>input{{position:absolute;left:0;top:0;margin:0;padding:0;width:calc(1600cqw + {dpx(2)});height:calc({dpx(8192)});-webkit-appearance:none;appearance:none;background:none;'
        f'transform-origin:0 0;transform:scaleX(.5) translateY(1150cqw) matrix(0,{1 / 4096},1,{-1 / 8192},0,0) rotate(0deg)}}',
        '/* (the pair\'s turns: p, or q over it once p was pressed) */',
        '.snp,#pF,#pS{pointer-events:auto}.snq{pointer-events:none}',
        '.onA~.tc #qA,.onB~.tc #qB,.onV~#app #qV,.onF~.tc #qF,.onS~.tc #qS{pointer-events:auto}',
        '.sn>input::-webkit-slider-runnable-track{height:100%;background:none;overflow:hidden}',
        f'.sn>input::-webkit-slider-thumb{{-webkit-appearance:none;appearance:none;width:calc({dpx(2)});height:10px;background:none}}',
        *(f'#{i}::-webkit-slider-thumb{{view-timeline:--tu{i} x}}' for i in SENSORS),
        '/* --- the cells: what the latches say, as a mark\'s place --- */',
        '.tcl{position:absolute;left:0;top:0;width:0;height:0;visibility:hidden}',
        '.tcc{position:absolute;left:0;top:0;height:4px;overflow:hidden}.tcm{position:absolute;top:0;width:2px;height:4px}',
        *(f'.tc{c}{{width:{f((hi - lo) * px + 2)}px}}.tc{c}>.tcm{{left:{f(-lo * px)}px;view-timeline:{tl} x}}' for c, (tl, lo, hi, px) in CELLS.items()),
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
