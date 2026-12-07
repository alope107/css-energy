# rigid3d.css

A 3D rigid-body physics engine (boxes and spheres in a tray) that runs entirely in Chrome's style engine. `src/gen3d.py` generates the CSS; `src/build3d.py` builds pages. The solver itself (broadphase, narrowphase, solve, final state, lowering, emit/render helpers) is `src/rigid3d.py` and the stages it hands to `src/solver/`, with `src/rigid3d.css` for the page CSS it needs: css-fps runs the same module, so after changing either also run `make smoke` in `../css-fps/`. A refactor that should change no output: `bash tools/same-output.sh A` before, `… B` after, `diff -r A B` (14 generator configurations, css-fps's included). Read `docs/ARCHITECTURE.md` before changing the generator; `docs/BENCHMARKS.md` has the measured cost model; `docs/HISTORY.md` lists what already failed (check it before proposing an idea) and the open ideas.

## Hard rules
- IMPORTANT: generated pages contain **no JavaScript**, ever, unless the user explicitly asks. JS is fine in `tools/` and `experiments/` (test harnesses only).
- Chrome first, and Firefox 159+ (158 with `layout.css.scroll-driven-animations.enabled`) and Safari 26+ must keep working: after generator changes run `BROWSER=firefox bash tools/smoke.sh 16` and `BROWSER=webkit NOIF=1 bash tools/smoke.sh 16` too (Safari 27.0 has no `if()`; `NOIF=1` shows the page as it sees it; without it, as WebKit trunk does), and `BROWSER=safari bash tools/smoke.sh 16` when the Mac's safaridriver is up: Playwright's WebKit is newer than the Safari people run and missed a bug that broke every body's rotation there. Chrome's speed wins any trade-off; Firefox-only fixes go in `@supports (-moz-appearance: none)` blocks, fixes for a missing feature in a feature query (`@supports not (width: if(…))`) (ARCHITECTURE.md §6, §7). Speed matters; CSS payload size does not (but load time does).
- Verify your own work in headless Chromium and report numbers or screenshots as evidence. Don't ask the user to test something you can test.
- Don't open or `cat` generated pages: they're 1–30 MB. Use grep, Python or the tools.

