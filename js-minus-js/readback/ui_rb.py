"""ui_rb.py — the editor and its scan readback (from the CSS Text Readback page), adapted for the compiler page.

Changes from the original:
  - every custom property / anchor / container name is namespaced (rb*), so nothing meets the font CPU's names
    (--R, --t, --k, --v, --hit); the visible read-back pane is hidden (its rows of latch cells still lay out).
  - each latch cell is a view-timeline register the compiler reads (ccpage5.cell_html).
  - the scan is clocked by layout passes, not frames: a view-timeline register counts passes since the sweep began
    (--rbsr), and a nest of PUMPD remembered-size elements whose widths follow it (the pump, ../../survey/PRIMITIVES.md
    finding 1) makes Chrome run PUMPD + 2 style+layout passes a frame while it counts. A pass reads three columns of every
    row: the scan font (mkfont2.py) makes them the width of the row's leading sentinel. So the 64 columns take 22 passes, inside one frame, and none of those passes paints. The latch cells are remembered-size leaves (finding 2):
    shown, and as wide as what they read, in their pass; display: none, holding that width, otherwise. They sit deeper than
    the nest, which is what makes them record every pass.
  - the scan runs after Run (#run, the first element of body; its state is read with sibling selectors, not :has()),
    which makes the editor read-only, or before it, while the editor is blurred (scan_state: read ahead): one full
    sweep, then it stops; with Run on it raises --rbrd, which shows the compiler. Edit lowers it again. While the user
    edits, the editor's font axis stays at 0 (scanning reshapes the text every pass, which made a selection's
    highlight jump) and the registers are frozen, so the pump stops: no extra passes while editing, compiling or
    running.
  - several editors (.ed: #ed, the page's program, then the sample programs), one shown at a time by the picker's radio
    buttons (#pk<i>, each right before its editor in .frame): a hidden editor is display: none, so the line anchors are
    the shown one's, and the per-line checks (:has) look at the editor after the checked radio button.
XHTML-safe output.
"""
import base64, html, subprocess, os, re
import sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'compiler'))
import ccpage5 as C
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'shared', 'py'))
import csslabel as lbl     # section and group comments in the output (../../shared/README.md#labels-in-generated-css)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'machine'))
import ffox                # FF=1: the Firefox page
FF = ffox.ON
import alu                 # registered integers as cssgraph values (alu.reg) and their CSS (alu.css)
from cssgraph import ints as I
from cssgraph.expr import abs_, clamp

# The scan's state machine as cssgraph values (the layout lengths around it stay text): each a registered <integer>,
# printed as one term (alu.css).
R_ = alu.reg
def D(name, e): return f'--{name}: {alu.css(e)};'

def scan_state(P):
    """#app's declarations: the group of columns read (--rbscan, from 1; 0: none), the sweep done (--rbdet), the registers'
    next values; and the rows' and the editor's (the same group from the register, without --rbrun, which isn't there).
    It reads ahead: with Run off, the sweep also runs while the editor is blurred, once it has been
    focused (fe: before that the first Run reads, so no sweep runs before the font has loaded), and it starts again after
    a focus or a pick of another sample (pf, the sample that shows + 16 x focused, against pl, the sample the sweep read).
    So the mousedown on Run, which blurs the editor, reads the text, and Run finds it read: --rbdet the pass after Run.
    (Text changes only in a focused editor or by the picker: the editor is read-only and the picker off while Run is on.)"""
    run, sr = R_('rbrun'), R_('rbsr'); NG = groups(P)
    pf, pl, fe = R_('rbpf'), R_('rbpl'), R_('rbfe')
    foc = clamp(0, pf - 15, 1); pk = pf - 16 * foc
    act = I.mx(run, (1 - I.mx(foc, I.mn(1, abs_(pl - pk)))) * fe)     # (with Run off: reset while focused or picked anew)
    ready = clamp(0, sr - (START + NG), 1)               # every group has been read: the cells get their boxes back
    done = clamp(0, sr - (START + NG + 2), 1)            # and have had them for two passes: the count stops
    grp = (1 - ready) * I.mx(0, sr - START)
    return dict(ready=D('rbready', act * ready), ed=D('rbscan', grp) + (' ' + D('rbfam', (1 - ready) * I.mn(1, sr)) if FF else ''), rows=D('rbscan', grp) + ' ' + D('rbrdy', ready),
                sr=D('rbn-sr', act * I.mn(sr + 1 - done, 4000)), rd=D('rbn-rd', run * done) + (' ' + D('rbact', act * (1 - done)) if FF else ''), det=D('rbdet', run * done),
                pl=D('rbn-pl', pk + act * I.mn(1, sr) * (pl - pk)), fe=D('rbn-fe', I.mx(fe, foc)))

