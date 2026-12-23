"""Touch input: each finger is a pointer of its own, as the mouse is one (docs/ARCHITECTURE.md "Touch").

A finger gives the engine what the mouse does: where it is, in view units from the middle (--sx, --sy), and whether it is
down (--att). The ray through it picks the body and the grab pulls the point it touched after it (gen3d.py, a grab per
slot). A second finger has --sx_1, --sy_1 and --att_1, and drags a body of its own; two on one body turn it. How a finger
is read, without script and without a gesture: ../../shared/py/fingers.py.

A fingertip is as wide as a body here, so a finger that just misses one still takes it (--pad), and the ring shows around
the finger, not under it.

build3d.py puts html() in the arena, where the mouse has its pointer grid (under the engine's own widgets, which keep their
taps), and css() in the page's sheet.

The rules are Chrome's. Firefox, which follows one finger at a time, has its own on top of them (firefox()), and latches for the
page's buttons (buttons()). In Safari a slider follows only a finger that lands on its thumb, so it reads where it rests, 2,000 px
off the middle: no finger is there, so it grabs nothing. The shake button works in all of them."""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'shared', 'py'))
import fingers
from fingers import X0, Y0, dpx, f

SLOTS = range(int(os.environ.get('FINGERS', 2)))     # the pointers: the first finger, which has the mouse's names, then more fingers
TOUCH = '(pointer: coarse) or ((pointer: fine) and (hover: none))'     # where there are fingers, and more than one pointer (the
                        # second: a touch screen that takes a pen too, as Firefox for Android has it)
PAD = 24                # px: a finger takes a body it misses by less than this (as long in the world: the room is drawn 1.2 to 1.3 times as large)
RING = 88               # px: the ring around a finger that holds something (a fingertip is about 60 across)
REST = 0.001            # a slider's value until a finger comes: y is 4 device px, of 4096, as no finger's is


def of(name, s):
    """slot s's `name`: the first pointer has the plain names"""
    return f'{name}_{s}' if s else name


IDS = [f'fg{s}' for s in SLOTS]
# a finger's cell: how many view units a device px is, 0 while the finger is up (0.2 to 4 on any screen)
CELLS = {str(s): (f'--td{s}', -1, 12, 1000) for s in SLOTS}
READS, FF_READS = ([r for s in SLOTS for r in (*fingers.places(IDS[s], y), fingers.cell(str(s), CELLS[str(s)][0]))] for y in ('--tu', '--tv'))


scope = lambda reads: f'timeline-scope:{",".join(dict.fromkeys(r[2] for r in reads))}'


def buttons(scenes=()):
    """the latches of the page's buttons, #app's children. "Hold shake" by touch: :active comes 100 ms late, ends when the finger
    drifts, and isn't given beside another finger. The others are for Firefox (firefox()). There a tap can leave a button :active
    until the next one, it can be over before a frame has seen it, and a long press may never have it, or a click. So press: something
    is down on the shake button or on one of the widgets style's; shaken: for a moment after a finger has left one; again: after the
    click that picks a scene, one of `scenes`, or a finger has left the widgets style's reset"""
    return (fingers.held('shake')
            + fingers.down('press', ('touchstart', 'touchmove', 'mousedown', 'keydown'), ('touchend', 'touchcancel', 'mouseup', 'mouseout', 'keyup'),
                           ('shake', 'wg-shake', 'wg-reset'))
            + fingers.after('shaken', (('shake', 'wg-shake'), ('touchend',)))
            + fingers.after('again', ((*(f'sc-{s}' for s in scenes), 'wg-reset'), ('click',)), (('wg-reset',), ('touchend',))))


def html():
    return ('<!-- touch: what says which fingers are down, and where they are (src/touch3d.py) -->\n        '
            + ''.join(fingers.held(i) for i in IDS) + ''.join(fingers.followed(i) for i in IDS)
            + '\n        <div class="tc" aria-hidden="true"><i class="tch"></i><div class="tcw"><div class="th">' + fingers.stack(IDS, 'drag the bodies', f(REST))
            + '</div>' + fingers.cells(CELLS) + '</div></div>')


