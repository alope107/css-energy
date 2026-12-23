# engine/

Checks of the Chrome behaviour css-physics and js-minus-js are built on. Several facts may be bugs rather than
specified behaviour, and the projects only work while they hold. Run both after every Chrome upgrade (the
devcontainer's Playwright image tag).

```bash
make engine-check     # node engine/check.js: facts, pass/fail, both browser profiles (~20 s)
make engine-costs     # node engine/costs.js: the style-engine cost table against the docs (~2 min, no other browser jobs)
make gpu              # node engine/gpu.js: what Chrome draws with here, and the flags that get it a real GPU (~30 s)
```

paint's dictionary registration rules are exercised by its own `make test`; its frame limit (~1,000 per page) isn't checked.

## Facts (`check.js`)

Each probe is a minimal page testing one fact, plus a control that must behave normally whatever the fact (if the
control fails the probe reports BROKEN, so a probe that observes nothing can't pass). Each page shows both sides of its
fact, so a change in Chrome flips a reading.

| Probe | Fact | Who relies on it |
|---|---|---|
| `style-int-256` | `@container style(--v: N)` never matches a calc()-computed registered `<integer>` ≥ 256 (a literal 256 matches) | js-minus-js dispatch values < 256 (ENGINE_NOTES 1) |
| `var-6-digits` | a calc()-computed registered `<integer>`, or any registered `<number>`, keeps 6 significant digits through `var()`: 1048575 → `1.04858e+06` | js-minus-js words \|v\| < 2¹⁹ (ENGINE_NOTES 2); css-physics 6 bodies per digest word |
| `style-bool` | `style(--x)` with no value is true iff a registered `--x` differs from its initial value; an unregistered one iff declared | css-physics `BOOLQ`, the `style(--GIr)` grab bug |
| `style-range` | range queries such as `style(--h > 5)` work | css-physics cost model (BENCHMARKS §2) |
| `if-style` | `if(style(--k: v): a; else: b)` selects by a custom property | js-minus-js `display: if(…)`, read ports |
| `if-lookup` | in `if()`, `style(--T: var(--t))` and `style(--T: calc(var(--t) + 1))` compare registered integers, past 255 too, in an `@function` on its caller's properties; an `inherit` branch keeps the parent's value; `and (not style(…))` parses | js-minus-js CPU: reads, writes (ENGINE_NOTES 121) |
| `named-query` | `@container n style(…)` asks the nearest ancestor named `n`, past nearer ones that aren't; `container-name` takes an `if()` | js-minus-js CPU: stopped levels (ENGINE_NOTES 122) |
| `anchor-last` | with a shared anchor name, `anchor-size()` reads the last element in tree order | js-minus-js compiler overlays (ENGINE_NOTES 21) |
| `anchor-hidden` | an element in a `display: none` subtree is no anchor: `anchor-size()` reads the fallback | js-minus-js sparse RAM (ENGINE_NOTES 42) |
| `anchor-view-name` | a discrete `anchor-name` animation on a view timeline names each `::after` by the row it shows in, nested or not, and `anchor-size()` reads the animated name | js-minus-js editor scan: its rows' names (ENGINE_NOTES 77) |
| `hidden-timeline` | a view timeline whose subject is in a `content-visibility: hidden` subtree stays active and says what it said when the subject was last laid out, whatever its place is by now; a subject never laid out has none | css-physics: the registers' places while the lock is closed (ARCHITECTURE.md "The lock") |
| `html-nesting-512` | the HTML parser stops nesting at 512; XHTML nests as deep as the markup | js-minus-js pages are XHTML (ENGINE_NOTES 19) |
| `font-resets-fvs` | the `font` shorthand resets `font-variation-settings` declared before it | both |
| `play-state-base` | `animation-play-state` computed from an element's own animated property doesn't pause it (read from the base style) | js-minus-js (ENGINE_NOTES 9) |
| `touch-snap-defer` | a scroll-snap container re-snaps after a layout change at once, except while a scroll gesture is active anywhere on the page: then when it ends (`LocalFrameView::ShouldDeferLayoutSnap`) | paint: the follower `.fo` (css-physics's touch until 2026-12-23) |
| `scroll-axis-lock` | `scroll-axis-lock: none` stops a touch drag that starts nearly horizontal from locking to that axis | paint: the drawing surface |
| `smil-touch` | an SVG `<set>` from an element's `touchstart` to 1 ms after its `touchend` is active exactly while a finger is on it, a still one too, whatever other fingers do | `shared/py/fingers.py` (the latches): css-fps's sticks, css-physics's dragging |
| `range-finger` | a range input takes the value where a finger lands on it and follows that finger outside its box, beside other fingers; rotated (`rotate(0deg)`) whichever way the finger goes, otherwise only if it starts along the track | `shared/py/fingers.py` (the sensors): both again |
| `touch-layout-hit` | two fingers that land in one frame are looked up one after the other, with a layout between: the second finds a box where the first one's slider thumb, its anchor, has just put it | `shared/py/fingers.py` (`stack`, several fingers on one area): css-physics's dragging |
| `quirks-lax-css` | a quirks-mode page applies a same-origin stylesheet whatever its Content-Type; a standards-mode one only `text/css` or none | js-minus-js: a `data:` child reading CORS JSON as CSS (57); the NET modem's answers until 2026-10-22 (ENGINE_NOTES 50) |
| `responsive-iframe` | `frame-sizing: content-height` sizes an iframe to an opted-in child's content height, no lower than its height at the child's load (a flag in 153) | js-minus-js: a `data:` child's return channel (51, 57) |
| `fragment-scroll` | a same-origin child navigated to `#t` scrolls the page's `overflow: hidden` box around it to `#t`, on both axes, through an `overflow: clip` box | js-minus-js NET modem's answers (56) |
| `devtools-log-css` | with `--remote-debugging-port`, `--custom-devtools-frontend=file://DIR/` and `--log-file=DIR/log.css`, Chrome serves DIR at `/devtools/` and logs a request's unknown-type file name and a console message's source URL raw: a page importing the log reads the `--w: 7` a request declared (its own Chrome, launched with those flags) | js-minus-js node.css: the server's store (`net/nodecss/README.md`, ENGINE_NOTES 92–94) |
| `var-ident` (watch) | `var(ident("--m" var(--k)))` is unsupported; if it ships, both projects gain dynamic indexing | — |

Chromium 153.0.8010.12 (2026-10-14, and on the mini PC 2026-10-17): every fact holds under both profiles; `var-ident`
is still unsupported. Chrome for Testing 158.0.8127.88 stable (2026-11-28, `CHROME=`): every fact holds under both
profiles, `var-ident` still unsupported; `responsive-iframe` also passes without its flag there (on by default from
154; 158 reads only the `allow-origins=*` meta, the probe sends both); the same synthetic touch drag scrolls 5-13%
farther than in 153; `costs.js` per-unit costs within noise of 153 (interleaved, unleased). Beta 159.0.8154.33 and Canary
160.0.8189.0 (2026-11-28): every fact holds. With `--enable-experimental-web-platform-features`, 160's `ident()` builds
names (`anchor-name`, `container-name`, `view-timeline-name`, `animation-name`, and
`anchor-size(ident("--a" var(--k)) width)` reads anchor `--a<k>`, k animated or calc()-computed too), but `var(ident())`
still reads nothing.

The touch facts drive real touches: CDP touch on a touch-emulated phone viewport goes through Chromium's own touch and
gesture handling. The fingers' three (`smil-touch`, `range-finger`, `touch-layout-hit`, 2026-12-23) hold in 153, 158,
159, 160 and 161.0.8219.4, under both profiles. `hidden-timeline` (2026-12-23) too (158 to 161 under `physics` only).

Not probed (they need a running engine): view-timeline and remembered-size update rates, the third style pass, the
transition latch, restyles inside size containers (js-minus-js ENGINE_NOTES 14–16, 37–38, 23, 34, 41).

## Costs (`costs.js`)

Re-measures the microbenchmarks behind css-physics `docs/BENCHMARKS.md` §2 (same templates as
`css-physics/experiments/costs/`, measured like `tools/stylebench.js`). The documented values in `costs.js` are the
mini PC's from 2026-10-17; per-unit costs that drift past half the documented low or twice the high are flagged.
After a real change, update css-physics BENCHMARKS §2 (js-minus-js ENGINE_NOTES 7 cites it).

## Which GPU (`gpu.js`)

Headless Chrome never uses a GPU by itself: Playwright starts it on SwiftShader, and Chrome then composites in software.
`gpu.js` starts Chrome nine ways (headless, headful without a display, headful on Xvfb; no flags, SwiftShader as a GPU, GL,
Vulkan) and prints the renderer each got and whether the page itself is drawn with it. Run it first in the GPU container
(`.devcontainer/README.md`): `PASS gpu` with flags to paste, or why not. In the default container (2026-12-23, Chromium
153) there is no `/dev/dri`, and it finds software only:

| Flags | Renderer here | Page drawn |
|---|---|---|
| none | SwiftShader | in software |
| `--use-angle=swiftshader --enable-unsafe-swiftshader` (css-fps's `GPU=1`) | SwiftShader | as on a GPU, by SwiftShader |
| `--use-angle=gl-egl --ignore-gpu-blocklist` | Mesa's llvmpipe (GL): the system's driver, so the GPU's where there is one | as on a GPU |
| `--use-angle=vulkan --enable-features=Vulkan --disable-vulkan-surface --ignore-gpu-blocklist` | SwiftShader (no Vulkan driver is installed; with Mesa's lavapipe it took that) | in software |

What a real GPU answers hasn't been seen yet.
