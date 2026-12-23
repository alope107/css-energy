"""Fingers: where each finger on a touch screen is, read by CSS without script, every finger on its own. css-fps's sticks
(css-fps/src/sticks.py) and css-physics's dragging (css-physics/src/touch3d.py) are made of it.

Chrome makes one gesture of all the fingers on the screen, so nothing made of gestures (:active, :hover, scrolling)
can tell two fingers apart, and a scroll gesture takes every finger's touches away. Two things do go by finger:

Down (latch, held). SMIL's <set> begins and ends on any DOM event of any element, so <set begin="pA.touchstart"
end="pA.touchend"> holds a class on its <svg> exactly while a finger is on #pA: no timer, a still finger keeps it. SMIL's
clock goes in frames, so two events between two frames tie, and Chrome then takes an end for no end: a touch that came and
went in one frame would have stayed on. So the end is 1 ms later. (Down, up and down in one frame, on one sensor, is a
tie that reads as up: a move begins the latch too, so it goes on as soon as the finger moves.)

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

Both in one pass (cell). A class comes a pass before the slider's reading: a press would be seen at the last finger's place.
So what a latch says goes the same way: a 2 px mark in a strip, its place read by a view timeline.

Several fingers on one area (stack). A sensor for each, one over the other: a layer lies over those before it only while all
of them are in use, and a cover over the last while that is too, for the fingers one more than there are sensors. (All of
them, not the last: with the first finger lifted and the second still down, the next one has to reach the first sensor.) A
finger must find a sensor in use the moment another has landed on it, and two can land in one frame, before any class or
timeline knows. Layout knows: a slider's thumb moves as its finger lands, and Chrome lays the page out before it looks up
the next finger. So a sensor is in use when its latch says so or its thumb (an anchor) isn't where it was at the last frame
(another, on a copy of the track, animated by the thumb's own timeline).

Device px (.tc): a hairline (a border is never thinner than a device px) 2^20 times as wide as it is high sets a grid
column's width, so in the container stretched across it 100cqw is 2^20 device px.

No finger may pan where these are (touch-action: none): no gesture ever starts and takes the touches away (pointercancel),
and the moves aren't throttled (Chrome sends a page that doesn't block them 5 a second). What is left is Chrome's:
on Android a first finger the page hasn't seen within 1 s is cancelled; and a lone finger's moves only come once it has
gone further than a tap's (8 px on Android, 15 elsewhere), then all of them: with two down they come at once.

The markup and rules here use the classes tl (a latch), tc, tch, tcw (device px), sn (a sensor), tcl, tcc, tcm (cells), sw,
mk (a stack's layers). The project puts .tc after the latches, as a sibling: a latch's rules are .on<name>~.tc …"""

ROW = 4096              # the track's px per device px of y
X0, Y0 = 2047.25, 2047.5        # kx, floor(ky) with the finger on the sensor's middle (x: half the thumb, in 2 px steps)


def f(v):
    return f'{v:.6f}'.rstrip('0').rstrip('.')


def dpx(n):
    """n device px, exactly: in .tcw, as a term of a calc()"""
    return f'100cqw / {f(1048576 / n)}'


# ---- markup ------------------------------------------------------------------------------------------------------------
def latch(name, begin, end, more=''):
    """an <svg> that has the class on<name> from the event `begin` to the event `end` (ids without a hyphen: SMIL). Its id: WebKit
    keeps one class list for all elements with the same attributes, and an animated class goes into it (../../bugs/README.md)"""
    return (f'<svg class="tl" id="tl{name}"><set attributeName="class" to="tl on{name}" begin="{begin}" end="{end}"{more}/></svg>')


def held(i):
    """... while a finger is on #<i>"""
    return latch(i, f'{i}.touchstart;{i}.touchmove', f'{i}.touchend+0.001s;{i}.touchcancel+0.001s', ' restart="whenNotActive"')


def sensor(i, label, cls='', rest='.5'):
    """the slider #<i>, around its parent's middle. rest: its value until a finger comes (.5: as if on the middle)"""
    return (f'<b class="sn"><input{f" class={chr(34)}{cls}{chr(34)}" if cls else ""} id="{i}" type="range" min="0" max="1" step="any" value="{rest}" '
            f'autocomplete="off" tabindex="-1" aria-label="{label}"></b>')


def stack(ids, label, rest='.5'):
    """a sensor per id over one area: fingers take them in this order, each finger one"""
    copy = lambda i: f'<i class="mk"><b><u id="{i}m"></u></b></i>'
    return ''.join(f'<div class="sw sw{k}">{sensor(i, label, rest=rest) + copy(i)}</div>' for k, i in enumerate(ids)) + f'<div class="sw sw{len(ids)}"></div>'


def cells(names):
    """the cells' strips"""
    return '<div class="tcl">' + ''.join(f'<b class="tcc tc{c}"><u class="tcm"></u></b>' for c in names) + '</div>'


