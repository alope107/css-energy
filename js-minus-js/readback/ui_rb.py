"""ui_rb.py — the editor and its scan readback (from the CSS Text Readback page), adapted for the compiler page.

Changes from the original:
  - every custom property / anchor / container name is namespaced (rb*), so nothing meets the font CPU's names
    (--R, --t, --k, --v, --hit); the visible read-back pane is hidden (its rows of latch cells still lay out).
  - each latch cell is a view-timeline register the compiler reads (ccpage5.cell_html).
  - the scan is clocked by layout passes, not frames: a view-timeline register counts passes since the sweep began
    (--rbsr), and a nest of PUMPD remembered-size elements whose widths follow it (the pump, ../../survey/PRIMITIVES.md
    finding 1) makes Chrome run PUMPD + 2 style+layout passes a frame while it counts. A pass reads six columns of every row:
    the scan font (mkfont2.py) makes three characters the width of the row's leading sentinel and the next three the width of
    its text, which a right-aligned row shows as the sentinel's distance from the editor's right edge. So the 64 columns take
    11 passes, inside one frame, and none of those passes paints. The latch cells are remembered-size leaves (finding 2):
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
  - the REPL's page (repl): no Run. The scan runs again from its start whenever the editor's row count (rows with a sentinel:
    --rbcnt, a register) differs from the one the sweep started with (nl, taken while the sweep counter is 0), and the
    sweep's start also takes the lines the compiler may skip, plus one (dn: the line count the last finished run read, the
    display's --rn, or 0 if the editor now has fewer or a run was going on, --rbz; machine/replui.py). dn is 0 from the moment
    the sweep stops until the next starts: the frame --ccgo drops in still had the last sweep's value, and a clear for it
    (dn 1: from line 0) blanked the console of a run that kept it. Its last row, the prompt, isn't read.
XHTML-safe output.
"""
import base64, html, subprocess, os, re
import sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'compiler'))
import ccpage5 as C
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'shared', 'py'))
import csslabel as lbl     # section and group comments in the output (../../shared/README.md#labels-in-generated-css)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'machine'))
import alu                 # registered integers as cssgraph values (alu.reg) and their CSS (alu.css)
from cssgraph import ints as I
from cssgraph.expr import abs_, clamp

# The scan's state machine as cssgraph values (the layout lengths around it stay text): each a registered <integer>,
# printed as one term (alu.css).
R_ = alu.reg
def D(name, e): return f'--{name}: {alu.css(e)};'

def scan_state(P, repl=False):
    """#app's declarations: the group of columns read (--rbscan, from 1; 0: none), the sweep done (--rbdet), the registers'
    next values; and the rows' and the editor's (the same group from the register, without --rbrun, which isn't there).
    The editor's page reads ahead: with Run off, the sweep also runs while the editor is blurred, once it has been
    focused (fe: before that the first Run reads, so no sweep runs before the font has loaded), and it starts again after
    a focus or a pick of another sample (pf, the sample that shows + 16 x focused, against pl, the sample the sweep read).
    So the mousedown on Run, which blurs the editor, reads the text, and Run finds it read: --rbdet the pass after Run.
    (Text changes only in a focused editor or by the picker: the editor is read-only and the picker off while Run is on.)"""
    run, sr = R_('rbrun'), R_('rbsr'); NG = groups(P)
    if repl: act = run; ahead = {}
    else:
        pf, pl, fe = R_('rbpf'), R_('rbpl'), R_('rbfe')
        foc = clamp(0, pf - 15, 1); pk = pf - 16 * foc
        act = I.mx(run, (1 - I.mx(foc, I.mn(1, abs_(pl - pk)))) * fe)     # (with Run off: reset while focused or picked anew)
        ahead = dict(pl=D('rbn-pl', pk + act * I.mn(1, sr) * (pl - pk)), fe=D('rbn-fe', I.mx(fe, foc)))
    ready = clamp(0, sr - (START + NG), 1)               # every group has been read: the cells get their boxes back
    done = clamp(0, sr - (START + NG + 2), 1)            # and have had them for two passes: the count stops
    grp = (1 - ready) * I.mx(0, sr - START)
    return dict(ready=D('rbready', act * ready), ed=D('rbscan', grp), rows=D('rbscan', grp) + ' ' + D('rbrdy', ready),
                sr=D('rbn-sr', act * I.mn(sr + 1 - done, 4000)), rd=D('rbn-rd', run * done), det=D('rbdet', run * done), **ahead)