HERE = os.path.dirname(os.path.abspath(__file__))

def fonts_b64(P):
    """the editor's font and the scan's, cached under their inputs: mkfont2.py and fontTools' and uharfbuzz's versions (a new
    version encodes them differently; uharfbuzz packs the GSUB)"""
    bd = os.path.join(os.path.dirname(HERE), 'build'); os.makedirs(bd, exist_ok=True)
    import hashlib, fontTools, uharfbuzz
    key = hashlib.sha256(open(os.path.join(HERE, 'mkfont2.py'), 'rb').read() + fontTools.version.encode()
                         + uharfbuzz.__version__.encode()).hexdigest()[:12]
    out = [os.path.join(bd, f'{n}{P}-{key}.woff2') for n in ('probe', 'scan')]
    if FF: out[1] = out[1].replace('.woff2', '-ff.woff2')
    args = out[:]
    if FF: out.append(out[1].replace('scan', 'blank'))      # (mkfont2.py names it so)
    if not all(map(os.path.exists, out)):
        subprocess.run([sys.executable, os.path.join(HERE, 'mkfont2.py'), str(P), *args, *(['ff'] if FF else [])], check=True, capture_output=True, cwd=bd)
    return [base64.b64encode(open(o, 'rb').read()).decode() for o in out]


PUMPD = 0 if FF else int(os.environ.get('PUMPD', '40'))   # the pump's depth: PUMPD + 2 passes a frame while the scan runs. A sweep takes 28, and
                                             # must end in the frame it began in (START)
START = 2                                    # passes before the first group is read: a cell records its width only at a
                                             # ResizeObserver step, and a frame's first two passes have none between them
REGS = ['sr', 'rd', 'pl', 'fe']              # passes since the sweep began, the sweep done, the sample it read, the editor was focused
# (FF: in frames, ff_clock; the scan font goes on with the count, before the first group)
# the scan font's groups of PK columns, one a pass, and in Chrome the pass that finds the rows it can't read on (.cut)
def groups(P): return C.packs(P) + (not FF)
PADX = 14                                    # .ed's side padding
BLOCKS = ('p, pre, li, h1, h2, h3, h4, h5, h6, blockquote, dt, dd, tr, ul, ol, dl, table, thead, tbody, tfoot, caption, '
          'section, article, header, footer, aside, nav, main, figure, figcaption, address, details, summary, fieldset, '
          'legend, center, form')     # pasted block elements: each shows as a row of its own

def cells_css():
    return f""".rows .rbg {{ --rbscan: inherit; --rbgj: calc(1 - min(1, abs(var(--rbscan) - sibling-index())));
  display: if(style(--rbrdy: 1): block; style(--rbgj: 1): block; else: none); }}
.rows .rbcl {{ display: block; }}
.rbcl > i {{ --rbp: clamp(0, var(--rbhi) - sibling-index() + 1, 1);
  display: if(style(--rbp: 1): flex; else: none); overflow: if(style(--rbrdy: 1): hidden; else: visible); }}
.rows .cr > .c {{ contain-intrinsic-inline-size: auto 1px; overflow: hidden; left: 0; top: 0;
  position: if(style(--rbrdy: 1): static; else: absolute); content-visibility: if(style(--rbrdy: 1): hidden; else: visible); }}
"""

def pump_css():
    return f"""/* the pass pump (../../survey/PRIMITIVES.md finding 1): {PUMPD} nested elements with contain-intrinsic-size: auto whose
   widths follow --rbsr. Each pass that changes them is followed by a ResizeObserver step (the observer behind remembered
   sizes), and Blink lays out again after it, one level deeper each time: {PUMPD} + 2 passes a frame while --rbsr
   counts, the usual 1 or 2 while it doesn't. contain keeps each level's layout to itself. (Not content-visibility: auto,
   which does too on screen, but off screen skips what is in it, and the pump with it: #app scrolled by 24px, as focus or
   scrollIntoView() can, was enough, and from then on every read was wrong. ENGINE_NOTES 126) */
.rbpump {{ contain: layout style paint; contain-intrinsic-size: auto 10px; min-height: 10px; width: calc(100% - 1px); }}
#app > .rbpump {{ position: fixed; left: 0; top: 0; visibility: hidden; pointer-events: none; z-index: -1; --rbsr: inherit;
  width: calc({PUMPD + 10}px + mod(var(--rbsr), 100) * 1px); }}
"""

