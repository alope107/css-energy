#!/usr/bin/env python3
"""Dictionary Paint: click or drag to paint. No JavaScript.

Every cell owns the namespace /c/<k>/. _redirects serves all cells from shared files, and relative URLs inside a
cell's writer document resolve under /c/<k>/, so one file serves 480 cells.

  READ   the page shows 16 probes /c/k/r/<v>.png per cell (-> r/<v>.png), each compressed against
         dictionary v. Only the stored value's probe decodes; it decodes to a (v+1)x1 image, so the
         probe row is UNIT * (value+1) px wide. (Reads must live in this one document: 480 frames dispatching
         their own probes at once exceed Chrome's outstanding-request limit and lose reads.)
         They go out in waves of four colours, and a cell that has its colour asks for no more. A sentinel image,
         /s.png?<n>, queues behind wave n, and a second one, /s.png?<n>b, behind the first; once that has loaded, gate n
         lets the next wave start.
  RETRY  a probe can fail outright: Cloudflare ends every connection after ~10,000 requests (HTTP/2 GOAWAY,
         HTTP/3 close) and Chrome drops some hundred requests it had queued (ERR_FAILED, not retried). Among each
         wave's probes are canaries, /s.png?<n>c<k>, one in 49 images. If one is missing after the last wave, every
         cell still blank shows a second probe row 3 s later, /c/k/r/2/<v>.png.
  INPUT  the page: a cell under the pointer while the grid is :active takes the palette colour, --L, held by
         a transition with a 1e7 s delay. The cell shows it at once. (Cells can't be documents: a press is
         captured by the frame it starts in, so a drag never reaches the next one.) Touch screens get a
         layer of scroller handles, one per cell; the dragged one names an anchor whose size
         encodes (cell, drag), which a container around the canvas reads with anchor-size(). A follower gives
         "finger down"; a handle returns to rest once still, a re-snap Chrome defers to the gesture's end.
  STROKE the stroke's cell as numbers on .grid (mouse: :has(:hover) per row and column; touch: the anchor), the
         last frame's in .gw (a 1 ms transition); every cell on the line between them paints, so a stroke
         faster than a cell per frame leaves no gaps.
  WRITE  three writer <object>s per cell, /c/k/w, each inside a box of the one before, hidden (no frame, nothing loaded)
         until the cell is first painted. A shown writer is (BASE + UNIT * L) x (BASE + UNIT * slot) px and loads the image
         d/<L>.png?<slot>, which _headers makes the dictionary for /c/k/r/*. A document fetches each URL once, so each
         change needs a new slot: --W follows --L SETTLE ms late, a per-cell clock runs while they differ, and the
         slot is the clock in TICKs. After SLOTS slots the next writer, a fresh document, takes over.
  LOST   a write that hasn't loaded after RETRY s is asked for again, by the writer. A writer document that fails has
         another as its fallback; one that hangs is given up after HANG s and the next writer takes over: the writer is
         an SVG whose natural width is 0, and an <object> is 300 px wider until its document is there.
  SAVING the page's spinner sits under the writer, whose square is as wide as its write lets it: still loading, it
         paints nothing, so the spinner shows until the write has loaded.
  BLANK  a cell never written shows the grid's checkerboard, not colour 0.

URLS   all page URLs are extensionless (/c/k/w): Cloudflare 308-redirects *.html to the extensionless path, and a
         redirect inside a rewrite would leave the cell's /c/<k>/ namespace.

Writes site/: w.svg, 16 d/*.png, 16 r/*.png, s.png, index.html, _headers, _redirects.
usage: python3 build.py [W] [H] [--fill] [--out DIR]      (pip install zstandard)
  --fill  scale the canvas up as far as the window allows (default: cells of at most 22 px)
  --out   write there instead of site/, with site/'s dictionaries (make build-16: 16 16 --fill --out build/site-16)
"""
import argparse, os, shutil, sys, xml.etree.ElementTree
from blobs import png, dcz    # the blank PNGs and dcz bodies (blobs.py, shared with selftest/build.py)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "shared", "py"))
import csslabel as lbl     # section and group comments in the output (../shared/README.md#labels-in-generated-css)

SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site")
ap = argparse.ArgumentParser()
ap.add_argument("W", type=int, nargs="?", default=24)
ap.add_argument("H", type=int, nargs="?", default=20)
ap.add_argument("--fill", action="store_true")
ap.add_argument("--out", default=SITE)
args = ap.parse_args()
W, H, OUT = args.W, args.H, os.path.abspath(args.out)
K, CELL = 16, 22
SLOTS, WRITERS = 64, 3        # write URLs per colour in one writer document; writer documents per cell
# px a step of a number that crosses as a length: colour and slot (a writer's size), the colour read (an image's width). An embedded
# document is a whole number of device px large and an image at least one wide, so a length can be 1 device px off: 4 px at 25%, the
# least zoom Chrome has. (With 1 px a step, until 2026-12-24, wrong colours were saved, and read, below 100%.)
UNIT = 10
BASE = 60                     # px: a writer's size for colour 0, slot 0: it covers the cell, and no page from before UNIT gives it one near it
TICK, SETTLE = 40, 50         # ms per slot; a change runs its cell's clock at least SETTLE ms (> TICK: a new slot)
HD = 3000                     # a touch handle scrolls up to this far from its rest offset
PHASE = 10                    # ms: the stroke's two position latches swap this often while drawing
RETRY = [8, 30, 120]          # s after a write is asked for: if nothing has loaded, ask again with a fresh URL
WAIT = 400                    # ms after its first paint before a cell's first writer loads, on touch screens
PUB, STILL = 8192, 100        # px per cell index in the publisher's width; ms still before a handle returns to rest
N = W * H
assert N <= 490, "Chrome keeps 500 dictionaries per top-level site"
PALETTE = ["#f4efe4", "#1d1b1a", "#5b5853", "#a8a39a", "#ffffff", "#c8372d", "#e8743b", "#f2c14e",
           "#8fb339", "#2f7a4f", "#3cb4b4", "#2f5fa8", "#6b4ca8", "#d06aa0", "#8a5a3b", "#f6c8b0"]




for sub in ("d", "r"):
    os.makedirs(f"{OUT}/{sub}", exist_ok=True)
for v in range(K):
    if OUT != SITE and os.path.exists(f"{SITE}/d/{v}.png"):
        shutil.copyfile(f"{SITE}/d/{v}.png", f"{OUT}/d/{v}.png")     # so deleting OUT loses nobody's canvas
    if not os.path.exists(f"{OUT}/d/{v}.png"):           # keep dictionaries stable across rebuilds
        open(f"{OUT}/d/{v}.png", "wb").write(png(1, 1, b"colour %d " % v + os.urandom(8).hex().encode()))
    open(f"{OUT}/r/{v}.png", "wb").write(dcz(open(f"{OUT}/d/{v}.png", "rb").read(), png(v + 1, 1)))
SENT = 8                                                  # a sentinel's width: what a gate narrows by once it has loaded
# The colours each wave of reads asks for: a cell asks for the next wave's only while no answer has come, so a cell that has its
# colour costs 10 requests on average, not 16, and 1,920 are out at a time, not 7,680.
WAVES = [range(v, v + 4) for v in range(0, K, 4)]
open(f"{OUT}/s.png", "wb").write(png(SENT, 1))

