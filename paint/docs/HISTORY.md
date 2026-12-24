# History: what failed

Dead ends and the lessons behind today's design, a line or two each: check here before proposing an idea. Headless
Chromium 141 then 153, local servers applying the same headers a static host would.

## 1. State that survives a reload (2026-10-12)

| Channel | Survives reload | Verdict |
|---|---|---|
| Root scroll position (written by scroll snap, read by scroll-driven animations) | yes | 48 bits (2²⁴ per axis, exact), per history entry; needs `overflow-anchor: none`. Survives a browser restart with session restore. |
| Nested scrollers, iframe scroll, iframe URLs, form control state | no | restored only on Back/Forward |
| Fractional or negative (RTL) scroll | — | whole pixels, same 2²⁴ range |
| HTTP cache as a timing channel | yes | 1 bit per URL, write-once, latency-dependent: too flaky |
| History entries + cross-document view transitions | partly | nothing script-free can traverse history |
| Geolocation permission | yes | 1 bit, set by the user |

## 2–3. Compression dictionaries (2026-10-12)

- The registration rules in `CLAUDE.md` came from failures: `no-store`/`no-cache`/`max-age=0` never register;
  random-byte image dictionaries lost ~75% of writes (the decoder cancels the load); reused write URLs failed every
  third round until `Vary: *`.
- K = 16, 256 and 4096 dictionaries per cell all read back with 0 errors, after a browser restart too.
- URLPattern `match="/r/*?k-*"` never matched (`*?` is an optional wildcard).
- An `if()` picking the write URL on the same element as the latched colour saw the pre-transition value (a palette
  change rewrote painted cells): it must sit on a child.

## 4. Cells as documents (2026-10-13 → 10-17, replaced 10-22)

- **Reads inside 480 frames:** ~7,700 requests in flight, past Chrome's limit, never sent or retried. Reads live in the
  top-level page.
- **Undo as Back/Forward** didn't persist: on history traversal Blink's MemoryCache serves every CSS-initiated fetch
  without reaching the network, so nothing registers; only `<link rel=compression-dictionary>` reaches the network,
  and its `media` is ignored.
- **16 hidden lazy iframes per cell** stalled after 59 cells (~1,000 frames per page, hidden or lazy). Never-shown
  `<object>`s take none.
- **The `<link>` write alone** was too slow: it waits for a main-thread idle period, ~30 s while the page probes.

## 5. Cloudflare (2026-10-14 → 10-17)

GitHub Pages can't set headers. Cloudflare's Shared dictionaries setting strips dictionary headers unless set to
passthrough (`selftest/` checks a host). `*.html` redirects and joined `_headers` values forced extensionless URLs and
non-overlapping rules.

## 6. Missing pixels on the live site (2026-10-18)

- Cloudflare ends each connection after ~10,000 requests (HTTP/2 `GOAWAY` after 10,011–10,039 streams; HTTP/3 close
  after 10,514); a load is ~9,000. HTTP/2: Chrome fails 200–500 queued requests with `ERR_FAILED`, never sent (a
  `SpdySession` race, `bugs/README.md`): 5–31 adjacent cells blank. HTTP/3: in-flight requests are retried over TCP
  (which marks HTTP/3 broken for the origin), queued ones are lost.
- Nothing on the page can keep a connection under 10,000 requests, so blank cells read again (`ARCHITECTURE.md#retry`).
- **When to retry:** a fixed delay is late or doubles a slow read; one sentinel after the grid fired 6–11 s early
  (re-sent requests queue behind it, 2,300–3,900 needless probes). A second sentinel requested once the first loads
  finished within 50 ms of the last first-pass probe.

## 7. Staged reads: built, not adopted (2026-10-18)

