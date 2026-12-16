# History: dead ends and open ideas

**How the design evolved (Oct 2026).** A 2D engine (rigid.css, Oct 9; in git at `91d73bc:css-physics/archive/rigid2d/`) established state in
layout read back through view timelines, solver levels as nested elements and `@container style()` gating. The 3D
port followed (Oct 9–10; the pre-optimization generator is at `83d4fde:css-physics/archive/rigid3d-v3/gen3d_v3.py`). One optimization session (Oct 10) produced today's architecture:
planes-first rounds, `K/J/JP` accumulators, the soft box patch, owner-named gating, the #LS/#LT split, two registers
per element, `.ts` scope nests, digests, `SHARE`. Oct 13 tried spatial partitioning; Oct 17 added Firefox, Oct 21 Safari;
Oct 18 replaced tap-to-pick-up touch with touch-and-drag (ARCHITECTURE.md "Touch"). Bugs that
shipped are CLAUDE.md gotchas, guarded by `tools/smoke.sh`.

Numbers are from BENCHMARKS.md (mini PC, Chromium 153) unless marked "141" (an older 2-core VM, Chromium 141).

## Paths that didn't work (or didn't pay)

### Solver and physics

- **Planes solved last:** a stack's floor push never reached the bodies above within the step; phantom downward
  velocities, stacks never slept.
- **`PATCHB=soft`** (soft box/box patch): leaning piles jitter and never sleep. **`PATCHW=depth`:** over-levels tilted
  boxes, which rock every other step.
- **Velocity-based sleep test:** phantom split-impulse velocity kept resting boxes awake.
- **Sleeping a cluster at once** (Dec 16, branch `phys-angles`, `experiments/sleep/README.md`). These were tried to
  make sleep more aggressive or to make a stack sleep together, and all three froze bodies mid-motion. Re-woken from
  their sleep at rest, a box on flip fell 154–160 px and turned 3.1 rad, and rain's bodies moved 6–24 px. Without the
  wakes, nothing re-checks a cluster that has gone to sleep while one of its bodies still tips slowly.
  - Wake hysteresis: a small move restarted the count at 2, so a creeping body woke no neighbour. Rain's wakes fell
    from 14 to 3–5.
  - A global hold: no ready body slept while any ready body was blocked. At the default thresholds, rain-MRP's one
    rocking box then kept all 32 bodies awake.
  - Blocking at two hops: a body touching a blocked body was blocked too, at one digest more. It fixed css-fps's lab
    stack at raised `SLEEP_DX`, but froze bodies like the others.
  Raising `SLEEP_DX` and `SLEEP_DA` did what was wanted, and the engine kept no code for these.
- **RATE 60 or 45:** at 32 bodies RATE 90 is all asleep at 3.5 s; at 60 five bodies never sleep, at 45 only 12–20 of
  32 sleep (BENCHMARKS §1). At 60 stacks also sink.
- **Starting every zero-velocity body asleep:** upper layers floated in mid-air. Only bodies on the floor now.
- **Angles (or MRP) instead of the quaternion in the registers** (Dec 16, branch `phys-angles`,
  `experiments/orient/REPORT.md`): no register saved (qw is already derived: 3 either way). Euler, rotation vector and
  modified Rodrigues parameters all fix the quaternion's one weakness, boxes resting upside down (qw ≈ 0, where
  sqrt(1 − v²) turns var()'s 6-digit rounding into ~1e-3 rad of tilt: they jitter and never sleep), but cost +4–9% a
  pass at 32 bodies and +10–18% in the sparse regime: the quaternion is rebuilt on #LS for every body (3 more
  declarations each). Worth it only once that rebuild is gated to awake bodies. Gated since (round 2: rebuilt where
  it's read, `ORIENT` in solver/orient.py, css-fps too): every encoding within 1–4% of quat, which got 4% cheaper
  in the sparse regime; which one becomes the default is open.

### Style engine mechanics

- **Unnamed `@container style()` gates:** each rule evaluates its style() every pass, matching or not (2.5–3.5 µs in
  141, 0.8 µs now), which dominated sparse scenes. Replaced by owner-named containers.
- **Container names on L0/L1 only:** named rules deeper down didn't re-match (Chrome 141; not reproduced in 153,
  `../../bugs/README.md`). Names are on every level, which is also the cheap lookup.
