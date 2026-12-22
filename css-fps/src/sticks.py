"""The touch sticks: two pads whose disc follows the thumb and stays where it was let go (docs/ARCHITECTURE.md §4
"Touch sticks"). gen.py reads the constants (the engine's side: a dead zone and a reach), build.py the HTML and CSS.

A range input takes its own finger's touches, so two pads work at once, but it reads one number per touch event. So a
pad's slider is swung between poses: lying flat it reads the finger's x, turned 90 degrees its y, each in a stretch of
its own of a long track, so the value says which one it is. The pose is always the opposite of the last reading: every
event reads the other axis than the one before, with no clock, and nothing moves while no finger does.

A tap is one event (Chrome drops moves within the touch slop, and a slider's touchend is handled, so no mouse events
follow), and it must set both axes. So the pad is ROWS sliders, each hit only in its row: the row hit is the y until the
finger has moved, the slider's reading the x. The middle row is the dead zone's height: a tap there centres the disc. A slider keeps its finger wherever that goes, so each reads over the whole pad.

Is an event a new touch, or the last finger moving on (which must not put y back to its row)? A touch never lands on the
slider used last: the spare slider covers its row. So a slider other than the last one changing is a new touch.

A slider that isn't in use waits in the x pose, in whichever of two stretches (X1, X2) its value isn't in: a touch
always changes its stretch, which is how the pad sees which slider was touched (even at the same x as before)."""

DISC = 54               # px: the disc's radius (108 px across, ~17 mm on a phone: it has to show around a thumb; at 28 it didn't)
REACH = 64              # px: how far from the middle the disc goes (it stops there, the finger can go on)
PAD = 2 * (REACH + DISC)     # px: the pad a finger can land on, a circle: all the disc can cover
RIM = 86                # px: the rim's radius (outside the disc at rest, and past a thumb on every side but the push's)
DEAD, FULL = 18, 58     # px from the middle, each axis: no push up to DEAD, all of it from FULL
# (as shares of half a pad, the unit of the engine's sticks: -1..1)
TDEAD, TFULL, TREACH = DEAD / (PAD / 2), FULL / (PAD / 2), REACH / (PAD / 2)

_side = 4               # rows above and below the middle one
_h = (PAD / 2 - DEAD) / _side
ROWS = [(k * _h, _h) for k in range(_side)] + [(PAD / 2 - DEAD, 2 * DEAD)] + [(PAD / 2 + DEAD + k * _h, _h) for k in range(_side)]
N = len(ROWS)           # the spare's number; N + 1 sliders
# the track, in pads: x at 0-1 (X1) or 16-17 (X2), y at 25-26 (Y). Between them, room for a finger that slides off the pad
# (its x past the right edge, its y above the top: the screen's width and height): it still reads as that axis, clamped
X2, Y, LEN = 16, 25, 26
SPLIT1, SPLIT2 = 12, 19
MAX = LEN * PAD - 2     # (the thumb is 2 px: the value is its left edge in px)
MID = PAD / 2 - 1
EDGE = 'max(100px, 3vw + 84px)'     # a stick's middle from the screen's side
XYPX = 1000             # px per 1 of the x and y cells: whole px, so a kept value can't creep
# The cells: what each keeps, its start, its range and px per 1. The ranges reach past every value it can hold: at the
# end of its range a read-back's animation is finished, and Chrome brings a finished one back a frame late. The y cell at
# exactly 0 did that: the frame after a new touch it still read 0, wrote that back, and the stick stayed up.
CELLS = [('S', 0, -1, 3 ** (N + 1), 1),          # the sliders' stretches (base 3)
         ('L', N, -1, N + 1, 10),                # the slider in use
         ('X', .5, -.1, 1.1, XYPX), ('Y', .5, -.1, 1.1, XYPX)]     # the finger's place (0-1 over the pad)


def html(pad, label):
    """one pad: the rim, the sliders, the cells that keep the state between frames, the disc"""
    slider = (f'<input type="range" min="0" max="{MAX}" step="any" value="{MID:g}" autocomplete="off" tabindex="-1" aria-label="{label}">')
    rows = ''.join(f'<b class="skr{r}">{slider}</b>' for r in range(N + 1))
    return (f'<div class="sk sk{pad}"><i class="skg"></i><i class="skh">{rows}</i>'
            '<i class="skc"><b><u></u></b><b><u></u></b><b><u></u></b><b><u></u></b></i><i class="skd"></i></div>')


def f(v):
    return f'{v:.6f}'.rstrip('0').rstrip('.')