open(f"{OUT}/_redirects", "w").write("""/c/:k/r/2/:v /r/:v 200
/c/:k/w /w.svg 200
/c/:k/r/:v /r/:v 200
/c/:k/d/:v /d/:v 200
""")
open(f"{OUT}/_headers", "w").write("""/c/:k/d/*
  Use-As-Dictionary: match="/c/:k/r/*"
  Cache-Control: public, max-age=31536000
  Vary: *
/c/:k/r/*
  Content-Encoding: dcz
  Cache-Control: no-store
  Vary: accept-encoding, available-dictionary
/c/:k/w
  Cache-Control: no-cache
/s.png
  Cache-Control: no-store
/
  Cache-Control: no-cache
""")

GATES, AGAIN, LATE = len(WAVES) + 1, 10, 45        # gates: one after each wave, one before the second look; s until a sentinel is asked for again, counts as there
ROW = (K + 1) * UNIT                                      # px: the room for a cell's probe rows, wider than any answer
CAN = 12                                                  # cells per canary: one among 48 reads
canaries = [(n, k) for n in range(1, GATES) for k in range(0, N, CAN)]
GATE = W * CELL + GATES * SENT                            # px: the box around the canvas, SENT narrower for each sentinel that has loaded
gate = lambda n: f"@container gate (width<{GATE - n * SENT + SENT // 2}px)"      # gate n is open
def sentinels():             # two per wave, .a<n> then .b<n>; each but the first in a box as wide as the one before it, whose contents wait for that one
    img = lambda u: f'<u><i style="content:url(/s.png?{u})"></i></u><u class=again><i style="content:url(/s.png?{u}a)"></i></u>'
    box = lambda c, imgs="": f'<b class="sn {c}">{imgs}<i class=late></i></b>'
    wait = lambda c, sn: f'<div class="sq {c}">{sn}</div>'
    first, second = (lambda n: box(f"a{n}", img(n))), (lambda n: box(f"b{n}", img(f"{n}b")))
    return first(1) + "".join(wait(f"p{n}", second(n)) + wait(f"q{n + 1}", first(n + 1) if n + 1 < GATES else box(f"b{GATES}")) for n in range(1, GATES))

lookup = lambda var: "if(" + "".join(f"style({var}:{v}):var(--p{v});" for v in range(K)) + "else:transparent)"

# ------------------------------------------------------------------ the writer
# w.svg, at /c/<k>/w: writes cell k. The page sizes it (BASE + UNIT * L) x (BASE + UNIT * slot) px, so its viewport says what to
# write; relative URLs resolve under /c/<k>/, so this one file serves every cell. Each (colour, slot) URL is fetched
# once per document, and the page moves to a fresh slot on every change (the clock below), so a cell can go back to
# a colour it held before. An image is 0 px wide until it has loaded, and the square's width follows it: until then
# the page's spinner, under this document, shows through. A request can fail for good (Cloudflare ends a connection
# every ~10,000), so a write not loaded after RETRY seconds is asked for again, with a URL of its own: ?<n>r<slot mod 4>
# (Chrome loads a url() once, so the same one can't be tried again; a retry is rare, so four slots do).
# It is an SVG document because an <object> takes its natural size from one (and from nothing else): NOSIZE px until the document
# is there to its last line, a <style> that makes the root's width, 1em, 0. So the page's layout knows a document that
# never comes (HANG, in the page's WRITE section).
NOSIZE = 300                  # px: the width of an <object> that has no natural one (yet)
HANG = [15, 60]               # s a writer document, the cell's first or second, may take before the page asks for another
def urls(slot, n):    # content: the URL for (--L, slot); slot: a style query per value 0..n-1 -> (condition, query string)
    return "if(" + "".join(f"style(--L:{v}):if(" + "".join(f"style({slot(i)[0]}):url(d/{v}.png?{slot(i)[1]});" for i in range(n))
                           + "else:none);" for v in range(K)) + "else:none)"
nr = range(1, len(RETRY) + 1)    # retry n: --w<n> follows the write asked for (--w) RETRY[n] s late; --t<n> once it has caught up
widest = lambda n: "max(" + ",".join(f"anchor-size(--a{j} width,0px)" for j in range(n)) + ",0px)"
writer = f"""<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="100%" style="font-size:{NOSIZE}px"><title>cell writer</title><style>
{lbl.header("paint/build.py", "paint/docs/ARCHITECTURE.md")}
{lbl.section("Writer: colour from the viewport width, slot from its height")}
@property --L{{syntax:'<integer>';inherits:true;initial-value:-1}}
@property --s{{syntax:'<integer>';inherits:true;initial-value:-1}}
@property --m{{syntax:'<integer>';inherits:true;initial-value:-1}}
@property --w{{syntax:'<integer>';inherits:true;initial-value:-1}}
""" + "".join(f"@property --{x}{j}{{syntax:'<integer>';inherits:true;initial-value:{iv}}}\n" for x, iv in (("w", -1), ("t", 0)) for j in nr) + """:root{""" + "".join(f"--p{v}:{c};" for v, c in enumerate(PALETTE)) + f"""--L:calc((100vw - {BASE}px) / {UNIT}px);--s:calc((100vh - {BASE}px) / {UNIT}px);
  --m:mod(var(--s),4);--w:calc(var(--L) * {SLOTS} + var(--s))}}
/* the page was opened before 2026-12-24: {CELL} px, and 1 px a colour and a slot */
@media (max-width:{BASE - UNIT}px){{:root{{--L:calc(100vw / 1px - {CELL});--s:calc(100vh / 1px - {CELL})}}}}
i,u{{position:absolute;left:0;top:0;opacity:0}}
{lbl.group("The write, and the square that covers the page's spinner once it has loaded")}
.w{{content:{urls(lambda i: (f"--s:{i}", i), SLOTS)};anchor-name:--a0}}
b{{position:absolute;left:0;top:0;height:{CELL}px;width:calc(min(1px,{widest(len(RETRY) + 1)}) * {CELL});background:{lookup('--L')}}}
{lbl.group("Retries")}
.k{{""" + "".join(f"--w{j}:var(--w);" for j in nr) + "transition:" + ",".join(f"--w{j} 0s {RETRY[j - 1]}s" for j in nr) + """}
@starting-style{.k{""" + "".join(f"--w{j}:-1;" for j in nr) + """}}
.t{""" + "".join(f"--t{j}:calc(1 - min(1,abs(var(--w) - var(--w{j}))));" for j in nr) + """}
u{height:0;container-type:inline-size}
""" + "".join(f"""u.r{j}{{width:{widest(j)}}}
.r{j} i{{anchor-name:--a{j}}}
@container (width:0px){{.r{j} i{{content:if(style(--t{j}:1):{urls(lambda i: (f"--m:{i}", f"{j}r{i}"), 4)};else:none)}}}}
""" for j in nr) + """</style><foreignObject width="100%" height="100%"><div xmlns="http://www.w3.org/1999/xhtml" class="k"><div class="t"><i class="w"></i>""" + "".join(
    f'<u class="r{j}"><i></i></u>' for j in nr) + """<b></b></div></div></foreignObject><style>
""" + lbl.section("Here to the end: natural width 0") + """
svg{font-size:0!important}
</style></svg>
"""
lbl.check(writer, "w.svg")
writer = writer.replace("'<integer>'", "'&lt;integer>'")      # XML, not HTML; the parser stops the build on what else isn't
xml.etree.ElementTree.fromstring(writer)
open(f"{OUT}/w.svg", "w").write(writer)