- **`@function`:** about 2–3× slower than the same math inline (141).
- **`if()` selection inside hot properties:** about 4.2 µs per property against 2 µs for calc (141). The 153
  microbenchmark (BENCHMARKS §2) shows 2.70 against 2.61 µs, so this may no longer hold: re-check before relying on it.
- **Anchor-positioned registers** (state read through anchor positioning instead of view timelines): about 5 ms of
  layout per frame (141).
- **`:has(:nth-child(k):hover)` pointer:** about 30 ms per mouse move; replaced by `anchor-name` on the hovered cell.
- **`.ts` timeline-scope wrappers inside `.rz`:** rendering vanished.
- **Explicit inheritance of #LS's children** plus a live toggle on #LS: idle cost 15 ms (141). Fixed by the #LT split,
  the plain wrapper and `.rz`.
- **Compositor interpolation of body poses** (`transition: transform`, a removed `SMOOTH=<ms>` option, so the
  compositor glides at 60 fps while physics runs at 4–9 fps):
  - Doesn't fire on `.bw` (changes from an element's own animations don't start transitions); only `.bd` transitions.
  - **Bodies jump back and forth:** each restart begins at the pose's *base* value (the spawn point), not the animated
    pose. `tools/transcheck.js`: 677 of 935 restarts more than 2 px off (up to 216 px); `tools/filmstrip.js`: 122
    snap-back cells per 1000 against 1.5. An unregistered copy failed the same way; a minimal page didn't reproduce it.
  - Halves the physics rate: restarts cost ∝ registered properties, which are page-global (BENCHMARKS §4).
  - Screenshots and 60/s draw counts looked perfect; only frame-by-frame checks showed it.
- **Inlining multi-use props** (`INL_ONLY1=0`, 2026-10-18): 4% fewer props at 48 bodies (`INL_DEPTH` 2–6 makes no
  difference), but the frozen 48 pile is unchanged: `ab.js` 12 rounds 0.991 (IQR 0.933–1.035) against an A-vs-A of 1.020
  (0.969–1.065). A first 6-round run without the control said 0.92: noise. Inlining more by raising the cost model's
  threshold (8.3 → 17 or 30, 7% or 13% fewer props) made the step 15% and 18% *slower*: a microbenchmark of one temp
  with U consumers says inlining pays up to U ≈ 5 (`../../survey/exp/fn/mkfn.py`), but the engine's temps don't follow it.
- **Hypothesis rejected: inherited custom properties are copied per level.** Inherited and non-inherited cost the same
  over 50 levels; 6,000 declared at level 1 cost 7.0–7.4 ms at 8, 66 and 130 levels deep.

### Spatial partitioning (Oct 13)

- **Spatial cells (`CELLS=1`, removed from `gen3d.py` on 2026-10-18; `83d4fde` has it):** awake bodies mark the 120-unit floor columns and rows in reach as
  digits of decimal words; a sleeper is present (named, touchable, wakeable) only when its column and row are marked;
  a pair's near test becomes a name-only nested rule. Correct but **slower**: one-body drag through 64 sleepers
  22.3–22.5 ms per pass against 16.1–16.3 for the all-pairs digest; 96 bodies with 4 awake about 60 against 35 ms. The
  sleepers' bookkeeping (cell properties and a digit extraction each) is about 6.6 ms at 64, more than the near tests
  it saves; the digest charges only awake bodies. All awake (frozen tower 48), all variants within about 5%.
- **`OWNLEV=1`** (unnamed rules at the round levels, to dodge the absent-name walk): 27 against 22 ms per pass in the
  64-body one-body drag.