def css(L, P, EDS=1):
    st = scan_state(P)
    FVIS, FSCAN, *FBLANK = fonts_b64(P)
    # The rows' names (--rbs<k>, rows 0 .. L-1), from the sentinels' view progress in the editor's frame. Rows are 24px
    # from the editor's 12px top padding, and a sentinel's box (16px: the probe font's content area) starts at its row's
    # top, 12 + 24r (measured), so a name changes halfway between two rows' boxes. RX cuts the scrollport to the rows
    # read: the progress of a box of height SH at top t is (RX - t) / (RX + SH).
    RX, SH = 24 * L + 36, 16
    edge = lambda r: (RX - 24 * r) / (RX + SH)     # the progress where row r begins
    segs = [(0, edge(L), 'none')] + [(edge(r + 1), edge(r), f'--rbs{r}') for r in range(L - 1, -1, -1)] + [(edge(0), 1, 'none')]
    rowkeys = '@keyframes rbrow {\n' + '\n'.join(f'  {max(0, a * 100 + .001):.4f}%, {min(100, b * 100 - .001):.4f}% {{ anchor-name: {n}; }}' for a, b, n in segs) + '\n}'
    # driver state does NOT inherit: #app changes every pass while the scan runs, and inherited changes would restyle every cell
    regprops = '\n'.join(f'@property --rb{n} {{ syntax: "<integer>"; inherits: false; initial-value: 0; }} @property --rbn-{n} {{ syntax: "<integer>"; inherits: false; initial-value: 0; }}'
                          for n in REGS) + '\n' + '\n'.join(f'@property --{n} {{ syntax: "<integer>"; inherits: {"true" if n in ("rbin", "rbhi", "rbrdy", "rbt", "rbtp", "rbcut") else "false"}; initial-value: 0; }}'
                                                           for n in (('rbpn', 'rbfc', 'rbfam', 'rbact', 'rbt', 'rbtp') if FF else ('rbcut',)) + ('rbrun', 'rbready', 'rbin', 'rbdet', 'rbhi', 'rbrdy', 'rbp', 'rbscan', 'rbgj', 'rbpf'))
    regkeys = '\n'.join(f'@keyframes rbk{n} {{ from {{ --rb{n}: 4096; }} to {{ --rb{n}: -1; }} }}' for n in REGS + ['pf', 'hi'])
    ROWS_CSS = f"""/* The sentinels lead their rows: line 0's the text typed straight into the editor, and every block that holds no block
   its own (a wrapper's would show as a blank row of its own; Chrome leaves no text beside the lines it nests). Leading,
   because <br> shows: an empty line's placeholder <br> is where the caret goes (hidden, ArrowUp/Down skipped the line
   and Enter in it lost lines), and a trailing sentinel after it made the line two rows tall. A <br> inside a line
   (Shift+Enter, or pasted) starts a row with no sentinel, unread: .unread says so. Each sentinel is named by the row it
   shows in (--rbs<k>, read by row k of the cells): a discrete animation of anchor-name on a view timeline, whose progress is where
   the sentinel is in the editor's frame (ENGINE_NOTES 77). The inset cuts the frame's scrollport to the rows read, so a
   frame that grows keeps every row's name; the rows below have none. (Positional selectors could only name the
   editor's children, and a paste or a deletion restyled every rule that named one.) A wrapper whose first element is a
   <br> has a row of its own before its lines: Enter at the end of line 0 wraps the lines below in a div, after the new
   line's text and a <br>. */
.ed::before, .ed :is(div, {BLOCKS}):is(:not(:has(> :is(div, {BLOCKS}))), :has(> br:first-child))::before {{ content: "\\2058"; animation: rbrow auto linear;
  animation-timeline: view(block 0px calc(100% - {RX}px)); }}
/* an empty block after the lines: line 0 then sits in a block of its own even when it is all the editor holds. Without
   one, line 0's sentinel had another box (its progress put it 12px higher) and read as no row at all. */
.ed::after {{ content: ""; display: block; }}
"""
    drv = ['sr', 'pl', 'fe'] + ([] if FF else ['pf'])     # the registers #app reads (FF: pf is no register, pf_ff)
    g = [lbl.group('Probe font, scan clock and latches', 'the readback font, the scan\'s driver state, the pass pump and the latch cells')]
    g.append(f"""
@font-face {{ font-family: "AsciiProbe"; src: url(data:font/woff2;base64,{FVIS}) format("woff2"); font-display: block; }}
@font-face {{ font-family: "AsciiScan"; src: url(data:font/woff2;base64,{FSCAN}) format("woff2"); font-display: block; }}{''.join(f"""
@font-face {{ font-family: "AsciiBlank"; src: url(data:font/woff2;base64,{b}) format("woff2"); font-display: block; }}""" for b in FBLANK)}
{regprops}
{regkeys}
{rowkeys}
/* scan driver, clocked by layout passes: --rbsr counts the passes since the sweep began (a register: its next value,
   --rbn-sr, is laid out and read back by the next pass), and the pump below makes {PUMPD} + 2 passes a frame while it
   changes. Pass {START} + g reads group g (columns 3g - 2 .. 3g, 1-based). It runs after Run, or before it while the editor
   is blurred (scan_state): one sweep of {groups(P)} groups; with Run on it then raises --rbrd, which lets the compiler see the
   text. The latches keep their values. */
#app {{
  timeline-scope: --rbsrT, --rbhiT, --rbplT, --rbfeT, --rbpfT{'' if FF else ', --rbcutT'};   /* (--rbrdT: on body, read outside #app) */
  animation: {', '.join(f'rbk{n} auto linear both' for n in drv)};
  animation-timeline: {', '.join(f'--rb{n}T' for n in drv)};
  --rbrun: 0;
  {st['ready']}
  /* once the sweep is done (--rbdet), and while editing, the count stops: no layout or timeline work per frame, and the
     pump stops (a further pumped pass would lay out the compile chain). Done: every cell has had its box back for two passes */
  {st['sr']} {st['rd']} {st['pl']} {st['fe']}
  {st['det']}
}}
#run:checked ~ #app {{ --rbrun: 1; }}
{pf_ff(EDS) + ff_clock() if FF else PF_CSS}#run:checked ~ #app .ed {{ -webkit-user-modify: read-only; opacity: .75; }}
.rbreg {{ position: absolute; left: 0; top: 0; width: 1px; height: 4096px; overflow: hidden; visibility: hidden; }}
.rbreg > div {{ display: block; width: 1px; }} .rbreg > .rbsp {{ height: calc(var(--rbin) * 1px); }} .rbreg > .rbsub {{ height: 1px; }} .rbreg > .rbpad {{ height: 4096px; }}
{'' if FF else pump_css()}/* a few layouts in the seconds after the page is up: Chrome captures the page's text (for Translate: ~330 ms here) at
   the first layout after the load event, and the page is idle until Run (no frame clock since 2026-12-16), which then
   paid for it */
.rbwake {{ position: absolute; left: 0; top: 0; height: 1px; visibility: hidden; animation: rbwake 1s steps(2) .5s 5 both; }}
@keyframes rbwake {{ from {{ width: 1px; }} to {{ width: 3px; }} }}
.rbdc {{ display: contents; }}
.ed {{
  anchor-name: --rbed; font: 16px/24px "AsciiProbe", monospace;
  font-kerning: normal; font-feature-settings: normal; letter-spacing: 0; word-spacing: 0;
  font-variation-settings: "SCAN" 0;
  /* nowrap, not pre: where newlines are preserved, Chrome pastes plain text and inserts Shift+Enter as '\n' inside one
     line div, and only the last row of it is read. Spaces stay visible as &nbsp; (Chrome's editor writes them where a
     space would collapse; the font maps U+00A0 to the space glyph). */
  white-space: nowrap;{' white-space-collapse: preserve-spaces;' if FF else ''} width: max-content; min-width: 100%; box-sizing: border-box; min-height: {L * 24 + 24}px;
  padding: 12px 14px; outline: none; caret-color: var(--accent); color: var(--ink);
}}
/* No rule may match the line divs: Chrome copies the properties of matched rules into style="" on every copied line.
   Pasted rich text shows in the editor's font and style: !important beats the style attribute a paste brings (a font,
   white-space: pre: the line would show one way and read another), and `all` leaves unicode-bidi: a <pre> or a div
   isolates (UA style), which makes its text a shaping run of its own, unread (ENGINE_NOTES 75). Blocks stay blocks, each
   a row with its own sentinel: a div nested in a line (lines pasted in the wrapper VS Code copies them in, and Chrome's
   editing in an empty line) shows as the line it is and reads as one. Whitespace collapses as in typed lines: a newline
   kept in pasted text (a <pre> code block) would start a row with no sentinel, so a code block shows and reads as one
   line (.merged says so). Embedded content shows nothing. */
.ed :not(div, br) {{ all: unset !important; display: inline !important; unicode-bidi: normal !important; }}
.ed div div, .ed > :is(div[style], div[align]) {{ all: unset !important; display: block !important; unicode-bidi: normal !important; }}
.ed :is({BLOCKS}) {{ display: block !important; }}
.ed :is(img, svg, video, audio, iframe, object, embed, canvas, input, select, textarea, button, hr, math) {{ display: none !important; }}
{rows_ff(L) if FF else ROWS_CSS}.rbout {{ anchor-name: --rbout; height: 0; visibility: hidden; }}
/* the latch cells (ccpage5.cell_html): a group (.rbg) per group of columns, in it a cell a row, for its sentinel's width.
   A cell becomes 1px + 4 times that wide (ccpage5 CX) in the pass that reads its group: absolutely positioned (nothing between it and #app is, and
   #app holds the editor: only so are the sentinels acceptable anchors). (The 1px is an offset the registers' keyframes take off again.) Only the group being read has boxes until
   the sweep is done, and a row that isn't there has none at all (its cells' registers are inactive: the compile chain reads
   spaces). Out of its pass a cell holds the last width it had at a ResizeObserver step (contain-intrinsic-size: auto). With
   the pump that is every pass (survey finding 2), if the cells lie deeper than the pump's deepest level (under PUMPD + 2
   wrappers), but a frame's first two passes have no step between them: START. The harnesses read the cells' widths
   (tools/page.js latchRows).
   Restyles: the group being read changes every pass and isn't inherited: a group takes it by explicit inheritance, and only
   the one shown and the one hidden change. What the cells need (--rbrdy, --rbhi) changes once a sweep and is inherited. */
.rows {{ visibility: hidden; width: 0; height: 0; overflow: hidden; animation: rbksr auto linear both, rbkhi auto linear both; animation-timeline: --rbsrT, --rbhiT;
  {st['rows']} }}
{'' if FF else cells_css()}""")
    g.append(lbl.group('Cells: row k reads the sentinel of row k'))
    if FF: g += cells_ff(L, P)
    for k in range(0 if FF else L):
        g.append(f'.rbcl > i:nth-child({k + 1}) > .c {{ width: if(style(--rbrdy: 1): auto; else: calc({C.CX} * anchor-size(--rbs{k} width, 0px) + 1px)); }}')
    # (:has() on the editors' section with child combinators: on #app it searched ~10,000 elements, per rule and editor,
    # and the picker's eleven editors made a compile ~1.7 s slower. The editor that shows is the one after the checked
    # radio button, so one set of rules serves every editor: per editor they cost ~10% of a compile with twelve samples)
    if not FF:
        # Text the scan can't read (CJK, an emoji, another script's letter, and what follows it: mkfont2.py): in the last group's
        # pass nothing of the scan font's has a width, so a row whose sentinel isn't at the editor's right edge (rows are right-aligned
        # then) has a glyph from another font. The cell is 1px + (L - the first such row) wide; its register shows the message.
        # It goes when the cells do: once the editor has focus again.
        far = f'calc(anchor(--rbed right, 0px) - {PADX}px)'
        first = ', '.join(f'{L - k} * clamp(0px, 64 * ({far} - anchor(--rbs{k} right, {far})), 1px)' for k in range(L))
        g.append(lbl.group('Text the scan can\'t read', 'the first row with a glyph from another font, and the message that names it'))
        g.append(f'@keyframes rbkcut {{ from {{ --rbcut: {C.HC - 1:.10g}; }} to {{ --rbcut: -2; }} }} .rows .rbcut > .c1 {{ width: 1px; }}\n'     # (in px)
                 '.rows .rbcut { display: flex; overflow: if(style(--rbrdy: 1): hidden; else: visible); }\n'
                 f'.rows .rbcut > .c {{ width: auto; left: if(style(--rbrdy: 1): auto; else: calc(-1px - max({first}))); right: if(style(--rbrdy: 1): auto; else: 100%); }}\n'
                 '.cut { position: absolute; pointer-events: none; left: anchor(--rbscanpos left); top: calc(anchor(--rbscanpos top) - 4px); white-space: nowrap;'
                 ' font: .8rem/24px system-ui, sans-serif; color: #b00; }\n'
                 f'.cut {{ animation: rbkcut auto linear both; animation-timeline: --rbcutT; counter-set: rbcut calc({L + 1} - var(--rbcut)) }}\n'
                 '/* (its text, not the box, comes and goes: a display: none element runs no animation, and the register is one) */\n'
                 '.cut::before { content: if(style(--rbcut: 0): none; else: "Line " counter(rbcut) ": emoji and letters like \\3C0  or \\6F22  aren\'t read, nor what follows them."); }')
    ed = '> .fwrap > .frame > .pkr:checked + .ed'
    g.append(f'#app > .pane:has({ed} > {"br" if FF else "div"}:nth-of-type({L})) .limit {{ display: block; }}')
    if not FF: g.append(f'#app > .pane:has({ed} pre) .merged {{ display: block; }}')
    # a row with no sentinel above one with a sentinel: row k absent while row k + 1 is there (a sentinel is 16px tall,
    # an absent row's anchor-size is 0). .unread is that tall, times 1.5, so it shows only then.
    gaps = ', '.join(f'anchor-size(--rbs{k + 1} height, 0px) - anchor-size(--rbs{k} height, 0px)' for k in range(L - 1))
    if FF: g.append('.unread { display: none; }')      # (every row is read: rows_ff)
    else: g.append(f'.scanpos {{ anchor-name: --rbscanpos; }}\n'
             f'.unread {{ position: absolute; left: anchor(--rbscanpos left); top: calc(anchor(--rbscanpos top) - 4px); overflow: hidden; '
             f'white-space: nowrap; font: .8rem/24px system-ui, sans-serif; color: #b00; height: calc(1.5 * max(0px, {gaps})); }}\n'
             '#run:checked ~ #app .unread { display: none; }')
    g.append(lbl.group('Scan: the editor while it is read', 'the scan font at the group\'s SCAN'))
    # (the editor that shows computes the group from the register, as .rows does. A rule per group on the editors,
    # @container style(), restyled all of them every pass; explicit inheritance from #app restyled every box on the way
    # and their children: the thirteen editors and radio buttons in .frame, ~1 ms a pass. geometricPrecision: subpixel
    # advances, which Chrome rounds where the desktop asks for full hinting)
    if FF:     # (a style query asks the parent, so .frame computes the group and hands it to the editor that shows)
        g.append('.frame { animation: rbksr auto linear both; animation-timeline: --rbsrT; ' + st['ed'] + ' } .frame > .pkr:checked + .ed { --rbscan: inherit; font-variation-settings: "SCAN" var(--rbscan); }\n'
                 '@container style(--rbfam: 1) { .frame > .pkr:checked + .ed { font-family: "AsciiScan", "AsciiBlank", monospace; width: 100%; text-rendering: geometricPrecision; } }')
    else: g.append('.frame > .pkr:checked + .ed { animation: rbksr auto linear both; animation-timeline: --rbsrT; ' + st['ed'] + '\n'
             '  font-variation-settings: "SCAN" var(--rbscan); font-family: if(style(--rbscan: 0): "AsciiProbe", monospace; else: "AsciiScan", monospace);'
             f' font-size: if(style(--rbscan: 0): 16px; else: {C.SCANPX}.0003px);\n'      # (.0003: a zoom of 0.9 is a float a little under it, and Chrome cuts the size to 1/100 px)
             '  width: if(style(--rbscan: 0): max-content; else: 100%); text-align: if(style(--rbscan: 0): start; else: right);'
             ' text-rendering: if(style(--rbscan: 0): auto; else: geometricPrecision); }')
    # (used from the start, so the scan's font is loaded before the first sweep)
    g.append('.scanpos::before { content: "x' + ('\\6F22' if FF else '') + '"; font: 16px "AsciiScan"' + (', "AsciiBlank"' if FF else '') + '; visibility: hidden; }')
    g.append(lbl.group('Character cells: the registers the compiler reads'))
    g.append(C.cell_css())
    return '\n'.join(g)

