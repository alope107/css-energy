"""uipage.py — the editor page's parts that don't depend on the CPU (taken out of the font CPU's page generator for
machine/gen_css.py): layout, the Run / Edit button, the compile status line, Edit clearing RAM, the ccgo gate."""
import html, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'shared', 'py'))
import csslabel as lbl

RULE, ACCENT = '#c9d1d9', '#2456c9'     # (:root's --rule and --accent: a document in an iframe inherits nothing)
# the compile status's spinner, an iframe so that its animation is on another document's list of pending ones (.cspin below)
SPINNER = '<iframe class="cspin" aria-hidden="true" tabindex="-1" srcdoc="' + html.escape(
    '<!DOCTYPE html><style>body { margin: 0; overflow: hidden; } i { display: block; box-sizing: border-box; width: 12px; height: 12px; '
    f'border: 2px solid {RULE}; border-top-color: {ACCENT}; border-radius: 50%; animation: spin .8s linear infinite; }} '
    '@keyframes spin { to { transform: rotate(1turn); } }</style><i></i>') + '"></iframe>'

def geometry(COLS, UIP):
    """the page's columns: the console's (CW px), a gap, the editor's (#app, AW px and
    its right padding). The pair is centred: --x0 is the console column's left edge."""
    CW, AW = COLS * 11 + 16, UIP * 10 + 60
    return CW, AW, CW + 40 + AW + 24