def repl_state():
    """the REPL page's #app: the scan runs while the row count is the sweep's (nl); dn, the lines the compiler may skip + 1"""
    sr, nl, cnt, dn, rn = R_('rbsr'), R_('rbnl'), R_('rbcnt'), R_('rbdn'), R_('rn')
    run = R_('rbrun'); idle = 1 - I.mn(1, sr)
    return ' '.join([D('rbrun', 1 - I.mn(1, abs_(cnt - nl))),
                     D('rbn-nl', nl + idle * (cnt - nl)),
                     D('rbn-dn', run * (dn + idle * (1 + I.mx(0, rn) * (1 - clamp(0, rn - cnt + 1, 1)) * (1 - R_('rbz')) - dn)))])

HERE = os.path.dirname(os.path.abspath(__file__))

def fonts_b64(P):
    """the editor's font and the scan's, cached under their inputs: mkfont2.py and fontTools' and uharfbuzz's versions (a new
    version encodes them differently; uharfbuzz packs the GSUB)"""
    bd = os.path.join(os.path.dirname(HERE), 'build'); os.makedirs(bd, exist_ok=True)
    import hashlib, fontTools, uharfbuzz
    key = hashlib.sha256(open(os.path.join(HERE, 'mkfont2.py'), 'rb').read() + fontTools.version.encode()
                         + uharfbuzz.__version__.encode()).hexdigest()[:12]
    out = [os.path.join(bd, f'{n}{P}-{key}.woff2') for n in ('probe', 'scan')]
    if not all(map(os.path.exists, out)):
        subprocess.run([sys.executable, os.path.join(HERE, 'mkfont2.py'), str(P), *out], check=True, capture_output=True, cwd=bd)
    return [base64.b64encode(open(o, 'rb').read()).decode() for o in out]


PUMPD = int(os.environ.get('PUMPD', '40'))   # the pump's depth: PUMPD + 2 passes a frame while the scan runs. A sweep takes 16, and
                                             # must end in the frame it began in (START)
START = 2                                    # passes before the first group is read: a cell records its width only at a
                                             # ResizeObserver step, and a frame's first two passes have none between them
BREGS = ['sr', 'rd']                         # passes since the sweep began, the sweep done
REGS = BREGS + ['pl', 'fe']                  # the editor's page: the sample the sweep read, the editor was focused
def groups(P): return C.packs(P) // 2        # the scan font's groups of 2 PK columns: one a pass
RREGS = BREGS + ['nl', 'dn']    # (the REPL's page)
BLOCKS = ('p, pre, li, h1, h2, h3, h4, h5, h6, blockquote, dt, dd, tr, ul, ol, dl, table, thead, tbody, tfoot, caption, '
          'section, article, header, footer, aside, nav, main, figure, figcaption, address, details, summary, fieldset, '
          'legend, center, form')     # pasted block elements: each shows as a row of its own