def rhi_html(L):
    """the highest named row + 1 (0 with none) as a register, --rbhiT: a box as wide as max((k + 1) x [row k has a sentinel])"""
    if FF: return ''     # (every row's cells show, and an absent row reads as spaces)
    w = ', '.join(f'calc({k + 1} * min(1px, anchor-size(--rbs{k} height, 0px)))' for k in range(L))
    return (f'<div class="rhiw" style="position: absolute; left: 0; top: 0; height: 1px; visibility: hidden; container-type: inline-size; width: max({w})">'
            '<div class="rbreg" style="--rbin: round(100cqi / 1px)"><div class="rbsp"></div><div class="rbsub" style="view-timeline-name: --rbhiT"></div><div class="rbpad"></div></div></div>')

PF_CSS = ('/* the sample that shows and whether the editors have focus, for the pf register (rpf_html): the checked radio button, '
          'a 1px box, is as tall as its sample\'s number + 1 and names itself --rbfoc while .frame has focus */\n'
          '.frame > .pkr:checked { anchor-name: --rbpk; height: calc(round((sibling-index() + 1) / 2) * 1px); }\n'
          '.frame:focus-within > .pkr:checked { anchor-name: --rbpk, --rbfoc; }\n')

def pf_ff(EDS):
    """FF: --rbpf straight from selectors on #app. (Firefox doesn't lay an element out again when the anchors it reads change, and nothing
    else would change rpf_html's box)"""
    fr = '> .pane > .fwrap > .frame'
    return ('#app { --rbpf: calc(var(--rbpn) + 16 * var(--rbfc)); --rbpn: 1; --rbfc: 0; }\n' + f'#app:has({fr}:focus-within) {{ --rbfc: 1; }}\n' +
            ''.join(f'#app:has({fr} > #pk{e}:checked) {{ --rbpn: {e + 1}; }}\n' for e in range(1, EDS)))