# ---- readings: (property, keyframes, timeline, iterations) ----------------------------------------------------------------
def places(i):
    """kx<i>, ky<i>: where the finger on #<i> is"""
    return [(f'k{v}{i}', f'kk{v}{i}', f'--tu{i}', n) for v, n in (('x', ROW), ('y', 1))]


def cell(c, timeline):
    """th<c>: what the cell c says"""
    return (f'th{c}', f'kth{c}', timeline, 1)


def animation(rs):
    """animation-* for a list of readings (with range contain)"""
    return (f'animation:{",".join(f"{k} linear both" for _, k, _, _ in rs)};animation-timeline:{",".join(t for _, _, t, _ in rs)};'
            f'animation-iteration-count:{",".join(str(n) for *_, n in rs)};animation-range:contain')


def place_keyframes(i):
    return [f'@keyframes kk{v}{i}{{from{{--k{v}{i}:{ROW}}}to{{--k{v}{i}:0}}}}' for v in 'xy']


def cell_keyframes(cells):
    """cells: {name: (timeline, lo, hi, px per 1)}. A strip has to reach past every value (lo, hi): at the end of its range a
    read-back is a finished animation, and Chrome brings a finished one back a frame late"""
    return [f'@keyframes kth{c}{{from{{--th{c}:{f(hi)}}}to{{--th{c}:{f(lo)}}}}}' for c, (_, lo, hi, _) in cells.items()]


# ---- rules ---------------------------------------------------------------------------------------------------------------
DEVICE_PX = ['.tch{box-sizing:border-box;border-top:.01px solid transparent;height:0;aspect-ratio:1048576}',
             '.tcw{container-type:inline-size}']
# (the slider, and a stack's copy of it)
_AT = f'position:absolute;left:50%;top:50%;width:0;height:0;opacity:0;transform-origin:0 0;transform:translate(calc(-{dpx(4096)}),calc(-{dpx(2048)} - 1150cqw)) matrix(2,0,0,1,0,0) translateY(calc({dpx(1 / 128)}))'
_BOX = f'position:absolute;left:0;top:0;margin:0;padding:0;width:calc(1600cqw + {dpx(2)});height:calc({dpx(8192)})'
_LAID = f'transform-origin:0 0;transform:scaleX(.5) translateY(1150cqw) matrix(0,{1 / 4096},1,{-1 / 8192},0,0) rotate(0deg)'
SENSOR = ["/* --- a sensor: a slider round its parent's middle, 8192 x 4096 device px, clipped to the parent. Its value is x / 2 + 4096 y --- */",
          f'.sn{{{_AT}}}',
          f'.sn>input{{{_BOX};-webkit-appearance:none;appearance:none;background:none;{_LAID}}}']


def slider(ids):
    """the sliders' parts, and each thumb's timeline"""
    return ['.sn>input::-webkit-slider-runnable-track{height:100%;background:none;overflow:hidden}',
            f'.sn>input::-webkit-slider-thumb{{-webkit-appearance:none;appearance:none;width:calc({dpx(2)});height:10px;background:none}}',
            *(f'#{i}::-webkit-slider-thumb{{view-timeline:--tu{i} x}}' for i in ids)]


CELLS = ['.tcl{position:absolute;left:0;top:0;width:0;height:0;visibility:hidden}',
         '.tcc{position:absolute;left:0;top:0;height:4px;overflow:hidden}.tcm{position:absolute;top:0;width:2px;height:4px}']


def strips(cells):
    """each cell's strip, its mark at 0 (cells: as in cell_keyframes)"""
    return [f'.tc{c}{{width:{f((hi - lo) * px + 2)}px}}.tc{c}>.tcm{{left:{f(-lo * px)}px;view-timeline:{tl} x}}' for c, (tl, lo, hi, px) in cells.items()]


def layers(ids):
    """a stack's rules (its markup: stack())"""
    out = ['/* --- several fingers, a sensor each: a layer is there only while every sensor under it is in use. Its latch says so (--o), and',
           '   before that its thumb: an anchor, which the last frame left where the copy still is (layout: the next finger is looked up in it) --- */',
           '.sw{position:absolute;inset:0;overflow:clip}.sn>input{pointer-events:auto}',
           f'.mk{{{_AT}}}.mk>b{{{_BOX};{_LAID}}}.mk u{{position:absolute;left:0;top:0;width:calc({dpx(2)});height:10px}}',
           '@keyframes kmk{from{left:1600cqw}to{left:0}}']
    used = []
    for k, i in enumerate(ids):
        used.append(f'max(var(--o{i}, 0px), abs(anchor(--a{i} top, 0px) - anchor(--m{i} top, 0px)))')
        out += [f'#{i}::-webkit-slider-thumb{{anchor-name:--a{i}}}#{i}m{{anchor-name:--m{i};animation:kmk linear both;animation-timeline:--tu{i};animation-range:contain}}',
                f'.on{i}~.tc{{--o{i}:9px}}',
                f'.sw{k + 1}{{bottom:100%;bottom:clamp(0px,100% - (min({",".join(used)}) - 1.5px) * 100000,100%)}}']
    return out + [f'.sw{len(ids)}{{pointer-events:auto}}']