def css(L, P, EDS=1, repl=False):
    REGS_ = RREGS if repl else REGS
    st = scan_state(P, repl)
    WIDE = 2 * (C.HC + 64)     # the editor's width while it's read: the two widths of a row side by side
    FVIS, FSCAN = fonts_b64(P)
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
                          for n in REGS_) + '\n' + '\n'.join(f'@property --{n} {{ syntax: "<integer>"; inherits: {"true" if n in ("rbin", "rbhi", "rbrdy") else "false"}; initial-value: 0; }}'
                                                           for n in ('rbrun', 'rbready', 'rbin', 'rbdet', 'rbhi', 'rbrdy', 'rbp', 'rbscan', 'rbgj') + (('rbcnt',) if repl else ('rbpf',)))
    regkeys = '\n'.join(f'@keyframes rbk{n} {{ from {{ --rb{n}: 4096; }} to {{ --rb{n}: -1; }} }}' for n in REGS_ + (['cnt'] if repl else ['pf']) + ['hi'])
    rtl = ['--rbsrT'] + (['--rbnlT', '--rbdnT', '--rbcntT', '--rnT', '--rbzT', '--mkET'] if repl else ['--rbplT', '--rbfeT', '--rbpfT'])
    rkf = ['rbksr'] + (['rbknl', 'rbkdn', 'rbkcnt', 'krn', 'krbz', 'kmkE'] if repl else ['rbkpl', 'rbkfe', 'rbkpf'])
    g = [lbl.group('Probe font, scan clock and latches', 'the readback font, the scan\'s driver state, the pass pump and the latch cells')]
    g.append(f"""
@font-face {{ font-family: "AsciiProbe"; src: url(data:font/woff2;base64,{FVIS}) format("woff2"); font-display: block; }}
@font-face {{ font-family: "AsciiScan"; src: url(data:font/woff2;base64,{FSCAN}) format("woff2"); font-display: block; }}
{regprops}
{regkeys}
{rowkeys}
/* scan driver, clocked by layout passes: --rbsr counts the passes since the sweep began (a register: its next value,
   --rbn-sr, is laid out and read back by the next pass), and the pump below makes {PUMPD} + 2 passes a frame while it
   changes. Pass {START} + g reads group g (columns 6g - 5 .. 6g, 1-based). It runs after Run, or before it while the editor
   is blurred (scan_state): one sweep of {groups(P)} groups; with Run on it then raises --rbrd, which lets the compiler see the
   text. The latches keep their values. */
#app {{
  timeline-scope: --rbsrT, --rbhiT{', --rbnlT, --rbcntT' if repl else ', --rbplT, --rbfeT, --rbpfT'};   /* (--rbrdT, --rbdnT: on body, read outside #app) */
  animation: {', '.join(f'{k} auto linear both' for k in rkf)};
  animation-timeline: {', '.join(rtl)};
  --rbrun: 0;
  {st['ready']}
  /* once the sweep is done (--rbdet), and while editing, the count stops: no layout or timeline work per frame, and the
     pump stops (a further pumped pass would lay out the compile chain). Done: every cell has had its box back for two passes */
  {st['sr']} {st['rd']} {st.get('pl', '')} {st.get('fe', '')}
  {st['det']}
}}
#run:checked ~ #app {{ --rbrun: 1; }}
{repl_run() if repl else PF_CSS}#run:checked ~ #app .ed {{ -webkit-user-modify: read-only; opacity: .75; }}
.rbreg {{ position: absolute; left: 0; top: 0; width: 1px; height: 4096px; overflow: hidden; visibility: hidden; }}
.rbreg > div {{ display: block; width: 1px; }} .rbreg > .rbsp {{ height: calc(var(--rbin) * 1px); }} .rbreg > .rbsub {{ height: 1px; }} .rbreg > .rbpad {{ height: 4096px; }}
/* the pass pump (../../survey/PRIMITIVES.md finding 1): {PUMPD} nested elements with contain-intrinsic-size: auto whose
   widths follow --rbsr. Each pass that changes them is followed by a ResizeObserver step (the observer behind remembered
   sizes), and Blink lays out again after it, one level deeper each time: {PUMPD} + 2 passes a frame while --rbsr
   counts, the usual 1 or 2 while it doesn't. content-visibility: auto keeps each level's layout to itself (it is on
   screen: fixed at #app's corner, which is its containing block: #app has contain: strict). */
.rbpump {{ content-visibility: auto; contain-intrinsic-size: auto 10px; min-height: 10px; width: calc(100% - 1px); }}
#app > .rbpump {{ position: fixed; left: 0; top: 0; visibility: hidden; pointer-events: none; z-index: -1; --rbsr: inherit;
  width: calc({PUMPD + 10}px + mod(var(--rbsr), 100) * 1px); }}
/* a few layouts in the seconds after the page is up: Chrome captures the page's text (for Translate: ~330 ms here) at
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
  white-space: nowrap; width: max-content; min-width: 100%; box-sizing: border-box; min-height: {L * 24 + 24}px;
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
/* The sentinels lead their rows: line 0's the text typed straight into the editor, and every block that holds no block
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
.rbout {{ anchor-name: --rbout; height: 0; visibility: hidden; }}
/* the latch cells (ccpage5.cell_html): a group (.rbg) per group of columns, in it two columns of cells (.rbcl), one for the
   rows' sentinels' widths (the group's first three characters) and one for their texts' (the next three), a cell a row.
   A cell becomes 1px + that wide in the pass that reads its group: absolutely positioned (nothing between it and #app is, and
   #app holds the editor: only so are the sentinels acceptable anchors), as wide as the sentinel, or from the sentinel's right
   edge to the end of the editor's content (14px of padding), where a right-aligned row's text ends. (At least 1px: a
   remembered size of 0 isn't recorded, and the cell would keep an earlier text's.) Only the group being read has boxes until
   the sweep is done, and a row that isn't there has none at all (its cells' registers are inactive: the compile chain reads
   spaces). Out of its pass a cell holds the last width it had at a ResizeObserver step (contain-intrinsic-size: auto). With
   the pump that is every pass (survey finding 2), if the cells lie deeper than the pump's deepest level (under PUMPD + 2
   wrappers), but a frame's first two passes have no step between them: START. The harnesses read the cells' widths
   (tools/page.js latchRows).
   Restyles: the group being read changes every pass and isn't inherited: a group takes it by explicit inheritance, and only
   the one shown and the one hidden change. What the cells need (--rbrdy, --rbhi) changes once a sweep and is inherited. */
.rows {{ visibility: hidden; width: 0; height: 0; overflow: hidden; animation: rbksr auto linear both, rbkhi auto linear both; animation-timeline: --rbsrT, --rbhiT;
  {st['rows']} }}
.rows .rbg {{ --rbscan: inherit; --rbgj: calc(1 - min(1, abs(var(--rbscan) - sibling-index())));
  display: if(style(--rbrdy: 1): block; style(--rbgj: 1): block; else: none); }}
.rows .rbcl {{ display: block; }}
.rbcl > i {{ --rbp: clamp(0, var(--rbhi) - sibling-index() + {1 - repl}, 1);
  display: if(style(--rbp: 1): flex; else: none); overflow: if(style(--rbrdy: 1): hidden; else: visible); }}
.rows .cr > .c {{ contain-intrinsic-inline-size: auto 1px; overflow: hidden; left: 0; top: 0;
  position: if(style(--rbrdy: 1): static; else: absolute); content-visibility: if(style(--rbrdy: 1): hidden; else: visible); }}
.rows .rbcl + .rbcl .c {{ width: auto; right: calc(anchor(--rbed right, 0px) + 13px); }}
""")
    g.append(lbl.group('Cells: row k reads the sentinel of row k', '(the REPL\'s page: row k is read only if row k + 1 is there, so the last row, the prompt, isn\'t)'))
    for k in range(L):
        g.append(f'.rbcl > i:nth-child({k + 1}) > .c {{ width: if(style(--rbrdy: 1): auto; else: calc(anchor-size(--rbs{k} width, 0px) + 1px)); }}'
                 f' .rbcl + .rbcl > i:nth-child({k + 1}) > .c {{ left: anchor(--rbs{k} right, anchor(--rbed right, 0px)); }}')
    # (:has() on the editors' section with child combinators: on #app it searched ~10,000 elements, per rule and editor,
    # and the picker's eleven editors made a compile ~1.7 s slower. The editor that shows is the one after the checked
    # radio button, so one set of rules serves every editor: per editor they cost ~10% of a compile with twelve samples)
    ed = '> .fwrap > .frame > .pkr:checked + .ed'
    g.append(f'#app > .pane:has({ed} > div:nth-of-type({L})) .limit {{ display: block; }}')
    g.append(f'#app > .pane:has({ed} pre) .merged {{ display: block; }}')
    # a row with no sentinel above one with a sentinel: row k absent while row k + 1 is there (a sentinel is 16px tall,
    # an absent row's anchor-size is 0). .unread is that tall, times 1.5, so it shows only then.
    gaps = ', '.join(f'anchor-size(--rbs{k + 1} height, 0px) - anchor-size(--rbs{k} height, 0px)' for k in range(L - 1))
    g.append(f'.scanpos {{ anchor-name: --rbscanpos; }}\n'
             f'.unread {{ position: absolute; left: anchor(--rbscanpos left); top: calc(anchor(--rbscanpos top) - 4px); overflow: hidden; '
             f'white-space: nowrap; font: .8rem/24px system-ui, sans-serif; color: #b00; height: calc(1.5 * max(0px, {gaps})); }}\n'
             '#run:checked ~ #app .unread { display: none; }')
    g.append(lbl.group('Scan: the editor while it is read', 'the scan font at the group\'s SCAN, every row right-aligned in a box wide enough for its two widths'))
    # (the editor that shows computes the group from the register, as .rows does. A rule per group on the editors,
    # @container style(), restyled all of them every pass; explicit inheritance from #app restyled every box on the way
    # and their children: the thirteen editors and radio buttons in .frame, ~1 ms a pass. geometricPrecision: subpixel
    # advances, which Chrome rounds where the desktop asks for full hinting)
    g.append('.frame > .pkr:checked + .ed { animation: rbksr auto linear both; animation-timeline: --rbsrT; ' + st['ed'] + '\n'
             '  font-variation-settings: "SCAN" var(--rbscan); font-family: if(style(--rbscan: 0): "AsciiProbe", monospace; else: "AsciiScan", monospace);\n'
             f'  width: if(style(--rbscan: 0): max-content; else: {WIDE}px); text-align: if(style(--rbscan: 0): start; else: right);'
             ' text-rendering: if(style(--rbscan: 0): auto; else: geometricPrecision); }')
    # (used from the start, so the scan's font is loaded before the first sweep)
    g.append('.scanpos::before { content: "x"; font: 16px "AsciiScan"; visibility: hidden; }')
    g.append(lbl.group('Character cells: the registers the compiler reads'))
    g.append(C.cell_css())
    return '\n'.join(g)