FLAG = 1 << 18           # px: what a row's width has over its value (mkfont2.py FLAG)
def rows_ff(L):
    """FF: the editor is contenteditable=plaintext-only: whatever is typed, pasted or cut, it holds text and <br>s, a row up to each <br>. (Editable
    as HTML, Firefox keeps the lines of a plain paste in one block with <br>s between, which take no sentinel: a <br> has no ::before.)
    So a row is read from where it ends: --rbe<k> is row k's <br>, or after the last row the editor's ::after, which takes no room."""
    return ('/* Firefox: row k ends at --rbe<k>, its <br>, or the ::after behind the text: how wide the row is in the scan font is what is read */\n'
            '.ed::after { content: ""; position: absolute; anchor-name: --rbe0; }\n'
            + '\n'.join(f'.ed > br:nth-of-type({k + 1}) {{ anchor-name: --rbe{k}; }}' for k in range(L)) + '\n'
            + '\n'.join(f'.ed:has(> br:nth-of-type({k}))::after {{ anchor-name: {f"--rbe{k}" if k < L else "none"}; }}' for k in range(1, L + 1)) + '\n')

def cells_ff(L, P):
    """FF: a cell is a leaf as RAM's are (memtree.py): shown and as wide as its row's value + 1px in its group's frame, content-visibility: hidden at
    its remembered width in every other. It spans from the row's start (the editor's padding and FLAG on) to its end. An absent or empty
    row's is 1px (spaces); one of two FLAGs (a row shaped in two runs) as wide as three tildes: a syntax error."""
    return ['@property --rbon { syntax: "<integer>"; inherits: true; initial-value: 0; }',
            '.rows .rbg { display: block; --rbon: 0; } .rows .rbcl { display: block; }',
            '.rows .cr > .c { content-visibility: hidden; contain-intrinsic-inline-size: auto 1px; overflow: hidden; width: auto; top: 0; }',
            *(f'@container style(--rbscan: {g + 1}) {{ .rows .rbg:nth-child({g + 1}) {{ --rbon: 1; }} }}' for g in range(groups(P))),
            '@container style(--rbon: 1) { .rows .cr > .c { content-visibility: visible; position: absolute; min-width: 1px; '
            f'max-width: {(C.PB ** C.PK - 1) * C.PU + 1}px; left: calc(anchor(--rbed left, 0px) + {PADX + FLAG - 1}px); }} '
            + ' '.join(f'.rows .rbcl > i:nth-child({k + 1}) > .c {{ right: anchor(--rbe{k} left, 100%); }}' for k in range(L)) + ' }']