def static(COLS, ROWS, UIL, UIP, WOFF, EDS=1):
    """the editor page's hand-written CSS (EDS: the editors, #ed and the samples the picker shows)"""
    TOPS = ROWS * 20 + 48
    CW, AW, GW = geometry(COLS, UIP)
    return f"""
  {lbl.section('Editor page', 'hand-written: the layout, the Run button and the compile status line')}
  {lbl.group('Layout', 'the console column and the editor, centred; the editor page is one screen tall (its editor scrolls in .fwrap when the screen is short)')}
  :root {{ --paper: #f3f5f7; --sheet: #fff; --ink: #17212b; --muted: #5b6875; --rule: {RULE}; --accent: {ACCENT};
    --x0: max(16px, calc((100vw - {GW}px) / 2)); }}
  body {{ background: var(--paper); color: var(--ink); }}
  #app {{ position: relative; overflow: hidden; margin: 0 0 0 calc(var(--x0) + {CW + 40}px); padding: 20px 24px 16px 0; width: {AW}px;
    display: flex; flex-direction: column; gap: 1rem;
    contain: strict; height: calc(100dvh - 36px);   /* the scan relayouts stay inside #app (the CPU's fixed readers are not touched) */
    will-change: transform; }}   /* its own compositor layer: the CPU's per-pass paint invalidations then don't re-record the editor */
  #app h1, .boot h1 {{ font-size: 1.15rem; margin: 0; }}
  #app > header {{ flex: none; }}
  .pane {{ display: flex; flex-direction: column; min-height: 0; }}
  .pane > * {{ flex: none; }}
  .bar {{ display: flex; align-items: center; gap: 1rem; flex-wrap: wrap; }}
  .label {{ font: 600 .72rem/1 ui-monospace, monospace; text-transform: uppercase; letter-spacing: .08em; color: var(--muted); }}
  .scanpos {{ font: .8rem ui-monospace, monospace; color: var(--muted); }}
  /* .fwrap scrolls, not .frame: the rows' names come from where each line sits in .frame's scrollport (readback/ui_rb.py), so
     .frame stays as tall as the editor and never scrolls up or down */
  .pane > .fwrap {{ flex: 0 1 auto; min-height: 96px; overflow: hidden auto; background: var(--sheet); border: 1px solid var(--rule); border-radius: 6px; }}
  .fwrap:has(> .frame > .ed:focus) {{ border-color: var(--accent); }}   /* (not a picker radio's focus: they sit in .frame) */
  .frame {{ overflow: auto; }}
  .ed {{ background: linear-gradient(to right, transparent {14 + UIP * 10}px, var(--rule) 0, var(--rule) {15 + UIP * 10}px, transparent 0); }}
  {lbl.group('Sample picker', 'radio buttons (#pk0, #pk1, ...), each right before its editor in .frame, pick the editor that shows; each keeps its own edits')}
  .pkr {{ position: absolute; left: 0; top: 0; width: 1px; height: 1px; opacity: 0; margin: 0; }}
  .picker {{ display: flex; flex-wrap: wrap; gap: .4rem; margin: .6rem 0 .7rem; }}
  .picker label {{ cursor: pointer; user-select: none; font: 500 .8rem/1 system-ui, sans-serif; padding: .38rem .72rem; border-radius: 999px;
    border: 1px solid var(--rule); background: var(--sheet); color: var(--muted); }}
  .picker label::before {{ content: attr(data-icon); margin-right: .35em; }}
  .picker label:hover {{ border-color: var(--accent); color: var(--ink); }}
  .picker label:active {{ background: #dbe4fb; border-color: var(--accent); color: var(--ink); }}   /* (no transitions: a press shows in the next frame) */
  .ed {{ display: none; }}
  .pkr:checked + .ed {{ display: block; }}
  {" ".join(f".pane:has(> .fwrap > .frame > #pk{e}:checked) > .picker > label[for=pk{e}]," for e in range(EDS))[:-1]} {{ background: var(--accent); border-color: var(--accent); color: #fff; }}
  {" ".join(f".pane:has(> .fwrap > .frame > #pk{e}:focus-visible) > .picker > label[for=pk{e}]," for e in range(EDS))[:-1]} {{ outline: 2px solid var(--ink); outline-offset: 2px; }}
  #run:checked ~ #app .picker {{ opacity: .45; pointer-events: none; }}   /* the scan reads the editor that shows: no switching while it runs */
  #run:checked ~ #app .pkr {{ visibility: hidden; }}
  {lbl.group('Run / Edit button')}
  .runbtn {{ position: relative; display: inline-block; cursor: pointer; font: 600 .9rem/1 system-ui, sans-serif; color: #fff; background: var(--accent);
    border-radius: 6px; padding: .55rem 1rem; user-select: none; }}
  .runcb {{ position: absolute; left: 0; top: 0; width: 1px; height: 1px; opacity: 0; margin: 0; }}
  .runbtn:hover {{ background: #1c469f; }}
  #run:focus-visible ~ #app .runbtn {{ outline: 2px solid var(--ink); outline-offset: 2px; }}
  .runbtn span::before {{ content: "\\25B6  Run"; }}
  #run:checked ~ #app .runbtn {{ background: #5b6875; }}
  #run:checked ~ #app .runbtn:hover {{ background: #48535e; }}
  /* pressed: the first thing a click shows, before the release does its work */
  #run ~ #app .runbtn:active, #run:active ~ #app .runbtn {{ background: #12306e; box-shadow: inset 0 2px 4px #0006; transform: translateY(1px); }}
  #run:checked ~ #app .runbtn:active, #run:checked:active ~ #app .runbtn {{ background: #2f3841; }}
  #run:checked ~ #app .runbtn span::before {{ content: "\\270E  Edit"; }}
  .limit, .merged {{ display: none; margin: 0; font-size: .85rem; color: var(--muted); }}
  .merged {{ color: #b00; }}
  {lbl.group('Loading', 'the stylesheets are linked in the body, after .boot: each blocks only what follows it, so the title, a spinner and a progress bar show while they load. The .bootp after each sheet shows once that sheet is in, a wider bar; #app, after them all, hides it')}
  .boot {{ position: fixed; left: calc(var(--x0) + {CW + 40}px); top: 20px; width: {AW}px; }}
  .bootbox {{ margin-top: 130px; height: min({UIL * 24 + 26}px, calc(100dvh - 193px));   /* where the editor will be */ box-sizing: border-box; background: var(--sheet);
    border: 1px solid var(--rule); border-radius: 6px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 14px;
    font: .9rem system-ui, sans-serif; color: var(--muted); }}
  .bootspin {{ width: 18px; height: 18px; border: 3px solid var(--rule); border-top-color: var(--accent); border-radius: 50%; animation: spin .8s linear infinite; }}
  .bootmsg::before {{ content: "Loading the compiler and the CPU\\2026"; }}
  body:has(> .bootend) .bootmsg::before {{ content: "Starting up\\2026"; }}
  .boottrack {{ anchor-name: --boottrack; width: 240px; height: 4px; border-radius: 2px; background: var(--rule); }}
  .bootp {{ position: fixed; position-anchor: --boottrack; left: anchor(left); top: anchor(top); height: anchor-size(height);
    width: calc(anchor-size(width) * var(--p)); border-radius: 2px; background: var(--accent); }}
  .bootcons {{ position: fixed; left: var(--x0); top: 16px; width: {CW}px; height: {ROWS * 20 + 16}px; background: #151515; border-radius: 6px; }}
  body:has(> #app) > :is(.boot, .bootp) {{ display: none; }}
  @keyframes spin {{ to {{ transform: rotate(1turn); }} }}
  {lbl.group('Machine status')}
  .head {{ left: var(--x0); top: {TOPS + 56}px; width: {COLS * 11 + 40}px; }}
  .head .status {{ display: grid; gap: .1rem; }}
  {lbl.group('Compile status: the compiler\'s result, read from its anchors')}
  .cst, .cst2 {{ position: fixed; left: var(--x0); height: 1px; visibility: hidden; }}
  .cst {{ top: {TOPS}px; container-type: inline-size; width: anchor-size(--ccinfo width, 0px); }}
  .cst2 {{ top: {TOPS + 36}px; width: anchor-size(--cctoo width, 0px); overflow: hidden; }}
  .cst2 > b {{ visibility: visible; white-space: nowrap; font: 12px ui-monospace, monospace; color: #b00; }}
  .cstv {{ position: absolute; left: 0; top: 0; width: {COLS * 11 + 40}px; visibility: visible; font: 13px/1.35 ui-monospace, monospace;
    --csi: round(100cqi / 1px); --csd: mod(var(--csi), 2); --cse: mod(round(down, var(--csi) / 2), 512); --csn: round(down, var(--csi) / 1024);
    counter-set: csn var(--csn) cse var(--cse); }}
  .cstv::before {{ content: "edit the program, then Run"; color: var(--muted); }}
  /* a spinner while it compiles (and the scan reads the editor): a document of its own (SPINNER). Its animation is a transform, so
     the compositor turns it through the compile's long frames; in this document the compile's gates would wait for the compositor
     to start it, for ever on one machine (ENGINE_NOTES 120) */
  .cspin {{ display: none; width: 12px; height: 12px; margin-left: .5em; vertical-align: -1px; border: 0; pointer-events: none; }}
  #run:checked ~ .cst .cspin {{ display: if(style(--csd: 0): inline-block; else: none); }}
  #run:checked ~ .cst .cstv::before {{ color: var(--ink);
    content: if(style(--csd: 0): "compiling\\2026"; style(--cse: 0): "compiled: " counter(csn) " words";
      style(--cse: 4): "error: undefined variable"; style(--cse: 5): "error: undefined variable"; style(--cse: 6): "error: undefined variable";
      style(--cse: 7): "error: undefined variable"; style(--cse: 20): "error: too many labels"; style(--cse: 21): "error: blocks nested too deeply";
      style(--cse: 22): "error: expression too deep"; style(--cse: 23): "error: too many functions"; style(--cse: 24): "error: too many variables";
      style(--cse: 41): "error: nested function"; style(--cse: 61): "error: statement too long"; style(--cse: 62): "error: program too long";
      style(--cse: 40): "error: missing }}"; style(--cse: 54): "error: unexpected }}"; style(--cse: 56): "error: break outside a loop";
      style(--cse: 57): "error: return outside a function"; style(--cse: 60): "error: undefined function";
      style(--cse: 73): "error: case outside a switch"; style(--cse: 75): "error: two defaults in a switch";
      style(--cse: 76): "error: wrong number of arguments";
      style(--cse: 25): "error: too many globals"; style(--cse: 26): "error: too much string data"; style(--cse: 68): "error: too many distinct strings";
      style(--cse: 77): "error: wrong number of arguments to a method"; style(--cse: 78): "error: redeclared in this scope";
      else: "syntax error (" counter(cse) ")"); }}
"""