def firefox(mid):
    """Firefox's rules: a finger at a time, which may land on either sensor (fingers.firefox)"""
    out, point = fingers.firefox(IDS, '.th', mid, '.arena'), []
    for s, i in zip(SLOTS, IDS):
        _, lo, _, px = CELLS[str(s)]
        up, down = f'{f(-lo * px)}px', f'max(0, var(--th{s}))'
        out.append(f'.on{i}~.tc .tc{s}>.tcm{{left:{up}}}.on{i}~.dn{i}~.tc .tc{s}>.tcm{{left:calc({up} + {f(px)}px * tan(atan2({dpx(1)}, var(--u))))}}')     # (length / length: Firefox 157 can't)
        point += [f'--{of("sx", s)}:calc((mod(2 * var(--kx{i}), 4096) - {fingers.FF_X0}) * {down})',
                  f'--{of("sy", s)}:calc((round(down, var(--ky{i}), 1) - {fingers.FF_Y0}) * {down})',
                  f'--{of("att", s)}:clamp(0, (var(--th{s}) - 0.02) * 1000, 1)']
    point.append(f'--pad:tan(atan2({PAD}px, var(--u)))')
    return [*out, f'.arena{{{scope(FF_READS)}}}.ptr{{animation-timeline:{",".join(r[2] for r in FF_READS)};{";".join(point)}}}',
            '/* --- the buttons: :active counts only while something is down on them (buttons()) --- */', '@keyframes after{}',
            *(fingers.after_css(late, .15) + f'#app#app:has(> .on{late}){{--{flag}:1}}#app#app#app#app:not(:has(> .dnpress)):not(:has(> .on{late})){{--{flag}:0}}'
              for flag, late in (('kick', 'shaken'), ('rst', 'again')))]


def css(vw, vh):
    """the section's rules; vw, vh: the view, in its units"""
    mid = f'calc({vh / 2:g} * var(--u))'
    out = [f"@property --{r[0]}{{syntax:'<number>';inherits:false;initial-value:0}}" for r in READS]
    for i in IDS:
        out += fingers.place_keyframes(i)
    out += fingers.cell_keyframes(CELLS)
    out += ['.tl{position:absolute;width:0;height:0}.tc{display:none}']
    point = lambda s: ';'.join((
        f'--{of("sx", s)}:calc((var(--kx{IDS[s]}) - {f(X0)}) * 2 * max(0, var(--th{s})))',
        f'--{of("sy", s)}:calc((round(down, var(--ky{IDS[s]}), 1) - {f(Y0)}) * max(0, var(--th{s})))',
        # (a reading comes back a hair off: 0 isn't always 0. The second factor: the slider isn't at rest)
        f'--{of("att", s)}:calc(clamp(0, (var(--th{s}) - 0.02) * 1000, 1) * clamp(0, var(--ky{IDS[s]}) - 8, 1))'))
    inner = [
        '/* --- no finger may pan in the arena: a gesture would take every finger\'s touches away --- */',
        f'.arena{{touch-action:none;{scope(READS)}}}',
        '/* --- device px: in .tcw 100cqw is 2^20 of them --- */',
        '.tc{display:grid;grid-template-columns:max-content;width:0;height:0;overflow:clip;pointer-events:none;-webkit-tap-highlight-color:transparent}',
        *fingers.DEVICE_PX,
        f'.th{{position:absolute;left:0;top:0;width:calc({vw} * var(--u));height:calc({vh} * var(--u));contain:strict}}',
        *fingers.SENSOR,
        *fingers.slider(IDS),
        *fingers.layers(IDS, mid),
        '/* --- the cells: a finger is down, and the size of a device px, as a mark\'s place --- */',
        *fingers.CELLS,
        *fingers.strips(CELLS),
        *(f'.on{IDS[s]}~.tc .tc{s}>.tcm{{left:calc({f(-lo * px)}px + {f(px)}px * ({dpx(1)} / var(--u)))}}' for s, (_, lo, _, px) in zip(SLOTS, CELLS.values())),
        '/* --- what the engine reads --- */',
        f'.ptr{{{fingers.animation(READS)};{";".join(point(s) for s in SLOTS)};--pad:calc({PAD}px / var(--u));--ring:max({RING}px, 16 * var(--u))}}',
        '.view{' + ';'.join(f'--{of(v, s)}:0' for s in SLOTS[1:] for v in ('sx', 'sy')) + '}',
        '/* --- hold shake --- */',
        '#app:has(> .onshake){--kick:1}#shake{touch-action:none}',
        fingers.FF + '{', *('  ' + r for r in firefox(mid)), '}',
    ]
    return '\n'.join(out) + f'\n@media {TOUCH}{{\n  .gr{{display:none}}\n  ' + '\n  '.join(inner) + '\n}'