def rpf_html():
    """the sample that shows (1 ..) + 16 if the editors have focus, as a register (--rbpfT): a box that wide. (After the
    editors: the radio buttons are absolutely positioned in #app, as this box is, and such an anchor counts only before
    the box that reads it, in tree order.)"""
    if FF: return ''
    return ('<div class="rpfw" style="position: absolute; left: 0; top: 0; height: 1px; visibility: hidden; container-type: inline-size; '
            'width: calc(anchor-size(--rbpk height, 0px) + 16 * anchor-size(--rbfoc width, 0px))">'
            '<div class="rbreg" style="--rbin: round(100cqi / 1px)"><div class="rbsp"></div><div class="rbsub" style="view-timeline-name: --rbpfT"></div><div class="rbpad"></div></div></div>')

def ff_clock():
    """FF: the count advances once a frame, not once a pass. Firefox runs a frame's style and layout again once if a timeline moved in the
    first, keeps a cell's size at the frame's end, and lays a cell that reads an anchor's place out again when that moves: counted in
    passes, a sweep that began on the wrong one of a frame's two left every cell with the next group's width (2026-12-22). A clock (--rbt,
    4 ms a step, while a sweep runs) and the value of it that was last laid out (--rbtp) tell a new frame: only then the count goes on.
    (Measured with a ResizeObserver: one group a frame, however the sweep starts. Advancing in the other pass is wrong every time.)"""
    sr, n, t, tp, act = R_('rbsr'), R_('rbn-sr'), R_('rbt'), R_('rbtp'), R_('rbact'); fresh = I.mn(1, abs_(t - tp))
    return ('@keyframes rbktp { from { --rbtp: 4096; } to { --rbtp: -1; } } @keyframes rbclk { from { --rbt: 0; } to { --rbt: 4000; } }\n'
            '.rbck { timeline-scope: --rbtpT; --rbact: inherit; --rbsr: inherit; --rbn-sr: inherit; animation: rbktp auto linear both; animation-timeline: --rbtpT; }\n'
            '@container style(--rbact: 1) { .rbck { animation: rbktp auto linear both, rbclk 16s linear infinite; animation-timeline: --rbtpT, auto; } }\n'
            '.rbck > .rbreg { --rbact: inherit; --rbsr: inherit; ' + D('rbin', act * (fresh * n + (1 - fresh) * sr) + (1 - act) * n) + ' } .rbck > .rbreg + .rbreg { --rbin: var(--rbt); }\n')

