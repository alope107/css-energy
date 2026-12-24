# Architecture

The canvas keeps no state in the page. Each cell's colour lives in Chrome's compression-dictionary store, a
per-site store the browser keeps on disk for Compression Dictionary Transport (`Use-As-Dictionary`,
`Available-Dictionary`, `Content-Encoding: dcz`). CSS writes it by loading files and reads it by loading probes. The
host only serves static files with fixed headers.

## The store

- A response with `Use-As-Dictionary: match="<URLPattern>"` that is fresh-cacheable becomes a dictionary for later
  requests matching the pattern. Its key is (match pattern, destinations), not its URL: loading another file with the
  same pattern replaces it. That replacement is the write.
- A later request matching the pattern carries `Available-Dictionary: :<sha-256>:`. A `dcz` response starts with a
  40-byte header (8 magic bytes, then the SHA-256 of the dictionary it was compressed with); Chrome decodes it only if that is the
  dictionary it advertised. Otherwise the request fails (`ERR_UNEXPECTED_CONTENT_DICTIONARY_HEADER`).
- Limits (Chromium `services/network/shared_dictionary`): `kDictionaryMaxCountPerNetworkContext = 1000` per profile,
  and `cache_max_count_per_site() = cache_max_count_ / 2`, so 500 per top-level site. Every frame under one top-level
  page shares that site's 500.
- Dictionary transport needs a secure context: HTTPS, or `http://localhost`.

## A cell

Cell k owns the path namespace `/c/k/`. `_redirects` maps every cell's URLs to shared files, so the site has 16
dictionaries, 16 probes and one writer page however many cells there are:

```
/c/:k/w     /w.svg    200      the cell's writer
/c/:k/r/:v  /r/:v     200      probes
/c/:k/d/:v  /d/:v     200      dictionaries (written as d/<v>.png?<slot>)
```

`_headers` matches the **request** path, so each cell gets its own pattern from the placeholder:

```
/c/:k/d/*     Use-As-Dictionary: match="/c/:k/r/*"   Cache-Control: public, max-age=31536000   Vary: *
/c/:k/r/*     Content-Encoding: dcz   Cache-Control: no-store   Vary: accept-encoding, available-dictionary
/c/:k/w       Cache-Control: no-cache
/s.png        Cache-Control: no-store
```

- `d/v.png` is a valid 1×1 PNG with a unique `tEXt` chunk: valid, because an image load that fails to decode is
  cancelled before Chrome stores the dictionary; unique, because the bytes are the value.
- `r/v.png` is a (v+1)×1 PNG, zstd-compressed against `d/v.png`.
- `Vary: *` on dictionaries keeps Blink's memory cache from serving a reused write URL without a network request.

## Reading (the page)

For each cell the page holds 16 probes, `<i style="content:url(/c/k/r/v.png)">`. Only the probe for the stored value
decodes; a failed probe is 0 px wide. So a row of them is 10 × (value + 1) px wide (`zoom: 10`: Zoom, below, says
why), and 0 for a cell never written.

They go out in waves of four colours. The four rows, and a fifth for the second look (Retry, below), are nested flex
rows: row n's probes take their width from a box of 170 px, box n gets what they leave, and the next row is inside
it, shown only while that is still all of it.

```css
.v0       { position: absolute; width: 170px }
.v0, .v   { display: flex; flex-direction: row-reverse; height: 0 }
.v        { flex: 1 1 0; min-width: 0; container-type: inline-size }              /* .v1 beside .rd1, in .v0; … */
.rd       { display: flex; flex: none; opacity: 0; zoom: 10 }                     /* a row of probes */
.rd2      { display: none }                                                        /* inside .v1 */
@container gate (width < …) { @container (width > 165px) { .rd2 { display: flex } } }   /* gate 1 open, no answer yet */
.px       { --rv: calc((170px - 100cqw) / 10px - 1); background: if(style(--rv: 0): var(--p0); …) }   /* in .v5; an <integer> */
```