def rhi_html(L):
    """the highest named row + 1 (0 with none) as a register, --rbhiT: a box as wide as max((k + 1) x [row k has a sentinel])"""
    w = ', '.join(f'calc({k + 1} * min(1px, anchor-size(--rbs{k} height, 0px)))' for k in range(L))
    return (f'<div class="rhiw" style="position: absolute; left: 0; top: 0; height: 1px; visibility: hidden; container-type: inline-size; width: max({w})">'
            '<div class="rbreg" style="--rbin: round(100cqi / 1px)"><div class="rbsp"></div><div class="rbsub" style="view-timeline-name: --rbhiT"></div><div class="rbpad"></div></div></div>')

PF_CSS = ('/* the sample that shows and whether the editors have focus, for the pf register (rpf_html): the checked radio button, '
          'a 1px box, is as tall as its sample\'s number + 1 and names itself --rbfoc while .frame has focus */\n'
          '.frame > .pkr:checked { anchor-name: --rbpk; height: calc(round((sibling-index() + 1) / 2) * 1px); }\n'
          '.frame:focus-within > .pkr:checked { anchor-name: --rbpk, --rbfoc; }\n')

def rpf_html():
    """the sample that shows (1 ..) + 16 if the editors have focus, as a register (--rbpfT): a box that wide. (After the
    editors: the radio buttons are absolutely positioned in #app, as this box is, and such an anchor counts only before
    the box that reads it, in tree order.)"""
    return ('<div class="rpfw" style="position: absolute; left: 0; top: 0; height: 1px; visibility: hidden; container-type: inline-size; '
            'width: calc(anchor-size(--rbpk height, 0px) + 16 * anchor-size(--rbfoc width, 0px))">'
            '<div class="rbreg" style="--rbin: round(100cqi / 1px)"><div class="rbsp"></div><div class="rbsub" style="view-timeline-name: --rbpfT"></div><div class="rbpad"></div></div></div>')