# ------------------------------------------------------------------ the page
# --fill: the largest scale at which the whole page fits the window. Across: the canvas and the body's padding. Down:
# the canvas, the row of 16 swatches (as wide as the canvas, so W * CELL / 16 px each before scaling) and REST px that
# don't scale: padding 32, header 34, the palette's margin 14, the note's 16 and its one line 18. A window too low
# for that gets the scale it would without --fill, and scrolls.
REST = 114
fill_css = f"""
{lbl.section("Fill: the canvas as large as the window allows")}
body{{padding:16px}}
/* a cell is a whole number of px: at 46.2 px its edges fell inside device pixels, both neighbours were antialiased
   there, and the checkerboard showed through as gaps */
main{{--s:calc(round(down,{CELL}px * min(calc((100vw - 32px) / var(--gw)),max(1,calc((100svh - {REST}px) / {H * CELL + W * CELL / 16:g}px))),1px) / {CELL}px)}}
/* zoomed, or on a display with a fractional scale, whole px aren't whole device pixels: there a cell's colour runs
   1 px (before scaling) under the cells to its right and below. (Not calc(1px / var(--s)): Chromium drops a calc() here.) */
@media not ((resolution:1dppx) or (resolution:2dppx) or (resolution:3dppx)){{
  .c{{overflow:clip;overflow-clip-margin:1px}}
  .px{{width:{CELL + 1}px;height:{CELL + 1}px}}
}}
.pal+p{{max-width:none}}
/* one check per cell, so a blank canvas shows its pixels */
.grid{{background-size:{2 * CELL}px {2 * CELL}px}}
""" if args.fill else ""

# --<p>r and --<p>c: the row and column of the cell, or on touch screens of the handle, in `state` (hover, active); --hv: 1 if any is.
# By children only: a :has() looks at every element its selector could reach, at each restyle of the box it is on, and with
# .wrap:has(.y5:hover) that was the whole canvas, 34,000 elements for each of the 44 rules, twice while drawing. A row's rule
# looks at the rows alone.
CELL_AT = (".grid", ">.gw>.gx>.gy>.r", ">.gw>.gx>.gy>.r>.rr>.x", ">.gw>.gx>.gy>.r")
HANDLE_AT = (".wrap", ">.hds>.y", ">.hds>.x", ">.hds>.hd")
def under(at, when, state, p):
    box, row, col, any_ = at
    return [f"{box}{when}:has({row}{i}:{state}){{--{p}r:{i}}}" for i in range(H)] + [f"{box}{when}:has({col}{i}:{state}){{--{p}c:{i}}}" for i in range(W)] + (
        [f"{box}{when}:has({any_}:{state}){{--{p}v:1}}"] if p == "h" else [])

