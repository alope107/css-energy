"""The mouse in WebKit: a slider in place of the pointer grid (docs/ARCHITECTURE.md "Input").

While a button is down WebKit gives :hover only to elements that were :active at the press (Document::updateHoverActiveState;
https://bugs.webkit.org/show_bug.cgi?id=195832, open since Safari 12), so no other cell of the grid gets it: the body flew to
the arena's middle as soon as the pointer left the cell it was pressed in. A slider does follow the mouse from the press to
the release, wherever it goes, but holds one number. So x and y share it, as a finger's do in Chrome
(../../shared/py/fingers.py, whose markup this uses), packed for WebKit, which rounds elsewhere:

- The pointer comes in 1/64 px (LayoutPoint; since Safari 26.2 a Mac's mouse has fractions of a px), and is taken to
  the slider through one matrix, in doubles. So y can't be made whole on the way, as in Blink.
- The place along the track is a 32-bit float: 24 bits for x and y.
- A view timeline takes the thumb's place from its scroller's far edge, in 32-bit floats too: 24 million px from the end
  of a track 33 million long that lost x (28 px off). So the scroller isn't the track but a box around the slider, which
  is no bigger than what is on the screen: transforms don't count for a timeline, and do for what a box clips. With it and
  the thumb 4096 px wide together nothing is rounded, and the animation's range says how long the track is.

The track is laid down the screen at 1/16384: the place on it is u = 16384 y + x / 8. A step of y, 1/64 px, is 256 px of
track, and x never fills those: x = (u mod 256) * 8, whatever y's fraction is. It comes back in steps of 2 to 8 px (a
float's, finer near the track's start, where the arena begins), as the grid's cells are 10 units.

A <set> holds a class from the slider's mousedown to its mouseup, as for a finger. (Not :active: Safari 26.2 to 27.3 take it
from a slider 200 ms after the press, until the mouse moves; https://bugs.webkit.org/show_bug.cgi?id=334059.)

The rules are for WebKit alone: a browser that isn't drops the block unread. On a touch screen touch3d.py's stay as they are."""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'shared', 'py'))
import fingers
from fingers import f
import touch3d

K, D = 16384, 8             # the track's px per px of y; px of x per px of the track
P = K // 64                 # the track's px per 1/64 px of y
ROWS = 131000               # of P in the track (the longest box there is has 2**25 px)
ABOVE = 128                 # px of the track's y over the arena's top; under it there are 1,900
SIDE = P * D // 2           # px either side of the arena's middle
THUMB, SPAN = 2, 4096       # px: the thumb's width; its and its scroller's together (a power of two: nothing is rounded)

LATCH = ('<!-- the mouse in WebKit: held (src/webkit_mouse.py) -->\n        '      # (before touch3d.html's .tc)
         + fingers.latch('mouse', f'{touch3d.IDS[0]}.mousedown', f'{touch3d.IDS[0]}.mouseup+0.001s') + '\n        ')
SCREEN = '@supports (-webkit-backdrop-filter: none){@media not (pointer: coarse){'


def css(vw, vh):
    """the block (after touch3d.css, whose names it uses for the first pointer); vw, vh: the view, in its units"""
    i, cell = touch3d.IDS[0], '0'
    tl, (lo, px) = touch3d.CELLS[cell][0], (touch3d.CELLS[cell][1], touch3d.CELLS[cell][3])
    n = lambda v: f'calc({f(v)} * var(--lp))'
    # (the thumb at the track's end, and at its start)
    track = f'cover {f(100 * (SPAN - THUMB - ROWS * P) / SPAN)}% cover {f(100 * (SPAN - THUMB) / SPAN)}%'
    reads = [(f'kkx{i}', f'--tu{i}', ROWS, track), (f'kky{i}', f'--tu{i}', 1, track), (f'kth{cell}', tl, 1, 'contain')]
    th, down = f'max(0, var(--th{cell}))', f'clamp(0, (var(--th{cell}) - 0.02) * 1000, 1)'
    row = fingers.ROW
    return '\n'.join([
        '/* --- The mouse in WebKit, where :hover stands still while a button is down (webkit_mouse.py): a slider over the arena',
        '   that holds x and y in one number --- */',
        SCREEN,
        f'  .gr{{display:none}}.arena{{timeline-scope:--tu{i},{tl}}}',
        '  .tc{display:grid;grid-template-columns:max-content;width:0;height:0;overflow:clip;pointer-events:none}',
        *('  ' + r for r in fingers.DEVICE_PX),
        '  /* --- --lp: a px of the layout\'s, whatever the page\'s zoom: .tcw is 2^20 of the screen\'s wide --- */',
        '  .tcw{--lp:calc(100cqw / 1048576)}@media (min-resolution: 1.5dppx){.tcw{--lp:calc(100cqw / 524288)}}',
        f'  .th{{position:absolute;left:0;top:0;width:calc({vw} * var(--u));height:calc({vh} * var(--u));contain:strict}}',
        '  .sw{display:none}.sw0{display:block;position:absolute;inset:0;overflow:clip}.sw0>.mk{display:none}',
        f'  .sn{{position:absolute;left:50%;top:0;width:{n(SPAN - THUMB)};height:{n(ROWS // 64 + 1)};overflow:hidden;opacity:0;transform:translate({n(-SIDE)},{n(-ABOVE)})}}',
        f'  .sn>input{{position:absolute;left:0;top:0;margin:0;padding:0;width:{n(ROWS * P + THUMB)};height:{n(2 * SIDE)};-webkit-appearance:none;background:none;'
        f'pointer-events:auto;cursor:grab;transform-origin:0 0;transform:matrix(0,{1 / K},1,{-1 / (K * D)},0,0)}}',
        '  .onmouse~.tc .sn>input{cursor:grabbing}',
        '  .sn>input::-webkit-slider-runnable-track{height:100%;background:none}',
        f'  .sn>input::-webkit-slider-thumb{{-webkit-appearance:none;width:{n(THUMB)};height:10px;background:none}}',
        f'  #{i}::-webkit-slider-thumb{{view-timeline:--tu{i} x}}',
        '  /* --- the cell: the button is down, and how many view units a px is --- */',
        *('  ' + r for r in fingers.CELLS),
        *('  ' + r for r in fingers.strips({cell: touch3d.CELLS[cell]})),
        f'  .onmouse~.tc .tc{cell}>.tcm{{left:calc({f(-lo * px)}px + {f(px)}px * (var(--lp) / var(--u)))}}',
        '  /* --- what the engine reads. (Let go where the track ends: x is lost there) --- */',
        f'  .ptr{{animation:{",".join(f"{k} linear both" for k, *_ in reads)};animation-timeline:{",".join(t for _, t, *_ in reads)};'
        f'animation-iteration-count:{",".join(str(c) for *_, c, _ in reads)};animation-range:{",".join(r for *_, r in reads)};'
        f'--sx:calc(((var(--kx{i}) * {f(P / row)} + 1) * {D} - {SIDE}) * {th});'
        f'--sy:calc(((var(--ky{i}) * {f(ROWS / 64 / row)} - {ABOVE}) * {th} - {f(vh / 2)}) * {down});'
        f'--att:calc({down} * clamp(0, var(--ky{i}) - 1, 1) * clamp(0, {row - 1} - var(--ky{i}), 1))}}',
        '}}'])