- **World-AABB broadphase:** keeps 108 of 118 sphere-near pairs at 64 bodies (37 touch); piles are full of close pairs.
- **Range style queries as the broadphase:** 1.7–2.3 µs per rule, about a property; per axis more than the `hypot` flag.
- **Per-body readback elements:** no gain (3.1 against 2.5–2.6 ms at 420 registers); unchanged timelines aren't
  re-sampled.
- **Considered, not built:** dynamically bound contact slots (no dynamic indexing: O(N) terms per input per slot,
  ranking O(N²)); Jacobi rounds (per-body sums cost more than the aliases saved; stacks need Gauss–Seidel); per-pair
  container names (N²/2 idents per level); K rules per pair under per-cell names; content-visibility or display:none
  per pair (rules must inherit into the chain).

### Firefox (Oct 17)

- **Container names from rules on a wrapper `#LN`** (portable instead of `if()`): every gate on #L0 had to become
  inherited, N² near flags included. Chrome, frozen 48: +6% (+11% with `BOOLQ=0`). Replaced by a Firefox-only block.
- **Moving the #LM clock into padding** to keep its box still: stopped the re-match.
- **Shrinking boxes 2–4%** so resting faces don't intersect: Firefox still draws whole bodies in document order.
- **A second step per frame:** not found; Firefox samples view timelines once per tick.

### Safari (Oct 25, the real Safari 26.6 on macOS)

- **Making pencil's filter on `.view` reach the scene:** `overflow: hidden`, `contain: paint`, `isolation: isolate`,
  `will-change: filter` or `transform`, `clip-path: inset(0)` on `.view`: no effect. WebKit runs a reference filter
  on the layer's own painting only, and every plane of the scene is its own layer
  (`../../bugs/webkit-reference-filter-composited.html`).
- **The filter on every plane instead, bodies included:** wobbles everything, but a moving face repaints and is
  filtered again every frame: 62 -> about 30 fps at 16 bodies. The scenery alone costs nothing (BENCHMARKS.md "Safari").

### Safari (Oct 21)

