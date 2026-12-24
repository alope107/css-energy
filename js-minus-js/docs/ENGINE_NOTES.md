# Engine notes: Chrome, Blink and HarfBuzz behaviour this project depends on

Observed on headless Chromium 153, Linux, `--no-sandbox --disable-gpu`; some may be bugs. Code and docs cite these
**by number**: never renumber. `make engine-check` (repo root, `../engine/README.md`) re-checks the notes marked
*(probe: `id`)*; run it after a Chrome upgrade. *(measured)*: measured when found. *(unverified here)*: from earlier
chats. "survey NN": the chapter of `../survey/chromium/` with the source-level evidence.

## CSS values and custom properties

1. **`@container style()` never matches a calc()-computed `<integer>` ≥ 256** (a literal 256 matches). Keep dispatch
   values (mode, token, variant id, lexer class) below 256; split larger ids. Also negatives, `style(--v: var(--w))`,
   and `style(--g)` at a calc-computed initial ≥ 256; `style(--v: calc(N))` works around it, and `if(style())` is
   unaffected (survey 03). *(probe: `style-int-256`)*
2. **A calc()-computed registered `<integer>` crossing `var()` keeps 6 significant digits**: 1048575 serializes as
   `1.04858e+06`, reads back in `calc()` as 1048580, and a plain `--y: var(--x)` into another registered `<integer>`
   is invalid at computed-value time (initial value, silently). Literals keep all digits. So words crossing `var()`
   are signed, |v| < 2^19 (`gen_css.py`). Precisely: `%.6g`, except integers ≤ 999,999 exact; literal and animated
   `<integer>`s keep int32 (survey 03). *(measured 2026-10-14; probe: `var-6-digits`)*