def props():
    """registered properties and keyframes (outside @media)"""
    out = []
    reg = lambda n, inh, v=0: out.append(f"@property --{n}{{syntax:'<number>';inherits:{'true' if inh else 'false'};initial-value:{f(v)}}}")
    for r in range(N + 1):
        reg(f'skv{r}', False, MID / MAX)     # the slider's thumb (0-1 along the track)
        reg(f'sku{r}', False)                # ... in pads
        reg(f'skg{r}', False)                # the stretch it's in: 0 X1, 1 X2, 2 Y
        reg(f'skc{r}', False)                # changed stretch since the last frame
        reg(f'ska{r}', True)                 # the slider in use
        reg(f'skp{r}', True)                 # its pose: 1 turned (y)
        reg(f'skq{r}', True)                 # ... 1 flat, over X2
        out.append(f'@keyframes skv{r}{{from{{--skv{r}:1}}to{{--skv{r}:0}}}}')
    for n, start, lo, hi, _ in CELLS:
        reg(f'sk{n}', False, start)
        out.append(f'@keyframes sk{n}{{from{{--sk{n}:{f(hi)}}}to{{--sk{n}:{f(lo)}}}}}')
    # the engine's reading of x and y (gen.py TOUCH_IN, on #LT), from the same cells
    lo, hi = CELLS[2][2:4]
    out += [f'@keyframes kk{v}{P}{{from{{--k{v}{P}:{f(hi)}}}to{{--k{v}{P}:{f(lo)}}}}}' for P in 'AB' for v in 'xy']
    for n in ('skt', 'skn', 'skf', 'skw', 'sku', 'skk'):
        reg(n, False)
    reg('skl', True, N)
    for n in ('sks', 'skx', 'sky', 'skox', 'skoy', 'sko'):
        reg(n, True)
    return '\n'.join(out)


