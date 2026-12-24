"""uipage.py — the editor page's parts that don't depend on the CPU (taken out of the font CPU's page generator for
machine/gen_css.py): layout, the Run / Edit button, the compile status line, Edit clearing RAM, the ccgo gate."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'shared', 'py'))
import csslabel as lbl
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'compiler'))
import ffox     # FF=1: the Firefox page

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
  :root {{ --paper: #f3f5f7; --sheet: #fff; --ink: #17212b; --muted: #5b6875; --rule: #c9d1d9; --accent: #2456c9;
    --x0: max(16px, calc((100vw - {GW}px) / 2)); }}
  body {{ background: var(--paper); color: var(--ink); }}
  #app {{ position: relative; overflow: {'clip' if ffox.ON else 'hidden'}; margin: 0 0 0 calc(var(--x0) + {CW + 40}px); padding: 20px 24px 16px 0; width: {AW}px;
    display: flex; flex-direction: column; gap: 1rem;
    contain: strict; height: calc(100dvh - 36px);   /* the scan relayouts stay inside #app (the CPU's fixed readers are not touched) */{FF_CLIP if ffox.ON else ''}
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
    border: 1px solid var(--rule); background: var(--sheet); color: var(--muted); transition: background .15s, color .15s, border-color .15s; }}
  .picker label::before {{ content: attr(data-icon); margin-right: .35em; }}
  .picker label:hover {{ border-color: var(--accent); color: var(--ink); }}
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
  #run:focus-visible ~ #app .runbtn {{ outline: 2px solid var(--ink); outline-offset: 2px; }}
  .runbtn span::before {{ content: "\\25B6  Run"; }}
  #run:checked ~ #app .runbtn {{ background: #5b6875; }}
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
  .cstv {{ position: absolute; left: 0; top: 0; width: {COLS * 11 + 40}px; visibility: visible; font: 13px/1.35 ui-monospace, monospace;{' } .csth {' if ffox.ON else ''}
    --csi: round(100cqi / 1px); --csd: mod(var(--csi), 2); --cse: mod(round(down, var(--csi) / 2), 512); --csn: round(down, var(--csi) / 1024);
    counter-set: csn var(--csn) cse var(--cse); }}
  .cstv::before {{ content: "edit the program, then Run"; color: var(--muted); }}
  /* a spinner while it compiles (and the scan reads the editor); a transform animation, which the compositor runs */
  .cstv::after {{ content: ""; display: none; width: 8px; height: 8px; margin-left: .5em; vertical-align: -1px; border: 2px solid var(--rule);
    border-top-color: var(--accent); border-radius: 50%; animation: spin .8s linear infinite; }}
  #run:checked ~ .cst .cstv::after {{ display: if(style(--csd: 0): inline-block; else: none); }}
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
{FF_STATUS if ffox.ON else ''}"""

# (scrolled, by a caret below a window under ~300px tall, Firefox's scan loses every other group of columns)
FF_CLIP = '   /* clip: it must not scroll, or the scan misreads */'

# (Firefox lays an anchor's reader out again only when the reader's own style changes: the height moves while Run is on. .cstv's text is
# style queries on .cst, so .csth, a box between, decodes the value)
FF_STATUS = '''  #run:checked ~ .cst, #run:checked ~ .cst2 { animation: ffh 1s linear infinite; } @keyframes ffh { to { padding-top: 60px; } }
'''

def props(WOFF, clear='#memw .cell'):
    """Run / Edit and the compile status properties. clear: the RAM leaves Edit zeroes (a selector after #run ~)"""
    return [lbl.section('Run / Edit', 'the Run checkbox starts the scan and the CPU; Edit clears RAM'),
                '@property --run { syntax: "<integer>"; inherits: true; initial-value: 0; }',
                '#run:checked ~ #clkw { --run: 1; }',
                f'#run:not(:checked) ~ {clear} {{ content-visibility: visible; width: {WOFF}px; }}   /* Edit: RAM back to zeros */',
                '#clkw > .oc { display: if(style(--ccgo: 1): block; else: none); }',
                # no CPU at all until Run's final scan sweep is done (its registers restart from zero on every Run)
                '#clkw { display: contents; animation: kccgo auto linear both; animation-timeline: --rbrdT; } #clk { display: if(style(--ccgo: 1): block; else: none); }',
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