def props(WOFF, clear='#memw .cell'):
    """Run / Edit and the compile status properties. clear: the RAM leaves Edit zeroes (a selector in #memw)"""
    return [lbl.section('Run / Edit', 'the Run checkbox starts the scan and the CPU; Edit clears RAM'),
                '@property --run { syntax: "<integer>"; inherits: true; initial-value: 0; }',
                '#run:checked ~ #clkw { --run: 1; }',
                # Edit: RAM back to zeros, a frame after the release: the ~3,600 boxes it restyles took most of the frame that shows the
                # button and the editor again. Run lets go of them a frame after its own answer too, and clears first, so
                # an Edit and a Run a frame apart still clear. (--clr: not inherited, asked of the named container: inherited, it restyled
                # every box in there, 7,800)
                '@property --clr { syntax: "<integer>"; inherits: false; initial-value: 0; } @keyframes kclr { from { --clr: 0; } to { --clr: 1; } } @keyframes krel { from { --clr: 1; } to { --clr: 0; } }',
                '#run:not(:checked) ~ #memw, #run:not(:checked) ~ #clkw .cons { animation: kclr 1ms 1ms both; } #run:checked ~ #memw, #run:checked ~ #clkw .cons { animation: krel 1ms 1ms both; } #memw, #clkw .cons { container-name: clr; }',
                f'@container clr style(--clr: 1) {{ {clear} {{ content-visibility: visible; width: {WOFF}px; }} }}',
                # The CPU's boxes (its registers restart from zero on every Run) are made in the compile's frames: made after it, the program
                # started ~150 ms late. Not in Run's own, which paints "compiling…" (--cgt: a frame after Run, as the
                # compile's gate), and the clock stands still until the program is compiled, so the CPU adds no passes to the compile.
                '@property --cgt { syntax: "<integer>"; inherits: true; initial-value: 0; } @keyframes kcgt { from { --cgt: 0; } to { --cgt: 1; } }',
                '#clkw { display: contents; animation: r-ccok auto linear both, r-halt auto linear both, kccgo auto linear both; animation-timeline: --ccok, --halt, --rbrdT; }',
                '#run:checked ~ #clkw { animation: r-ccok auto linear both, r-halt auto linear both, kccgo auto linear both, kcgt 1ms 1ms both; animation-timeline: --ccok, --halt, --rbrdT, auto; }',
                '#clk { display: if(style(--ccgo: 1) and style(--cgt: 1): block; else: none); } @container style(--ccok: 0) { #clkw > #clk { animation-play-state: paused; } }',
                # the CPU's clock (gen_css.py: --t, a frame's first pass issues) stops at HALT, and so do the page's frames: it ran
                # three passes a frame for nothing, and every click and pointer move waited for them. Pressing Edit stops it too:
                # the release is answered at once (dragging off the button lets the program go on). A label's :active is its
                # control's. (#clkw >: #clk's animation shorthand comes later and would start it again.)
                '@container style(--halt: 1) { #clkw > #clk { animation-play-state: paused; } } #run:checked:active ~ #clkw > #clk { animation-play-state: paused; }',
                # The fill stage's boxes (.sr1_0, .sr2_0: fixed, as wide and tall as RAM words, 2^20 px) cover the page while
                # the CPU runs: without this they took the pointer (an arrow over the button and the editor) and the clicks (Edit's too).
                '#memw, #ccw, #clkw { pointer-events: none; } .head { pointer-events: auto; }'] + \
               [lbl.group('Compile status values')] + \
               [f'@property --{n} {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}' for n in ('csi', 'csd', 'cse', 'csn')]

def boot_html(title):
    """the loading screen (static's Loading group): the title, a box where the editor will be with a spinner, a message and the
    progress bar's track, and the console's box"""
    return (f'<div class="boot"><h1>{title}</h1><div class="bootbox"><div class="bootspin"></div><div class="bootmsg"></div>'
            f'<div class="boottrack"></div></div><div class="bootcons"></div></div>')

def boot_links(links, weights):
    """the stylesheets' links (all but the first, page.css, which is in the head), each followed by its progress step: the bar
    up to that sheet (weights: each sheet's share, e.g. its compressed size; to 90%: the rest is the start-up). The last
    step says the sheets are in (.bootend)"""
    tot, acc, out = sum(weights), 0, []
    for k, (l, w) in enumerate(zip(links, weights)):
        acc += w
        out.append(f'{l}\n<i class="bootp{" bootend" if k == len(links) - 1 else ""}" style="--p: {0.9 * acc / tot:.3f}"></i>')
    return '\n'.join(out)