## Setup
- Python 3.10+ (stdlib only). `npm install` for the tools; run them from the repo root (they resolve page paths against the cwd).
- Browser launch (`CHROME=`, the `physics` profile, the image's Chromium fallback) and the harness shared with js-minus-js: `../shared/README.md`. This project's own helpers are in `tools/lib/physics.js` (camera projection, BODYINFO, freezing). After changing either, run `make test-shared` at the repo root and `smoke.sh`.
- Firefox: `BROWSER=firefox` (evaluate-based tools only: smoke, floatcheck, grabtest, perf3, …; tracing needs Chrome); `FIREFOX=/path` overrides.
- WebKit: `BROWSER=webkit` (Playwright's WebKit; headless it's WPE; the image's `/ms-playwright/webkit-*` unless `WEBKIT=/path/pw_run.sh`), evaluate-based tools as for Firefox. Its screenshots flatten 3D (a software snapshot): look at a frame of a `recordVideo` recording instead.
- Safari: `BROWSER=safari` drives the real Safari on the Mac host through `safaridriver` (`../shared/js/safari.js`; setup and limits: `../shared/README.md#safari-on-the-mac-host`): evaluate-based tools, `smoke.sh` included, one at a time, pages served by the repo-root server on :8765. No `NOIF` needed for Safari 26.x/27.0: it has no `if()`.
- **Don't `npx playwright install` in the devcontainer:** it garbage-collects the image's other browsers, `/usr/local/bin/chromium`'s target included (restore with `npx playwright@1.63.0 install`).
- After a Chrome upgrade: `make engine-check` at the repo root (the behaviours this engine depends on; `../engine/README.md`).

## Commands (repo root)
- Debug build (readable names + BODYINFO, which the tools need): `COUNTS=16 PLAIN=1 python3 src/build3d.py out/p16.html` (`SCENE=tower|rain|stack`, `NBOX_FIX=4` for 4 boxes and the rest spheres)
- The engine is one cssgraph program (`../shared/py/cssgraph/DESIGN.md`): the solver's stages (`src/solver/`, with
  #LS's and #LT's flags in `solver/flags.py`) and gen3d.py's (and css-fps's) own values; `rigid3d.lower_model()` lowers it (cssgraph's `lower()`: dead values,
  inlining, inheritance, shared names) into the Gen, whose emitter writes the page. `make test` runs the stages in
  Python (no browser, ~1 s). A refactor must keep the output's meaning: `bash tools/same-output.sh A` before, `… B`
  after, then `python3 tools/same-meaning.py A B` (0 differ); a change to the lowering renumbers the shared names
  (`--zn…`), which same-meaning can't follow: compare the next state in Chromium from one frozen state instead.
- Smoke and regression tests (pass/fail, ~4.5 min): `bash tools/smoke.sh 16`, after every generator change. Besides the physics check it runs `statcheck.py` (every scene declares every body's start state; boolean gates only on 0/1 flags), `floatcheck.js` (no body asleep in mid-air, on load or after switching scenes), `grabtest.js` (dragging one body moves no other) `overlaycheck.js` (the grab ring, pin and tether follow the drag) and, in Chromium, `touchcheck.js` (touch dragging on a phone-sized touch screen); each guards a bug that shipped. Make skips unchanged passing checks (`up to date`); `RERUN=1` runs them all. The checks run in real time, one at a time: run nothing else beside them (another browser job, a fuzz), or they see fewer frames and grabtest catches less (`../shared/README.md#parallel-runs`).
- Step cost: `node tools/tr.js out/p16.html 1500 1500`; compare variants with `bash tools/bench.sh 3 a.html b.html` or `node ../shared/js/ab.js -p bigmed 'node tools/tr.js {} 1500 1500' a.html b.html` (pass one page twice for the noise floor).
- User-level fps (chaos/settle/idle/drag/hold): `node tools/perf3.js out/p32.html`
- The widgets style: `node tools/widgetcheck.js out/p16.html` (clicks and typing on the moving faces, the wired controls; after changing art3d.py's widgets).
- Touch: `node tools/touchcheck.js out/p16.html` (real gestures through Chromium's gesture recognizer over CDP, phone viewport; `TOUCHCHECK_SHOT=x.png` saves a mid-drag frame); `TOUCH=1 [TOUCHDRAG=1] node tools/tr.js …` times touch mode. Synthetic touch has no show-press or long-press: for those and Android's input path, the emulator (`../shared/android/README.md`, ~9 min to boot, about 1 fps for the engine) with `experiments/touch/android.js`.
- Profile one step (freeze + ablate) and microbenchmarks: the `perf-profile` skill. Tool index: BENCHMARKS.md "How to measure".
- Sparse regime: `SCENE=field TRAY=2 FIELD_GAP=30 COUNTS=32 PLAIN=1 python3 src/build3d.py out/g32.html`, then `node tools/sparse.js out/g32.html 32 c`; freeze mid-drag with `BODY=k node tools/freezegrab.js`.
- Published site: `python3 src/build3d.py out/x.html` (one page per count, its CSS in linked sheets named by what they hold: shared ones in `out/x/`, the count's in `out/x/N/`; ARCHITECTURE.md §4); CI deploys `../deploy/assemble.sh css-physics <dir>`
- Other engines against Chrome: `node tools/xcheck.js out/p16.html [ms] webkit webkit:noif firefox` freezes a state and compares every value on every level (`XFROM=webkit` takes the state from WebKit; static, so load doesn't matter). `smoke.sh` runs it for `BROWSER=firefox|webkit`.
- Motion checks: `node tools/filmstrip.js page.html out.png [delay] [dur]` (compositor frames as a contact sheet, plus a snap-back score); `node tools/transcheck.js page.html` (transform transitions must restart where the running one was).

## Working style for performance work
- Hypothesis → microbenchmark or freeze+ablate → change → short tests at 16 bodies → validate at 32, the most the pages build (a 32-body build takes about 11 s).
- Anything that changes how things move (transitions, animations, interpolation) needs a motion check: `filmstrip.js` on it and on the unchanged page, comparing snap-back scores. Screenshots and fps looked perfect on a page whose bodies jumped back and forth.
- Timings are noisy: interleave repeats and compare relatively. Check physics (`smoke.sh`, `sleepy.js`) before reporting a speedup.
- Record new measurements in `docs/BENCHMARKS.md` (replace the old number, don't append history) and every dead end, with its reason, in `docs/HISTORY.md`.

## Non-obvious gotchas
- `var()` of a registered number keeps only **6 significant digits** in Chrome and Firefox, **6 decimal places** in WebKit (1e-8 is 0 there); the wake digests rely on this (6 bodies per decimal word, integers both keep).
- Registers read back a hair off (46 as 45.999999): Chrome's rounding hides it, WebKit's doesn't. Compare a register that holds a whole number (`SC`, `GYP`) with a margin, never exactly; an exact test woke every sleeping body in WebKit. Registering it `<integer>` doesn't help: WebKit doesn't round an animated `<integer>` ([327925](https://bugs.webkit.org/show_bug.cgi?id=327925)).
- `@container` rules with an **absent** container name are cheap only at shallow depth: the lookup walks every ancestor and scans its name list (about 0.2 µs + 0.6–0.9 ns × depth × names; about 0.2 + 0.01 × depth µs in the engine). A present name costs 0.2 µs, `style(--flag)` 0.5 µs, `style(--flag: 1)` 0.8 µs, a range query 1.7 µs (mini PC, 2026-10-17). Gate with owner names (`b{i}`), and put `container-name: var(--AN)` on **every** level, so each level finds its owner name at the parent (Chrome 141 also didn't re-match deeper named rules; not reproduced in 153, `../bugs/README.md`). Nested queries evaluate the innermost first.
- `style(--x)` (no value) on a registered property is, in Chrome, true iff its value differs from the initial value (in Firefox: always); `BOOLQ=1` gates 0/1 flags with it (off by default, for Firefox). Never for a multi-valued flag: `style(--GIr)` as body 0's grab gate was true whenever any body was held, so every drag also pulled body 0 (the generator now skips flags tested against other values).
- Scene start states cascade: the first scene's `#INI` rule is overridden by the selected scene's, so every scene rule must declare every body's `--isc` (start sleep counter), or a body keeps another scene's "asleep" and hangs in mid-air. Test scene switches with a real press (~150 ms): an instant click flips the radio without the reset.
- A `:has()` whose argument isn't anchored with `>` (`#app:has(#x:checked) …`) searches the whole subtree once per style pass, as soon as anything restyled that pass tries one of its rules: the art styles' first scoping cost 11–18% per pass. Test radios that are the anchor's children (`#app:has(> #x:checked)`), as `art3d.py` does.
- CSS math functions (`mod`, `round`, `pow`) are dear: a digit extraction costs about 5 µs. Anything computed per sleeping body per pass kills the sparse regime; charge awake bodies instead (the digests do; this is why spatial cells lost). The N² floor is the rule visits (about 3 per pair), not the near tests.
- `freeze3.js` wobbles every register: a frozen page's base is 2–3× the live base. Compare frozen variants with each other only.
- Gauss–Seidel order: tray planes **first**, then pair rounds. Planes-last leaves stacks with phantom velocities that never sleep.
- Keep the `.ts` timeline-scope wrappers **above** `#RB`. Inside `.rz`, rendering vanishes.
- The camera constants (`PERSP`, `TILT`, `CAM_TY`, `CAM_DIST`) live in `gen3d.py`, `ui3d.css` (placeholders filled by build3d) and `tools/lib/physics.js`: change all three.
- RATE below 90 doesn't settle piles. Sleep is tested on displacement, not velocity.
- The CSS `font` shorthand resets `font-variation-settings`; declare the latter after it.
- Non-PLAIN builds prefix and minify every engine name (`F1a`, `K2c`: an upper-case prefix letter, then base 36); debug
  only on PLAIN builds. A custom property in shared CSS (ui3d.css, art3d.py) that an engine registers takes its type:
  build3d.py fails the build on one; name per-face art variables in lower case.
- Headless Chromium here composites in software: SVG filters and backdrop filters cost much more than on a GPU, and a
  backdrop filter under a 3D rotation at DPR 2 is clipped (a Chrome bug, `../bugs/README.md`). Judge the art styles'
  looks on the GPU path: `--use-angle=swiftshader --enable-unsafe-swiftshader --ignore-gpu-blocklist` (`extraArgs`).
- Label the CSS you add (`lbl.section` / `lbl.group` in gen3d.py and build3d.py, `/* === … === */` in ui3d.css;
  `../shared/README.md#labels-in-generated-css`). `python3 ../shared/py/csslabel.py out/p16.html` prints a page's outline.
- Touch (ARCHITECTURE.md "Touch") rests on three Chrome behaviours `make engine-check` probes: layout re-snaps wait while a scroll gesture is active (the "finger down" bit), `scroll-axis-lock: none`, touch deltas unprojected onto a 3D-transformed scroller. Anything inherited from `#TI` changes every frame of a drag: zero it where unused (`.view`, `.rz`), as `--sx` is.
- Safari 26 (ARCHITECTURE.md §7) doesn't re-apply an explicit `inherit` of a registered non-inherited property when the parent's value changes: the child keeps its first value. Every `inherit` of a value that changes needs an inherited copy in the `WebKit: explicit inherit` block of gen3d.py (as the pose, shadow and face colours have); `tools/posecheck.js` (in `smoke.sh`) checks the pose's.
- WebKit (ARCHITECTURE.md §7): no `if()` before Safari 27.x; one step per frame (two-thirds speed at 60 Hz), as in Firefox; `tan()` of `atan2()` of a relative length (`cqw`, `em`) is wrong in Safari 26.x (degrees read as radians): divide lengths with typed division instead (`calc(100cqw / 900px)`), with the old form declared first for Firefox 157.
- Firefox (ARCHITECTURE.md §6): `style(--flag)` is always true (hence `BOOLQ=0`); `x - hypot(…)` is `x + hypot(…)` (hence `1 * hypot`); no `if()`; style-query rules aren't re-matched after animation-driven changes (the `#LM` size-container clock forces it, so anything below #LM positioned in percentages or sized in `cq*` units follows #LM's box: register such a value, like `--u`).

## When compacting
Preserve: the files modified, the benchmark commands and numbers from this session, and any hypothesis still being tested.