- **Fewer requests.** A cell that has its colour asks for no more: 4, 8, 12 or 16 probes, 10 on average over the 16
  colours (a cell never written still takes all 16). And 1,920 requests at most are in flight, not 7,680. Both count:
  the main thread is busy throughout a load, and among other things walks all the images still loading after every
  layout (Blink's `UpdateImagePrioritiesAndSpeculativeDecodes`). `BENCHMARKS.md#the-canvas` has the times.
- **Flex rows, not anchors.** The rows' widths were read with `anchor-size()` until 2026-12-23, by boxes placed beside
  them. Every layout of the page goes over all anchored boxes, dirty or not, and with one more per wave in each of 480
  cells a stroke's frame took three times as long to lay out. Flex rows that don't change cost nothing.
- **Gates.** Wave n + 1 may start once gate n is open. `.sig`, the container around the canvas, is 8 px wider per gate
  than the canvas. Wave n's sentinel, an 8×1 image, `/s.png?<n>` (no-store), is requested right after the wave, at the
  same priority: it loads once the wave has gone out. Then a second one is, `/s.png?<n>b`, and when that has loaded
  `.sig`, which stands after the sentinels and takes the second ones' widths by `anchor-size()`, gets 8 px narrower. Each
  sentinel but the first is in a box as wide as the one before it, and asked for once that is there. (Until then
  sentinels were flex items beside the canvas, and lay over its last column.)
- **Why two.** The first comes a little before the wave's last answers are laid out, and a cell without its answer when
  the gate opens asks for the next four colours too. A round trip later nearly all have theirs (`BENCHMARKS.md#the-canvas`).
- **A sentinel is asked for a frame after its wave** (a 1 ms animation). In the same frame it went out first: a
  container's contents get their style after everything outside it, so the cells' probes came last. The very first also
  waits for `.pal`, the element after the canvas (`.stage:has(+ .pal)`): on a slow line or CPU the page draws frames
  before the canvas is parsed, and that sentinel went out ahead of its wave.
- **A lost sentinel.** After 10 s the page asks for another, `/s.png?<n>a`, and after 45 s it counts as loaded.
- A picture appears by groups of colours, not from the top down.

The reads must live in the one top-level document. When each cell's own document read its probes, 480 frames put
about 7,700 requests in flight at once, Chrome rejected the excess before sending them, and those cells read blank. A
single document's loader throttles itself.

Each probe URL is fetched once per document, so the page reads each cell once per load, and once more if reads were lost.

### Retry

A probe can fail outright, not just answer "no". Cloudflare ends every connection after about 10,000 requests (HTTP/2:
`GOAWAY` with last stream 19999; HTTP/3: a close with `H3_NO_ERROR` and no `GOAWAY`), and a load is 5,000 to 8,000.
When the HTTP/2 `GOAWAY` arrives, Chrome retries the streams the server refused but fails a few hundred requests it
had queued with `ERR_FAILED`, never sent and never retried ([crbug 355006326]; the cause is in `SpdySession`,
`bugs/README.md`). The HTTP/3 close retries in-flight requests over TCP and loses the queued ones. Either way about
5–30 cells read blank after such a load on the live site; locally, over HTTP/1.1, never.

Chrome itself also refuses reads now and then, on any host: once in 12 reloads on a busy machine, 229 requests of 15
neighbouring cells failed with `ERR_INSUFFICIENT_RESOURCES`, never sent (2026-12-22). The same retry reads them, seconds
after the page's load event, so a harness has to wait for the colours, not look once.

A blank cell can't tell a lost answer from "never written", so until 2026-12-23 every blank cell read again, 16 more
requests each (an empty canvas: 15,360 in all). Now the page notices whether anything was lost:

- **Canaries.** Requests are lost in runs, neighbours in the queue. So every 12th cell has one more image among each
  wave's probes, `/s.png?<n>c<k>`, which every host has: one request in 49. If one isn't there after the last wave,
  reads were lost. (They go out whether or not their cell still needs the wave: a picture can have its first colours
  just there.)
- `.cl`, after the canvas, is as wide as the narrowest canary (`min()` of their `anchor-size()`s), so 0 px if one was
  lost. A box inside it stands at that distance in a scroller, and its view timeline carries that out to gate 5 as
  `--lost`, a frame later: the gate's box comes before the canvas, and can't take the anchors' sizes itself. `.cl` is
  there only from the last wave on, and for 20 s if nothing was lost.
- With `--lost` on, gate 5 opens 3 s after the last wave, and every cell still blank shows its fifth row, `.rt`: 16
  probes `/c/k/r/2/<v>.png` (another `_redirects` rule onto `r/<v>.png`, inside the dictionary's `match`). The 3 s are
  for what Chrome re-sends after a `GOAWAY`.
- A run shorter than 49 requests can miss every canary. Of the 12 cells it touches, those whose colour is in that wave
  (3 on average) then stay blank until the next load. None was seen that short (200–500 on the live site, 229 above).

`tools/goaway.js` runs loads over a server that ends its connections as Cloudflare does.

[crbug 355006326]: https://issues.chromium.org/issues/355006326

## Painting

The page owns the input and the display; small writer documents do the writes (cell documents failed: `HISTORY.md`
§8).

### Input and display

```css
.l                       { --L: -1; transition: --L 0s 1e7s }           /* the colour painted in this page */
.grid:active .c:hover>.l { --L: var(--pal); transition-delay: 0s }      /* .l: the cell's one child */
.px { background: if(style(--L: -1): <the colour read>; else: <colour L>) }
```

- Pressing anywhere on the grid makes it `:active`; every cell the pointer enters while it is takes the palette
  colour. A click is a one-cell drag. The colour shows in the frame the pointer reaches the cell, before any write.
- The latch: leaving the cell starts a transition back to -1 with a 1e7 s delay, which holds the colour; the next
  paint of the cell starts one with no delay.
- `.px` shows `--L`, else the colour read, else nothing: a cell never written shows the grid's checkerboard, so it
  can't be mistaken for colour 0.
- The grid is one document because a press is captured by the frame it starts in: when cells were `<object>`
  documents, a drag that began in one never reached the others (`:hover` stayed on the first, in the page too).

### Strokes

Chrome delivers about one pointer position per frame, so a stroke faster than a cell per frame (~1,300 px/s at 60 Hz)
would leave gaps. The page draws the line from a recent earlier position to the current one instead:

```
.grid  --qr/--qc/--qv     the stroke's cell and "drawing" (mouse: :has(:hover) rules; touch: the handles)
  .gw  --ph               a clock, 0/1 every 10 ms, running only while drawing
    .gx  --pz, --fa/--fb  the phase copied; which latch follows
      .gy                 latches a and b (--ar/--ac/--av, --br/--bc/--bv); the grid of cells
        .r  --lo/--hi     per row (display: contents): the columns of this row on the line
          .rr             --lo/--hi and --pal only: a row whose own didn't change stops the restyle here
            .c  --on      lo ≤ my column ≤ hi
              .l  --L     the latch: on → the palette colour (a child: see below)
```

- `.grid` holds the stroke's cell as numbers, `--qr`/`--qc`, and `--qv` = drawing: for the mouse 20 row and 24 column
  rules, `.grid:active:has(>.gw>.gx>.gy>.r5:hover) { --hr: 5 }` (on touch screens the same on `.wrap` for a tapped
  handle). By children only: at each restyle of the element it is on, a `:has()` looks at every element it could
  match, and as `.wrap:has(.y5:hover)` (until 2026-12-23) that was the whole page for each of 88 rules, on every move
  of the mouse. For a touch drag the handles' drag, below. `--or`/`--oc` is where a stroke's first segments start,
  before a latch holds a point of it: the pressed cell for the mouse (`:active` stays on it, read by the same rules
  with `:active`), the cell the finger came down on for touch (the first update comes past the slop), the latter only
  within 4 cells (after a frame where "drawing" dropped, it isn't the start).
- **The previous point.** Two latches take turns: while one follows the stroke (no transition) the other holds
  (target -100, a 1e7 s delay keeps its last value); they swap every 10 ms. The holding one is 1–2 frames old. Both
  follow while nothing is drawn, so a stroke never starts from the last one's end.
- **Each row** works out which of its columns are on the line from the previous point (or the origin, if there is
  none and it is within 2 cells) to the current one: Bresenham's line, one cell per step along the major axis, the
  nearest, rounding half up. x-major rows hold a run, y-major rows one cell. A cell compares its column with its row's
  `[--lo, --hi]`: 20 row computations a recalc instead of 480.
- All of these are registered `inherits: false` and taken with `inherit`, so a stroke frame restyles the 20 rows, the
  cells of the rows whose `--lo` or `--hi` changed, and nothing under them but in a cell that changes colour. (Until
  2026-12-23 all 480 `.c`.) The palette colour, `--pal`, comes down from `main` the same way: inherited, each pick
  restyled the page's 34,000 elements.
- **Why two latches** (HISTORY.md §8): a single "1 ms late" transition never catches up, since Chrome starts a
  transition only at a later frame. The phase reaches a latch's `transition-delay` as a copy made on the parent (an
  `if()` on the inherited animated `--ph` isn't recomputed), and a latch switched back to "follow" needs a different
  hold target, or its running hold carries on. A style query on `--ph` would restyle the whole grid every 10 ms.
- **Decide on the parent, latch on the child.** A `transition-delay: if(style(--on: 1) …)` on the element that
  computes `--on` from values that change through transitions upstream was sometimes left stale: a cell got its
  colour target with a 1e7 s delay and never showed it (most of a fast stroke missing, intermittently). `.c` computes
  `--on`; its child `.l` takes it with `inherit` and holds `--L`. The writers' `--seen` latch is split the same way
  (`--wsh` on `.q`, the latch on `.t`), as is the cell clock (`--d` on `.q`, the play state on `.t`).
- `tools/e2e.js` checks lines that jump 6 cells at a time, and a turning stroke sent like a real mouse: a move every
  4 ms through CDP without waiting for each (Playwright's `mouse.move` waits, which spaces moves a frame or more
  apart and hid the bug), which must stay within 1.5 cells of its path and reach its corners. The strokes are paced by
  the page's frames, not the clock (`tools/strokes.js`): the pointer never gets more than a cell past the last frame.
  Timed at 900 ms, the turning stroke failed on a busy machine, where one frame can take as long.

### Writes

Each cell holds three writer `<object>`s, `/c/k/w`, `/c/k/w?3` and `/c/k/w?5`, each in a box beside the one before it
(Lost writes, below), all hidden until the cell is first painted in this page; an `<object>` never shown creates no
frame and loads nothing, so a page that paints nothing loads no documents. The first writer appears once no stroke is
being drawn (`--seen` keeps it): a document loaded per newly painted cell mid-stroke made frames of 100–500 ms, and
the stroke lost its corners. A shown writer is sized `(60 + 10 L) × (60 + 10 slot)` px, and reads both from its viewport:

```css
:root { --L: calc((100vw - 60px) / 10px); --s: calc((100vh - 60px) / 10px) }       /* registered <integer>s */
i.w   { content: if(style(--L: 0): if(style(--s: 0): url(d/0.png?0); …); …); anchor-name: --a0 }
b     { background: <colour L>; width: calc(min(1px, max(anchor-size(--a0 width), …)) * 22) }    /* 0 until loaded */
```

The writer is an SVG document with the HTML in a `foreignObject` (Lost writes says why). The relative URL resolves under
`/c/k/`, so one 42 KB file serves every cell, and `_headers` makes it cell k's
dictionary. A document fetches each URL once, so writing a colour the cell held earlier needs a URL the writer hasn't
loaded: the slot.

- **The clock.** Each cell has a paused animation of `--C` (seconds). `--W` follows `--L` 50 ms late (a transition
  delay), and the clock runs while they differ, so each change advances it at least 50 ms (measured: 50–150 ms).
  The slot is `floor(C / 40 ms)` mod 64: every change moves to a slot the writer hasn't used, about 1.75 slots per
  change. Within the 50 ms the slot may step twice; each step is a fresh URL of the same colour.
- **Writers.** After 64 slots the next writer takes over (`--wj`), a fresh document with fresh URLs: about 36 changes
  per writer, 110 per cell per page load. After the third, the cell's spinner stays: unsaved until a reload. Every
  shown writer is one of Chrome's ~1,000 frames per page; a writer once shown keeps its frame (hiding an `<object>`
  keeps its document).
- **The gate's form matters.** `animation-play-state: if(style(--L: var(--W)): paused; else: running)` on the
  element whose `--W` transitions failed: Chrome recomputes animation properties from the base style, and a
  transition ending doesn't restyle them, so some clocks ran on forever. The working form computes
  `--d: calc(var(--L) - var(--W))` on a child and tests `style(--d: 0)` on a grandchild, from inherited values.

### Zoom

The colour and the slot reach the writer as a length, and so does the answer of a read: layout is the only way from a page
to a document inside it, or from an image to CSS. But an embedded document is a whole number of *device* pixels large, and
an image at least one wide. At 25%, the least zoom Chrome has, a device pixel is 4 px. So a step of such a number is 10 px
(build.py `UNIT`): off by a whole device pixel, it still rounds to itself.

- With 1 px a step (until 2026-12-24) a cell painted below 100% looked right and could be saved in another colour: 12 of 96
  cells at 90%, 70 at 33%, 72 at 25%. Changing the zoom of an open page did it to cells saved long before: their writers read
  another number, and wrote it. Reads were wrong at 67% and less, for the lowest colours. At 100% and up a device pixel is
  at most a px, and nothing was off.
- **Nothing else crosses.** An embedded document sees its size and the `color-scheme` of its `<object>`, one bit. A document
  per colour, with the colour in its URL, would need no number, but every one shown is one of the page's ~1,000 frames.
- **Pages opened before** give their writers 22 to 37 px, and get the same `w.svg`: up to 50 px it reads the old way. A page's
  reads are its own: the answers, `r/v.png`, didn't change, `zoom` widens them. (A page of the new build whose host goes
  back to an older one saves nothing more: no colour there is as wide. Its spinners stay.)
- The gates and canaries compare lengths too, sentinels of 8 px against 4: 2 device pixels at 25%, exact in layout units. The
  stroke's cells are numbers set by rules, not lengths.

`tools/zoom.js` paints all 16 colours at 25%, changes the zoom before and after they are saved, and reads them back at 25% and
100%.

### Lost writes

A write's request can be lost like a probe's (Retry, above). Until 2026-12-22 nothing asked again: the spinner stayed and
the paint was gone at the next reload. Now:

- **A lost image.** Chrome loads each `url()` in a stylesheet once: switching it off and on asks for nothing, whether it
  failed, hung or loaded. (A restyle sometimes asks for a failed one again, never for a hung one.) So the writer has three more images, `d/<L>.png?<n>r<slot mod 4>`, each in a container as wide as the
  widest image before it and loaded only while that is 0 px. Image n waits until `--w<n>`, which follows (colour, slot)
  8, 30 or 120 s late, has caught up; a new change starts the wait again. The waits grow so that a slow connection isn't
  sent more and more. Four slots a retry, not 64, keep the file small: a URL could only repeat after two losses of one
  colour in one cell.
- **A lost document.** Each writer `<object>` holds another, `/c/k/w?2`, as its fallback content: Chrome loads it at once
  if the first one fails, and never otherwise.
- **A document that hangs** (never answered, or cut off without an end; since 2026-12-23) fires no event, and the
  page's own load event waits for it too. But the page's layout can tell: an `<object>` takes its width from an SVG
  document's natural size, and until there is one it is 300 px wide.
  - The writer's root is `width="1em"` with `font-size: 300px`, and a `<style>` on its last line makes that 0. So the
    `<object>`'s automatic width is 300 px until the document is there to its end, then 0, and the page adds the size
    it wants the writer to read: `width: calc-size(auto, size + 60px + var(--L) * 10px)`.
  - `.o0`, beside writer 0, takes its width with `anchor-size()` and is a container; `.n0`, inside it, latches `--h0:
    1` once that has been 300 px or more for 15 s. Writer 1 is inside `.n0`, and the writer shown is the clock's plus
    `--h0`, so it takes over, a fresh document with a URL of its own. (With the same URL Chrome's cache holds the
    second request until the first has an answer, 20 s at most: `HttpCache::Transaction::AddCacheLockTimeoutHandler`,
    read, not measured.) Writer 2 is inside writer 1's box, after 60 s there. If all three hang, the spinner stays.
  - The writer that hangs stays shown: if its document comes after all it writes the colour the cell has now, as the
    next one does.
  - `@starting-style` starts the wait when the box appears: without it `--h0` would be 1 at once. It must come after the
    `@container` rule, which has the same specificity: before it, a first paint loaded all three writers.
  - A document that fails and whose fallback fails leaves an `<i>` of 300 px as the `<object>`'s width: also a wait.
  - It costs a normal write nothing: one document and one image, as before.

`tools/drops.js` loses requests in each way and checks that every cell is saved and reads back.

### Saving indicator

The page draws a spinner (`mix-blend-mode: difference`, visible on every colour) under the writer. The writer's
square is as wide as its write's image makes it: 0 px until the dictionary file has loaded, which is when it registers,
so the spinner shows through until then. Each slot restarts the spinner (`--wp`, the slot's parity
between two identical keyframes); it turns for 2 s, then stays still until covered (a hundred spinners turning for
28 s after a big paint cost the next stroke its frames). A reload before it disappears
can lose that paint, and once a reload ~50 ms after it disappeared read the old colour (`tools/e2e.js` waits 500 ms).

### Touch

A finger drag gets no `:hover` and only a passing `:active`, so touch screens (`@media (pointer: coarse)`) use the
scroller handles css-physics had until 2026-12-23 (`git show 8423020:css-physics/docs/ARCHITECTURE.md`, Touch), with a
different way to collect them:

```
.wrap                     position: relative; overflow: clip
  .hds                    the handles, one per cell, over the canvas
    .hd > b > em > strong > i (rest area), u (follow area), p > s (publisher)
  .R                      width/height: anchor-size(--drag, else --idle); container-type: size
    .Rv                   --tgi, --tdx, --tdy decoded from 100cqw / 100cqh
      .grid > .fo, .wh, .gw > .c …
```

- A handle `.hd` is a scroller resting mid-content (3000, 3000). The gesture latches to the handle under the finger;
  its offset from rest is the drag in grid px (Chrome maps it through the page's `scale`), read by the handle's own
  anonymous `scroll()` timelines as `--tx/--ty`. `scroll-axis-lock: none`, `overscroll-behavior: contain`: drawing
  never scrolls the page.
- **Publishing.** While off rest (step keyframes: 0 within 0.6 px of rest) the handle names its publisher `s`
  `anchor-name: --drag`. `s` is `(index + 1) × 8192 + 3000 + tx` px wide and `3000 + ty` px tall, inside a 0×0
  `overflow: clip` box so it doesn't stretch the scroller. `.R`, after the handles in tree order, is sized by
  `anchor-size(--drag)` (3000 × 3000 with no drag), and `.Rv` reads the numbers back from container units. The
  numbers then reach `.grid` and the cells as the mouse's do.
- **Why not sum timelines.** The first build gave `.grid` one additive animation per handle and axis, on timelines
  hoisted with `timeline-scope`, as css-physics did for its ≤ 64 bodies. With 960 of them every layout took ~94 ms
  (mini PC, leased): scoped timelines consumed by animations cost about 0.1 ms each per layout, wherever the
  consumers sit (20 row elements of 48: 75 ms; `timeline-scope: all`: 24 ms). Named or anonymous timelines consumed
  inside their own scroller cost nothing measurable. Publishing brought a forced layout to ~3 ms.
- **Still slow: a touch drag runs at ~8–12 fps** (leased, headless and headed). On a touch screen (high DPI) every
  scroller is composited: the handles make 966 layers (a scroll layer and a contents layer each) against 4 for the
  mouse. Every frame of a drag ticks scroll-driven animations, which re-layerizes the whole page (`Layerize`, ~60 ms
  a frame; with no animations in the handles, 10 ms a stroke). 480 bare scrollers with animations re-layerize
  cheaply; this page's don't, for a reason not found (not the canvas, the probes, the spinners, the scale, content
  size or layer order). Hiding the handles' content cut it to a quarter. Fewer, larger handles would cut it further
  (half the handles: a quarter of the cost) at the price of knowing less exactly where a stroke starts. Not tried: one
  range input over the canvas per finger, which gives the finger's place without a scroller (`../../shared/py/fingers.py`,
  what css-physics and css-fps use now).
- **Finger down**: the follower `.fo`, a snap container whose snap area sits at the drag, re-snaps after every layout
  except while a scroll gesture is active (`touch-snap-defer` in `../../engine/`), so `--held` is "`.fo` lags".
  A stroke needs `--held` and a handle off rest.
- **Which handle.** `--held` and the handle's index live in `.Rv`, after the handles, so they get them another way: `.wh > i`
  sits `--held × index` px into a 600 px scroller, and `.hds` reads its view timeline (scoped to `.wrap`) as `--who`: the
  handle under the finger, 0 with no finger down. (Read by `.wrap`, each frame of a drag restyled it: ~3 ms, for its
  `:has()` rules. `--who` isn't inherited, and `--still` ignores it in a handle at rest: a finger going down or up
  restyles 4 elements per handle, not 8.)
- **Back to rest.** A handle snaps to an area around its current offset (`u`, which follows the offset) until its offset
  has been still for 100 ms (`--txd`, a copy 100 ms late) and the finger isn't down on it, then to its rest area (`i`).
  Stillness alone isn't enough: Chrome defers a re-snap to the gesture's end and then glides it, still "held", so a pause
  before the lift drew a line back to the start. A lift while moving keeps the handle where it is (no snap motion) until
  it has been still. A handle back at rest unnames its publisher, so the jump to rest is never drawn. A fling stops
  within 40 px (the follow area's margin).
- **Two handles off rest.** A stroke begun before the last one's handle is back finds that handle still publishing, and the
  re-snap that would take it back is deferred while the new finger is down. The last one in the document would win, and
  the new stroke paint only its first cell. So a handle that moved in the last 100 ms publishes as `--drag`, one that
  stands still as `--idle`, and one that stands still while the finger is down on another not at all; `.R` takes `--drag`
  first. `--qi`, the handle that draws, is part of the latched previous point: a line never joins two handles' strokes.
- The finger's cell, `start row + round(tdy / 22)` and `start column + round(tdx / 22)`, is the stroke position; the
  start cell is the origin, since the first scroll update comes only past the touch slop, often a few cells on. A new
  handle's stroke starts there however late its first frame; the same handle's (back from outside the canvas) only within
  4 cells. `--lq` remembers the last handle that drew.
- A stroke trails the finger by the touch slop (~15 px in desktop Chromium's emulation, ~8 dp on Android): about a
  cell at phone scale, in the stroke's first direction. Taps paint through the hover rules (the handles carry the
  cells' row and column classes).

## URLs

Every page URL is extensionless (`/c/k/w`). Cloudflare redirects `*.html` to the extensionless path; a redirect inside
a 200 rewrite would leave the `/c/<k>/` namespace. (The writer was `w.html`, served at `/w`, until 2026-12-23; `w.svg`
is named in the rewrite, and its type, `image/svg+xml`, comes from the extension.)

The change was tried across a deploy, the old site swapped for the new one behind one address (2026-12-23): a tab opened
before it goes on painting and saving, with the new writers (they read the same sizes); the new page asks again for a
writer the old one had cached (`no-cache`); and one that got the old HTML writer all the same writes nothing with it,
since its `<object>` is 300 px too wide, and saves with its next writer after 15 s.

## Capacity

500 entries per site × log₂K bits per entry, with K probes to read a cell (each probe is an equality test, so
reading can't be cheaper than K). The host's file limit caps K at half its file count (Cloudflare Workers: 20,000
files per version on the free plan).

| K | Per cell | 500 cells | Probes per read |
|---|---|---|---|
| 16 (this canvas) | 4 bits | 250 B | 16 |
| 256 | 8 bits | 500 B | 256 |
| 4096 | 12 bits | 750 B | 4,096 |

## Feeding a CSS machine

The read already ends as a registered `<integer>` (`--rv`), so a machine's read port can take it the way
js-minus-js reads anchor sizes: nest the port under the reader, or give it `anchor-size()` of the probe row.

- Values arrive asynchronously, over seconds: wait on a ready flag (row width > 0). Format every cell once on first
  run so that 0 always means "not loaded yet".
- Read once per page load into machine RAM, and write back. In-page writes from a register: a child with
  `mask-image: if(style(--w: 0): url(…/d/0.png); …)` under a latched parent, limited to one fetch per URL per
  document. More writes need fresh URLs (the cells' slots: a clock that moves on every change) or fresh documents
  (the cells' writers, three per cell).
