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

Firefox (followed, firefox) reads one finger at a time, the same way: Gecko's slider follows a finger by touch only if it landed
with no other on the screen (HTMLInputElement::PostHandleEventForRangeThumb), and nothing else there says where a finger is:
pointer events do go by finger, but SMIL never hears them (WidgetEvent::IsAllowedToDispatchInSystemGroup). What differs:
- y in whole px. Gecko maps a touch through one matrix, and nothing on the way rounds. But a touch is in whole device px, so
  y is whole when the sensor starts on one: its area is fixed (the viewport starts on one), where the page's box is on the screen,
  rounded to one (on_px). A view timeline of the box says where that is, also when the page is scrolled. A pinch zoom would take the
  whole px away, so the page allows none there (touch-action).
- Down. A finger that lands beside another is on the slider, but the slider keeps its last value, and would read as a finger
  at the last one's place. So the latch goes by the slider's own input event, which says that it follows. Where the last
  finger was let go, a landing would change no value and send none: the sensor lies 4096 px further left while no finger is
  on it, and x is read modulo 4096. The latch is the other way round (down) so that a tap within one frame can't stay on.
  (No frame, no move of the sensor: a finger that lands on the very px such a tap was on isn't seen until it moves by one.)
- The thumb isn't inside its track there: .sn itself is the scroller its view timeline goes by, and has the transform.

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
    """an <svg> that has the class on<name> from the event `begin` to the event `end` (ids without a hyphen: SMIL)"""
    return (f'<svg class="tl"><set attributeName="class" to="tl on{name}" begin="{begin}" end="{end}"{more}/></svg>')


def held(i):
    """... while a finger is on #<i>"""
    return latch(i, f'{i}.touchstart;{i}.touchmove', f'{i}.touchend+0.001s;{i}.touchcancel+0.001s', ' restart="whenNotActive"')


# (Firefox's own latches. They name the elements with escapes, which Gecko alone reads: elsewhere nothing listens for them)
_events = lambda ids, es, late='': ';'.join(rf'\{i.replace("-", chr(92) + "-")}.{e}{late}' for i in ids for e in es)


def down(name, by=('touchstart', 'touchmove'), off=('touchend', 'touchcancel'), ids=()):
    """dn<name>: held() for Firefox (ids: the elements, if not #<name>), where that one can stay on for good. Gecko drops an event that
    would end an animation before its first frame, so it misses the end of a tap that came and went within one. Here the <set> is on
    while nothing is down, and takes the class away: what gets lost is a landing in the frame of a lift, until the finger moves.
    (Before the page's first frame the class is there too, so a rule asks for both: .on<i>~.dn<i>~…)"""
    ids = ids or (name,)
    return (f'<svg class="tl dn{name}"><set attributeName="class" to="tl" begin="0s;{_events(ids, off, "+0.001s")}" end="{_events(ids, by)}" '
            'restart="whenNotActive"/></svg>')


def after(name, *by):
    """on<name>, in Firefox: for a while after an event (by: pairs of ids and their events), and for a frame at least, however long that
    is: a dur= could pass between two. What ends it is an animation the class runs (after_css), so a frame has had the class first. The
    animation repeats: an event that comes just as it ends keeps the class on, and the next round ends that"""
    return (f'<svg class="tl" id="{name}"><set attributeName="class" to="tl on{name}" begin="{";".join(_events(*b) for b in by)}" '
            f'end="{name}.animationiteration"/></svg>')


def after_css(name, s):
    return f'#{name}.on{name}{{animation:after {s:g}s infinite}}'


def followed(i):
    """dn<i> while the slider #<i> follows the finger, for firefox(). (mouseup: a tap's mouse events come after it, and a mousedown
    begins a drag of the slider's own)"""
    return down(i, ('input',), ('touchend', 'touchcancel', 'mouseup'))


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
def places(i, y='--tu'):
    """kx<i>, ky<i>: where the finger on #<i> is. (Firefox before 161 gives a timeline's time to the first animation on it alone:
    with y='--tv' ky has its own, on the same thumb)"""
    return [(f'kx{i}', f'kkx{i}', f'--tu{i}', ROW), (f'ky{i}', f'kky{i}', f'{y}{i}', 1)]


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


def layers(ids, mid):
    """a stack's rules (its markup: stack()). mid: half the area's height, as a length. (Not 50%: a layer that isn't there has no
    height, and a finger that came to it while it was, a second one that is still down, goes on moving)"""
    out = ['/* --- several fingers, a sensor each: a layer is there only while every sensor under it is in use. Its latch says so (--o), and',
           '   before that its thumb: an anchor, which the last frame left where the copy still is (layout: the next finger is looked up in it) --- */',
           '.sw{position:absolute;inset:0;overflow:clip}.sn>input{pointer-events:auto}',
           f'.mk{{{_AT}}}.sw>.sn,.mk{{top:{mid}}}.mk>b{{{_BOX};{_LAID}}}.mk u{{position:absolute;left:0;top:0;width:calc({dpx(2)});height:10px}}',
           '@keyframes kmk{from{left:1600cqw}to{left:0}}']
    used = []
    for k, i in enumerate(ids):
        used.append(f'max(var(--o{i}, 0px), abs(anchor(--a{i} top, 0px) - anchor(--m{i} top, 0px)))')
        out += [f'#{i}::-webkit-slider-thumb{{anchor-name:--a{i}}}#{i}m{{anchor-name:--m{i};animation:kmk linear both;animation-timeline:--tu{i};animation-range:contain}}',
                f'.on{i}~.tc{{--o{i}:9px}}',
                f'.sw{k + 1}{{bottom:100%;bottom:clamp(0px,100% - (min({",".join(used)}) - 1.5px) * 100000,100%)}}']
    return out + [f'.sw{len(ids)}{{pointer-events:auto}}']


# ---- Firefox ---------------------------------------------------------------------------------------------------------------
FF = '@supports (-moz-appearance:none)'
FF_X0, FF_Y0 = 2046, 1024       # 2 kx mod 4096, floor(ky) with the finger on the sensor's middle: 1024 px of the track above it,
                                # 3072 below, for a finger that goes down the page (at its end x is lost); y near 0 is read best


def on_px(at):
    """the length `at` (either sign), rounded to a whole device px. Gecko cuts a length to 1/60 px towards 0, and a hair less than
    a whole device px would lose one of those, which is 360 px of x: so half of one more"""
    return f'round(down,{at},{dpx(1)}) + clamp(-.008px,{at},.008px)'


def firefox(ids, area, mid, box):
    """the rules, in FF, that make a stack's sensors work there. area: the selector of what they fill (its `animation` is taken); mid: as
    in layers(); box: that of an element around it with no scroller but the page. The readings are those of places(i, '--tv'), with
    FF_X0 and FF_Y0"""
    return ['/* --- Firefox: one finger at a time. The area starts on a whole device px, so y is whole; .sn is the scroller and has the transform --- */',
            "@property --tcy{syntax:'<length>';inherits:false;initial-value:0px}",
            '/* (where the box is on the screen, however far the page is scrolled: anchor() goes by the page. No pinch: its px are the page\'s, not the screen\'s) */',
            '@keyframes tcy{from{--tcy:4096px}to{--tcy:-4096px}}html{touch-action:pan-x pan-y}',
            f'{box}{{anchor-name:--tcb;view-timeline:--tcb}}.tc{{anchor-name:--tc}}',
            f'{area}{{position:fixed;animation:tcy linear both;animation-timeline:--tcb;animation-range:exit-crossing -4096px exit-crossing 4096px;'
            f'left:calc({on_px("anchor(--tc left)")});top:calc({on_px("(var(--tcy) + anchor(--tc top) - anchor(--tcb top))")})}}.mk{{display:none}}',
            f'.sw>.sn{{left:calc({on_px(f"(50% - {dpx(2048 + 4096)})")});top:calc({on_px(f"({mid} - {dpx(1024)})")});'
            f'width:calc(1600cqw + {dpx(2)});height:calc({dpx(8192)});overflow:hidden;touch-action:none;transform:matrix(0,{1 / 4096},1,{-1 / 8192},0,0)}}',
            '.sn>input{position:static;display:block;border:0;width:100%;height:100%;touch-action:none;transform:none}',
            '.sn>input::-moz-range-track{height:100%;background:none}',
            f'.sn>input::-moz-range-thumb{{appearance:none;border:0;border-radius:0;width:calc({dpx(2)});height:10px;background:none}}',
            *(f'#{i}::-moz-range-thumb{{view-timeline:--tu{i} x,--tv{i} x}}' for i in ids),
            '/* (a finger is followed: the next one goes to the layer above, and the sensor is 4096 device px to the right) */',
            *(f'.on{i}~.tc{{--o{i}:0px}}.on{i}~.dn{i}~.tc{{--o{i}:9px}}.on{i}~.dn{i}~.tc .sn:has(>#{i}){{translate:calc({dpx(4096)})}}' for i in ids)]