def repl_run():
    """the REPL's page: the scan runs while the editor's row count (--rbcnt) is the one the sweep started with (the nl register),
    and a sweep's start takes it and the lines the compiler may skip + 1 (dn: the last finished run's line count, --rn, unless
    the editor now has fewer lines or a run was going on; 0 while the sweep is stopped)"""
    return '#app { ' + repl_state() + ' }\n'

def rcnt_html(L):
    """the REPL's page: the editor's row count as a register (inside #app): a box as wide as the rows with a sentinel are many
    (each 16px tall, an absent one 0), whose register reads its width"""
    w = ' + '.join(f'min(1px, anchor-size(--rbs{k} height, 0px))' for k in range(L))
    return (f'<div class="rcntw" style="position: absolute; left: 0; top: 0; height: 1px; visibility: hidden; container-type: inline-size; width: calc({w})">'
            '<div class="rbreg" style="--rbin: round(100cqi / 1px)"><div class="rbsp"></div><div class="rbsub" style="view-timeline-name: --rbcntT"></div><div class="rbpad"></div></div></div>')

def regs_html(repl=False):
    """the scan registers (inside #app). --rbrdT is read outside #app (by the compiler's wrapper), so it is scoped on body
    (and the REPL's --rbdnT: by the compiler's, RAM's and the CPU's wrappers)."""
    return ''.join(f'<div class="rbreg" style="--rbn-{n}: inherit; --rbin: var(--rbn-{n})"><div class="rbsp"></div><div class="rbsub" style="view-timeline-name: --rb{n}T"></div><div class="rbpad"></div></div>'
                   for n in (RREGS if repl else REGS))