def regs_html():
    """the scan registers (inside #app). --rbrdT is read outside #app (by the compiler's wrapper), so it is scoped on body."""
    def reg(n, st=None):
        st = f'--rbn-{n}: inherit; --rbin: var(--rbn-{n})' if st is None else st
        return f'<div class="rbreg" style="{st}"><div class="rbsp"></div><div class="rbsub" style="view-timeline-name: --rb{n}T"></div><div class="rbpad"></div></div>'
    if FF: return f'<div class="rbck">{reg("sr", "--rbn-sr: inherit")}{reg("tp", "")}</div>' + ''.join(reg(n) for n in REGS[1:])
    return ''.join(reg(n) for n in REGS)

def editor_html(text):
    """the first line straight in the editor (line 0, after #ed::before), every other line in its own div. (Enter in
    line 0, with lines below, makes Chrome nest all of them in one new div; nested lines read as they show.)"""
    first, *rest = [nbsp(html.escape(s)) if s else '<br/>' for s in text.rstrip('\n').split('\n')]
    # (rows_ff. Plain spaces, which white-space-collapse keeps: a row of at most 32 characters with U+00A0 and no U+0020 is shaped in pieces, cut
    # at each U+00A0, so an indented `}` read as two runs: bugs/firefox-word-cache-nbsp.html)
    if FF: return '<br/>'.join(html.escape(s) for s in text.rstrip('\n').split('\n'))
    return first + ''.join(f'<div>{s}</div>' for s in rest)