page_css = (lbl.header("paint/build.py", "paint/docs/ARCHITECTURE.md") + "\n" +
            lbl.section("Palette, registered properties and page layout") + "\n:root{" +
            "".join(f"--p{v}:{c};" for v, c in enumerate(PALETTE)) + "}") + f"""
@property --pal{{syntax:'<integer>';inherits:false;initial-value:1}}
@property --s{{syntax:'<number>';inherits:true;initial-value:1}}
@property --rv{{syntax:'<integer>';inherits:false;initial-value:-1}}
@property --go{{syntax:'<integer>';inherits:true;initial-value:0}}
@property --L{{syntax:'<integer>';inherits:true;initial-value:-1}}
@property --W{{syntax:'<integer>';inherits:true;initial-value:-1}}
@property --d{{syntax:'<integer>';inherits:true;initial-value:0}}
@property --C{{syntax:'<number>';inherits:true;initial-value:0}}
@property --g{{syntax:'<integer>';inherits:true;initial-value:0}}
@property --ws{{syntax:'<integer>';inherits:true;initial-value:0}}
@property --wj{{syntax:'<integer>';inherits:true;initial-value:0}}
@property --wp{{syntax:'<integer>';inherits:true;initial-value:0}}
@property --seen{{syntax:'<integer>';inherits:true;initial-value:0}}
""" + "".join(f"@property --{n}{{syntax:'<integer>';inherits:false;initial-value:{iv}}}\n" for n, iv in
              [("tdx", 0), ("tdy", 0), ("rw", 0), ("fox", 0), ("foy", 0), ("tgi", 0), ("held", 0), ("who", 0), ("mv", 0), ("pub", 0), ("qi", 0), ("lq", -1), ("fr", 0),
               ("fc", 0), ("dv", 0), ("hr", 0), ("hc", 0), ("hv", 0), ("qr", 0), ("qc", 0), ("qv", 0), ("or", 0), ("oc", 0), ("og", 0), ("mr", 0), ("mc", 0), ("pr", 0), ("pc", 0), ("pv", 0), ("ph", 0), ("pz", 0), ("fa", 0), ("fb", 0), ("wsh", 0), ("ar", 0), ("ac", 0), ("av", 0), ("br", 0), ("bc", 0), ("bv", 0), ("kc", 0), ("on", 0)]) + \
    "".join(f"@property --{n}{{syntax:'<number>';inherits:false;initial-value:0}}\n" for n in
              ["sx", "sy", "dx", "dy", "maj", "sg", "on1", "x0", "x1", "e1", "e2", "on0", "xl", "xh", "iny", "yc", "lo", "hi", "rr"]) + \
    "".join(f"@property --{n}{{syntax:'<number>';inherits:true;initial-value:0}}\n" for n in
              ["tx", "ty", "txd", "tyd", "tgx", "tgy", "tgl", "still"]) + f""":root{{--bg:#ebe5d8;--ink:#1d1b1a;--mute:#7c766c;--frame:#c9c1b1;--ck1:#ddd6c8;--ck2:#e9e3d6;--gw:{W * CELL}px}}
@media (prefers-color-scheme:dark){{:root{{--bg:#141312;--ink:#ece6da;--mute:#8d867a;--frame:#3a3732;--ck1:#262421;--ck2:#1d1b19}}}}
html,body{{margin:0;background:var(--bg);color:var(--ink)}}
body{{font:13px/1.5 ui-monospace,"SF Mono",Menlo,Consolas,monospace;min-height:100vh;display:grid;
  place-items:center;padding:28px 16px;box-sizing:border-box;overflow-x:clip}}
/* (While the page reads, the box around the canvas, .sig, is up to {GATES * SENT} px wider than it: past a phone's edge, and a phone
   makes the page as wide as what overflows it, hidden or not. So body clips; html has an overflow, or body's would be the window's) */
html{{overflow-x:hidden}}
main{{--s:min(1,calc((100vw - 32px) / var(--gw)));width:calc(var(--gw) * var(--s))}}
header{{display:flex;justify-content:space-between;align-items:baseline;gap:12px;margin:0 0 14px}}
h1{{font-size:12px;font-weight:600;letter-spacing:.14em;text-transform:uppercase;margin:0}}
header span{{color:var(--mute);font-size:12px;text-align:right}}
.stage{{height:calc({H * CELL}px * var(--s))}}
{lbl.section("GATES: when the next wave of reads may start", "the container around the canvas, .sig, narrows by SENT px once wave n has gone out: gate n is open")}
/* wave n's sentinel, /s.png?n, is asked for a frame after it, so it queues behind it: when it is there, so are the wave's answers,
   nearly. (Not in the same frame: a container's contents get their style after what is outside, so
   the sentinel went out first.) Then a second, /s.png?nb, and the gate opens when that one is there: a round trip more, in which the
   last answers come and are laid out, or their cells would ask for the next four colours too. In case one got lost another is asked for
   {AGAIN} s later (.again), which on a slow line queues behind the wave as well, and {LATE} s later it counts as there (.late). One box
   around the canvas, which takes the sentinels' widths by anchor-size(): with a box per gate, flex rows in each other, every layout
   of the canvas took five times as long. */
.stage{{position:relative;timeline-scope:--Cl}}
.sig{{position:absolute;left:0;top:0;width:calc({GATE}px{"".join(f" - anchor-size(--g{n} width,0px)" for n in range(1, GATES + 1))});
  container:gate/inline-size;transform-origin:0 0;scale:var(--s)}}
.sn{{position:absolute;left:0;top:0;display:grid;opacity:0;pointer-events:none}}
.sn>*{{grid-area:1/1}}
.sq{{position:absolute;left:0;top:0;height:0;container:sq/inline-size}}
.sq>.sn{{display:none}}
@container sq (width>{SENT // 2}px){{.sq>.sn{{display:grid}}}}
@keyframes go{{from,to{{--go:1}}}}
.sn u{{animation:go 0s 1ms forwards}}
/* the first one waits for the whole canvas to be parsed (.pal comes next): on a slow line or CPU there are frames before that, and it went out ahead of its wave */
.stage:not(:has(+.pal))>.a1>u{{animation:none}}
.sn .again{{animation-delay:{AGAIN}s}}
.sn u>i{{display:if(style(--go:1):block;else:none)}}
@keyframes late{{to{{width:{SENT}px}}}}
.late{{width:0;animation:late 0s {LATE}s forwards}}
""" + "".join(f".a{n}{{anchor-name:--a{n}}}\n.p{n}{{width:anchor-size(--a{n} width,0px)}}\n" for n in range(1, GATES)) + \
    "".join(f".b{n}{{anchor-name:--g{n}}}\n" for n in range(1, GATES + 1)) + "".join(f".q{n}{{width:anchor-size(--g{n - 1} width,0px)}}\n" for n in range(2, GATES + 1)) + f"""\
{lbl.group("The second look: only if reads were lost", "gate " + str(GATES) + " has no image: it opens 3 s after the last wave, if a canary is missing then (--lost)")}
/* Reads get lost, never sent, some hundred neighbours in the queue at a time: when Cloudflare ends a connection, or when
   Chrome refuses more. So every {CAN}th cell asks for a canary among each wave's probes, one in {CAN * K // len(WAVES) + 1} requests or more, /s.png?1c0 to ?{len(WAVES)}c{N - CAN}: one that
   was lost stays 0 px wide. .cl, after the canvas, is as wide as the narrowest, and .cl i
   stands at that distance in a scroller, so its view timeline tells gate {GATES}, outside, a frame later. */
@property --lost{{syntax:'<integer>';inherits:true;initial-value:0}}
.cl{{display:none;position:absolute;left:0;top:0;height:0;container-type:inline-size;visibility:hidden;pointer-events:none;
  width:min({SENT}px,{",".join(f"anchor-size(--c{n}-{k} width,{SENT}px)" for n, k in canaries)})}}
.cl>b{{position:absolute;left:0;top:0;width:{2 * SENT}px;height:1px;overflow:hidden}}
.cl>b>i{{position:absolute;left:100cqw;top:0;width:1px;height:1px;view-timeline:--Cl x}}
@keyframes lost{{0%,70%{{--lost:0;animation-timing-function:step-end}}70.01%,100%{{--lost:1}}}}
.b{GATES}{{animation:lost linear both;animation-duration:auto;animation-timeline:--Cl}}
.b{GATES}>.late{{display:if(style(--lost:1):block;else:none);animation-delay:3s}}
/* it is there from the last wave on, and only for 20 s if nothing was lost: its {len(canaries)} anchors are looked up at every layout of the canvas */
@keyframes gone{{to{{display:none}}}}
{gate(GATES - 1)}{{.cl{{display:block;animation:gone 0s 20s forwards}}}}
{gate(GATES)}{{.cl{{animation:none}}}}
{lbl.section("The canvas: one .c per cell")}
/* a cell never written shows the checkerboard behind it, so it can't be mistaken for colour 0 */
.grid{{width:var(--gw);
  background:repeating-conic-gradient(var(--ck1) 0 25%,var(--ck2) 0 50%) 0 0/{CELL}px {CELL}px;
  cursor:crosshair;user-select:none;-webkit-user-select:none;-webkit-touch-callout:none}}
.c{{position:relative;width:{CELL}px;height:{CELL}px;overflow:hidden}}
.c *{{pointer-events:none}}
{lbl.section("INPUT: press and drag", "a cell under the pointer while the grid is pressed takes the palette colour")}
/* --L, the colour painted in this page (-1: none), on .l inside each cell, holds for 1e7 s after the pointer leaves;
   the cell shows it at once, before the write. (The latch sits on a child of the element that decides it, --on on
   .c: a transition-delay from an if() on a value computed on the same element was sometimes left stale, and
   a cell on a fast stroke never took its colour.) */
.l{{--L:-1;transition:--L 0s 1e7s}}
.grid:active .c:hover>.l{{--L:var(--pal);transition-delay:0s}}
{lbl.group("Strokes: the cells between two frames' positions", "a fast stroke crosses several cells per frame; every cell on the segment from the last frame's position paints")}
/* the stroke's cell (--qr, --qc; --qv: 1 while drawing) and where a stroke's first segment starts (--or, --oc: the
   cell itself for the mouse, the cell the finger came down on for touch, whose first update comes past the slop) are
   set on .grid, by the mouse rules below or the touch handles; .gx holds a recent earlier position (--pr, --pc, --pv,
   below), and each cell paints if it is on the line
   between them: one cell per step along the major axis, the nearest (as Bresenham). All non-inherited: .c takes them
   with inherit, so nothing below it restyles. */
""" + "".join(under(CELL_AT, ":active", "hover", "h")) + f"""
/* the pressed cell (:active stays on it through the press) starts a mouse stroke's first segments */
""" + "".join(under(CELL_AT, "", "active", "m")) + f"""
.R,.Rv{{--hr:inherit;--hc:inherit;--hv:inherit;--mr:inherit;--mc:inherit}}
.grid{{--hr:inherit;--hc:inherit;--hv:inherit;--mr:inherit;--mc:inherit;--qr:var(--hr);--qc:var(--hc);--qv:var(--hv);
  --or:var(--mr);--oc:var(--mc)}}
/* the previous point: two latches, a and b, take turns following the stroke, swapping every {PHASE} ms (a clock
   that runs only while drawing). The one not following holds where the stroke was when it stopped following:
   1-2 frames ago. (A transition {"1 ms"} late failed: Chrome starts a transition only at a later frame, so a point
   that moves every frame replaced it each time and the "previous" point stayed at the stroke's start.) */
@keyframes ph{{0%{{--ph:0;animation-timing-function:step-end}}50%{{--ph:1;animation-timing-function:step-end}}100%{{--ph:1}}}}
.gw{{--qr:inherit;--qc:inherit;--qv:inherit;--qi:inherit;--or:inherit;--oc:inherit;
  animation:ph {2 * PHASE}ms infinite;animation-play-state:if(style(--qv:1):running;else:paused);
  /* the last handle that drew, 50 ms late, held while none does: another one's stroke is new (see --og) */
  --lq:if(style(--qi:0):-1;else:var(--qi));transition:--lq 0s if(style(--qi:0):1e7s;else:50ms)}}
.gx{{--qr:inherit;--qc:inherit;--qv:inherit;--qi:inherit;--or:inherit;--oc:inherit;--lq:inherit;--ph:inherit;
  --og:if(style(--qi:0):99;else:calc(4 + 95 * min(1,abs(var(--lq) - var(--qi)))))}}
/* a latch: the stroke's position while following (no delay; both follow while nothing is drawn, so a stroke never
   starts from the last one's end), -100 while holding (a 1e7 s delay holds the last
   position). Changing the target is what starts the hold and ends it: with the same target, a running hold
   carries on whatever its delay becomes. The phase is copied into --pz on .gx and read on .gy: an if() on the
   animated --ph itself in transition-delay was never recomputed (as with the cell clock's play state), and a
   style query on it restyled the whole grid every phase (100-700 ms frames). */
.gx{{--pz:calc(var(--ph));--fa:max(1 - var(--pz),1 - var(--qv));--fb:max(var(--pz),1 - var(--qv))}}
.gy{{display:grid;grid-template-columns:repeat({W},{CELL}px);
  --qr:inherit;--qc:inherit;--qv:inherit;--qi:inherit;--or:inherit;--oc:inherit;--og:inherit;--pz:inherit;--fa:inherit;--fb:inherit;
  --ar:if(style(--fa:1):var(--qr);else:-100);--ac:if(style(--fa:1):var(--qc);else:-100);
  --av:if(style(--fa:1):calc(var(--qv) * (1 + var(--qi)));else:-100);--br:if(style(--fb:1):var(--qr);else:-100);
  --bc:if(style(--fb:1):var(--qc);else:-100);--bv:if(style(--fb:1):calc(var(--qv) * (1 + var(--qi)));else:-100);
  transition-property:--ar,--ac,--av,--br,--bc,--bv;transition-duration:0s;
  transition-delay:if(style(--fa:1):0s,0s,0s;else:1e7s,1e7s,1e7s),if(style(--fb:1):0s,0s,0s;else:1e7s,1e7s,1e7s)}}
/* each row (.r, display: contents) works out which of its columns the line covers, [--lo, --hi], so a cell only
   compares its column: one cell per step along the major axis, the nearest (Bresenham's line, rounding half up).
   x-major rows hold a run, y-major rows one cell. 20 row computations a recalc instead of 480. */
.r{{display:contents;--qr:inherit;--qc:inherit;--qv:inherit;--qi:inherit;--or:inherit;--oc:inherit;--og:inherit;--pz:inherit;
  --ar:inherit;--ac:inherit;--av:inherit;--br:inherit;--bc:inherit;--bv:inherit;
  --pr:if(style(--pz:0):var(--br);else:var(--ar));--pc:if(style(--pz:0):var(--bc);else:var(--ac));
  --pv:calc(1 - min(1,abs(if(style(--pz:0):var(--bv);else:var(--av)) - var(--qi) - 1)));   /* 1: drawn by the same handle (0: the mouse) */
  /* with no previous point (a stroke's first frames, before a latch has held a point of it, or after "drawing"
     dropped for a frame) the segment starts at the origin: the pressed cell, or for touch the cell the finger came
     down on. A new handle's stroke always starts there, however late its first frame; one that drew before only within
     --og = 4 cells: it may be back from outside the canvas */
  --on1:calc(1 - sign(max(0,max(abs(var(--qr) - var(--or)),abs(var(--qc) - var(--oc))) - var(--og))));
  --sx:if(style(--pv:1):var(--pc);style(--on1:1):var(--oc);else:var(--qc));
  --sy:if(style(--pv:1):var(--pr);style(--on1:1):var(--or);else:var(--qr));
  --dx:calc(var(--qc) - var(--sx));--dy:calc(var(--qr) - var(--sy));
  --maj:sign(max(0,abs(var(--dx)) - abs(var(--dy)) + 0.5));--sg:sign(var(--dx) * var(--dy));
  --x0:min(var(--sx),var(--qc));--x1:max(var(--sx),var(--qc));
  --e1:calc((2 * (var(--rr) - var(--sy)) - 1) * var(--dx) / (2 * var(--dy) + 1 - abs(sign(var(--dy)))));
  --e2:calc((2 * (var(--rr) - var(--sy)) + 1) * var(--dx) / (2 * var(--dy) + 1 - abs(sign(var(--dy)))));
  --on0:calc(1 - min(1,abs(var(--rr) - var(--sy))));
  --xl:if(style(--sg:1):calc(var(--sx) + round(up,var(--e1),1));style(--sg:-1):calc(var(--sx) + round(down,var(--e2),1) + 1);
    else:if(style(--on0:1):var(--x0);else:1000));
  --xh:if(style(--sg:1):calc(var(--sx) + round(up,var(--e2),1) - 1);style(--sg:-1):calc(var(--sx) + round(down,var(--e1),1));
    else:if(style(--on0:1):var(--x1);else:-1000));
  --iny:calc(1 - sign(max(0,(var(--rr) - var(--sy)) * (var(--rr) - var(--qr)))));
  --yc:round(var(--sx) + (var(--rr) - var(--sy)) * var(--dx) / (var(--dy) + 1 - abs(sign(var(--dy)))));
  --lo:if(style(--qv:1):if(style(--maj:1):max(var(--xl),var(--x0));else:if(style(--iny:1):var(--yc);else:1000));else:1000);
  --hi:if(style(--qv:1):if(style(--maj:1):min(var(--xh),var(--x1));else:if(style(--iny:1):var(--yc);else:-1000));else:-1000)}}
/* .rr, one per row, has only what the cells need: in a row the line doesn't cross nothing changes, and its cells aren't restyled */
.rr{{display:contents;--lo:inherit;--hi:inherit}}
.c{{--lo:inherit;--hi:inherit;--on:calc((1 - sign(max(0,var(--lo) - var(--kc)))) * (1 - sign(max(0,var(--kc) - var(--hi)))))}}
.l{{--on:inherit;--L:if(style(--on:1):var(--pal);else:-1);transition-delay:if(style(--on:1):0s;else:1e7s)}}
.c:hover::after{{content:"";--pal:inherit;position:absolute;inset:0;z-index:3;pointer-events:none;
  box-shadow:inset 0 0 0 2px {lookup('--pal')},inset 0 0 0 3px #fff8}}
{lbl.group("Touch: handles", "a finger drag gets no :hover, but it scrolls the handle it came down on (docs/ARCHITECTURE.md, Touch)")}
/* a layer of handles over the canvas, one per cell: a scroller resting mid-content. Each reads its own offset (an
   anonymous scroll timeline, --tx/--ty: the drag) and, while off rest, names its publisher --drag: a box
   (cell index + 1) * {PUB} + {HD} + tx px wide and {HD} + ty px tall. .R, around the canvas, is sized by
   anchor-size(--drag) and .Rv decodes it, so the drag reaches every cell without a timeline-scope (960 animations
   on scoped timelines made every layout cost ~90 ms). A handle snaps to an area around its offset (u: nothing moves
   when the finger lifts) until the finger is off it (--who) and its offset has been still for {STILL} ms, then to rest (i).
   (By stillness alone, a finger that paused before lifting left the handle snapped to rest: the lift glided it there,
   and the stroke followed, a line back to its start.) */
.hds,.fo,.wh{{display:none}}
.wh{{position:absolute;left:0;top:0;width:600px;height:1px;overflow:hidden;visibility:hidden;pointer-events:none;
  --tgi:inherit;--held:inherit}}
.wh>i{{position:absolute;top:0;width:1px;height:1px;--tgi:inherit;--held:inherit;left:calc(var(--held) * var(--tgi) * 1px);
  view-timeline:--Wx x}}
@keyframes htx{{from{{--tx:{HD}}}to{{--tx:{-HD}}}}}
@keyframes hty{{from{{--ty:{HD}}}to{{--ty:{-HD}}}}}
@keyframes hgx{{0%,49.99%{{--tgx:1;animation-timing-function:step-start}}50.01%{{--tgx:0;animation-timing-function:step-start}}100%{{--tgx:1}}}}
@keyframes hgy{{0%,49.99%{{--tgy:1;animation-timing-function:step-start}}50.01%{{--tgy:0;animation-timing-function:step-start}}100%{{--tgy:1}}}}
@keyframes hdl{{from{{left:-40px}}to{{left:{2 * HD - 40}px}}}}
@keyframes hdt{{from{{top:-40px}}to{{top:{2 * HD - 40}px}}}}
.fo{{position:absolute;left:0;top:0;width:10px;height:10px;overflow:hidden;scroll-snap-type:both mandatory;
  visibility:hidden;pointer-events:none;scroll-timeline:--Fx x,--Fy y}}
.fo,.fo>i,.fo>i>b{{--tdx:inherit;--tdy:inherit}}
.fo>i{{display:block;position:relative;width:{2 * HD + 10}px;height:{2 * HD + 10}px}}
.fo>i>b{{position:absolute;width:10px;height:10px;scroll-snap-align:start;
  left:calc(({HD} - var(--tdx)) * 1px);top:calc(({HD} - var(--tdy)) * 1px)}}
@keyframes hwh{{from{{--who:600}}to{{--who:-1}}}}
@keyframes hfx{{from{{--fox:{HD}}}to{{--fox:{-HD}}}}}
@keyframes hfy{{from{{--foy:{HD}}}to{{--foy:{-HD}}}}}
.wrap{{position:relative;width:var(--gw);height:{H * CELL}px;overflow:clip;outline:1px solid var(--frame);
  box-shadow:0 12px 30px -18px rgba(0,0,0,.35)}}
/* a handle that moved in the last {STILL} ms (--drag) goes before one that stands still off rest (--idle) */
.R{{position:absolute;left:0;top:0;width:anchor-size(--drag width,anchor-size(--idle width,{HD}px));height:anchor-size(--drag height,anchor-size(--idle height,{HD}px));
  container-type:size}}
.Rv{{width:var(--gw);--rw:calc(100cqw / 1px);--tgi:round(down,var(--rw) / {PUB});--tdx:calc(var(--rw) - var(--tgi) * {PUB} - {HD});
  --tdy:calc(100cqh / 1px - {HD})}}
@media (pointer:coarse){{
  .c:hover::after{{display:none}}
  /* a tap: the finger's handle counts as the cell under it */
  """ + "".join(under(HANDLE_AT, ":active", "hover", "h") + under(HANDLE_AT, "", "active", "m")) + f"""
  .fo{{display:block}}
  /* --who: the handle (index + 1) under the finger, 0 with no finger down, for the handles, which come before
     .grid: .wh>i sits --held * --tgi px into .wh, and .hds reads its view timeline. (Not .wrap: its :has() rules make a
     restyle of it cost ~3 ms, and the animation restyles its element every frame of a drag.) --who isn't inherited,
     only passed on to the elements that need it: a finger going down or up restyles 4 elements per handle, not 8
     (--still stays 1 in a handle at rest) */
  .wh{{display:block}}
  .wrap{{timeline-scope:--Wx}}
  .hds{{animation:hwh linear both;animation-duration:auto;animation-timeline:--Wx;
    display:grid;grid-template-columns:repeat({W},{CELL}px);position:absolute;left:0;top:0;z-index:5}}
  .hd,.hd b,.hd em,.hd strong{{--who:inherit}}
  .hd{{display:block;width:{CELL}px;height:{CELL}px;overflow:scroll;scrollbar-width:none;scroll-snap-type:both mandatory;
    overscroll-behavior:contain;scroll-axis-lock:none;touch-action:pan-x pan-y;-webkit-tap-highlight-color:transparent}}
  .hd::-webkit-scrollbar{{display:none}}
  /* the content is hidden (it draws nothing): a full re-layerization, which every frame of a drag gets, cost a quarter */
  .hd>b{{display:block;position:relative;width:{2 * HD + CELL}px;height:{2 * HD + CELL}px;visibility:hidden;pointer-events:none;
    animation:htx linear both,hty linear both,hgx linear both,hgy linear both;
    animation-timeline:scroll(nearest x),scroll(nearest y),scroll(nearest x),scroll(nearest y)}}
  .hd em{{display:block;--tgl:max(var(--tgx),var(--tgy));--txd:var(--tx);--tyd:var(--ty);
    transition:--txd 0s {STILL}ms,--tyd 0s {STILL}ms}}
  /* --mv: moved in the last {STILL} ms. --still, snap to rest: not while moving, nor off rest with the finger down on
     this handle. --pub: 2 moving, 1 standing still off rest, unless the finger is down on another one, else 0 */
  .hd strong{{display:block;--mv:sign(abs(var(--tx) - var(--txd)) + abs(var(--ty) - var(--tyd)));
    --still:calc((1 - var(--mv)) * (1 - (1 - min(1,abs(var(--who) - var(--kk)))) * sign(abs(var(--tx)) + abs(var(--ty)))));
    --pub:calc(var(--tgl) * max(2 * var(--mv),1 - min(1,var(--who) * abs(var(--who) - var(--kk)))))}}
  .hd p,.hd s{{--pub:inherit}}
  .hd i{{position:absolute;left:{HD}px;top:{HD}px;width:{CELL}px;height:{CELL}px;
    scroll-snap-align:if(style(--still:1):start;else:none)}}
  .hd u{{position:absolute;left:0;top:0;width:{CELL + 80}px;height:{CELL + 80}px;
    animation:hdl linear both,hdt linear both;animation-timeline:scroll(nearest x),scroll(nearest y);
    scroll-snap-align:if(style(--still:1):none;else:start)}}
  .hd p{{position:absolute;left:0;top:0;width:0;height:0;margin:0;overflow:clip}}
  .hd s{{position:absolute;left:0;top:0;width:calc(var(--kk) * {PUB}px + {HD}px + var(--tx) * 1px);
    height:calc({HD}px + var(--ty) * 1px);anchor-name:if(style(--pub:2):--drag;style(--pub:1):--idle;else:none)}}
  /* a drag needs a handle off rest and the finger down; the cell it came down on starts its first segment */
  .grid{{--tdx:inherit;--tdy:inherit;--tgi:inherit;timeline-scope:--Fx,--Fy;
    animation:hfx linear both,hfy linear both;animation-duration:auto;animation-timeline:--Fx,--Fy;
    --held:sign(max(0,abs(var(--tdx) - var(--fox)) + abs(var(--tdy) - var(--foy)) - 0.01));
    --fr:calc(round(down,(var(--tgi) - 1) / {W}) + round(var(--tdy) / {CELL}));
    --fc:calc(mod(var(--tgi) - 1,{W}) + round(var(--tdx) / {CELL}));
    --dv:calc(var(--held) * (1 - sign(max(0,0 - var(--fr),var(--fr) - {H - 1},0 - var(--fc),var(--fc) - {W - 1},1 - var(--tgi)))));
    --qr:if(style(--dv:1):var(--fr);else:var(--hr));--qc:if(style(--dv:1):var(--fc);else:var(--hc));
    --qv:max(var(--dv),var(--hv));
    --or:if(style(--dv:1):round(down,(var(--tgi) - 1) / {W});else:var(--hr));
    --oc:if(style(--dv:1):mod(var(--tgi) - 1,{W});else:var(--hc));--qi:if(style(--dv:1):var(--tgi);else:0)}}
}}
{lbl.section("READ: the probe rows", f"a row is {UNIT} px * (stored value + 1) wide once the stored colour's probe has decoded, else 0, and leaves the next one the rest")}
/* .v0 is wider than any answer. .rd1, the first wave's probes, takes its width from that, and .v1 is what it leaves; in .v1, .rd2, the
   second's, shown once the first is out and has found nothing; and so on. The last row, .rd{GATES}, is the second look (gate
   {GATES}): all {K} once more, under fresh URLs. (Flex rows, not boxes that take a row's width by anchor-size(): every layout of the page
   goes over all of its anchored boxes, and with four in each cell a frame of a stroke took three times as long to lay out.) */
.v0{{position:absolute;left:0;top:0;width:{ROW}px}}
.v0,.v{{display:flex;flex-direction:row-reverse;align-items:start;height:0}}
.v{{flex:1 1 0;min-width:0;container-type:inline-size}}
.rd{{display:flex;flex:none;opacity:0;pointer-events:none;zoom:{UNIT}}}
.rd i{{display:block;flex:none}}
/* a canary (GATES, above) goes out with its wave, whether its cell still needs the wave or not: a picture could have its colours there early */
.cn{{position:absolute;left:0;top:0;display:block;opacity:0}}
""" + "".join(f".cn{n}{{display:none}}\n{gate(n - 1)}{{.cn{n}{{display:block}}}}\n" for n in range(2, GATES)) + \
    "".join(f".rd{n}{{display:none}}\n{gate(n - (n < GATES))}{{@container (width>{ROW - UNIT / 2:g}px){{.rd{n}{{display:flex}}}}}}\n" for n in range(2, GATES + 1)) + f"""\
/* the colour painted in this page if any, else the colour read (transparent if never written) */
.px{{position:absolute;left:0;top:0;width:{CELL}px;height:{CELL}px;--rv:calc(({ROW}px - 100cqw) / {UNIT}px - 1);
  background:if(style(--L:-1):{lookup('--rv')};else:{lookup('--L')})}}
{lbl.section("WRITE: a clock per cell and the writer documents", "every change of --L runs the clock for SETTLE ms, so each write gets a fresh slot")}
/* --W follows --L SETTLE ms late; the clock runs while they differ. (The test reads --d on a grandchild:
   on the element whose transition moved, animation-play-state isn't recomputed when it ends.) */
.k{{--W:var(--L);transition:--W 0s {SETTLE}ms}}
.q{{--d:calc(var(--L) - var(--W))}}
.t{{animation:ck 1000000s linear infinite;animation-play-state:if(style(--d:0):paused;else:running)}}
/* a cell's first writer loads only once the mouse is up: a document per newly painted cell, loaded mid-stroke, made
   frames of 100-500 ms and the stroke lost its corners. A selector, so only press and release restyle .t (passing
   "drawing" down to every cell's subtree cost more than the writers). A finger drag sets no :active: on touch
   screens the first writer waits {WAIT} ms after the first paint instead. --seen keeps it once shown. */
.q{{--wsh:calc(1 - min(1,abs(var(--L) + 1)))}}
.wrap:active .q{{--wsh:0}}
.t{{--wsh:inherit;--seen:if(style(--wsh:1):1;else:0);transition:--seen 0s if(style(--wsh:1):0s;else:1e7s)}}
@media (pointer:coarse){{.t{{transition:--seen 0s if(style(--wsh:1):{WAIT}ms;else:1e7s)}}}}
@keyframes ck{{from{{--C:0}}to{{--C:1000000}}}}
/* (Each writer holds a second one, its fallback content: Chrome loads it only if the first one's document fails.) */
/* slot --ws within writer --wn; the writer reads (colour, slot) from its size, which starts from its document's natural
   width: 0 (HANG, below). A hidden <object> never loads, so a cell gets its first writer when first painted, and the next
   one when the slots run out, or when a writer's document hangs */
@property --wn{{syntax:'<integer>';inherits:false;initial-value:0}}
.u{{display:if(style(--L:-1):none;else:block);--g:round(down,calc(var(--C) * 1000 / {TICK}));
  --ws:mod(var(--g),{SLOTS});--wj:round(down,calc(var(--g) / {SLOTS}));--wp:mod(var(--g),2)}}
.u object{{position:absolute;left:0;top:0;display:none;border:0;color-scheme:normal;
  width:calc-size(auto,size + {BASE}px + var(--L) * {UNIT}px);height:calc({BASE}px + var(--ws) * {UNIT}px)}}
""" + "".join(f".u object.w{j}{{--wn:calc(var(--wj){''.join(f' + var(--h{i})' for i in range(j))});"
              f"display:if(style(--seen:1):if(style(--wn:{j}):block;else:none);else:none)}}\n" for j in range(WRITERS)) + f"""
{lbl.group("HANG: a writer document that never comes", "--h0, --h1: 1 once the page has waited HANG s for that writer's document; the cell then takes the next writer")}
/* An <object> is {NOSIZE} px wide, plus what the page adds, until its document is there to the end. .o0 takes writer 0's
   width, and .n0, inside it, sets --h0 once that has stayed so for {HANG[0]} s, for good: --wn counts one writer more, and
   the next one, inside .n0, loads. (The box and the wait begin together: without @starting-style --h0 would be 1 at once.) The one that hangs stays: if it comes after all, it writes the same colour. (No
   load event can tell: a document that hangs fires none, and keeps the page from firing its own.) */
""" + "".join(f"@property --h{j}{{syntax:'<integer>';inherits:true;initial-value:0}}\n" for j in range(WRITERS - 1)) + \
    f""".u{{anchor-scope:{",".join(f"--o{j}" for j in range(WRITERS - 1))}}}
/* a document that fails, and its fallback too, leaves the fallback's own content, as wide: also a wait */
.u object>i{{position:absolute;left:0;top:0;width:{NOSIZE}px;height:0}}
""" + "".join(f".u .w{j}{{anchor-name:--o{j}}}\n" for j in range(WRITERS - 1)) + "".join(f"""\
.o{j}{{position:absolute;left:0;top:0;height:0;width:anchor-size(--o{j} width,0px);container-type:inline-size}}
.n{j}{{--h{j}:0;transition:--h{j} 0s 1e7s}}
@container (width>={NOSIZE}px){{.n{j}{{--h{j}:1;transition:--h{j} 0s {HANG[j]}s}}}}
@starting-style{{.n{j}{{--h{j}:0}}}}
""" for j in range(WRITERS - 1)) + f"""{lbl.group("Saving: a spinner under the writer, covered once its write has loaded", "it turns for 2 s from each slot (--wp), then stays still: 100 turning spinners made strokes drawn just after a big paint lose frames")}
.sp{{position:absolute;left:5px;top:5px;width:12px;height:12px;border-radius:50%;mix-blend-mode:difference;
  background:conic-gradient(#fff0,#fff);mask:radial-gradient(closest-side,#0000 55%,#000 60%);
  animation:if(style(--wp:0):spa;else:spb) .7s linear 3}}
@keyframes spa{{to{{rotate:1turn}}}}
@keyframes spb{{to{{rotate:1turn}}}}
{lbl.section("Palette picker and notes")}
.pal{{display:grid;grid-template-columns:repeat(16,1fr);gap:4px;margin:14px 0 0}}
.pal input{{position:absolute;opacity:0;pointer-events:none}}
.pal label{{aspect-ratio:1;border-radius:3px;cursor:pointer;box-shadow:inset 0 0 0 1px rgba(0,0,0,.12)}}
.pal input:checked+label{{box-shadow:0 0 0 2px var(--bg),0 0 0 4px var(--ink)}}
.pal input:focus-visible+label{{outline:2px solid var(--ink);outline-offset:4px}}
p{{color:var(--mute);font-size:12px;margin:16px 0 0;max-width:62ch}}
kbd{{font:inherit;border:1px solid var(--frame);border-radius:3px;padding:0 4px}}
/* --pal, the colour picked, isn't inherited but handed down, from main to the cells: inherited, each pick restyled all 40,000
   elements of the page, for a third of a second on a busy machine */
.stage,.sig,.wrap,.R,.Rv,.grid,.gw,.gx,.gy,.r,.rr,.c,.l{{--pal:inherit}}
""" + "".join(f"main:has(#pc{v}:checked){{--pal:{v}}}" for v in range(K)) + fill_css