- **Registering `SC` and `GYP` as `<integer>`** so their registers read back exact: WebKit doesn't round an animated
  `<integer>` (45.999975 stays, [327925](https://bugs.webkit.org/show_bug.cgi?id=327925)). Margins of 0.5 instead.
- **A second step per frame:** WebKit samples view timelines once per frame too (0.97–0.99 steps per frame).

### Touch (Oct 18)

The old touch input was a scrollable layer 3× the arena: tap a body (`:hover` on a cell gave the point), drag
anywhere, tap again to drop; Chrome's axis lock bent diagonal drags. Behaviour was read from the Chromium source
(`ui/events/gesture_detection`, `GestureManager::GetHitTypeForGestureType`) and tested with CDP touch (gesture
recognizer, no show-press) and the software-emulated Android emulator (`../../shared/android/`).

- **`:active`/`:hover` as the press:** set only by show-press (100–150 ms still), `:active` cleared at the slop by
  tap-cancel. A quick drag gets neither; hence the old "tap again to drop".
- **A range slider's `:active`:** never set for touch (`SliderContainerElement::HandleTouchEvent`); one axis anyway.
- **`scroll-state(snapped)` as the press:** follows the would-snap target mid-gesture (`snapchanging` timing).
- **The dragged scroller snapping itself back:** Chrome's end-of-gesture snap is animated (200 ms per 100 px, 500 ms
  after a fling) and part of the gesture: the follower stayed frozen and the body was pulled back along the drag.
- **A held-time snap area exactly at the offset:** a frame behind at release; Chrome animated a sub-pixel snap for
  250 ms before ending the gesture. The area is now 80 units bigger.
- **A grid of small scrollers as touch tiles:** bodies are 20–40 px on a phone, so ~8 px tiles, over 1,000
  scrollers. Per-body handles name the body exactly.
- **The touch-down point inside a handle** (to grab off-centre and swing boxes): nothing gives it on a quick drag.

### Art styles (Oct 23)

- **Scoping a style with `:root:has(#a-NAME:checked)`:** a `:has()` whose argument isn't anchored with `>` searches
  the whole subtree (the engine and 5,040 pointer cells) once per style pass for each style, as soon as something
  restyled in that pass tries one of its rules: the default page cost 11–18% more per pass at 16 and 32 bodies,
  with 11 styles. Gating the per-frame rules by container name instead got that to 13%; the rest came from the static rules.
  Now the radios are `#app`'s children and every test is `#app:has(> #a-NAME:checked)`: ±0 (BENCHMARKS.md).
- **Oil: regular brush stripes on the faces:** under the smearing filter they read as corrugated cardboard. The
  impasto is now a lit noise in the filter, over everything.
- **Impressionist: colour flecks** (thresholded colour noise, soft-light) read as confetti, and a posterized
  displacement (each patch shifted by one vector, meant as dabs) punched holes through the bodies' edges.
- **Pixel in user-space units** (5 px cells, `feFlood x="2"`): WebKit draws nothing (bug 323497, `../bugs/README.md`).
  In `objectBoundingBox` units it draws, but its dilation comes out a pixel short; merged over the source it worked.
- **Specular as pow(n·h, p) in the deferred-lighting filter (Nov 28):** every filter step stores 8 bits per channel,
  so n·h is off by up to ±0.012 and the power's slope (×24–40) turns that into a grid of steps one filter pixel wide
  across every highlight. A finer normal map (160 px) didn't help. The highlight is now a product of per-channel
  Gaussians of n − h, whose 8-bit difference keeps its precision (`fx3d.deferred`). A half vector passed as a gradient
  block also showed a grid: Skia dithers gradients by one level, which the highlight magnifies; it's the plain
  background colour now.
- **`k4` in `feComposite arithmetic` for an offset:** k1–k4 apply to alpha too, so `N − H + 0.5` gave alpha 0.5 and the
  next primitive un-premultiplied the colours by it (the highlights vanished). Offsets now keep alpha ≥ 1, which clamps.
- **Glass (Nov 28):** glass marbles and blocks refracting what is behind them, `backdrop-filter: url()` with
  `feDisplacementMap` (a ball-lens map per sphere, the bevel normals per face, one displacement per colour channel for
  dispersion), caustics on a pool floor, coloured shadows with a caustic spot. It worked in the 3D scene (Chrome only),
  but every visible face and disc read its backdrop and ran three displacements every frame: 8 fps in software
  compositing at 16 bodies, and "hella slow" by hand. Dropped; in the svg-shading branch's history (9e19514).
- **Normal-mapped materials (Nov 28):** materials first ran studio's per-pixel lighting filter with two more
  `feImage`s per face: each texture's normal map (tiled in px by an SVG pattern) bumping the bevel's normals, and its
  colour map times the albedo. It looked richer (grain and tread catching the light, rounded edges), but the
  per-pixel filter on every face and ball halved the frame rate (0.24 of original in software compositing, 0.38 on
  SwiftShader; without it 0.53 and 0.69). The user preferred the speed: faces are now lit per face in CSS. In eef8fa5.
- **Balls as faceted spheres (Nov 29):** a sphere of 8 × 12 textured facets (trapezoids on the sphere, the texture
  wrapped like a map of the globe) per ball. In the scene's one 3D context that was ~1,150 more planes to sort: 2 fps
  at 16 bodies. Each ball as its own flattened, camera-facing 3D context (one plane in the scene) didn't help much: the
  cost is per composited layer, about 0.24 ms per facet per frame in software compositing (linear: 96, 48, 24 facets
  gave 2, 5, 8 fps; 18 without). A cube of 6 faces inside the ball, masked to its outline, costs nothing measurable and
  turns the texture just as well; the shading over it hides that it's a cube.
- **A spotlight filter on a floor that never changes (Nov 28):** studio's `feSpotLight` floor costs nothing on the GPU
  path, but in software compositing it was filtered again on every frame (30% of materials' frame rate). Materials
  bakes the light into two small images instead (`fx3d.spot_floor_maps`); studio still has the filter, with its bump.
- **Glass discs in `objectBoundingBox` units:** in a backdrop filter, Chrome's `feDisplacementMap` scale wasn't scaled
  to the box (no visible refraction). Discs are a fixed 112 px, scaled by `transform`, and the filter is in px.
- **Glass in headless screenshots at DPR 2:** software compositing filtered only a corner of each marble (a Chrome
  bug, `../bugs/chrome-backdrop-filter-software-dsf.html`); GPU compositing is right. Check looks with SwiftShader:
  `--use-angle=swiftshader --enable-unsafe-swiftshader --ignore-gpu-blocklist`.
- **Dropped styles, again (Nov 29):** cel, baroque, Mondrian and crate (a plain-CSS textured style), when the user
  trimmed the page; in main's history before the trim branch. The face widgets were their own page
  (experiments/widgets, an 8-body engine with larger boxes, a recorded TV video, a camera select); they're now the
  widgets style on the main page, on its own boxes (smaller faces: fewer, smaller controls; a CSS DVD logo for the TV).
- **Dropped styles** (in f22b31f): wireframe, undulating, impressionist, oil, plasma and pixel were built and
  measured, then dropped when the user picked which to keep. Wireframe, plasma, pixel and oil were also the ones that
  cost most frame rate in software compositing (BENCHMARKS.md at that commit).

### Alternative compute substrates

- **Variable-font metrics** (`1ch`/`1ic` read HVAR, `1ex`/`1cap` MVAR, exactly, at style time):
  each new set of axis values is a new font instance (47 µs at 8 axes, 106 µs at 64 axes with 200 regions, BENCHMARKS
  §3), 4 outputs, 14-bit inputs. Rigid-body math is branchy and changes every step: a rotation matrix cost about 105 µs
  in a font against 36 µs in CSS (141).
- **GSUB shaping as arithmetic:** about 25 ns per glyph per lookup, but dozens of lookups per multiply, and outputs
  still need registers. Break-even at best.
- **avar2** (Chrome 148+): a hidden layer, but neither the per-instance cost nor the input precision improves.
- **Paused animations as evaluators:** about 128 µs per element against 9–13 µs for calc.
- **`var(ident(…))` dynamic indexing:** unsupported in Chromium 141 and 153.
- **Iframes for parallelism:** only cross-site iframes get their own process, and the only script-free channel
  between frames is the iframe's size, parent to child. A single-origin artifact can't use it.
- **Newer Chrome:** 153 is only about 10–15% cheaper per property than 141.

## Open ideas, not yet tried

- **Spheres only:** 1.5–2.5× faster per step, about a third more bodies (48 → 64) at equal fps; per-body overhead,
  registers and the N² pair table remain.
- **Contact slots read by anchor name** (from js-minus-js; `../../COMPARISON.md`): pick a partner's anchor name with a
  two-level `if()` and read it with one `anchor-size()`, so K slots per body make pair rules O(N·K). Caveats: the value
  arrives in layout (the solver must sit under a size-container reader); anchor-positioned registers once cost about
  5 ms of layout per frame; choosing partners still needs the broadphase. js-minus-js measured the layout side: a size
  container restyles its subtree inside layout every dirty pass, and each rendered anchor costs ~1.5 µs per layout pass
  (its ENGINE_NOTES 34, 40). First: a microbenchmark against the per-pair
  rules at 64 bodies.
- **AVBD** (Giles, Diaz and Yuksel, SIGGRAPH 2025): body-centric gather, stable stacks at few iterations; but a
  per-body 6×6 Hessian with LDLᵀ is costly in calc, and warm starting needs per-contact registers. Prototype in JS
  first.
