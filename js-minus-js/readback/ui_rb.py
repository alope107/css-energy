"""ui_rb.py — the editor and its scan readback (from the CSS Text Readback page), adapted for the compiler page.

Changes from the original:
  - every custom property / anchor / container name is namespaced (rb*), so nothing meets the font CPU's names
    (--R, --t, --k, --v, --hit); the visible read-back pane is hidden (its rows of latch cells still lay out).
  - each latch cell is the view-timeline register the compiler reads (ccpage5.cell_html).
  - the scan is clocked by layout passes, not frames (2026-12-16, from exp/pumpscan): a view-timeline register counts
    passes since the sweep began (--rbsr), and a nest of PUMPD remembered-size elements whose widths follow it (the pump,
    ../../survey/PRIMITIVES.md finding 1) makes Chrome run PUMPD + 2 style+layout passes a frame while it counts. A pass
    reads two columns, j by the rows' leading sentinels and j + H by their trailing ones (H: half the longest row), each
    for HOLD passes. The latch cells are remembered-size leaves (finding 2): shown, and as tall as their row's sentinel
    is wide, while their column is read; display: none, holding that height, otherwise. They sit deeper
    than the nest, which is what makes them record every pass. A frame-locked scan took a frame a column (~23 ms).
    The range is fixed at P columns: a range derived from the editor's width flickers, because the trailing sentinel
    glyph's width is the code being read.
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
from cssgraph.expr import abs_, clamp, round_

# The scan's state machine as cssgraph values (the layout lengths around it stay text): each a registered <integer>,
# printed as one term (alu.css).
R_ = alu.reg
def D(name, e): return f'--{name}: {alu.css(e)};'
def ceil_div(x, k): return round_(I.lift(x) / k, mode='up')
def col(sr, P):
    """the column read in pass sr (1-based; 0 before START): column k in passes START + HOLD(k - 1) + 1 .. START + HOLD k"""
    return I.mn(P, ceil_div(I.mx(0, sr - START), HOLD))
def scan_state(P, repl=False):
    """#app's declarations: the column read (--rbscan), the sweep done (--rbdet), the registers' next values; and the
    rows' and the editor's (the same column from the registers, without --rbrun, which isn't there).
    The editor's page reads ahead: with Run off, the sweep also runs while the editor is blurred, once it has been
    focused (fe: before that the first Run reads, so no sweep runs before the font has loaded), and it starts again after
    a focus or a pick of another sample (pf, the sample that shows + 16 x focused, against pl, the sample the sweep read).
    So the mousedown on Run, which blurs the editor, reads the text, and Run finds it read: --rbdet the pass after Run.
    (Text changes only in a focused editor or by the picker: the editor is read-only and the picker off while Run is on.)"""
    run, sr, en, sm, snt, rk = (R_(n) for n in ('rbrun', 'rbsr', 'rben', 'rbsum', 'rbsnt', 'rbrk'))
    # H, latched while the count is 0 (at rest: SCAN 0) and held for the sweep. The measured one (--rbhs) moves while
    # reading: a leading sentinel's cancelling kern doesn't reach a glyph in another inline box (a pasted <span>), so
    # such a row's text shifts by the code read. At most SPLIT, the font's SPLT range (a row past P columns)
    hm = I.mn(SPLIT, R_('rbhs')); hs = R_('rbhl')
    ready = I.mn(1, en); t = sr - START; last = col(sr - 1, P)     # the column the registers' sums are of (read last pass)
    if repl: act = run; ahead = {}
    else:
        pf, pl, fe = R_('rbpf'), R_('rbpl'), R_('rbfe')
        foc = clamp(0, pf - 15, 1); pk = pf - 16 * foc
        act = I.mx(run, (1 - I.mx(foc, I.mn(1, abs_(pl - pk)))) * fe)     # (with Run off: reset while focused or picked anew)
        ahead = dict(pl=D('rbn-pl', pk + act * I.mn(1, sr) * (pl - pk)), fe=D('rbn-fe', I.mx(fe, foc)))
    done = ready * clamp(0, rk - 1, 1)     # every cell has had a box for two passes since E
    return dict(
        ready=D('rbready', ready),
        scan=D('rbscan', act * (1 - R_('rbready')) * col(sr, P)) + ' ' + D('rbsplit', act * (1 - R_('rbready')) * hs),
        ed=D('rbscan', (1 - ready) * col(sr, P)) + ' ' + D('rbsplit', (1 - ready) * hs),
        rows=D('rbscan', (1 - ready) * col(sr, P)) + ' ' + D('rbsplit', (1 - ready) * hs) + ' ' + D('rbrdy', ready),
        # E: the first column every row has ended by (its sum 0); or, once column H + 1 is read, 2H + 1 if the rows
        # without a trailing sentinel (read only by the leading one) have ended by then (the rest are at most 2H long:
        # their columns H .. 2H - 1 were read by the trailing sentinels); P + 1 after the last column
        en=D('rbn-en', act * (en + (1 - ready) * clamp(0, t - 2 * HOLD, 1)
                              * I.mx((1 - I.mn(1, sm)) * last, clamp(0, t - (HOLD * P + 1), 1) * (P + 1),
                                     I.eq(last, hs + 1) * (1 - I.mn(1, snt)) * I.mn(P + 1, 2 * hs + 1)))),
        sr=D('rbn-sr', act * I.mn(sr + 1 - done, 4000)),
        rd=D('rbn-rd', run * done),
        rk=D('rbn-rk', act * ready * I.mn(rk + 1, 8)),
        hl=D('rbn-hl', hm + I.mn(1, sr) * (hs - hm)),
        # the sweep is done two passes after --rbready (every cell has had a box for two passes); the compiler sees it with Run on
        det=D('rbdet', run * done), **ahead)
def repl_state():
    """the REPL page's #app: the scan runs while the row count is the sweep's (nl); dn, the lines the compiler may skip + 1"""
    sr, nl, cnt, dn, rn = R_('rbsr'), R_('rbnl'), R_('rbcnt'), R_('rbdn'), R_('rn')
    run = R_('rbrun'); idle = 1 - I.mn(1, sr)
    return ' '.join([D('rbrun', 1 - I.mn(1, abs_(cnt - nl))),
                     D('rbn-nl', nl + idle * (cnt - nl)),
                     D('rbn-dn', run * (dn + idle * (1 + I.mx(0, rn) * (1 - clamp(0, rn - cnt + 1, 1)) * (1 - R_('rbz')) - dn)))])

HERE = os.path.dirname(os.path.abspath(__file__))

def font_b64(P):
    bd = os.path.join(os.path.dirname(HERE), 'build'); os.makedirs(bd, exist_ok=True)
    # the readback font, cached under its inputs: mkfont2.py and fontTools' version (a new version encodes it differently)
    import hashlib, fontTools
    key = hashlib.sha256(open(os.path.join(HERE, 'mkfont2.py'), 'rb').read() + fontTools.version.encode()).hexdigest()[:12]
    out = os.path.join(bd, f'probe{P}-{key}.woff2')
    if not os.path.exists(out):
        subprocess.run([sys.executable, os.path.join(HERE, 'mkfont2.py'), str(P), out], check=True, capture_output=True, cwd=bd)
    return base64.b64encode(open(out, 'rb').read()).decode()


PUMPD = int(os.environ.get('PUMPD', '72'))   # the pump's depth: PUMPD + 2 passes a frame while the scan runs
START = int(os.environ.get('START', '2'))    # passes after Run before column 1 is read
HOLD = int(os.environ.get('HOLD', '1'))      # passes a column is read for: a cell records its height only at a ResizeObserver
                                             # step, and a frame's first two passes have none between them (exp/pumpscan)
BREGS = ['sr', 'rd', 'en', 'rk', 'hl']       # passes since the sweep began, the sweep done, its end column E, passes since E, H
SPLIT = 32                                   # the font's SPLT axis: H = 0 .. 32 (mkfont2.py)
REGS = BREGS + ['pl', 'fe']                  # the editor's page: the sample the sweep read, the editor was focused
RREGS = BREGS + ['nl', 'dn']    # (the REPL's page)
BLOCKS = ('p, pre, li, h1, h2, h3, h4, h5, h6, blockquote, dt, dd, tr, ul, ol, dl, table, thead, tbody, tfoot, caption, '
          'section, article, header, footer, aside, nav, main, figure, figcaption, address, details, summary, fieldset, '
          'legend, center, form')     # pasted block elements: each shows as a row of its own

def css(L, P, GS, EDS=1, repl=False):
    REGS_ = RREGS if repl else REGS
    def local(x):
        """column x (1-based, 0: none) as an index in the group (sibling-index()) of GS columns: 1 .. GS, 0 outside it"""
        o = f'{GS} * (sibling-index() - 1)'
        return f'calc(({x} - {o}) * clamp(0, {x} - {o}, 1) * clamp(0, {GS + 1} - {x} + {o}, 1))'
    st = scan_state(P, repl)
    # The rows' names (--rbs<k>, rows 0 .. L-1), from the sentinels' view progress in the editor's frame. Rows are 24px
    # from the editor's 12px top padding, and a sentinel's box (16px: the probe font's content area) starts at its row's
    # top, 12 + 24r (measured), so a name changes halfway between two rows' boxes. RX cuts the scrollport to the rows
    # read: the progress of a box of height SH at top t is (RX - t) / (RX + SH).
    RX, SH = 24 * L + 36, 16
    edge = lambda r: (RX - 24 * r) / (RX + SH)     # the progress where row r begins
    segs = [(0, edge(L), 'none')] + [(edge(r + 1), edge(r), f'--rbs{r}') for r in range(L - 1, -1, -1)] + [(edge(0), 1, 'none')]
    rowkeys = '\n'.join(f'@keyframes rbrow{x} {{\n' + '\n'.join(f'  {max(0, a * 100 + .001):.4f}%, {min(100, b * 100 - .001):.4f}% {{ anchor-name: {n.replace("--rbs", "--rb" + (x or "s"))}; }}'
                                                                for a, b, n in segs) + '\n}' for x in ('', 't'))
    # driver state does NOT inherit: #app changes every pass while the scan runs, and inherited changes would restyle every cell
    regprops = '\n'.join(f'@property --rb{n} {{ syntax: "<integer>"; inherits: false; initial-value: 0; }} @property --rbn-{n} {{ syntax: "<integer>"; inherits: false; initial-value: 0; }}'
                          for n in REGS_) + '\n' + '\n'.join(f'@property --{n} {{ syntax: "<integer>"; inherits: {"true" if n == "rbin" else "false"}; initial-value: 0; }}'
                                                           for n in ('rbrun', 'rbready', 'rbin', 'rbdet', 'rbsum', 'rbsnt', 'rbhs', 'rbhi', 'rbrdy', 'rbp', 'rbsplit', 'rbgjr', 'rbside') + (('rbcnt',) if repl else ('rbpf',)))
    regkeys = '\n'.join(f'@keyframes rbk{n} {{ from {{ --rb{n}: 4096; }} to {{ --rb{n}: -1; }} }}' for n in REGS_ + (['cnt'] if repl else ['pf']) + ['sum', 'snt', 'hs', 'hi'])
    rtl = ['--rbsrT', '--rbenT', '--rbsumT', '--rbsntT', '--rbhsT', '--rbrkT', '--rbhlT'] + (['--rbnlT', '--rbdnT', '--rbcntT', '--rnT', '--rbzT', '--mkET'] if repl else ['--rbplT', '--rbfeT', '--rbpfT'])
    rkf = ['rbksr', 'rbken', 'rbksum', 'rbksnt', 'rbkhs', 'rbkrk', 'rbkhl'] + (['rbknl', 'rbkdn', 'rbkcnt', 'krn', 'krbz', 'kmkE'] if repl else ['rbkpl', 'rbkfe', 'rbkpf'])
    g = [lbl.group('Probe font, scan clock and latches', 'the readback font, the scan\'s driver state, the pass pump and the latch cells')]
    g.append(f"""
@font-face {{ font-family: "AsciiProbe"; src: url(data:font/woff2;base64,{font_b64(P)}) format("woff2"); font-display: block; }}
@property --rbscan  {{ syntax: "<integer>"; inherits: false; initial-value: 0; }}
@property --rbgj    {{ syntax: "<integer>"; inherits: false; initial-value: 0; }}
@property --rbhit   {{ syntax: "<integer>"; inherits: false; initial-value: 0; }}
{regprops}
{regkeys}
{rowkeys}
/* scan driver, clocked by layout passes: --rbsr counts the passes since the sweep began (a register: its next value,
   --rbn-sr, is laid out and read back by the next pass), and the pump below makes {PUMPD} + 2 passes a frame while it
   changes. Columns k and k + H (1-based) are read in passes {START} + {HOLD}(k - 1) + 1 .. {START} + {HOLD}k. It runs after
   Run, or before it while the editor is blurred (scan_state): one sweep, which stops at the first column blank in every
   row (--rben, E); with Run on it raises --rbrd, which lets the compiler see the text. The latches keep their values. */
#app {{
  container-name: rbscan;
  timeline-scope: --rbsrT, --rbsumT, --rbsntT, --rbhsT, --rbrkT, --rbhlT, --rbhiT{', --rbnlT, --rbcntT' if repl else ', --rbplT, --rbfeT, --rbpfT'};   /* (--rbrdT, --rbenT, --rbdnT: on body, read outside #app) */
  animation: {', '.join(f'{k} auto linear both' for k in rkf)};
  animation-timeline: {', '.join(rtl)};
  --rbrun: 0;
  {st['ready']}
  {st['scan']}{early_driver(P, repl)}
  /* once the sweep is done (--rbdet), and while editing, the count stops: no layout or timeline work per frame, and the
     pump stops */
  {st['sr']} {st['rd']} {st['rk']} {st['hl']} {st.get('pl', '')} {st.get('fe', '')}
  /* the sweep is done (--rbdet) once every group of cells has had boxes for two passes (they get them back at
     --rbready). The count stops then: a further pumped pass would lay out the compile chain. (Holding --rbrd back a
     frame more, until the cells' view timelines had surely started, cost ~5% end to end: BENCHMARKS §29.) */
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
.ed div div, .ed > div[style] {{ all: unset !important; display: block !important; unicode-bidi: normal !important; }}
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
/* and a trailing sentinel (--rbt<k>) on every row that has an end of its own: not line 0 (text straight in the editor,
   whose ::after is the block below), and not a row with a <br> (the sentinel would go on a row of its own). It reads
   column j + H while the leading one reads column j (the font's SPLT axis: H, half the longest line with one), and its
   left edge is where its row's text ends. A negative margin keeps its width (up to 95px while it reads) out of the
   row's width. */
.ed :is(div, {BLOCKS}):not(:has(> :is(div, {BLOCKS}, br)))::after {{ content: "\\2058"; margin-inline-end: -128px; animation: rbrowt auto linear;
  animation-timeline: view(block 0px calc(100% - {RX}px)); }}
/* an empty block after the lines: line 0 then sits in a block of its own even when it is all the editor holds. Without
   one, line 0's sentinel had another box (its progress put it 12px higher) and read as no row at all. */
.ed::after {{ content: ""; display: block; }}
.rbout {{ anchor-name: --rbout; height: 0; visibility: hidden; }}
/* the latch cells (ccpage5.cell_html): a row of P per editor row, in groups of GS. Each cell becomes as tall as its row's
   sentinel was wide (the code - 31, 0 for a space or past the line's end; at least 1px) when its column was read. A row
   is a size container as tall as its sentinel is wide (anchor-size(), in the same pass), 0px wide if there is no such
   row; it is positioned with no positioned box between it and #app, which holds the editor (a sentinel is an
   acceptable anchor only for a box whose containing block holds it). Only the group being read (--rbgj: its cell's
   index from 1) has boxes until the sweep is done, and a row that isn't there has none at all (its cells' registers
   are inactive: the compile chain reads spaces). A cell is a remembered-size leaf (ENGINE_NOTES 90): visible and 100cqh
   tall while hit, content-visibility: hidden with height: auto otherwise, which keeps the last height it had at a
   ResizeObserver step. With the pump that is every pass (survey finding 2), but a frame's first passes have no step
   between them: HOLD passes a column. The cells lie deeper than the pump's deepest level (under PUMPD + 2 wrappers):
   only there does a remembered size record every pass. A cell shows nothing; the harnesses read its height.
   Restyles: a restyled box restyles its children, and a restyled content-visibility: hidden cell is rebuilt, so the
   column reaches each group by explicit inheritance of non-inherited properties, and only a hit flag that changed
   restyles a cell's insides. (Until 2026-12-16 the cells were transition latches, which hold a value a frame: a
   column a frame. With every group shown, a column restyled ~1,600 cells.) */
.rows {{ visibility: hidden;
  animation: rbksr auto linear both, rbken auto linear both, rbkhi auto linear both, rbkhl auto linear both;
  animation-timeline: --rbsrT, --rbenT, --rbhiT, --rbhlT;
  {st['rows']} }}
.rows .rbg {{ display: block; --rbscan: inherit; --rbsplit: inherit; --rbrdy: inherit; --rbhi: inherit;
  --rbgj: {local('var(--rbscan)')};
  --rbgjr: {local('calc((var(--rbscan) + var(--rbsplit)) * min(1, var(--rbsplit)) * min(1, var(--rbscan)))')};
  display: if(style(--rbrdy: 1): block; style(--rbgj: 0) and style(--rbgjr: 0): none; else: block); }}
.rows .rbcl {{ --rbgj: inherit; --rbgjr: inherit; --rbrdy: inherit; --rbhi: inherit;
  --rbside: calc(1 - min(1, abs(var(--rbgj) - sibling-index())) + 2 * (1 - min(1, abs(var(--rbgjr) - sibling-index()))));
  display: if(style(--rbrdy: 1): block; style(--rbside: 0): none; else: block); }}
.rbcl > i {{ font-style: normal; --rbrdy: inherit; --rbhi: inherit; --rbside: inherit; --rbp: clamp(0, var(--rbhi) - sibling-index() + {1 - repl}, 1);
  display: if(style(--rbp: 1): block; else: none); overflow: if(style(--rbrdy: 1): hidden; else: visible); }}
.rows .cr > .c {{ --rbrdy: inherit; --rbside: inherit; contain-intrinsic-block-size: auto 1px; overflow: hidden; left: 0; top: 0;
  position: if(style(--rbrdy: 1): static; else: absolute); content-visibility: if(style(--rbrdy: 1): hidden; else: visible); }}
.rows .cr > .c1, .rows .cr::after {{ --rbrdy: inherit; display: if(style(--rbrdy: 1): block; else: none); }}
""")
    g.append(lbl.group('Rows of cells: row k is as tall as the sentinel of row k is wide', '(the REPL\'s page: row k is read only if row k + 1 is there, so the last row, the prompt, isn\'t)'))
    for k in range(L):
        # (present: below the highest named row; the REPL's, below the one under it)
        g.append(f'.rbcl > i:nth-child({k + 1}) > .c {{ height: if(style(--rbrdy: 1): auto; style(--rbside: 2): max(1px, anchor-size(--rbt{k} width, 0px));'
                 f' else: max(1px, anchor-size(--rbs{k} width, 0px))); }}')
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
    g.append(lbl.group('Scan: the editor\'s font axes', 'SCAN picks the column the leading sentinels read (column - 1), SPLT how far right of it the trailing ones read'))
    # (the editor that shows computes them from the registers, as .rows does. A rule per column on the editors,
    # @container style(), restyled all of them every pass; explicit inheritance from #app restyled every box on the way
    # and their children: the thirteen editors and radio buttons in .frame, ~1 ms a pass)
    g.append('.frame > .pkr:checked + .ed { animation: rbksr auto linear both, rbken auto linear both, rbkhl auto linear both;'
             ' animation-timeline: --rbsrT, --rbenT, --rbhlT;\n  ' + st['ed'] + '\n  font-variation-settings: "SCAN" var(--rbscan), "SPLT" var(--rbsplit); }')
    # (no column number: a counter-reset that changes every pass cost ~2 ms of style a pass, and a column a pass can't be
    # read anyway)
    g.append('.scanpos::before { content: "reading\\2026"; } @container rbscan style(--rbscan: 0) { .scanpos { visibility: hidden; } }')
    g.append(lbl.group('Character cells: the registers the compiler reads'))
    g.append(C.cell_css())
    return '\n'.join(g)

def early_driver(P, repl=False):
    """the sweep's end: column k (1-based) is read in passes HOLD(k - 1) + 1 .. HOLDk after Run (pass 0 reads none), and
    the first pass that sees (in --rbsum, the rows' sentinel widths summed by rsum_html, laid out by the pass before) a
    column blank in every row ends it: --rben latches that column, E, which raises --rbready. (It looks only from pass
    2 HOLD + 1 on: before Run the axis is 0 and every sentinel 0px wide, so a register a pass or two late would end
    it at once.) A row's columns past its end read 0, as a blank column does. Cells past the blank column keep whatever
    an earlier, longer text left there: the compile chain reads every column from E on (1-based) as a space (--rbe, from
    the register --rbenT, ccpage5.py). Past P columns the sweep ends anyway (E = P + 1).
    (A reset of every cell at the sweep's start cost a frame of 200+ ms of layout: each shown cell that changed.)"""
    return '\n  ' + scan_state(P, repl)['en']

def rsum_html(L):
    """the rows' sentinel widths summed (the scanned column's codes; 0 where every row is past its end) as a register,
    --rbsumT: a box that wide (at most 1px), read through 100cqi"""
    w = ' + '.join(f'anchor-size(--rbs{k} width, 0px)' for k in range(L))
    return (f'<div class="rsumw" style="position: absolute; left: 0; top: 0; height: 1px; visibility: hidden; container-type: inline-size; width: min(1px, {w})">'
            '<div class="rbreg" style="--rbin: round(100cqi / 1px)"><div class="rbsp"></div><div class="rbsub" style="view-timeline-name: --rbsumT"></div><div class="rbpad"></div></div></div>')

def rhi_html(L):
    """the highest named row + 1 (0 with none) as a register, --rbhiT: a box as wide as max((k + 1) x [row k has a sentinel])"""
    w = ', '.join(f'calc({k + 1} * min(1px, anchor-size(--rbs{k} height, 0px)))' for k in range(L))
    return (f'<div class="rhiw" style="position: absolute; left: 0; top: 0; height: 1px; visibility: hidden; container-type: inline-size; width: max({w})">'
            '<div class="rbreg" style="--rbin: round(100cqi / 1px)"><div class="rbsp"></div><div class="rbsub" style="view-timeline-name: --rbhiT"></div><div class="rbpad"></div></div></div>')

def rlen_html(L):
    """H, half the longest row with a trailing sentinel (rounded up), as a register (--rbhsT): a box from the editor's text
    to the furthest trailing sentinel's left edge, which is where its row's text ends (10px a character). The text starts
    at row 0's leading sentinel (the REPL's editor is indented further than the page's)"""
    r = ', '.join(f'anchor(--rbt{k} left, 100000px)' for k in range(L))
    return (f'<div class="rlenw" style="position: absolute; top: 0; height: 1px; visibility: hidden; container-type: inline-size; left: anchor(--rbs0 left); right: min({r})">'
            '<div class="rbreg" style="--rbin: round(up, 100cqi / 20px)"><div class="rbsp"></div><div class="rbsub" style="view-timeline-name: --rbhsT"></div><div class="rbpad"></div></div></div>')

def rsnt_html(L):
    """the leading sentinels' widths summed over the rows without a trailing sentinel (line 0, rows with a <br>) as a register,
    --rbsntT: 0 once all of them have ended"""
    w = ' + '.join(f'anchor-size(--rbs{k} width, 0px) * (1 - min(1, anchor-size(--rbt{k} height, 0px) / 1px))' for k in range(L))
    return (f'<div class="rsntw" style="position: absolute; left: 0; top: 0; height: 1px; visibility: hidden; container-type: inline-size; width: min(1px, {w})">'
            '<div class="rbreg" style="--rbin: round(100cqi / 1px)"><div class="rbsp"></div><div class="rbsub" style="view-timeline-name: --rbsntT"></div><div class="rbpad"></div></div></div>')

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

def probes_html(L, P, GS):
    """the latch cells' rows, under PUMPD + 2 wrappers, so every cell is deeper than the pump's deepest level: a remembered
    size records every pass only there"""
    NG = P // GS
    rows = ''.join('<b class="rbg">' + ''.join('<b class="rbcl">' + ''.join(C.cell_html(k, g * GS + j) for k in range(L)) + '</b>' for j in range(GS)) + '</b>'
                   for g in range(NG))
    return '<div class="rbdc">' * (PUMPD + 2) + f'<div class="rows">{rows}</div>' + '</div>' * (PUMPD + 2)

def pump_html():
    """the pass pump (inside #app): PUMPD nested levels, each one deeper"""
    return ''.join(f'<div class="rbpump" style="--rbpk: {d}">' for d in range(PUMPD)) + '<b>x</b>' + '</div>' * PUMPD + '<i class="rbwake"></i>'