def css():
    """the rules (inside @media (pointer: coarse))"""
    R = range(N + 1)
    total = lambda t: ' + '.join(t)
    calc = lambda t: f'calc({t})'
    d = []
    for r in R:
        d.append(f'--sku{r}:calc((var(--skv{r}) * {MAX} + 1) / {PAD})')
        d.append(f'--skg{r}:calc(clamp(0, sign(var(--sku{r}) - {SPLIT1}), 1) + clamp(0, sign(var(--sku{r}) - {SPLIT2}), 1))')
        d.append(f'--skc{r}:min(1, abs(var(--skg{r}) - mod(round(down, round(var(--skS)) / {3 ** r}, 1), 3)))')
    # t: some slider changed; l: the one in use; n: a new touch (another than the last)
    d.append('--skt:max(' + ', '.join(f'var(--skc{r})' for r in R) + ')')
    d.append('--skl:calc(var(--skt) * max(' + ', '.join(f'var(--skc{r}) * {r}' for r in R) + ') + (1 - var(--skt)) * round(var(--skL)))')
    d.append('--skn:min(1, abs(var(--skl) - round(var(--skL))))')
    for r in R:
        d.append(f'--ska{r}:calc(1 - min(1, abs(var(--skl) - {r})))')
        d.append(f'--skp{r}:calc(var(--ska{r}) * (1 - max(0, var(--skg{r}) - 1)))')
        d.append(f'--skq{r}:calc((1 - var(--ska{r})) * (1 - min(1, var(--skg{r}))))')
    # f: its reading is an x; u: the reading, in pads; w: the row hit's middle (the spare's: the row of the slider used last)
    d.append('--skf:calc(1 - max(0, ' + total(f'var(--ska{r}) * var(--skg{r})' for r in R) + ' - 1))')
    d.append('--sku:calc(' + total(f'var(--ska{r}) * var(--sku{r})' for r in R) + ')')
    rowmid = [f((t + h / 2) / PAD) for t, h in ROWS]
    d.append('--skw:calc(' + total(f'(var(--ska{r}) + var(--ska{N}) * (1 - min(1, abs(round(var(--skL)) - {r})))) * {rowmid[r]}' for r in range(N)) + ')')
    d.append(f'--skx:calc(var(--skf) * clamp(0, var(--sku) - {X2} * clamp(0, sign(var(--sku) - {SPLIT1}), 1), 1) + (1 - var(--skf)) * var(--skX))')
    d.append(f'--sky:calc((1 - var(--skf)) * clamp(0, var(--sku) - {Y}, 1) + var(--skf) * (var(--skn) * var(--skw) + (1 - var(--skn)) * var(--skY)))')
    d.append('--sks:calc(' + total(f'var(--skg{r}) * {3 ** r}' for r in R) + ')')
    # the disc: from the middle, in half pads, no further than REACH; o: out of the dead zone (as gen.py's stick)
    d.append(f'--skk:calc({f(TREACH)} / max({f(TREACH)}, hypot(2 * var(--skx) - 1, 2 * var(--sky) - 1)))')
    d.append('--skox:calc((2 * var(--skx) - 1) * var(--skk))')
    d.append('--skoy:calc((2 * var(--sky) - 1) * var(--skk))')
    d.append(f'--sko:clamp(0, sign(max(abs(var(--skox)), abs(var(--skoy))) - {f(TDEAD)}), 1)')
    names = [f'skv{r}' for r in R] + ['skS', 'skL', 'skX', 'skY']
    local = [f'--skv{r}' for r in R] + ['--skS', '--skL']
    out = ['/* --- the sticks (src/sticks.py): each slider\'s reading, which one a finger is on, the finger\'s x and y --- */',
           f'.sk{{display:block;position:fixed;z-index:3;width:{PAD}px;height:{PAD}px;bottom:calc(max(100px, 1vh + 96px) - {PAD / 2:g}px);pointer-events:none;'
           f'timeline-scope:{",".join(local)};animation:{",".join(f"{n} linear both" for n in names)};animation-range:contain;'
           + ';'.join(d) + '}']
    for P in 'AB':      # (x and y are the engine's too: their timelines are the body's)
        out.append(f'.sk{P}{{animation-timeline:{",".join(local)},--skx{P},--sky{P}}}')
        out.append(f'.sk{P} .skc>b:nth-child(3)>u{{view-timeline:--skx{P} x}}.sk{P} .skc>b:nth-child(4)>u{{view-timeline:--sky{P} x}}')
    out += [
        # (the middles 100 px and more from the screen's edges, where thumbs rest: a disc pushed all the way out is cut a little)
        f'.skA{{left:calc({EDGE} - {PAD / 2:g}px)}}.skB{{left:calc(100vw - {EDGE} - {PAD / 2:g}px)}}',
        f'.tbF,.tbS{{left:calc(100vw - {EDGE} - {PAD / 2 + 62:g}px)}}',
        '/* the cells: a box each, a 2 px mark at the value */',
        '.skc{position:absolute;left:0;top:0;width:0;height:0;visibility:hidden}',
        '.skc>b{position:absolute;left:0;top:0;height:4px;overflow:hidden}.skc u{position:absolute;top:0;width:2px;height:4px}',
        *(f'.skc>b:nth-child({k}){{width:{f((hi - lo) * px + 2)}px}}.skc>b:nth-child({k})>u{{left:calc((round(var(--sk{n.lower()}) * {px}) + {f(-lo * px)}) * 1px)'
          + (f';view-timeline:--sk{n} x' if n in 'SL' else '') + '}' for k, (n, _, lo, hi, px) in enumerate(CELLS, 1)),
        '/* the sliders: each over the whole pad, hit in its row; the spare over the row of the one in use */',
        f'.skh{{position:absolute;inset:0;overflow:clip;border-radius:50%;pointer-events:auto;-webkit-tap-highlight-color:transparent}}',
        '.skh>b{position:absolute;inset:0}',
        *(f'.skr{r}{{clip-path:inset({f(t)}px 0 {f(PAD - t - h)}px)}}' for r, (t, h) in enumerate(ROWS)),
        f'.skr{N}{{clip-path:inset(calc(({total(f"var(--ska{r}) * {f(t)}" for r, (t, h) in enumerate(ROWS))}) * 1px) 0 '
        f'calc(({PAD} - ({total(f"var(--ska{r}) * {f(t + h)}" for r, (t, h) in enumerate(ROWS))})) * 1px))}}',
        f'.skh input{{position:absolute;left:0;top:0;width:{LEN * PAD}px;height:{PAD}px;margin:0;padding:0;-webkit-appearance:none;appearance:none;background:none;transform-origin:0 0}}',
        *(f'.skr{r}>input{{transform:translate(calc((var(--skp{r}) - {X2} * var(--skq{r})) * {PAD}px),calc(var(--skp{r}) * {-Y * PAD}px)) rotate(calc(var(--skp{r}) * 90deg))}}'
          f'.skr{r}>input::-webkit-slider-thumb{{view-timeline:--skv{r} x}}' for r in R),
        '/* the rim, the dead zone and the disc: white at rest, gold while it pushes */',
        '.skg,.skd{--w:calc(255 - 50 * var(--sko)) calc(255 - 195 * var(--sko))}',
        f'.skg{{position:absolute;inset:{f(PAD / 2 - RIM)}px;border-radius:50%;box-sizing:border-box;'
        'border:4px solid rgb(255 var(--w)/calc(.3 + .6 * var(--sko)));box-shadow:0 0 14px rgb(255 var(--w)/calc(.6 * var(--sko)));'
        'background:radial-gradient(closest-side,rgb(255 255 255/.12),rgb(255 255 255/.03))}',
        f'.skg::after{{content:"";position:absolute;inset:{f(RIM - DEAD - 4)}px;border-radius:9px;box-sizing:border-box;border:1px solid rgb(255 255 255/.3)}}',
        f'.skd{{position:absolute;left:{f(PAD / 2 - DISC)}px;top:{f(PAD / 2 - DISC)}px;width:{2 * DISC}px;height:{2 * DISC}px;border-radius:50%;box-sizing:border-box;'
        f'transform:translate(calc(var(--skox) * {f(PAD / 2)}px),calc(var(--skoy) * {f(PAD / 2)}px));will-change:transform;'
        'background:rgb(255 var(--w)/.42);border:3px solid rgb(255 var(--w)/.85);'
        'box-shadow:0 1px 6px rgb(0 0 0/.35)}',
    ]
    return '\n  '.join(out)