Colour 1 first, the other 15 only on a miss (an `<img>` probe is 0×0 pending, 16×16 failed). It passed every test, but
cost a round trip per non-1 cell and a later retry for hung probes: loads 26–33 s against 20–25 s for ~6% fewer
requests. Traps: `<img>` fetches under `display: none` (`loading=lazy` holds it back); a lost request can hang rather
than fail. The patch is `../survey/exp/patches/paint-staged-reads.patch` (against `59187f4`); it may pay for a
js-minus-js save area (a likely value per cell). The waves of four colours adopted on 2026-12-23 (§9) differ: a wave
starts for all cells at once, behind a sentinel, so no cell waits a round trip of its own, and lost requests are
looked for apart.

## 8. Drag to paint (2026-10-22 → 10-23)

- **A drag can't cross cell documents** (a press is captured by its frame), so input moved to the page and the cell
  documents went, and with them Back/Forward undo: page-latched colours would disagree with what Back restores.
- **A re-shown `<object>` keeps its document**, so writes need fresh URLs: slots from a per-cell clock.
- **`animation-play-state: if(style(--L: var(--W)))`** on the element whose `--W` transitions left clocks running
  forever: decide on a child, test on a grandchild.
- **Touch by summing 960 additive animations** on `timeline-scope`d timelines: ~94 ms per layout (consumers cost ~0.1 ms
  each wherever they sit). The dragged handle publishes an anchor size instead.
- **Previous point as a transition 1 ms late:** Chrome starts a transition only at a later frame, so it never caught up
  and every frame drew from the stroke's start ("huge hunks"). Two latches swapping every 10 ms now. Traps on the way:
  `transition-delay: if()` on an animated inherited value isn't recomputed; a held transition with an unchanged target
  carries on; a style query on the clock restyled the whole grid (100–700 ms frames); `--on` decided and used on the
  same element was sometimes stale. Headless tests with Playwright's awaited `mouse.move` never saw it: send moves
  through CDP every 4 ms.
- **Writers loading mid-stroke** made 100–500 ms frames (a `.wrap:active` selector holds them); passing "drawing" into
  every cell cost more. A hundred spinners turning for 28 s cut the next stroke's corners: 2 s now.
- **Touch was never smooth:** 966 composited layers re-layerized every frame, 8–12 fps (`ARCHITECTURE.md#touch`).
- **Lifting a finger drew a line back to the start** (until 2026-12-22, on phones too). A handle was aligned to its rest
  area once still for `STILL` (100 ms), finger down or not; after a pause the lift glided it there over a few frames,
  still "held", and the stroke followed. A straight stroke hid it, a bent one got a chord. A handle now also waits
  for the finger to be off it (`--who`). `tools/touch.js` rested exactly 100 ms, so it failed at random.
- **Quick strokes painted only their first cell** (until 2026-12-22): the last stroke's handle, still off rest, kept the
  drag from the new one (`ARCHITECTURE.md#touch`). The first fix of the line above, waiting for any finger to be up, made
  it worse on a phone: 100 ms apart, 5 strokes painted 10, 0, 1, 0, 0 cells of 13 (before it 11, 0, 0, 0, 0 with 5–6 stray
  cells; now 7–12).
- **Test flakes** (2026-10-23, load 6–28): strokes timed in ms cut corners and left gaps when frames were long; paced by
  the page's frames since 2026-12-22 (`tools/strokes.js`).