# Writer j and its fallback; beside it, in the boxes that wait for its document, the next one. Each asks for its document under
# a URL of its own: Chrome's cache holds a second request for a URL back for 20 s while the first has no answer.
def writers(k, j=0):
    one = lambda q, inner: f'<object class=w{j} type=image/svg+xml data="/c/{k}/w{q}" title="cell {k}">{inner}</object>'
    return one(f"?{2 * j + 1}" if j else "", one(f"?{2 * j + 2}", f"<i class=w{j}></i>")) + (
        f"<div class=o{j}><div class=n{j}>{writers(k, j + 1)}</div></div>" if j + 1 < WRITERS else "")

# Cell k's rows of probes, one per wave and the second look, each inside the box that has what the ones before it found.
def reads(k, n=1):
    if n > GATES: return "<b class=px></b>"
    probes = (f"/c/{k}/r/2/{v}.png" for v in range(K)) if n == GATES else (f"/c/{k}/r/{v}.png" for v in WAVES[n - 1])
    can = f'<i class="cn cn{n}" style="content:url(/s.png?{n}c{k});anchor-name:--c{n}-{k}"></i>' if (n, k) in canaries else ""
    return can + f'<span class="rd rd{n}{" rt" if n == GATES else ""}">' + "".join(f'<i style="content:url({u})"></i>' for u in probes) + f'</span><div class="v v{n}">{reads(k, n + 1)}</div>'