def nbsp(s):
    """the spaces of a line as Chrome's editor writes them under white-space: nowrap: a run at either end of the line,
    and all but the last space of a run inside it, become U+00A0, so none collapses"""
    return re.sub(' +', lambda m: '\u00a0' * len(m.group()) if m.start() == 0 or m.end() == len(s) else '\u00a0' * (len(m.group()) - 1) + ' ', s)

def probes_html(L, P):
    """the latch cells, under PUMPD + 2 wrappers, so every cell is deeper than the pump's deepest level: a remembered
    size records every pass only there"""
    col = lambda m: '<b class="rbcl">' + ''.join(C.cell_html(k, m) for k in range(L)) + '</b>'
    rows = ''.join(f'<b class="rbg">{col(g)}</b>' for g in range(C.packs(P)))
    if not FF: rows += '<b class="rbg"><i class="cr rbcut"><b class="c"></b><b class="c1" style="view-timeline-name: --rbcutT"></b></i></b>'
    return '<div class="rbdc">' * (PUMPD + 2) + f'<div class="rows">{rows}</div>' + '</div>' * (PUMPD + 2)

def pump_html():
    """the pass pump (inside #app): PUMPD nested levels, each one deeper"""
    return ''.join(f'<div class="rbpump" style="--rbpk: {d}">' for d in range(PUMPD)) + ('' if FF else '<b>x</b>') + '</div>' * PUMPD + '<i class="rbwake"></i>'