3. **Registered numbers are doubles; an `<integer>` serializes as int32.** Floats are only in `<length>`, scroll
   offsets and layout (a register's value through a view timeline: |v| < 2^24). The DSL keeps |value| < 2^24
   (`cssgraph/ints.py`). (survey 03)
4. **Every new keyframe model walks every registered property with an `initial-value`** (~0.06 µs each): each
   transition restart (a latch's write → hold) or animation rebuild pays for all registrations; the steady state is
   free (survey 04; `../bugs/README.md` Performance). Temps share a pool of names (`ccpage5.py`) to keep the count
   down (4,832 `@property` rules on the editor page, 2026-12-16).
5. **Inherited properties that change every frame restyle the whole subtree.** Driver state is `inherits: false`. An
   earlier page with inherited routing properties: 167 ms per pass instead of 14. *(unverified here)*
6. **Identical elements share computed style through the matched-properties cache**, so replicated "hardware" must
   stay textually identical; any tree-scoped name (`anchor-name`, animation or timeline names, 153's
   `container-name`) disables it (survey 02).
7. **Rules selected by container query only cost where they match**, so per-(mode, token) variants win: a level
   evaluates only its own. *(measured)* But each rule still costs a test on every element it's tested against (a
   false `style(--x: v)` 0.8 µs, `style(--x)` 0.5 µs, a range query 1.7 µs: css-physics `docs/BENCHMARKS.md` §2),
   and every token level tests every variant rule (BENCHMARKS §4c). `and` stops at the first false test (left to
   right; nested `@container` innermost first): put the most selective test first. Over-specialising to 46 MB of CSS
   was slower.
8. **The `font` shorthand resets `font-variation-settings`** when declared after it. *(probe: `font-resets-fvs`)*

## Animations and timelines

9. **`animation-play-state` is read from the base style**: a pause driven by an animated flag is ignored.
   *(probe: `play-state-base`, the literal reading: an element's own animated flag in `animation-play-state:
   if(style(…))`)*
10. **An animation created paused doesn't reliably take its timeline's value.** Sources keep running; the chain is
    shown and hidden instead (`display: if(style(--ccgo: 1): …)`).
11. **A paused animation keeps its value after its timeline is detached.**
12. **An animation on an inactive timeline costs nothing**; an active pair costs every frame.
13. **An animation on every level of a deep chain restyled the chain per timeline update, ~3 ms per level.**
    *(measured)* The cause: a named-timeline lookup walks every ancestor per animation per restyle, O(depth²)
    (survey 04). Animate a few sources (per line, per 32 tokens) and let levels inherit.
14. **View-timeline registers update every layout pass; remembered sizes once per frame** (`memtree.py`).
15. **Chrome re-runs style and layout within a frame while view timelines are stale**: later passes already show
    next frame's counter. A frame-clocked scan gated its updates on a freshness flag (`--rbfresh`, until 2026-12-16);
    the scan now counts the passes themselves (112).
16. **When nothing changes, Blink stops re-running layout within the frame.** Saturate counters (`min(K, k + 1)`)
    so frames settle.
17. **A hidden element has no registers** (inactive animations, stale inherited values). Give it base values (a line
    past the text must read as spaces, `ccpage5.py`).
18. **A time-driven scan skips columns when frames are slow.** Lock scans to frames.

## Layout, DOM and parsing

19. **The HTML parser stops nesting at 512 elements; XHTML doesn't** (`display: contents` chains work ≥ 4,000 deep).
    *(probe: `html-nesting-512`)*
20. **`display: contents` levels avoid deep layout recursion**; `contain: strict` keeps the chain out of the CPU's
    per-frame layout.
21. **With a shared anchor name, `anchor-size()` reads the last element in tree order.** Compiler overlays override
    RAM leaves this way; only for cells the program never writes. *(probe: `anchor-last`)*
22. **A RAM leaf is a `content-visibility: hidden` element whose remembered width is the value.** Off-path decode
    nodes computing constants took style + layout from 70 to ~20 ms per pass, but only on passes where the channels
    don't change (see 41). *(measured)*
23. **A 0 s transition writes and a 1,000,000 s delay holds**: the "transition latch" of readback cells and RAM
    groups. It kept up to 200 burst writes without frames between. *(unverified here)*
24. **Run state is read with sibling selectors** (`#run:checked ~ …`), not `:has()`; reason unrecorded, likely
    `:has()` invalidation over 10k elements.

## HarfBuzz and fonts

25–33 are what the font CPU relied on (removed; its code last exists at commit `181cbb7`). The readback font
(`mkfont2.py`) still relies on 31.

25. **One Lookup can be referenced many times from the LookupList**, so one shaping runs S cycles. fontTools can't
    express it, hence `otl.py`.
26. **The OTS sanitizer rejects more than 16,384 subtables.** uharfbuzz (no sanitizer) loads such a font but never
    runs the lookups past the cap: at 531 per cycle × S = 32 the export lookup was dropped and every register read
    0, silently (2026-10-17). Keep S × subtables per cycle ≤ 16,384. The cap counts LookupList entries (survey 07).
27. **Input sequences are capped at 64 glyphs (backtrack and lookahead aren't), and a match consumes its whole input**, hence one lookup per broadcast. Two
    rules of one lookup with overlapping input spans can't both apply (the later-starting is skipped): two temp loads
    in one micro-cycle (`T3 := MDR`, `T1 := IMM`) or the two sign flags need a lookup each. One expression's digits
    can share a subtable, since each digit's span ends before the next digit's source (`cpu4.merge_digits`).
28. **HarfBuzz cost ≈ rules tried × context walk distance** (in buffer glyphs, hidden ones included: each a mark-set
    test, survey 07). Make state glyphs GDEF marks and use mark-filtering sets
    so each lookup sees only its cells (`cpugen.py`).
29. **Positions must line up exactly**: HarfBuzz is 16.16 fixed point, Chrome positions in whole device pixels (without subpixel positioning; headless Linux keeps fractions). One
    font unit = one device pixel, no glyph ≥ 32,768 device px, ratio found by resolution media queries (`zoomfix.py`).
30. **Shaping runs across span boundaries within a line**, so a span's width can depend on its neighbours; the
    state readback relies on it.
31. **A variable axis can switch lookup sets via GSUB FeatureVariations, and a GPOS kern can cancel a sentinel's
    width.** The readback font uses both (`mkfont2.py`).
32. **Not in any shipping browser**: the HarfBuzz WASM shaper; multicore (one document's style, layout and shaping
    share a thread; cross-site iframes get their own processes, css-physics `docs/BENCHMARKS.md` §5). A child can
    report back: SVG `<object>` children report their natural size every frame, across processes (survey 01). *(the
    WASM shaper: unverified)*
33. **avar2 can compute arbitrary two-input lookup tables** (Chrome 148+; Fontations had a perf bug ~axes³). Unused.
    *(unverified here)*
34. **A size container restyles its dependent subtree inside layout, every pass its size is dirty.** Trace category
    `disabled-by-default-devtools.timeline.invalidationTracking` shows `StyleResolver::ResolveStyle` instants: on the
    CPU page 98% were inside `Layout` (~1,300 per pass, under the readback readers) against ~48 in
    `Document::recalcStyle`. Keep what sits under a size container tiny. *(measured 2026-10-13)*
35. **A view-timeline subject may be absolutely positioned in its scroller** (`top` from container units); the
    timeline is active with no in-flow content under `overflow: hidden`. The registers work this way.
36. **`will-change: transform` on a large static pane stops root-layer re-recording** (~7 ms per frame from the CPU's
    per-pass invalidations; `#app` has its own layer). *(measured)*
37. **More than two issues per frame run on stale state**: 3 or 4 gave duplicate steps (1,555 and 3,323 instead of
    1,329) and garbage; 2 issues (3 passes per frame) are exact. *(measured)* The settle pass (38) is likely a
    ResizeObserver re-arm (RAM leaves after pass 2), or a post-layout `UpdateCounters()` layout (survey 01, 03).
38. **Blink doesn't always run the settle pass**: the CPU-only page mostly ran 2 passes per frame, the full page
    always 3, both correct. The trigger is `#cpu`'s `ScrollTimeline` style invalidation after the second shaping.
    Unexplained: 1,536 extra active view-timeline animations *removed* the third pass on the CPU-only page at no
    cost; a time-driven animation changed nothing (2026-10-13).
39. **The trace window must sit inside the run.** `trace.js` `RUN=1` traces from `RUNWAIT` ms after Run (default 8 s);
    idle frames past HALT flatter everything. FizzBuzz now compiles ~2.0 s and halts ~3.2 s after Run, so the default
    traces idle frames: time a longer program (a sample such as `primes`), or FizzBuzz with `RUNWAIT=2100` and 1 s.
40. **Every rendered anchor costs ~1.5 µs per layout pass**, read or not (Blink merges children's anchors into the
    containing block's anchor query: a reference per anchor per rebuilt ancestor fragment; only locked
    `content-visibility` or `display: none` stops it, survey 05). 32K anchored cells: 272 ms per frame, 137 ms without the unused ones' names.
    *(measured 2026-10-13)*
41. **A changing inherited custom property restyles the whole subtree below, every time**; redeclaring it constant
    one level down stops it only where the element's whole inherited custom-property set is unchanged (survey 02). A read block pushed down the RAM trees each pass resolved ~38,000 elements per
    pass at 16K (90 ms). Keep per-pass state `inherits: false` and off the ancestors of big subtrees. *(measured;
    qualifies 22)*
42. **A `display: none` subtree costs nothing per pass**, and a transition-latched property can show it for good on
    first write (`memtree.py` groups). Hidden elements aren't anchors, so `anchor-size(--n width, <fallback>)` reads
    the fallback. Traps: the latch delay also delays a static first 0 → 1 (always-on elements need
    `transition: none`), and `display: if(style(--x: 1))` doesn't match 2, so clamp summed flags.
    *(measured; probe: `anchor-hidden`)*
43. **An advance is at most 32,767 font units** (int32 16.16 px per glyph, saturating at 32,768 px; per glyph, not
    per span), so a 4-hex-digit span carries 15 bits; 16-bit addresses would need a
    second span.
44. **Enter in text directly inside a contenteditable host nests every later line** (`a<div>b</div>` →
    `a<div><br/><div>b</div></div>`; no CSS changed it). Hence an all-div initial program.
45. **Select-all then Delete, Backspace or Cut empties the host**, and new text goes straight into it. No guard
    element prevented that without breaking something else.
46. **Copying from a contenteditable writes every matched author rule into `style=""`**, and pasting such lines
    nests them. With no rule matching the line divs, pasted lines merge flat (except into an empty line).
    `plaintext-only` makes Enter insert `\n` instead of a div.
47. **Selected text is painted at GPOS-adjusted positions**: while the scan ran, a selection over line 0 painted
    shifted or not at all in 14–19 of ~105 frames. Hence scanning only after Run. *(measured)*
48. **With `white-space: pre`, pasted plain text and Shift+Enter insert `\n` inside the line**; otherwise paste
    splits into divs and Shift+Enter inserts `<br>`. `white-space-collapse: preserve-spaces` is unsupported in 153.
    Hence `nowrap` and `&nbsp;`.
49. **An inline `div` is a separate shaping run** (UA `unicode-bidi: isolate`), which the scan's GSUB chain can't
    cross. `unicode-bidi: normal` (or `all: unset`) fixes it.

## The network modem (`NET`, `net/server.js`)

50. **A quirks-mode page applies a same-origin stylesheet whatever its Content-Type**: `application/json`,
    `text/plain`, `text/html`, even `image/png`. A standards-mode or XHTML page applies only `text/css`, no
    Content-Type, or `application/x-unknown-content-type`. `X-Content-Type-Options: nosniff` still blocks it.
    (`StyleSheetContents::ParseAuthorStyleSheet`: lax iff quirks mode and CORS-same-origin;
    `CSSStyleSheetResource::CanUseSheet`.) The page is XHTML, which has no quirks mode; an HTML iframe without a doctype
    can read any same-origin answer as CSS this way (the modem's answers are in its documents now, HISTORY 70). *(measured 2026-10-19; probe: `quirks-lax-css`)*
51. **Responsive iframes carry a number from a child document to the page**: `frame-sizing: content-height` on the
    iframe, `<meta name="responsive-embedded-sizing">` in an HTML child. Chrome 153 needs
    `--enable-blink-features=ResponsiveIframes` and reads the meta's content as the allowed origins (`*`); 155 has the
    feature on and reads `allow-origins=*`. The modem has both metas; each version ignores the other's. The height is
    recorded at DOMContentLoaded and at load (or by script, `requestResize()`), not as the content changes: the child
    must load again to report again. Each report marks the iframe for layout, changed or not. It works cross-site,
    with the child in its own process. *(measured; probe: `responsive-iframe`)*
52. **The reported height is measured with the viewport the child document started with**, which is the iframe's
    height then (`LocalFrameView::NaturalSizeLayoutScope`, "consistent ICB"): content shorter than that reports the
    viewport, so a reported height never shrinks. The modem reports `100vh + mod(R - 100vh, 4096px)`, which grows the
    iframe by less than 4096 px to the next height that is R mod 4096, and the page reads it mod 4096. A document that
    isn't opted in clears the size (the iframe falls back to 150 px): `/net/reset.html`, past 2^24 px. *(measured)*
53. **An `<object>` or a lazy iframe fetches when first shown, and only then**: under `display: none` neither is
    fetched; showing it fetches; hiding and showing it again reuses the frame and fetches nothing
    (`HTMLPlugInElement::AttachLayoutTree`: "re-use it now. We do not want to reload the frame"); Firefox doesn't re-fetch
    either, WebKit does, and the spec's re-fetch is an open issue (`../../bugs/README.md`). So CSS fires each
    such element's request once. A 404 shows the object's fallback content. An SVG's natural size comes from its
    `width` / `height` attributes (`SVGSVGElement::IntrinsicWidth`), not from CSS. A non-lazy iframe is fetched even
    under `display: none`. Repeatable requests need a document that reloads itself: `<meta http-equiv="refresh"
    content="0">` reloads about 75 times a second beside an idle page. *(measured)*
54. **There is no `src()`: a CSS URL can't be computed**, so every URL the page can request is in its CSS. What CSS
    can choose is which one: `background-image: if(style(--x: v): url(…); …)` requests the chosen URL in each fresh
    document (with `Cache-Control: no-store`), while `@import` and `<link>` are fetched whatever their media.
    *(measured)*
55. **A same-process child gets few loads when the page's frames are heavy, and a cross-site child slows the page's
    frames.** (Measured with the font CPU's height-channel modem, superseded by 56.) Beside the CPU page the modem loaded about 3 times a second in process (the page at 11–13 frames/s,
    0.7–0.8 s per word). Cross-site (the page on 127.0.0.1, the modem on localhost: `net/server.js` rewrites the
    iframe's URL) it loads about 40 times a second in its own process, but the page dropped to 5–6 frames/s; still
    0.5 s per word, about 3 frames. Pacing the modem to 9 loads/s gave 14.5 frames/s but 1.06 s per word; layout
    containment around the iframe changed nothing. *(measured 2026-10-19)*
56. **A same-origin child's fragment scroll moves the page's scroll containers**: an iframe navigated to `x.html#t`
    scrolls its `overflow: hidden` ancestors on the page so that `#t` is in view. With `#t` as wide as the box and after a
    span R px wide, the box's `scrollLeft` is R (larger or smaller than before), and a scroll timeline reads it. This is
    the modem's answer channel: no flag (unlike responsive iframes, 51), 2 ms after the child's load. Facts:
    a cross-origin or `data:` child scrolls nothing; `<meta http-equiv="refresh" content="0">` to the same URL doesn't
    reload (alternate two URLs: 118 loads/s beside an idle page); the box may be `position: fixed; visibility: hidden`;
    `scrollLeft` is exact to 2^25 px, but a scroll timeline's registered integer is off by 2–4 above 2^24 (floats), so
    answers stay below 2^20; the fragment survives a redirect and a form GET (`action="x.html#t"`). From the user's
    XHTML-parent test (2026-10-16). *(measured 2026-10-20; probe deleted, in git history)*
57. **A quirks-mode `data:` child reads any CORS-enabled response as CSS**: a cross-origin `<link rel=stylesheet
    crossorigin>` applies whatever its Content-Type (JSON, `text/plain`, `text/html`) if the response has
    `Access-Control-Allow-Origin`; without `crossorigin` only `text/css` or none applies. A `data:` or `srcdoc` child
    can opt in to responsive sizing (51) when the page is http (an `about:blank` page matches no source list), also when
    reached by a form GET; each navigation resets the iframe to 150 px first, so answers below 150 read 150. `data:` URL
    navigations load up to between 2,030 and 2,050 KB. Trap: Chrome's memory cache hands a URL's earlier response to a
    later request in another CORS mode; give each probe its own URL. *(measured 2026-10-20; probe deleted, in git history)*
58. **Several modem children run side by side, paced by the page's frames**: beside the page running a `read()` loop
    (34 frames/s, 4.3 words/s), one more child doing its own round trips ran at 4.0–4.2 words/s and the page's own
    stayed at 4.0–4.2 (8.0–8.2 in all); three more: 3.6 each, 14.3 in all. A word takes about 8 page frames whichever
    child carries it. *(measured 2026-10-21, the extra children driven by a harness)* Built
    into the page (4 modems, 2 bytes each), a body takes half the time, not a quarter: the 4 modems' reloads cost the
    page a third of its frames (32 → 22 frames/s), and the CPU then works through 8 bytes per word (BENCHMARKS §16).
59. **A box that goes `display: none` keeps its scroll offset and gets it back when it shows again**
    (`PaintLayerScrollableArea`: saved into the element when the box is destroyed, restored when it is made again;
    `paint_layer_scrollable_area.cc` 173 / 219 in 153). A scroll timeline on it then reads the old offset at once. With
    the modems inside `#clk` (hidden by Edit), the last run's answers came back on Run and passed for the first word's
    (the gateway never saw it). Hence the modems' boxes outside `#clk`, never hidden; a hidden *child* (now the iframe's
    clip box, `.nclip`) only leaves its box nothing to scroll, which clamps the offset to 0. *(measured 2026-10-21)*
60. **A transition latch fed by a value that an animation changes didn't hold here**: `--nlive: min(1, var(--rreq));
    transition: --nlive 0s calc((1 - min(1, var(--rreq))) * 1000000s)`, with `--rreq` from a scroll-driven animation on
    the same element or inherited from its parent, followed `--rreq` back to 0 within the frame, where memtree's group
    latch (fed by registers) holds. A held register (`rlive`, zeroed by Edit like the others) latches instead.
    *(observed 2026-10-21, not reduced)*
61. **A document fetches a CSS image URL once**: `CSSImageValue::CacheImage` keeps the image it fetched, and the style
    engine caches image contents by URL per document (`StyleEngine::CacheImageContent`), so an `if()` that comes back to
    a branch it took before requests nothing, `no-store` or not. A request a document sends more than once needs a URL
    that changes: the modem's digit URLs carry a tag that every new word changes (its sequence bit) and the document's
    id. *(Blink source, 153; the modem's tags rely on it)*
62. **A navigation the server holds leaves the old document working**: while an iframe's next document (here its
    `<meta http-equiv="refresh" content="0">`) waits for the response, the old one stays, is laid out on resize and
    sends the requests its CSS chooses; the new one replaces it at commit. 20 s of waiting raised nothing. Each held
    navigation holds one of Chrome's 6 connections per host, so the gateway holds at most 4 per browser.
    *(measured 2026-10-22; `net/server.js`)*
63. **Each same-process child document costs its page two forced style + layout updates**: `Document::FinishedParsing`
    calls `UpdateStyleAndLayoutTree()`, and after the load, once the document lays out with `document.fonts.ready`
    still pending, `FontFaceSetDocument::FireDoneEventIfPossible` (a task posted by `DidLayout`) calls
    `UpdateStyleAndLayout()`. A child's update first updates its owner's document (`Document::UpdateStyleAndLayoutTree`),
    so on the CSS CPU page each is a style pass of the page between frames, 10–13 ms here (traces, the tasks' `posted
    from`: `html_document_parser.cc ScheduleEndIfDelayed`, `font_face_set.cc HandlePendingEventsAndPromisesSoon`). With
    4 modems, one document each per word, that was 8 updates and ~100 ms of the page's main thread per word, a third of
    it. A render-blocking stylesheet arriving after the parse (at once or 15 ms later) didn't skip the first.
    `visibility: hidden` on the iframe skips a third, the load event's (`Document::ImplicitClose` checks
    `View()->IsVisible()`). Hence two answers per document (ARCHITECTURE §3.8). *(measured 2026-10-22)*
64. **A `requestAnimationFrame` loop in the page runs the network programs ~1.5× faster**: `net_long` 6.7–6.9 s with a
    harness's rAF loop, 9.9–11.5 s without (FizzBuzz ~10–20%). In 2.5 s of trace Chrome ran 48 lifecycle updates with
    the loop and 34 without (99–142 `BeginMainFrame`s), for the same style work. The page has no script, so time it
    without one: `net/probe/pagenet.js` counts frames only with `FRAMES=1`.
    *(measured 2026-10-22)*
75. **Formatted text pasted into a contenteditable keeps its style attributes, and they beat author rules**: VS Code
    pastes `<div style="font-family: …; white-space: pre">` around a `<div>` per line, a web page a `<pre>` with
    highlighting spans, Google Docs `<p>`s in a `<b>`. With the editor's `.ed :not(div, br) { all: unset }` the pasted
    font and white-space still applied (inline style wins over a normal author rule): the line showed one way and the
    probe font read another, and every such paste gave a syntax error. `!important` beats the style attribute; `all`
    leaves `unicode-bidi`, and a `<pre>` (or a div, UA style) isolates: its text is a shaping run of its own, which a
    probe font's sentinel doesn't see. `unicode-bidi: normal !important` with it reads the paste as shown.
    *(measured 2026-10-23; tests/editor_input.js "paste formatted …")*
76. **Replacing many lines of a contenteditable costs one forced style and layout update per line, and positional
    selectors make each restyle all following siblings**: pasting 400 lines over 400 ran ~406 style recalcs, each over
    every remaining line and its `::after` (824, 822, … elements: the `.ed > div:nth-of-type(k)::after` rules), plus
    the probes the `:has(> … > div:nth-of-type(k))` rules hide: 4.3 s, and 24.9 s for 1,600 over 1,600. Rules inside an
    `@container style()` query that is false still do it (Chrome matches their selectors, and :has() still invalidates);
    leaving the probes' contents out (`content-visibility: hidden` while editing) cut a 200-over-200 formatted paste
    from 3.5 s to 1.2 s. *(measured 2026-10-23; BENCHMARKS §18)*
77. **A discrete animation of `anchor-name` on a view timeline names a box by where it shows**: `@keyframes` with
    `anchor-name: --r0`, `--r1`, … over ranges of view progress, run on `animation-timeline: view(block …)`, gives each
    `::before` / `::after` the name of the row it is laid out in, however deep its element is nested, and
    `anchor-size()` reads the animated name (a probe per row). It takes a layout to apply: the names are last frame's.
    A view inset of `calc(100% - X)` cuts the scrollport to a fixed X, so a scroller that grows doesn't move the
    progress of the rows above X. Measured in the editor: a sentinel's box (16px, the probe font's content area at
    16px) starts at its 24px row's top, and progress is `(X - top) / (X + 16)`; except a `::before` in a block that
    holds only inline content, whose progress put it 12px higher (line 0 alone in the editor read as no row) until a
    `display: block` `::after` put the inline content in an anonymous block. Positional selectors can name only an
    element's siblings, and each line a paste adds or removes restyles every one of them (76).
    *(measured 2026-10-23; readback/ui_rb.py; tests/editor_input.js)*
78. **A contenteditable's empty line needs its placeholder `<br>` rendered, and Tab always leaves it**: with
    `br { display: none }` an empty `<div><br></div>` has no caret position, so ArrowUp/Down skip it, a click can't
    land in it, and typing lines with blank ones between lost a blank (`display: contents`, `position: absolute`,
    `float`, `font-size: 0` on the `<br>` either hid it the same way or still broke the line). Rendered, it breaks the
    line, so a sentinel after it starts a second row: the editor's sentinels lead their rows instead. Shift+Enter writes
    `abc<br>def` (no trailing `<br>` once text follows), so a mid-line `<br>` can't be told from a placeholder by a
    selector. Tab: `KeyboardEventManager::DefaultTabEventHandler` moves focus unless the document is in design mode
    (script only); past the last element `FocusController` hands focus to the browser's UI, so the Tab key never
    reaches the editor's InsertTab command. *(measured 2026-10-24; Chromium 153 source; tests/editor_input.js)*
79. **A change an animation makes doesn't start a transition; a container query's does.** A latch held by
    `transition: --v 0s calc((1 - var(--g)) * 1000000s)` never held when `--v`'s change came from an inherited custom
    property that an animation (a view timeline register) drives: `getAnimations()` listed no transition, and the value
    followed at once. With the gate in a rule, `@container style(--g: 1) { .x { --v: …; transition-delay: 0s } }` over
    `--v: -1` and a 1,000,000 s delay, the transition starts and holds the last value (the editor scan's latches work
    this way, through `@container rbscan style(--rbscan: k)`).
    *(observed 2026-10-24, Chromium 153)*
80. **A positioned element outside a `contain: strict` subtree can anchor to an element inside it**: the console box
    (`position: absolute`, containing block the initial one) takes `anchor(--rbed top)` / `anchor-size(--rbed width)` of
    the editor inside `#app` (`contain: strict; will-change: transform`), and follows it. The other way round doesn't
    serve: a reader's anchors must be inside its containing block (the console box holds its leaves and its readers).
    *(observed 2026-10-24, Chromium 153)*
81. **A view timeline's progress counts relative positioning, not transforms** (scroll-animations-1 §3.1: "Transforms
    are ignored, but relative and absolute positioning are accounted for"): a `::before` with
    `animation-timeline: view(block)` in a line div moved down 100px by `position: relative; top: 100px` reads the
    progress of a box 100px lower (0.555 against its row's 0.870); moved by `transform: translateY(100px)` it keeps its
    row's. So an editor's lines can be moved with a transform (as the removed REPL did), not with `position: relative`: the
    rows' names (ENGINE_NOTES 77) followed the lines, and the probes read the wrong rows. The
    sentinels are inline `::before`s, and Chrome takes an inline subject's position to be its containing block's origin
    (the line div's), ignoring its own place and offsets, against the spec (bugs/chrome-view-timeline-inline-relative.html):
    so a row's name is its line div's position, which `position: relative` on the div moves.
    *(measured 2026-10-24, Chromium 153)*
82. **The CSS `inherit()` function isn't in Chromium 153**: `--x: calc(inherit(--x) + 1)` is invalid at parse time (the
    element keeps the inherited value). So a chain level can't read its parent's value of a property it writes, and the
    compile chain keeps its parity copies (`--s-<n>-A/B`, `--p-<n>-A/B`). *(measured 2026-10-24)*
83. **Creating an animation costs ~25 µs, and many animations on one element cost every paint ~O(n²)**: the compile
    chain's 24 line sources create 1,536 named-view-timeline animations each time the chain shows (~40 ms of the lexer's
    style pass; kept alive, the pass took 215 against 255 ms). The same 1,536 animations on one element (a single source
    for every line) made every paint lifecycle 170–280 ms (untraced self time). A walk up the tree for each animation's
    named timeline (`CSSAnimations::FindAncestorTimeline`, uncached, to the `timeline-scope` on body) was the first
    suspect, but a shallow source cost the same. *(measured 2026-10-24, Chromium 153; compiler/ccpage5.py, BENCHMARKS §21)*
84. **A glyph thousands of pixels wide makes every pass of the scan dearer**: a probe font whose sentinel carried two
    columns (W = (a − 31) + 96 (b − 31) px, up to 9,215 px, the width beyond an advance's 511 px from GPOS single
    adjustments and as many pair adjustments cancelling it on the next glyph) ran 2.4 style and layout passes per frame
    against 1.5, each layout 18.7 against 13.1 ms, so two columns a frame were slower than one (BENCHMARKS §21). Not the
    editor frame's scroll overflow (`overflow: visible` while running: 44 against 50 ms of layout), not the probes'
    height (sized at W / 64 px, LayoutUnits being 1/64 px: unchanged), not shaping (HarfBuzz 1.8 against 0.6 ms a frame).
    Headless Chromium keeps fractional glyph advances (ten 10.23 px glyphs: 102.25 px), but Linux desktop Chrome
    without subpixel positioning may not, so the probe font keeps whole pixels. *(measured 2026-10-24, Chromium 153)*
85. **A transition latch can't be overridden with its own hold target**: a cell holding a value has a transition to the
    hold's target pending (1,000,000 s delay); a new value equal to that pending transition's end value leaves it running
    (css-transitions-1: a running transition whose end value equals the after-change value is kept), so the held value
    stays. A reset to the hold's target did nothing; a reset to any other value works. *(measured 2026-10-24; the editor
    scan's cells, transition latches until 2026-12-16)*
86. **A custom property change on many visible inline elements is a layout**: setting `--lv` on the 512 shown latch cells
    at once (−1 → 0, no box depending on it) took a 210 ms layout; so did starting a held transition on each (−1 → −2,
    1,000,000 s delay, the value unchanged). One or two cells a frame cost little. And container-query rules that select
    many elements make them depend on the container's style: a `@container rbscan style(--rbreset: 1)` rule on the cells
    restyled all 1,536 every frame (`#app` changes every frame), +30% a compile. *(measured 2026-10-24, Chromium 153)*
87. **A decode tree restyles its paths, not the tree, when the off-path nodes' children come out equal.** Blink
    recalcs only the children of an element whose diff is `kInherited` (`ComputedStyle::ComputeDifference`,
    `ApplyComputedStyleDiff`), and each child's own diff decides whether to go on. With memtree's two parities and the
    address masked by the enable at every level, a read address changing at 16K cells restyled ~1,300 elements per
    update (inherited properties: two levels off the path), ~520 with non-inherited properties taken by explicit
    `inherit` (one level), out of ~17,500. An unmasked inherited address, or any inherited property every node reads,
    restyles every node (likely HISTORY dead end 35). *(measured 2026-10-24; exp/ram §1, restyles.js)*
88. **A paused animation's `animation-delay` picks a keyframe, exactly, in the same style update**: a discrete
    `<custom-ident>` animation, `animation: nm Ns linear paused both; animation-delay: calc(-1s * var(--i) - 0.25s)`,
    names the anchor `anchor-size()` reads. Every change rebuilds the keyframe model, so it costs ~N keyframes per
    change: 3–4× an `if()` over the same names at 4K–16K. *(measured 2026-10-24; exp/ram §1)*
89. **Nested `position: fixed` size containers chain layout → style inside one update**: a level's width is
    `anchor-size()` of a name chosen from the level above's `100cqw`, and 32 dependent reads come out exact in one
    forced update (~3 resolves per level, linear). Nested `position: absolute` levels can't: each level's containing
    block is the one above, and anchors outside it aren't acceptable (fallback). `100cqw / 1px` comes out a hair
    under an exact width: `round(down, …)` floors 255 to 254, so round to nearest. A size query on the level above
    makes a cheap name mux: one `@container (width >= a) and (width < b)` rule per high digit, so only that rule's
    `if()` is evaluated (10–25× cheaper than one two-level `if()` at 4K–16K). *(measured 2026-10-24; exp/ram §2)*
90. **A `content-visibility: hidden` leaf remembers both axes**: `contain-intrinsic-size: auto 1px auto 1px` keeps
    width and height separately (exact up to 2^20 px each), so a RAM leaf can hold two words. *(measured 2026-10-24;
    exp/ram §3, feasible.js)*
91. **A scroll offset is a latch written by snapping**: an `overflow: hidden` scroller with one snap area at `top: v`
    snaps to it while `scroll-snap-type` is on; with snapping off it keeps the offset while the area moves, and through
    `display: none` (59); a scroll timeline reads it. `ident()` (test flag) works in a registered `<custom-ident>`
    (`--n: ident("--c" var(--k))`, then `anchor-size(var(--n) width)`), where `anchor-size(ident(…))` itself crashes
    (bugs/README). *(measured 2026-10-24; exp/ram §3)*
92. **Chrome's DevTools server serves a directory**: with `--remote-debugging-port` and
    `--custom-devtools-frontend=file://<dir>/`, `/devtools/<path>` answers `<dir>/<path>`, read at each request
    (`ServerWrapper::OnHttpRequest`, `debug_frontend_dir_`; `remote_debugging_server.cc` sets it from the flag only for a
    `file:` URL). The type comes from the extension (`.html .css .js .mjs .png .gif .json .svg .avif`), else `text/plain`
    and a `LOG(ERROR)` "GetMimeType doesn't know mime type for: <name>", the path without its query, raw. A missing file
    is 200 with an empty body; a path with `..` comes back empty (`ReadFileToString` refuses it). The `Host` header must
    be an IP address or localhost (else 500); pages' `Origin` is checked only on WebSockets. `/json/new` takes PUT only
    (GET: 405); `/json/activate|close/<id>` take GET but ids are unguessable. node.css serves the page and its log this
    way. *(Chrome 153 source and probes, 2026-11-06; engine-check `devtools-log-css`)*
93. **`--log-file` is truncated at start and gets console messages with their source URL raw**: `--enable-logging
    --log-file=<f> --log-level=0` writes each line at once (a page reading `<f>` 14 ms later sees it). Console messages
    are logged at INFO (`LogConsoleMessage`; `LogJsConsoleMessages`, on by default on desktop) as `"<message>", source:
    <document URL> (<line>)`: a no-script page's CSP violation (an image its policy blocks) logs its own URL with the
    query's `{` `}` unescaped, where request paths have them percent-encoded. *(Chrome 153, 2026-11-06)*
94. **A document computes style once before its linked stylesheets load, and requests the images that style picks**:
    an inline `<style>`'s `background-image: if(style(--x: 1): url(a); else: url(b))` with `--x` from a linked sheet
    requested `b` in 89 of 91 loads, then `a` too. An `@import` at the top of the document's only sheet defers every
    rule until the import has loaded (0 of 134). A new document requests again a CSS image URL an earlier document
    fetched (91 of 91, a response with no cache headers): 61's once-per-URL is per document. *(measured 2026-11-06)*
95. **A page served as `image/svg+xml` whose root is XHTML's `<html>` runs like the `.xhtml` page**: the XML parser
    builds the same HTML elements; the editor, the compile chain and the CPU work (FizzBuzz, the network programs).
    node.css serves the page so, as DevTools types `.xhtml` as `text/plain`. *(measured 2026-11-06)*
96. **Meta refresh counts whole seconds**: `content="0.3"` refreshed every ~13 ms, as 0 (the HTML spec ignores the
    fraction). So a static document polls at 0 (as fast as it loads) or at 1 s or more. *(observed 2026-11-06)*
97. **declarativeNetRequest redirects chain**: a request a regex rule redirects is matched again, so rules can rewrite
    a URL in hops (here up to 8 path components merged per hop), within the network stack's 20 redirects. The
    substitution can change scheme and host, and applies to `<object>` and `<iframe>` navigations (resource types
    `object`, `sub_frame`). A `modifyHeaders` rule can set a response's `Content-Type` and remove `X-Frame-Options` and
    CSP. An unpacked extension loads in headless Chrome for Testing with `--load-extension`. *(probed 2026-11-06)*
98. **An `<object>` loads only once it's rendered, and keeps its frame when hidden**: `display: none` (its own or an
    ancestor's) and the object never requests its `data`. Shown, hidden and shown again, it loaded once in four
    showings: the frame stays, so a new load needs a new element. When its load fails (no such host) it shows its
    children (the fallback). *(probed 2026-11-06)*
99. **Line heights read a text a character at a time**: in a `<pre>` 1 px wide with `word-break: break-all;
    line-break: anywhere; white-space: break-spaces`, every character is on its own line, spaces included (without
    `line-break: anywhere` a space stays on the line before it); a newline is a forced break, not a line. With
    `line-height: normal` and a `@font-face` per character (`unicode-range`) whose `ascent-override` is `n%` at 100 px,
    the character's line is n px tall, exactly, and `-webkit-line-clamp: k` makes the box as tall as its first k lines.
    A content script's stylesheet can declare `@property`, and a `<head>` it shows, absolutely positioned and sized
    with `anchor-size()` of the `<pre>`, is a container its `::before` reads with `100cqi`. A public page's request to
    127.0.0.1 is blocked ("Permission was denied … `loopback` address space") unless `LocalNetworkAccessChecks` is off.
    *(probed 2026-11-06, api.github.com and httpbin.org)*
100. **A frame can grow its URL a byte at a time through its fragment**: an `<object data="#.x">` in
    `x.html?u=abc` asks for `x.html?u=abc#.x`, and a `declarativeNetRequest` regex rule sees the fragment and can
    redirect to `x.html?u=abcx` (one hop). Chrome refuses a frame URL only when two of its ancestors have it (one is
    allowed: the frame's own document, `navigation_request_unittest.cc`), and each step's URL is new. Through 300
    nested frames a probe URL of 74 bytes with `% & ' / ? { } |` came out intact, apart from the escapes a query
    makes (`'` → `%27`). Nesting costs grow with depth: ~10 ms a level at depth 20, ~130 ms at 260 (1 px objects, a
    loaded machine), as every new frame's lifecycle walks the tree. A frame whose viewport is set by its object's size
    can read its depth (`100vw`) and a value its ancestors pass down (`100vh`), live. *(probed 2026-11-28)*
101. **The routes to a URL that a path, userinfo or host carries end early**: Linux follows at most 40 symlinks in a
    path (`ELOOP`; the DevTools server then answers an empty 200), so a path of symlinks to `.` holds 40 components.
    A subframe whose URL has credentials loads only if its parent's URL has the same ones
    (`NavigationRequest::CheckCredentialedSubresource`), so a chain can't change its userinfo. The DevTools server
    accepts any `*.localhost` Host (`net::IsLocalHostname`), but hosts are lowercased. *(Chrome 153 source, 2026-11-28)*
102. **A newline after a character never gets a line of its own**: in a `<pre>` one character wide, `a\nb` is two
    lines, as `ab` is; `a\n\nb` is three (the second newline is an empty line, the strut's height). The newline's box
    is on `a`'s line with the primary font's metrics, which are the strut's, so it can't make the line taller.
    Probed and the same: `white-space-collapse` `break-spaces`, `preserve`, `preserve-spaces` (it turns the newline
    into a space, which hangs at the line's end like the real spaces), `collapse`; `line-break` `anywhere`, `auto`,
    `after-white-space`; `text-indent: … each-line` (and `hanging`), which moves a line after a forced break but never
    breaks it; `tab-size: 0`. `text-transform: full-width` applies after white space is processed (a space stays
    U+0020). A tab gets its own line, the strut's height, as an empty line. *(probed 2026-11-28)*
103. **windows-1252 text and a font per byte read every byte**: a response `Content-Type: text/plain;
    charset=windows-1252` (a rule sets it) decodes each byte to one character (the encoding's five holes to C1
    controls; a NUL becomes U+FFFD in the parser), so UTF-8 text reads as its bytes. A content script's CSS can load
    fonts from its extension (`url(chrome-extension://__MSG_@@extension_id__/g.ttf)`, `web_accessible_resources`);
    one blank glyph mapped from every code point (fontTools, 1 KB) keeps any character from falling back to another
    font, which would bring its own height. The strut uses the first face whose `unicode-range` has U+0020 even when
    its font has no glyph for it, and a space then falls through to the next face: the strut and the space can have
    different heights. *(probed 2026-11-28)*
104. **One character per line costs lines × shaping runs a layout**: every line's `ShapeResultView` walks every run of
    its text item (`PopulateRunInfoParts`), and a face change starts a run, so with a face per character a text item
    (a paragraph) of n characters costs ~n². Relayout of 8,000 alternating characters: 117 ms, against 6 ms for one
    character repeated and 8 ms for runs of 50; 2,000 characters 10 ms, 20,000 750 ms, 40,000 3.4 s. A newline ends
    the item. `font-kerning: none`, `text-rendering: optimizeSpeed`, `contain` and the standard `line-clamp` change
    nothing. *(measured 2026-11-28)*
105. **A value past 2 MB is dropped at substitution, and display: none skips style**: a declaration with an
    `if()` (an arbitrary substitution function) whose text is past `CSSVariableData::kMaxVariableBytes` (2,097,152)
    computes to the initial value, silently: a 2.6 MB `background-image: if(…)` was `none`, the same at 1.3 MB on two
    elements worked. Chrome computes no style inside a `display: none` box, so big `if()`s behind a box shown only
    when needed cost nothing the rest of the time (the ticker: 41 → 38 ms a load). *(measured 2026-11-28)*
106. **A CSS image URL that failed is requested again, and a style pass can run before its layout**: a
    `background-image` URL whose response isn't an image is fetched again each time the value changes back to it, so a
    log line can be written again with the same text. In a step that changes a clamp, a container's `::before` can
    first be styled with the last layout's `100cqi` (and request that URL) and again after the layout, two requests
    racing; a size the layout itself carries (here the `<pre>`'s width, back through `100cqb`) tells the two apart.
    An https page's request to `http://127.0.0.1` logs a "Mixed Content … was not upgraded" console message quoting
    the URL, once per request. *(probed 2026-11-28)*
107. **An out-of-process frame nested ~200 deep never loads**: creating its process sends it its ancestors, one
    nesting level each, and mojo rejects a message nested past `kMaxRecursionDepth` (200):
    `VALIDATION_ERROR_MAX_RECURSION_DEPTH` on `blink.mojom.RemoteFrame`, and the frame stays at no URL. A cross-site
    answer at depth 333 failed so; at 41 and ~100 it loaded. `--disable-site-isolation-trials` keeps cross-site
    subframes in their parent's process, and the same answer loaded. With it, `--isolate-origins=http://localhost:<port>`
    still gives that origin a process: a `127.0.0.1` frame in a `localhost` page goes to another one, and its own
    cross-site children stay with it. The reader, sharing a main thread with the self-reloading ticker, wrote ~15 of a
    window's 33 values per attempt; in a process of its own ~30. *(probed 2026-11-28)*
108. **A frame's every frame walks its process's whole frame tree**: an answer nested 333 frames deep in one process
    got a frame every ~120 ms (17 ms at depth 41), with only its own animation running: ~0.36 ms per frame above it.
    An out-of-process frame is a tree of its own, but past ~200 deep it can't load (107). *(measured 2026-11-28)*

## Registers (shared/exp/regs, 2026-12-07; in the CPU 2026-12-15)

109. **The animations on one element cost (moving read-backs) × (read-backs on it) each frame**, ~50 ns a pair, in
    the paint phase (`CancelIncompatibleAnimationsOnCompositor` walks all of an element's animations for each pending
    one, even custom-property animations that can never be composited), outside style and layout metrics. 392 on
    `#cpu`, all moving: ~7.6 ms a frame. Spread over nested readers (`#rd1` … `#cpu`, `cssgraph.readback.spread`),
    each extra level ~13 µs a pass. *(measured: `shared/exp/regs/anatomy/REPORT.md`)*
110. **Registers can share one scroller, two to a subject** (`view-timeline: --a block, --b inline`, `top` and `left`):
    each keeps its own offset, and its keyframes span the shared scroller (`direct_keyframes`). A scroller per register
    costs ~5.5 µs a pass (style and layout), a subject ~4.4 µs (re-resolved whenever restyled: its offsets have
    `var()`s). *(measured: anatomy/REPORT.md; checked by C2 and L5 since 2026-12-15)*
111. **`style()` in an `@function` sees the caller's properties**, those its own rule declares included: a read port
    declares its block's digits and its leaf name in one rule, and the name's tree of `@function`s tests the digits.
    Each evaluated `style()` test costs ~0.66 µs and an untaken branch is skipped token by token, so a nested `if()` in
    one declaration costs its whole text; an `@function` level costs ~1.5–2 µs. *(measured: `shared/exp/regs/index/REPORT.md`;
    `make cssgraph-check` compares `fn_tree` with Chrome)*

112. **A pass pump runs PUMPD + 2 style and layout passes a frame, and remembered sizes record between them**
    (survey PRIMITIVES.md findings 1–2; the editor scan, `ui_rb.py`): 16 nested `contain-intrinsic-size: auto` elements
    whose widths follow a pass counter gave 18 passes a frame; a `content-visibility: hidden` cell with
    `contain-intrinsic-block-size: auto 1px` keeps the height it had at the last ResizeObserver step, if it sits deeper
    than the nest. A frame's first two passes have no step between them, so what they show isn't kept; from the third
    on a value shown for one pass is (the scan reads a column a pass from there, START 2, HOLD 1). 72 levels give 74
    passes a frame at no measurable cost a pass over 16. What a pumped pass costs is every box it restyles, which is more than the changed ones:
    - a restyled box restyles its children even when its computed style doesn't change (a container-query recalc, or an
      explicit `inherit` of a custom property);
    - a restyled `content-visibility: hidden` box is rebuilt (removed from layout and added back), which loses nothing
      of its remembered size but costs a layout;
    - an animated element restyles every pass its view timeline changes;
    - container-query rules that could match an element make it restyle whenever the container's style changes
      (as in 86).
    The scan's first version (per-row registers and `@container style()` picks) restyled ~900 boxes a column pass; with
    the pick done by arithmetic on an explicitly inherited integer (`sibling-index()`), non-inherited intermediates and
    `display: none` on the cell groups not being read, 231: ~4.5 ms of style and ~6.5 of layout a column pass, ~2 ms
    for the others. *(measured 2026-12-16, Chromium 153)*
113. **Chrome captures the page's text for Translate at the first layout after the load event** (~330 ms on the
    editor page; `ChromeRenderFrameObserver::CapturePageText`, from `DidMeaningfulLayout(kFinishedLoading)`). A page
    that settles before it finishes loading pays it at the first frame that lays out after an interaction: here the
    Run frame. A few small layouts right after load (`.rbwake`, a 1px box animated for ~3 s) take it off the Run
    path. Harnesses that time from Run must wait past it (`readback/scantime.js` waits 6 s). *(measured 2026-12-16,
    Chromium 153, headless)*
114. **What else a pumped pass must avoid, and what the read-ahead can't use** (the editor scan, 2026-12-16; pinned
    to E-cores, single-frame per-pass medians):
    - a `counter-reset` whose value changes every pass (the column number shown while reading) cost ~2.3 ms of style a
      pass;
    - a size container whose size changes every pass, with `cqh` dependents (the rows as tall as their sentinel is
      wide), cost ~1.3–2.3 ms of layout a pass; absolutely positioned cells sized by `anchor-size()` directly took
      ~3.1 ms of layout off a pass and added ~1.6 ms of style, which the column-major cells then took back;
    - an animation created during a frame (an element going from `display: none` to shown) stays at its first keyframe
      until the next frame, so it can't carry a value from pass to pass inside the frame that shows it;
    - explicit `inherit` from `#app` down to the editor restyled every box on the way and each one's children (the
      thirteen editors and their radio buttons in `.frame`), ~1 ms a pass: the editor computes its axes from the
      registers' timelines instead;
    - an absolutely positioned anchor in the same containing block as the box that reads it counts only if it comes
      first in tree order (css-anchor-position-1, *acceptable anchor element*): `anchor-size()` of a later one is the
      fallback;
    - the GPOS kern that cancels a leading sentinel's width (`mkfont2.py`) doesn't reach a glyph in another inline box:
      in a row whose text starts in a `<span>` (a VS Code paste), the text shifts right by the code being read (row 7's
      end at 450px at rest, 491px at SCAN 3), so a length measured from it moves while reading (H, `rlen_html`, is
      latched at rest; measured every pass, it read some columns of every row as blanks);
    - a focused contenteditable that becomes `-webkit-user-modify: read-only` loses its focus (the focus fixup rule)
      and doesn't get it back when it's editable again, so the page can't freeze the editor while Run is hovered to read
      earlier than the mousedown. *(measured 2026-12-16, Chromium 153, headless)*
115. **Wide glyphs are cheap in passes that don't paint, and one box can carry three characters** (the editor scan,
    2026-12-22). A sentinel up to 221,184 px wide, and a row's text as wide again beside it, laid out in 2–4 ms a step for
    8 rows and 4–8 for 24, every code exact (0 of 1,536 wrong). (84 measured a pair sentinel dearer than a single one: in the
    old font, which carried each value through every glyph of the row, in frames that painted.) What it takes:
    - the units are 1/4 px (9/32 since 2026-12-24, note 125): LayoutUnits are 1/64, and glyph widths add up in floats (exact to 2^24). Chrome positions glyphs at subpixels
      unless the desktop asks for full hinting at scale 1 (`WebFontRenderStyle::ApplyDefaults`, `font_platform_data.cc`);
      `text-rendering: geometricPrecision` forces it;
    - no glyph over 32,767 device px: HarfBuzz's positions are 16.16 fixed point. A wider advance is a run of glyphs;
    - no glyph over 32,767 font units either: macOS (CoreText) reads an advance as signed 16-bit, and wider ones came out
      negative (seen on a Mac, Chrome 159; not on Linux);
    - a right-aligned row's leading inline box gives a second measure, its distance from the container's end, which is the
      width of everything after it, glyphs from fallback fonts (CJK, emoji) included: the page doesn't use it for that;
    - **HarfBuzz stops a contextual match's remaining replacements once one has grown the match past 64 glyphs**
      (`apply_lookup`, `HB_MAX_CONTEXT_LENGTH`): silently, so a rule with three records applied only the first. A lookup each;
    - HarfBuzz lets a contextual rule match a default-ignorable character (a zero-width space) or skip it, whichever fits: with a
      glyph that a rule names it was both, and two rules fired for one column. Left out of the font, it is skipped;
    - OTS refuses a font whose glyf table is empty ("zero-length table"): one glyph needs an outline.
121. **An `if()` costs its whole text, an `@function`'s body only when it is called** (the CPU's lookups, 2026-12-23; read in
    `StyleCascade::ResolveTokensInto` / `ResolveIfInto`, `ResolveFunctionInto`, measured with `exp/csscpu/chainab.js`):
    - Chrome tokenizes the branches it skips as well: ~7 ns a token, so a 32-way `if()` with a word's lookup in each branch was ~10,000 tokens, ~70 µs, for one
      result. A test costs ~0.5–0.7 µs, a call ~1.5–2 µs. A two-level lookup with the second level in functions reads the first level's text and one body;
    - a `style()` test in `if()` takes `var()` in its value, and calc() with one (`style(--T3: var(--tg))`, `style(--T3: calc(var(--tg) + 1))`), and matches a
      registered integer past 255 too (5002 in the test; a container query compares a computed one with a literal only below 256). In a function's body it sees the caller's properties (111);
    - `inherit` as an `if()` branch is the CSS-wide keyword when it is the whole result, on a registered property too: a declaration can keep the parent's value in
      the cases it doesn't change, without naming them;
    - `and not style(…)` isn't valid in an `if()` condition: `and (not style(…))`. The invalid declaration computes to the initial value, silently (a blank console, here);
    - an unregistered property (`syntax: "*"`) carries a number of any size through `var()` as its tokens: two 20-bit words travel in one property, where a
      registered integer keeps 6 digits. *(Chromium 153, headless)*
122. **A container query's answer is kept with the container it asked, and a named one can ask far up** (2026-12-23; `ContainerQueryEvaluator`). `@container f style(--cls: 3)`
    asks the nearest ancestor whose `container-name` has `f`. Every element below that finds the same one shares the answer, so a chain stopped at its
    top evaluates its ~45 queries once, not 32 times, and the levels below look the answers up: 7.16 → 1.20 ms of CPU time, 0.17×. Unnamed, each element asks its parent, a
    container of its own.
    - When a container's style changes, Chrome evaluates again every query it has an answer for, and if one came out different throws them all away and evaluates
      them once more as its children match: a level whose state changes pays for its rules' queries twice.
    - `container-name` can be conditional: `container-name: if(style(--stop: 0): x; else: none)`.
123. **A counter that changes makes Chrome walk the whole document** (2026-12-23; `StyleEngine::UpdateCounters`, `CountersAttachmentContext`). When any element's
    counter directives change in a style pass, the walk visits every element, ~20,000 on the page: 7.5% of FizzBuzz's run while the status line's steps, pc
    and fp changed every pass and each console cell set a counter to its character. The CPU's page has no counter that changes per pass now.
124. **An animation created costs a look at every custom property name of its element's style** (2026-12-23; `KeyframeEffectModelBase::SnapshotCompositableProperties`:
    can the compositor run it? It asks each name in `ComputedStyle::GetVariableNames()`, the registered ones all among them: ~4,700 here). The compile chain creates 22 animations
    on each line's source and 128 on each group of 32 tokens' when it appears: 9% of a compile. Not avoided: it would take fewer registers, or their
    readers kept alive outside the chain's switch.
125. **A font's size is cut twice, a box once, a timeline's time once more: a width is exact only at some sizes** (the editor scan, 2026-12-24; measured in Chromium 153, read in 162).
    `FontDescription::EffectiveFontSize` cuts the size in device px (font-size × zoom × display scale, in floats) down to 1/100. FreeType's sizes are 26.6 fixed point: cut to 1/64
    (`SkScalarToFDot6`), up to 256 device px; over that Skia measures the glyph at 64 px and multiplies (`SkFont::setupForAsPaths`). Blink caps a size at 10,000 px. Boxes are cut to 1/64
    device px, and what a register reads off a place to 1/16: a scroll or view timeline's time is whole microseconds, 16 a px (`kScrollTimelineMicrosecondsPerPixel`). Text doesn't
    show it: 16 px at 110% are 17.6, laid out as 17.59375, 0.036% narrow. The scan needs a width of up to 912,673 units to half a unit, 5e-7, and at 90 and 110% (67, 80, 120, 160, 180,
    220%) every program was a syntax error; at 100, 125, 150, 200% 16 px are whole 64ths. **Now 576.0003 px at 2048 units an em (a unit 9/32 px), and a cell 4 times as wide as its sentinel:**
    - 576 × each of the 17 zoom levels Chrome offers × a display scale in quarters, 64ths (X11) or, from 50% up, 120ths (Wayland) is whole hundredths (and whole 64ths up to 256);
    - the .0003 is for the floats: 90% is 0.89999998, so 576 px came out as 518.39996 and were cut to 518.39, 17 units off. A little more than whole is cut to whole;
    - the 4 is for 25%: a unit of the sentinel is 0.07 device px there, about what a register's time is cut to (720 px without it read right cells and wrong registers).
    The 24 widest rows read right by the flag at 0.5 to 5, the worst cell 0.17 of a unit off, and FizzBuzz and a wide program at all 17 zoom levels, set while the page is open.
    By the arithmetic of the cuts (every level × display scale) it still goes wrong at 500% from a display scale of 3.5 on (the cap), at 25, 33 and 67% with some display scales in
    thirds or 120ths, and at 80, 90 and 110% with one in odd percent (101%; steps of 5 are right).
    Firefox's scan, still at 16 px, has the same bug at 67, 80, 90, 110, 120, 133, 170 and 240%: open, because its zoom is 60/n (110% is 60/55, 90% 60/67) and no size is exact at all of them.
    `deviceScaleFactor` of a Playwright context (`Emulation.setDeviceMetricsOverride`) leaves the layout at scale 1, so it shows none of this: launch with
    `--force-device-scale-factor` (`tests/screen.js`), or zoom with an extension's `chrome.tabs.setZoom`.
126. **`content-visibility: auto` inside `content-visibility: auto` is off screen as soon as its container is scrolled a little** (the scan's pump, 2026-12-24; measured in 153, read
    in 162). Chrome skips an element by an intersection observer whose margin, 150% of the window, is added to the *target* (`DisplayLockDocumentState::EnsureIntersectionObserver`), which is
    then clipped by each container on the way up. An outer element grows past its own clip; a nested one is clipped by the outer one's paint containment, so when a scroller moves the outer
    one out, the outer one counts as on screen and the nested one doesn't. The pump's 40 levels sat at the corner of `#app` (`overflow: hidden`, which a script, a caret or `focus()` can still
    scroll): 24 px of scroll skipped level 1's contents, so a frame made 1–3 layouts instead of 42, the sweep went over many frames, and its cells held other columns. It lasted until `#app` was scrolled back.
    In a window 250 px tall (a normal one at 400%) typing in the last rows is enough: every program was a syntax error. `contain: layout style paint` gives the same containment and
    nothing to skip; the remembered sizes work without `content-visibility`. (Playwright's `click()` scrolls too, when the button is covered: that's how it was seen, after a stop in mid-run.)