- **Spinners that never ended** (until 2026-12-22): a write whose request was lost was never asked for again, and the
  paint was gone at the next reload (`ARCHITECTURE.md#lost-writes`). It also ended ~1 test run in 20 on a busy machine: in
  the one traced, a cell had moved on two slots of one colour and the second image never finished. That one wasn't
  reproduced: not by resizing ~8,000 writers around their first load (a missed restyle isn't it). A retry covers it if
  the request hung.

## 9. Hung writers, waves of reads, cheaper strokes (2026-12-23)

- **A writer document that never answers** left its cell unsaved for good. Tried, and why not:
  - Hiding the `<object>` and showing it again asks for nothing: it keeps its load. So a second element, with a URL of
    its own.
  - SMIL's or the document's load events: a document that hangs fires none, and holds back the page's own, so SMIL
    clocks in the page don't start either.
  - `frame-sizing` (a frame as big as its content) is behind a flag in Chrome 153. An SVG document's natural size isn't.
- **`@starting-style` before the rule it should win over does nothing** (the same specificity: the later one wins):
  every first paint loaded all three writers. No check saw it, since every write was saved; `tools/drops.js` now
  counts the documents.
- **Waves of reads** (`ARCHITECTURE.md#reading-the-page`), what went wrong on the way:
  - A sentinel shown in the same frame as its wave was requested before it: containers' contents get their style after
    what is outside.
  - One sentinel per wave opened the gate a little early, the first one far too early on a busy machine, where the page has
    frames before the canvas is parsed: 500 to 1,400 requests more than the 4,800 needed. Two in a row now, the first once the canvas
    is there (2026-12-24). It showed in `drops.js`, which lost "the 501st to 600th read" and one day hit another wave's.
  - Looking twice at every blank cell cost as many requests as the first pass saved. Canaries tell whether anything
    was lost.
  - Canaries as a row of their own after each wave, with the URLs of ones among the probes, didn't measure the same
    load: zoomed to fit they were 0 px, and they went out first. Anchors on the ones among the probes do.
  - An invisible sentinel beside the canvas lay over its last column and took the presses there: over 8 px of it since
    the first retry (2026-10-18), over all of it with four gates.
  - The box around the canvas starts 40 px wider than it, and on a phone the page was 13 px wider than the screen until the
    last wave: `overflow-x: hidden` on `body` is the window's, and a phone sizes the page by what overflows it all the
    same. `body` clips it now. (The finger checks of `paint-touch`, which measure the page at once, found it.)
  - One gate per wave as flex rows in each other, and a probe row's width read by an anchored box: with four of each,
    a layout of the canvas took four times as long. Now one gate box and flex rows
    (`ARCHITECTURE.md#reading-the-page`).
  - Canaries inside the row of probes went out only where a cell still needed the wave: a picture with its first
    colours in those columns would have had none in the later waves.
- **What a stroke's frame cost** (`BENCHMARKS.md`). `.wrap:active:has(.y5:hover)`, one rule per row and column, twice
  (`:active` too), had every restyle of `.wrap` look at all 34,000 elements for each of 88 rules. Child combinators
  from `.grid` down to the cell bound the search. The picked colour, `--pal`, was inherited from `html`: each pick
  restyled the page. And each frame of a stroke restyled all 480 cells, though it crosses a row or two: an element
  between row and cell that takes only what the cells need stops it.

## 10. Wrong colours when zoomed out (2026-12-24)

Since the writers of 2026-10-22, a cell painted in a window zoomed out to 90% or less could be saved in another colour, and
nobody saw it before a reload: the page shows the colour that was picked. Changing the zoom of an open page did
the same to cells saved long before, with nothing painted (237 writes in 17 changes with 96 cells painted, 151 of them wrong).
Pictures saved wrong stay so: the store holds the wrong colour.

- **Why**: colour and slot reached the writer as the size of its `<object>`, 1 px a step, and Chrome makes that a whole number of
  device pixels, each more than a px when zoomed out (`ARCHITECTURE.md#zoom`). The colour read, an image 1 to 16 px wide, had it
  too: at 67% colour 0 came back as 1, at 25% colours 0 to 2 as 3. And the self-test page, which wants exact widths, came to no
  verdict at 90% and 50%.
- **No check saw it** because every one ran at 100% or as a phone. `tools/zoom.js` runs at 25%.
- **`--force-device-scale-factor` isn't the browser's zoom**: Chrome doesn't go under 0.5 with it. The checks use an extension of
  one line (`chrome.tabs.setZoom`), which also changes the zoom of an open page.

## Ideas not tried

- **Undo** without history entries: one level per cell is cheap (latch the previous colour); more needs value stacks.
- **Slop compensation for touch**: add back the first movement's direction, latched.
- **Packing**: `zoom: 17^j` on cell j's probes, so one row reads several cells as one number.
- **A save area for js-minus-js** (`../COMPARISON.md`), with the scroll register (48 bits) as a superblock.
- **Save codes**: copyable text generated from RAM and parsed back by a font, for more than ~500 bytes.
