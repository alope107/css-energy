# Browser-specific code

Every fallback, workaround and optimization in the repo that exists because of one browser: what the browser does, what
the code does about it, and where. It covers what is on `main` (not `survey/`, `experiments/` or unmerged branches).
"Where" names a file and something to search for in it. The bugs themselves, with reproductions, are in
[bugs/README.md](bugs/README.md); the Chrome facts that are checked after an upgrade are in
[engine/README.md](engine/README.md).

- [Which browsers each project runs in](#which-browsers-each-project-runs-in)
- [How the code picks out a browser](#how-the-code-picks-out-a-browser)
- [Firefox](#firefox)
- [Safari](#safari)
- [Chrome: workarounds](#chrome-workarounds)
- [Chrome: optimizations](#chrome-optimizations)
- [Test harness](#test-harness)
- [What can be removed, and what would break](#what-can-be-removed-and-what-would-break)

## Which browsers each project runs in

| Project | Chrome | Firefox | Safari |
|---|---|---|---|
| css-physics | yes, the main target | 159+ (158 with `layout.css.scroll-driven-animations.enabled`) | 26+ |
| css-fps | yes, the main target | 162+ | no |
| js-minus-js | yes, the main target | 162+ (a page of its own at the same address; no `fetch`) | no |
| paint | yes (needs compression dictionaries) | no | no |

Chrome's speed wins any trade-off, so Firefox and Safari fixes sit in blocks that Chrome drops, or cost it nothing
measurable. paint has no fallbacks for other browsers: all its entries are under Chrome.

## How the code picks out a browser

| Condition | True in | Used in |
|---|---|---|
| `@supports (-moz-appearance: none)`, `@import … supports(not (-moz-appearance: none))` | Firefox; not Firefox | css-physics; js-minus-js |
| `media="(device-posture)"`, on `<link rel="preload">`s only (a sheet's own link Firefox fetches whatever its media) | Chrome | js-minus-js |
| `media="(min--moz-device-pixel-ratio: 0)"`, on `<link rel="preload">`s only | Firefox | js-minus-js |
| `@supports (-webkit-backdrop-filter: none)` | Safari | css-physics (`and @media not (pointer: coarse)`: with a mouse) |
| the same `and (not (width: inherit(--x)))` | Safari 26.0 to 27.2 (WebKit without the `inherit()` function) | css-physics |
| `@supports not (width: if(style(--x: 1): 1px; else: 2px))` | no `if()`: Firefox, Safari before 27.3 | css-physics |
| `@supports not (top:if(else:0))` | the same, shorter: Chrome tokenizes every block's prelude | css-fps |
| `@supports not (scroll-initial-target: nearest)` | Firefox, Safari | css-fps |
| `@supports (scroll-initial-target: nearest)` | Chrome | css-physics |
| `@supports not (animation-timeline: --a)` | no scroll-driven animations: shows the "unsupported browser" line | css-physics, css-fps |
| two declarations of one property | a browser that rejects the second keeps the first | css-physics |
| `@media (pointer: coarse)` | touch screens; the code inside relies on Chrome's touch behaviour | css-physics, css-fps |

A test for a missing feature is preferred to a test for a browser: it switches itself off when the feature ships. The
`-moz-`/`-webkit-` tests are for bugs, which no feature query can see.

Ordinary vendor-prefixed duplicates (`-webkit-user-select`, `-webkit-mask`, `::-webkit-scrollbar`, …) sit beside their
standard forms in css-physics, css-fps and paint, and aren't listed below.

## Firefox

### css-physics

Details: [ARCHITECTURE.md §6](css-physics/docs/ARCHITECTURE.md#6-firefox). All of it together costs Chrome nothing
measurable.

| Firefox | What the code does | Where |
|---|---|---|
| No `if()` ([1981485](https://bugzilla.mozilla.org/show_bug.cgi?id=1981485)) | Every body's container name is always on, so every gate is evaluated: correct, but slower | [gen3d.py](css-physics/src/gen3d.py) `@supports not (width: if(` |
| `style(--x)` with no value is always true for a registered property ([MRE](bugs/firefox-style-boolean-registered.html)) | 0/1 gates are written `style(--x: 1)` | [gen3d.py](css-physics/src/gen3d.py) `BOOLQ`, [rigid3d.py](css-physics/src/rigid3d.py) `gate_query` |
| 157–160: a subtracted `hypot()` is added ([2083404](https://bugzilla.mozilla.org/show_bug.cgi?id=2083404), fixed in 161) | Every `hypot(` in the finished CSS becomes `1 * hypot(`, in `calc()` where it was the whole value | [gen3d.py](css-physics/src/gen3d.py) `HYPOT1`, `_calc_bare_hypot` |
| 157–160 (161 not checked): style-container rules aren't re-matched when an animation changes the value ([MRE](bugs/firefox-style-query-animation.html)) | `#LM` is a size container whose size changes in every frame and step while anything is awake or a reset runs, which makes Firefox re-match its subtree; `#LW` restores the arena's size | [gen3d.py](css-physics/src/gen3d.py) `FFQ`, [ui3d.css](css-physics/src/ui3d.css) `--u` |
| `@container <name>` rules aren't re-matched when the name changes ([2027807](https://bugzilla.mozilla.org/show_bug.cgi?id=2027807)) | Firefox gets its own copy of the art styles' per-frame rules, with the radio's `:has()` in each selector | [art3d.py](css-physics/src/art3d.py) `_fx_pre` |
| A style query matches a transition's end value before the transition counts: the drag hint went, came back for its fade and went again, and in a few drags of a hundred its parts' animations ran on unseen | The parts take `display: none` themselves, not their parent | [ui3d.css](css-physics/src/ui3d.css) `Drag hint` |
| 157: a view timeline whose element became `display: none` still hides an earlier one of the same name ([MRE](bugs/firefox-timeline-hidden-shadows.html)) | The talk page's two pointer grids have marker timelines of their own | [talk.css](css-physics/src/talk.css) `--pmx3` |
| No typed division before 158 | The view's scale is declared as `tan(atan2(100cqw, W))`, then as `100cqw / W`; old versions keep the first | [ui3d.css](css-physics/src/ui3d.css) `atan2` |
| Intersecting 3D planes are drawn in document order ([1709716](https://bugzilla.mozilla.org/show_bug.cgi?id=1709716), [MRE](bugs/firefox-preserve3d-order.html)) | Each body's shadow comes first in it | [gen3d.py](css-physics/src/gen3d.py) `the shadow comes first` |

**Not worked around:** one physics step a frame, because Firefox samples timelines once per frame
([2048416](https://bugzilla.mozilla.org/show_bug.cgi?id=2048416)); a box resting on another can be drawn behind it;
dragging by touch does nothing (its sliders' parts have other names, and they follow a lone finger only).

### css-fps

Details: [ARCHITECTURE.md §7](css-fps/docs/ARCHITECTURE.md#7-firefox). Chrome drops all of these blocks; it pays only
for tokenizing them at load.

| Firefox | What the code does | Where |
|---|---|---|
| No `if()` ([1981485](https://bugzilla.mozilla.org/show_bug.cgi?id=1981485)) | The build writes a fallback after every rule that uses one, and fails if it can't. Numbers become arithmetic; keywords become `@container style()` rules; a keyword picked by the element's own flag moves to its children. Costs +16 KB in the lab, +42 KB in the playtest, +135 KB in rooms | [ffcompat.py](css-fps/src/ffcompat.py) `SUPPORTS`, called in [build.py](css-fps/src/build.py) `ffcompat.add` |
| (the same) | Platform slot names are computed on `#LM`, one element higher, so that the fallback works in the same pass | [gen.py](css-fps/src/gen.py) `slot names on #LM` |
| (the same, in the level editor) | The same generator, plus a list of rules whose flag is set on the element itself. +141 KB; Chrome loads it 1.07–1.09× slower | [editor/gen.py](css-fps/editor/gen.py) `FF_OWN` |
| No range style queries (`style(--v < 0)`) | A registered 0/1 helper `--ffr<n>` per range (editor) | [ffcompat.py](css-fps/src/ffcompat.py) `_ranges`, [editor/gen.py](css-fps/editor/gen.py) `range_host` |
| No `scroll-initial-target` | The page and the gun wheel snap to their start position; an animation turns that snapping off after 0.5 s | [ui.css](css-fps/src/ui.css) `ffunsnap`, `ffsnapon` |
| A length of 17,895,698 px or more counts as `auto` ([1205604](https://bugzilla.mozilla.org/show_bug.cgi?id=1205604)), and timelines lose precision over many iterations | A smaller scroll range of its own: 448 rows, ±806,400 px | [gen.py](css-fps/src/gen.py) `SROWS_FF` |
| Arrow keys scroll up to 205 px in a frame, which the walk latch read as the opposite direction | The walk timeline's period spans 1,600 px instead of 400 | [gen.py](css-fps/src/gen.py) `WKP_FF` |
| No `display` in keyframes | A portal's lid ends its opening `visibility: hidden` instead of `display: none`; Firefox all but stops animating what is hidden, so it costs nothing | [ui.css](css-fps/src/ui.css) `lidoff0` |

**Not worked around:** Space also switches guns, because it doesn't make a button `:active`
([68851](https://bugzilla.mozilla.org/show_bug.cgi?id=68851)); one physics step a frame; intersecting platforms can be
drawn in the wrong order; the show's song is fetched at page load, not on the click
([2030271](https://bugzilla.mozilla.org/show_bug.cgi?id=2030271)).

### js-minus-js

Firefox's page is a build of its own (`FF=1`), and Chrome's page shows it in a frame. Why each is needed: [ARCHITECTURE.md §7](js-minus-js/docs/ARCHITECTURE.md#7-firefox).

| Firefox | What the code does | Where |
|---|---|---|
| Needs other sheets and markup than Chrome (~20 MB of CSS each) | Chrome's page holds Firefox's in an `<iframe loading="lazy">` with `display: none`, shown by `@supports`; Chrome's sheets are `@import`s that Firefox skips. Chrome's load time is unchanged | [gen_css.py](js-minus-js/machine/gen_css.py) `ONE =` |
| No `if()` ([1981485](https://bugzilla.mozilla.org/show_bug.cgi?id=1981485)) | Each is rewritten as arithmetic or `@container style()` rules | [ffox.py](js-minus-js/compiler/ffox.py) `lower` |
| `calc()` is 32-bit, and integers from 2²³ are rounded wrong ([MRE](bugs/firefox-integer-round-2pow23.html)) | Doubles are computed in 11-bit limbs | [fpu32.py](js-minus-js/machine/fpu32.py) |
| `anchor-size()` keeps an old value ([MRE](bugs/firefox-anchor-size-stale.html)) | Memory reads pick the anchor by style queries and change by a few px in every pass | [gen_css.py](js-minus-js/machine/gen_css.py) `by another 1 to 4 px` |
| Named timelines outlive `display: none` ([MRE](bugs/firefox-timeline-display-none.html)) | The compiler hides a pass after its timelines' names go | [ccpage5.py](js-minus-js/compiler/ccpage5.py) `FF_HIDE` |
| Animations of custom properties alone stop out of view ([2087794](https://bugzilla.mozilla.org/show_bug.cgi?id=2087794), [MRE](bugs/firefox-custom-property-throttled.html)) | Memory's roots animate `min-height` too | [memtree.py](js-minus-js/machine/memtree.py) `m-clock` |
| Font rules across a space are missed ([MRE](bugs/firefox-font-feature-variations-space.html), [MRE](bugs/firefox-word-cache-nbsp.html)) | A rule for the space in the scan font's `calt`; ordinary spaces in the editor | [mkfont2.py](js-minus-js/readback/mkfont2.py) `feature calt`, [ui_rb.py](js-minus-js/readback/ui_rb.py) `preserve-spaces` |
| A pasted block's lines take no marker | The editor is `plaintext-only`, and a row is read from where its `<br>` is | [ui_rb.py](js-minus-js/readback/ui_rb.py) `rows_ff` |
| At a zoom of 60/n (110% is 60/55) no font size is a whole number of the units glyphs are measured in | Nothing: at 67, 80, 90, 110, 120, 133, 170 and 240% every program is a syntax error. (Chrome's page had the same: its scan reads at 576 px, exact at every zoom it offers) | [ENGINE_NOTES 125](js-minus-js/docs/ENGINE_NOTES.md) |
| A fragment's scroll stays inside its frame | Nothing: `fetch` returns -1 | [ARCHITECTURE.md §7](js-minus-js/docs/ARCHITECTURE.md#7-firefox) |

## Safari

css-physics only. Details: [ARCHITECTURE.md §7](css-physics/docs/ARCHITECTURE.md#7-safari-webkit). Each version's engine runs here,
on Linux: `BROWSER=webkit WEBKIT=26.4` ([shared/README.md](shared/README.md#webkit-by-safari-version)). "All" is 26.0 to 27.3
and WebKit's trunk of 2026-12.

| Safari | What the code does | Where |
|---|---|---|
| All: while a mouse button is down `:hover` stands still ([195832](https://bugs.webkit.org/show_bug.cgi?id=195832)), so a dragged body flew to the middle of the view | A slider reads the mouse instead of the grid of hover cells, x and y packed in its one number | [webkit_mouse.py](css-physics/src/webkit_mouse.py) |
| 26.2–27.3: a pressed element loses `:active` after 200 ms, a slider always ([334059](https://bugs.webkit.org/show_bug.cgi?id=334059)) | SMIL holds a class from `mousedown` to `mouseup` | [webkit_mouse.py](css-physics/src/webkit_mouse.py) `LATCH` |
| All: a class animated by SMIL goes into every element with the same attributes, for good ([MRE](bugs/webkit-smil-class-shared.html)) | Each latch has an `id` (css-fps's touch latches too) | [fingers.py](shared/py/fingers.py) `latch` |
| No `if()` before 27.3 | The same fallback as Firefox: every body's name is always on | [gen3d.py](css-physics/src/gen3d.py) `@supports not (width: if(` |
| 26.0–27.2: an explicit `inherit` of a registered, non-inherited property isn't updated when the parent changes ([321094](https://bugs.webkit.org/show_bug.cgi?id=321094)), so bodies slid without turning, and css-physics stood still after one frame too short to step. From 27.3 on, trunk too, what a `calc()` on the same element makes of it still isn't ([325900](https://bugs.webkit.org/show_bug.cgi?id=325900)): css-fps's arrows and gun wheel did nothing | Inherited copies, which the children read: of the pose (`--Qi`…`--Qy`), the step's flags (`--Qst`, `--Qgo`) and the face colours (`--K0`–`--K5`); css-fps's of everything the input takes (`--Q…`) | [gen3d.py](css-physics/src/gen3d.py) `WebKit: explicit inherit`, [ui3d.css](css-physics/src/ui3d.css) `--Qi`, [art3d.py](css-physics/src/art3d.py) `sx_wk`, [fx3d.py](css-physics/src/fx3d.py) `Safari 26`, css-fps's [gen.py](css-fps/src/gen.py) `take` |
| `var()` keeps 6 decimal places, so registers read back a hair off, and an animated `<integer>` isn't rounded ([327925](https://bugs.webkit.org/show_bug.cgi?id=327925)): sleeping bodies woke on every pass | The sleep counter and gravity are compared with a margin of 0.5 | [flags.py](css-physics/src/solver/flags.py) `sleep_k + 0.5`, [state.py](css-physics/src/solver/state.py) `sleep_k + 0.5` |
| 26.0–26.6: `tan(atan2())` of a relative length is wrong (probably [323108](https://bugs.webkit.org/show_bug.cgi?id=323108), [MRE](bugs/webkit-tan-atan2-relative.html)) | The typed division is declared second and wins | [ui3d.css](css-physics/src/ui3d.css) `atan2` |
| An SVG filter skips composited descendants ([MRE](bugs/webkit-reference-filter-composited.html)) | The pencil style filters the scenery's planes instead of the whole view. Bodies stay unfiltered: filtering every face halved the frame rate | [art3d.py](css-physics/src/art3d.py) `webkit` |

**Not worked around:** one physics step a frame (real time at 60 Hz, slow motion under it); after a drag the slider has the
focus, so on the talk's page the arrow keys do nothing until a click on a step's button; the neon style's glow doesn't reach the
scene; touch on iOS is untested, and should do nothing (Safari's sliders
follow only a finger that lands on their thumb). css-fps isn't supported: it runs in WebKit on Firefox's fallbacks, too slowly
to play ([what stands in the way](css-fps/docs/ARCHITECTURE.md#webkit-how-far-it-gets)).

## Chrome: workarounds

### Shared CSS generator (css-physics, css-fps, js-minus-js)

| Chrome | What the code does | Where |
|---|---|---|
| `@container style(--v: N)` never matches a computed integer outside 0–255 ([571450199](https://issues.chromium.org/issues/571450199)) | Such tests are written `calc(N)`; dispatch keys are kept small | [css.py](shared/py/cssgraph/css.py) `style_value`, `style_query`, [dispatch.py](shared/py/cssgraph/dispatch.py) `256` |
| Registered numbers keep 6 significant digits through `var()` ([40266999](https://issues.chromium.org/issues/40266999)) | css-physics packs 6 bodies into each decimal word; js-minus-js uses signed 20-bit words, below 2¹⁹ | [broadphase.py](css-physics/src/solver/broadphase.py) `DIGITS`, [alu.py](js-minus-js/machine/alu.py) `signed 20-bit` |
| Lengths are clamped at 2²⁵ px | The build rejects a larger read-back scroller | [readback.py](shared/py/cssgraph/readback.py) `LayoutUnit` |

### Touch (css-fps's sticks, css-physics's dragging)

Details: the docstring of [fingers.py](shared/py/fingers.py).

| Chrome | What the code does | Where |
|---|---|---|
| All fingers merge into one gesture (`:active`, `:hover`, scrolling), except on range inputs and in SMIL's events | Each finger has a range input whose one number holds x and y, and a `<set>` that begins and ends with its `touchstart` and `touchend` | [fingers.py](shared/py/fingers.py) `def sensor`, `def latch` |
| A scroll gesture takes every finger's touches away; without one, touch moves are throttled only if the page lets a finger pan | `touch-action: none` wherever a finger is read | [ui.css](css-fps/src/ui.css), [touch3d.py](css-physics/src/touch3d.py) `touch-action:none` |
| On Android, a first finger that the page hasn't seen within 1 s of its landing is cancelled | None: the pages' frames are far shorter ([css-fps's ARCHITECTURE](css-fps/docs/ARCHITECTURE.md) §2) | [sticks-android.js](css-fps/experiments/touch/sticks-android.js) `limit` |
| A lone finger's moves are held back until it has gone further than a tap's (8 px on Android, 15 elsewhere), unless a script takes the touch | None: css-physics holds a body from the landing on, and it catches up | [touch3d.py](css-physics/src/touch3d.py) |
| A SMIL end at the same moment as its begin is ignored ([MRE](bugs/chrome-smil-end-equals-begin.html)): a tap between two frames left a stick pushed | The end is 1 ms after the lift | [fingers.py](shared/py/fingers.py) `+0.001s` |
| A touch is mapped through each transform in 32-bit floats | That rounds y to whole px (12 million px away they're 1 px apart), so one number can hold x beside it. A finger's 1 px box can round to nothing there: a 1/128 px nudge in a `matrix()`, which is worked out in doubles | [fingers.py](shared/py/fingers.py) `1150cqw`, `1 / 128` |
| Two fingers can land in one frame, before any style knows of the first; Chrome does lay out between them | css-physics's second sensor lies over the first by an anchor on the first one's thumb, which moved | [fingers.py](shared/py/fingers.py) `def layers` |

### css-physics

| Chrome | What the code does | Where |
|---|---|---|
| Rules named for a container weren't re-matched deeper than its children (seen in 141, not reproduced in 153) | Every level repeats the body names, so each finds them on its parent | [ARCHITECTURE.md](css-physics/docs/ARCHITECTURE.md) `Owner names` |

### css-fps

| Chrome | What the code does | Where |
|---|---|---|
| Lengths are clamped at 2²⁵ *physical* px: on a 2× screen the player stepped back and right at load | The scroll range fits up to a 6× scale, checked at build | [gen.py](css-fps/src/gen.py) `SROWS`, `SCALE_MAX` |
| An elliptical clip or a `clip-path` under perspective gets a huge mask layer, repainted every frame ([MRE](bugs/chrome-perspective-clip-mask-size.html)): pieces of portals went missing | Portal windows are laid out as circles and squashed by their transform | [gen.py](css-fps/src/gen.py) `AdjustMaskLayerGeometry` |
| Software compositing loses pieces of 3D planes that cut each other inside a clip ([MRE](bugs/chrome-software-3d-split-under-clip.html)) | Portals stay 2 units clear of inside corners; textured balls are three flat faces placed with a 2D `matrix()`, not a 3D cube | [gen.py](css-fps/src/gen.py) `PMARG`, `Balls with materials` |
| A textured plane a few px from the eye is drawn stretched for a moment | The eye stays 4 units below the ceiling | [gen.py](css-fps/src/gen.py) `EYEC` |
| A layer under perspective is rasterized at its layout size, and blurs up close | Discs, portal rims and the rover are laid out 2–3× too large and scaled back; portal windows by a power of two picked from their size on screen | [ui.css](css-fps/src/ui.css) `__DSS__`, `__RSS__`, [rover.py](css-fps/src/rover.py) `RS = 2`, [gen.py](css-fps/src/gen.py) `KMAX` |
| CSS sees a held key only as `:active` on a focused button (Space), or as scrolling (arrows) | The whole game is one button; Enter toggles a popover; the arrows' scrolling goes through latches that bridge the key-repeat delay | [ui.css](css-fps/src/ui.css) `popover-open`, [gen.py](css-fps/src/gen.py) `LATCH` |
| `:focus` needs an active window, and the click that activates it also reached the game | A "click to play" layer that stays 0.4 s after focus returns | [ui.css](css-fps/src/ui.css) `click to play` |

The show also relies on Chrome loading an `<object>` only once it is rendered, then autoplaying the audio file in it:
[show.py](css-fps/src/show.py) `SONG`.

### js-minus-js

Numbers in brackets are entries in [ENGINE_NOTES.md](js-minus-js/docs/ENGINE_NOTES.md).

| Chrome | What the code does | Where |
|---|---|---|
| The HTML parser stops nesting at 512 elements [19, 20] | Pages are XHTML, and the levels are `display: contents` | [ccpage5.py](js-minus-js/compiler/ccpage5.py) `display: contents` |
| `animation-play-state` ignores values set by an animation, and an animation created paused is unreliable [9, 10] | The chain is shown and hidden with `display` instead of paused | [ccpage5.py](js-minus-js/compiler/ccpage5.py) `animation-play-state` |
| On macOS, a glyph's advance is read as signed 16-bit, so wider glyphs came out negative and characters read as blank [115] | The scan font builds a large width from several glyphs, none over 8,192 units; a check fails on a wider one | [mkfont2.py](js-minus-js/readback/mkfont2.py) `macOS`, [fontcheck.py](js-minus-js/readback/fontcheck.py) `32767` |
| Glyph advances are rounded where the desktop asks for full hinting, which breaks reading text by its width [115] | `text-rendering: geometricPrecision` while the editor is read | [ui_rb.py](js-minus-js/readback/ui_rb.py) `geometricPrecision` |
| The page's text is captured for Translate at the first layout after load (~330 ms), which landed on the first Run [113] | A 1px box changes size for a few seconds after load, so the capture happens before Run | [ui_rb.py](js-minus-js/readback/ui_rb.py) `rbwake` |
| A registered integer that isn't a single term silently becomes 0 | The build checks every one | [gen_css.py](js-minus-js/machine/gen_css.py) `lint` |
| No `inherit()` function in 153 [82] | State alternates between two sets of properties, A and B | [memtree.py](js-minus-js/machine/memtree.py) `parity` |
| Contenteditable: `pre` puts a pasted newline inside the line, pasted styles beat the page's, and an empty line needs its `<br>` [44–49, 75–78] | `nowrap` instead of `pre`; pasted elements reset with `!important`; the marker that reads a row comes first in it; no author rule matches a plain line `div`, because copying would write the rule into it | [ui_rb.py](js-minus-js/readback/ui_rb.py) `nowrap`, `unicode-bidi`, `sentinel` |
| A URL can't be computed in CSS (no `src()`) [54], and a document fetches an image URL once [61] | Every possible digit URL is in the stylesheet, picked by `if()`, with an alternating tag in it | [server.js](js-minus-js/net/server.js) `tag` |
| A refresh to the same URL doesn't reload | Each network frame alternates between two URLs | [server.js](js-minus-js/net/server.js) `alternating` |
| At most 6 connections per host | At most 4 held requests per browser; the rest poll | [server.js](js-minus-js/net/server.js) `MAXHELD` |
| A hidden scroller gets its old offset back when it is shown again [59] | The network's scrollers are outside the part that is hidden | [gen_css.py](js-minus-js/machine/gen_css.py) `outside #clk` |

node.css ([build.py](js-minus-js/net/nodecss/build.py)) depends on a stock Chrome's DevTools server, so it works around
more of it:

| Chrome | What the code does | Search for |
|---|---|---|
| The DevTools server has no `.xhtml` type [95] | The page is served as `.svg` | `js_in_css.svg` |
| Styles are computed once before the stylesheets load, which requests the wrong images [94] | The log is an `@import` at the top of the one stylesheet, so no rule applies before it | `IMPORT` |
| A value over 2 MB is dropped [105] | The largest table is split between `::before` and `::after` | `2 MB` |
| A frame in another process more than ~200 deep never loads [107] | `--disable-site-isolation-trials`, with `--isolate-origins` for the ticker | `site-isolation` |
| Requests to the local network are blocked | `--disable-features=LocalNetworkAccessChecks,…` | `LocalNetworkAccessChecks` |

### paint

Details: [ARCHITECTURE.md](paint/docs/ARCHITECTURE.md). Everything is in [build.py](paint/build.py).

| Chrome | What the code does | Search for |
|---|---|---|
| The memory cache would answer a write URL that was used before | Write responses send `Vary: *` | `Vary: *` |
| 500 dictionaries per site | The build allows at most 490 cells | `490` |
| A limit on outstanding requests | All reads happen in one document | `outstanding-request` |
| Queued requests fail when an HTTP/2 connection ends ([355006326](https://issues.chromium.org/issues/355006326)) | Marker images (canaries) among the reads tell when some were lost, and a second row of probes reads the blank cells again | `GOAWAY` |
| A document that never answers fires no event, and holds back the page's load event | The writer is an SVG document: its `<object>` is 300 px wide until the document is there, and a cell gives up on it after 15 s | `HANG` |
| An embedded document is a whole number of device pixels large, an image at least one wide: zoomed out, a length can be several px off | Numbers that reach a writer, or come back from a read, as a length take 10 px a step, enough at 25% | `UNIT` |
| What is inside a container gets its style, and asks for its images, after everything outside it | A wave's sentinel image waits a frame | `sentinel` |
| `overflow-clip-margin: calc()` is rejected ([MRE](bugs/chrome-overflow-clip-margin-calc.html)) | A plain `1px` | `overflow-clip-margin` |
| A `transition-delay` or play state from an `if()` on the element's own value can go stale | The parent decides and the child holds the value; the stroke's position alternates between two latches | `transition-delay` |
| ~1,000 frames per page | Writer frames are `<object>`s that load only when their cell is first painted | `WRITERS` |

## Chrome: optimizations

These are correct in any browser, but were chosen by measuring Chrome. Numbers are from each project's docs.

| Chrome's cost | What the code does | Where |
|---|---|---|
| Animations on one element cost (changing ones) × (all of them), each frame | Register reads are spread over nested elements, ~70 each (4.2 → 2.1 ms a frame with 32 bodies). js-minus-js gained nothing and keeps one | [readback.py](shared/py/cssgraph/readback.py) `PER_READER` |
| A `style()` test costs time for every rule, even for a body at rest | Rules name the body they belong to, and a sleeping body drops its name, so their tests are skipped | [rigid3d.py](css-physics/src/rigid3d.py) `gate_query` |
| A changing inherited property restyles everything below it | Poses don't inherit; children that need one ask with an explicit `inherit` (about 3× cheaper). Values that change each frame are kept off the solver's ancestors. paint hands the picked colour and the stroke down the same way, and an element per row stops them where nothing changed | [rigid3d.css](css-physics/src/rigid3d.css) `inherits:false`, [build.py](paint/build.py) `.rr`, [gen3d.py](css-physics/src/gen3d.py) `Pointer gating` |
| One explicit `inherit` makes Chrome restyle all of its siblings | The rover's static faces are in a group of their own | [rover.py](css-fps/src/rover.py) `static faces` |
| A frame has two style and layout passes when a timeline moved in the first, and the second restyles everything that inherits what is new | The solver is hidden (`content-visibility`) in a pass that has nothing to do on it, and a sleeping body's registers in every pass (0.64–0.73× the style and layout of a frame with bodies awake, 0.38–0.6× at rest, 0.93–0.96× where frames are so slow that both passes step) | [gen3d.py](css-physics/src/gen3d.py) `The lock` |
| Where animations set an element's custom properties, all its declarations are applied twice | Elements that run animations hold little else: start values sit on an ancestor, flags on plain elements below | [readback.py](shared/py/cssgraph/readback.py) `start_values`, [flags.py](css-physics/src/solver/flags.py) `at: another stage` |
| Showing or hiding a box marks every box above it for layout, up to one whose size and layout are contained | The lock's parent has `contain: layout size` (0.8 ms a frame) | [gen3d.py](css-physics/src/gen3d.py) `#LW{contain` |
| `:has()` without `>` searches the whole subtree on every pass (11–18% of a pass) | The style radios are tested with `#app:has(> …)`; the editor's checks start from a small section instead of the app root. paint's hover rules go down to the cell by children | [art3d.py](css-physics/src/art3d.py) `:has(> …)`, [build.py](paint/build.py) `CELL_AT`, [ui_rb.py](js-minus-js/readback/ui_rb.py) `:has() on the editors' section` |
| `cqw` units cost ~70 µs per element | The scene is laid out in fixed px and scaled once | [ui3d.css](css-physics/src/ui3d.css) `scaled once` |
| `url()` passed through `var()` is parsed again, and repainted, on every restyle | The portal rims' image and the art styles' textures are in declarations without `var()` | [ui.css](css-fps/src/ui.css) `rule without var()` |
| A long nested `if()` costs its whole text each time | Lookups are trees of `@function`s | [css.py](shared/py/cssgraph/css.py) `fn_tree`, [gen_css.py](js-minus-js/machine/gen_css.py) `MUXFN` |
| Each new animation model walks every registered property | Temporary properties share a small pool of names | [dispatch.py](shared/py/cssgraph/dispatch.py) `pool` |
| A frame normally has only one or two layout passes, so reading the editor a column per frame took ~50 frames | Nested elements that remember their size make Chrome lay out again up to 42 times in a frame, so the whole editor is read in one frame without painting (Run to compiled: 0.51–0.55×; [ENGINE_NOTES 112](js-minus-js/docs/ENGINE_NOTES.md)) | [ui_rb.py](js-minus-js/readback/ui_rb.py) `PUMPD` |
| Off-screen content is still styled | css-fps: portal windows out of view are `content-visibility: hidden` (lab 118 → 206, rooms 45 → 67 units walked a second). js-minus-js: so are RAM cells, and groups never written are `display: none` | [gen.py](css-fps/src/gen.py) `content-visibility`, [memtree.py](js-minus-js/machine/memtree.py) `content-visibility` |
| Every 3D layer costs compositor time, seen or not | Faces that can't be seen from the player's cell are hidden (~30% less compositor work) | [gen.py](css-fps/src/gen.py) `Face culling`, [cull.py](css-fps/src/cull.py) |
| A face is rasterized again whenever its size on screen changes, so on every frame of a walk; stacked layers with blend modes make that expensive | Each face's layers are baked into one repeating tile at build (rooms 42 → 52, lab 96 → 125 units walked a second), and the baked light is a dark PNG drawn as a `border-image`, with no blend mode | [tiles.js](css-fps/textures/tiles.js), [bake.py](css-fps/src/bake.py) `border-image` |
| A main-thread animation restyles every frame | Portal rims and rover wheels are compositor animations of `transform` and `opacity`, with `will-change` | [ui.css](css-fps/src/ui.css) `rimspin`, [rover.py](css-fps/src/rover.py) `rspin` |
| An endless animation inside `visibility: hidden` goes on, on the main thread | A portal's lid is `display: none` once it is open, by a 1 ms animation of its own (in the same keyframes as a `transform` it would take that off the compositor) | [ui.css](css-fps/src/ui.css) `lidoff0` |
| A background whose gradient moves is painted again even where it is fully transparent | The portal light's place is 0 on a face without the portal, so a shot repaints only the faces it leaves and lands on (raster per shot ~200 → ~40 ms, with the lids' and rims' changes) | [gen.py](css-fps/src/gen.py) `_spill` |
| Reading a register costs time even when it isn't used | Touch registers are read only under `@media (pointer: coarse)` | [gen.py](css-fps/src/gen.py) `TOUCH_REGS` |
| A layout or repaint spreads to the rest of the page | `contain` on the pointer grid, the console and the app; the app also gets its own layer | [rigid3d.css](css-physics/src/rigid3d.css) `contain:`, [gen_css.py](js-minus-js/machine/gen_css.py) `contain: strict`, [uipage.py](js-minus-js/machine/uipage.py) `will-change` |
| Every layout goes over all anchored boxes | A cell's rows of probes in paint take what is left of a flex row, instead of reading each other's widths with `anchor-size()` (a third of the layout time) | [build.py](paint/build.py) `Flex rows` |
| Each scoped timeline costs ~0.1 ms per layout | A drag in paint reaches every cell through `anchor-size()` instead of `timeline-scope` | [build.py](paint/build.py) `anchor-size(--drag)` |

## Test harness

These affect only the tools, never the pages.

| Browser or driver | What the tools do | Where |
|---|---|---|
| Chromium | Two sets of launch flags, `physics` and `fontcpu`. Benchmarks were taken with them, so they aren't merged | [browser.js](shared/js/browser.js) `fontcpu` |
| Chromium | `GPU=1` draws with a software GPU, because some drawing bugs show only there | [lib.js](css-fps/tools/lib.js) `GPU_ARGS` |
| Chromium | The 2²⁵ px check uses `--force-device-scale-factor`: Playwright's own scale setting doesn't reproduce it | [smoke.js](css-fps/tools/smoke.js) `force-device-scale-factor` |
| Firefox | Sets the scroll-driven animations preference, counts one step a frame, and copies through a real click | [lib.js](css-fps/tools/lib.js) `firefoxUserPrefs`, `STEPS`, `setClip` |
| Firefox, Safari 27.3+ | `NOIF=1` tests a copy of the page with `if()` disabled | [Makefile](css-physics/Makefile) `NOIF` |
| WebKit | `WEBKIT=<Safari version>` picks a build made for that Safari: Playwright's own is newer than any | [webkits.py](shared/webkits.py), [webkit.js](shared/js/webkit.js) `resolve` |
| WebKit | `page.screenshot()` flattens 3D; `picture(page)` takes the frame the compositor drew from the inspector's screencast | [webkit.js](shared/js/webkit.js) `picture` |
| WebKit | A drag is checked against the pointer, not the hovered cell: there is none | [overlaycheck.js](css-physics/tools/overlaycheck.js) `WK` |
| Real Safari | `safaridriver` forgets a pressed mouse button, so the press is sent again with each move ([script](bugs/safaridriver-pressed-button.sh)) | [safari.js](shared/js/safari.js) `pointerDown` |

`make engine-check` tests the Chrome behaviour css-physics and js-minus-js rely on; run it after every Chrome upgrade.

## What can be removed, and what would break

| When | Remove |
|---|---|
| Now: css-physics's minimum is Firefox 158, which has typed division | The `tan(atan2())` line, which only Firefox 157 (tested, not supported) still uses |
| css-physics needs Firefox 161+ | `1 * hypot(` (`HYPOT1`) |
| css-physics needs Firefox 162+ | The `#LM` size clock (`FFQ`; 161 may be enough, but wasn't checked) |
| Firefox ships `if()` | css-fps's `ffcompat.py`; css-physics's fallback too, once Safari before 27.3 is dropped |
| Safari before 27.3 is no longer supported | The inherited pose and colour copies |
| WebKit updates `:hover` while a button is down ([195832](https://bugs.webkit.org/show_bug.cgi?id=195832)), and no older Safari is supported | css-physics's `webkit_mouse.py` |

The projects also rely on Chrome behaviour that a fix would take away:

| If Chrome changes | Then |
|---|---|
| Registered properties losing their "animated" mark ([503630452](https://issues.chromium.org/issues/503630452)) | css-physics's body names (`container-name: var(--AN)`) and js-minus-js's RAM write latches (`--wnow`) stop working |
| 6 significant digits through `var()` ([40266999](https://issues.chromium.org/issues/40266999)) | css-physics's 6-bodies-per-word digests need checking again |
| View timelines of what is in a hidden subtree keeping their last reading (probe `hidden-timeline`) | css-physics's lock loses the state |
| Snapping put off during a touch gesture (probe `touch-snap-defer`) | drawing by touch in paint stops working |
| SVG animations that begin on touch events (SMIL; probe `smil-touch`), or range inputs that follow their finger outside themselves (`range-finger`) | css-fps's touch sticks and css-physics's dragging by touch stop working |
| Layout between two fingers that land in one frame (`touch-layout-hit`) | in css-physics, the second of two such fingers grabs nothing |