def editor_html(text):
    """the first line straight in the editor (line 0, after #ed::before), every other line in its own div. (Enter in
    line 0, with lines below, makes Chrome nest all of them in one new div; nested lines read as they show.)"""
    first, *rest = [nbsp(html.escape(s)) if s else '<br/>' for s in text.rstrip('\n').split('\n')]
    return first + ''.join(f'<div>{s}</div>' for s in rest)

def nbsp(s):
    """the spaces of a line as Chrome's editor writes them under white-space: nowrap: a run at either end of the line,
    and all but the last space of a run inside it, become U+00A0, so none collapses"""
    return re.sub(' +', lambda m: '\u00a0' * len(m.group()) if m.start() == 0 or m.end() == len(s) else '\u00a0' * (len(m.group()) - 1) + ' ', s)

def probes_html(L, P):
    """the latch cells, under PUMPD + 2 wrappers, so every cell is deeper than the pump's deepest level: a remembered
    size records every pass only there"""
    col = lambda m: '<b class="rbcl">' + ''.join(C.cell_html(k, m) for k in range(L)) + '</b>'
    rows = ''.join(f'<b class="rbg">{col(2 * g)}{col(2 * g + 1)}</b>' for g in range(groups(P)))
    return '<div class="rbdc">' * (PUMPD + 2) + f'<div class="rows">{rows}</div>' + '</div>' * (PUMPD + 2)

def pump_html():
    """the pass pump (inside #app): PUMPD nested levels, each one deeper"""
    return ''.join(f'<div class="rbpump" style="--rbpk: {d}">' for d in range(PUMPD)) + '<b>x</b>' + '</div>' * PUMPD + '<i class="rbwake"></i>'