cells = [(f'<div class="c y{k // W} x{k % W}" style="--kc:{k % W}"><div class=l><div class=v0>{reads(k)}</div><div class=k><div class=q><div class=t><div class=u><i class=sp></i>'
                + writers(k)
                + '</div></div></div></div></div></div>')
         for k in range(N)]
rows = "".join(f'<div class="r r{r}" style="--rr:{r}"><div class=rr>' + "".join(cells[r * W:(r + 1) * W]) + '</div></div>' for r in range(H))
hds = "".join(f'<i class="hd y{k // W} x{k % W}" style="--kk:{k + 1}"><b><em><strong><i></i><u></u><p><s></s></p></strong></em></b></i>'
              for k in range(N))
pal = "".join(f'<input type=radio name=pal id=pc{v} autocomplete=off{" checked" if v == 1 else ""}>'
              f'<label for=pc{v} style="background:var(--p{v})" title="colour {v}"></label>' for v in range(K))
note = ("Click or drag to paint; a spinning cell is still being saved." if args.fill else
        """Pick a colour, then click or drag to paint. A cell shows its colour at once and spins until the
browser has stored it; the picture survives reloads and restarts. Unpainted cells are checkered.""")
canvas = (f'<div class=wrap><div class=hds>{hds}</div><div class=R><div class=Rv><div class=grid><div class=fo><i><b></b></i></div><div class=wh><i></i></div>'
          f'<div class=gw><div class=gx><div class=gy>{rows}</div></div></div></div></div></div><div class=cl><b><i></i></b></div></div>')
html = f"""<!doctype html>
<html lang=en>
<meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>Dictionary Paint</title>
<!-- No JavaScript. Each cell is one compression dictionary Chrome keeps for this site. See build.py. -->
<style>{page_css}</style>
<main>
<header><h1>Dictionary Paint</h1><span>{W}×{H} · 16 colours · no JS</span></header>
<div class=stage>{sentinels()}<div class=sig>{canvas}</div></div>
<div class=pal>{pal}</div>
<p>{note}</p>
</main>
</html>
"""
lbl.check(html, "index.html")
open(f"{OUT}/index.html", "w").write(html)
print(f"{W}x{H}: index.html {len(html)/1e3:.0f} KB, w.svg {len(writer)/1e3:.0f} KB, data files {2*K}")
