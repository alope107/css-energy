# More data per register: packing

Chromium 153.0.8010.12 (`physics` profile), mini PC, CPUs 4–5; interleaved in one process, unleased, other agents
running. (Written by the lead from the agent's hand-back.) Commands run in `shared/exp/regs/pack/` with
`NODE_PATH=/workspaces/css-energy/css-physics/node_modules taskset -c 4,5`.

## Verdict

1. **One view timeline carries 29 bits end to end, or two independent 22-bit values.** Layout and the timeline
   aren't where bits are lost; `var()` is (6 significant digits, ~20 bits), on the write (`top: calc(1px*var(--n))`)
   and the read. Three exact ways round it (thousands of random values, edges included):
   - **Animated `<integer>` readback** (`int.js`): in Chromium and Firefox a literal or *animated* registered
     `<integer>` crosses `var()` with every digit (only calc-computed ones are cut, ENGINE_NOTES 2). One linear
     readback gives the exact tick count; with 29 bits (top + inset write, 2^25 px scroller) exact except the first
     and last tick. Split with `mod()` / `round(down)`.
   - **Fields from the animation engine, no calc** (`ext.js`): one animation per field on one timeline; `steps(S)`
     over the range = high digits; `animation-iteration-count: T/P` + `steps(S)` = (w mod P)/(P/S). Exact only with
     the range shifted half a tick: `cover calc(0% - 0.03125px) cover calc(100% - 0.03125px)` (else ~0.4% off by
     one). Fields < 1e6 (20-bit words signed).
   - **Two-ended register** (`ext2.js`): one value moves the timeline's start (end inset), the other its end (start
     inset, or the subject's height); each read on a fixed-length px range anchored at `cover 0%` / `cover 100%`.
     2 × 22 bits exact; limit 2^18 px per value (range offsets are float Lengths).
2. **Packing saves ~10–25% of register cost, not more.** 768 fields, all changing; baseline (one field per
   timeline) 10.9 µs per field per pass. int2 (two fields per timeline, `<integer>` readback split in calc) 8.1 µs
   (0.75×); pack2 (two `steps` animations) 9.7 µs (0.91×); pack3 0.85×. Splitting in calc beats an extra animation
   (~3 µs a frame each outside style). Most of the cost stays: the readback animation, its registered property, the
   next-state and write declarations.
3. **A bigger cost found on the way: per-frame animation work grows as (animations whose timeline moved) ×
   (animations on that element), ~56 ns per pair**, in `LocalFrameView::RunPaintLifecyclePhase`, outside
   `UpdateLayoutTree`/`Layout`, so the projects' style+layout metrics miss it. 768 moving readbacks on one element:
   34 ms/frame; spread over 16 nested elements 3.0–3.5 ms; main thread 47 → 17 ms/frame (0.35×). One of 768
   moving: 0.3 ms. css-physics has 422 animations on `#JLS`: paint phase 3.7 ms/frame at 32 bodies, 1.4 at 16.
   js-minus-js has ~392 on `#cpu`, few moving per pass.

## Measurements

**Capacity** (`cap.js`): raw readback within 1/16 px for 2000/2000 values written at 1/64 px (`current_time` is
integer µs at 16 µs/px, `scroll_timeline.cc`: 1 tick = 1/16 px; `cap.js pos`). Literal `top` over 2^25 px loses
odd px above 2^24 (position read as float `PointF`); an inset over 2^24 px off by ≤ 0.5 px (float `Length`)
(`cap.js posbig`, `inset`). 29-bit write, `top` (multiple of 64 px) + inset (rest): 2000/2000 within 1/16 px over
2^25 px (`cap.js posinset`). `top: calc(1px*var(--n))` off by up to 5 px at 1e6; two vars combined in one calc
exact to 1/16 px (`varpos`, `var2pos`). A child's `calc(var(--x)+0)` keeps 6 significant digits in every mode.

**Types through `var()`** (`types.js`, `ENGINE=firefox|webkit`): Chromium: only literal or animated `<integer>`
exact; calc-computed `<integer>` and all other types 6 digits. Firefox 157: `<integer>` always. WebKit 27.2: every
type exact.

**Animated `<integer>` readback** (`int.js px20|t24|t29 4000`): Chromium 1 px ticks 2^20 px 0/4000 wrong; 1/16 px
ticks 2^24 2/4000 (w = 1 and T−1); 2^29 1/4000 (w = 1). Firefox: 1 px / 2^20 exact; 1/16 px 37/2000 off by one
(app units 1/60 px); 2^25 px scroller fails. WebKit: unrounded (327925), ±0.04, needs `round()`.

**Steps/iteration fields** (`ext.js top24 1` / `top24 0` / `pi29 1 6000`): 24-bit register with fields (2^24,
4096), (4096, 4096), (65536, 16): 0/3000 wrong with the half-tick shift, 12–15/3000 without. A 2^20-step field fails
after `var()` (values reach 1e6). 29-bit: exact except the last 3 ticks. Firefox: coarse exact, 1/16 px low fields
off by one.

**Two-ended** (`ext2.js inset 5000`, `size 5000`): 2 × 22 bits (12-bit low, 10-bit high, 20-bit signed each)
0/5000 wrong with both the inset and the size write; 2 × 23 bits (`L=524288`) ~2% wrong.

**Cost, 768 fields, readbacks spread over 16 elements, all changing** (`res-768-int2.txt`; main = renderer
main-thread task time per frame, 2 passes/frame; baseline 16.75 ms, A-vs-A 0.997 [0.964–1.019]):

| Variant | Main ratio [IQR] | Style ratio |
|---|---|---|
| pack2 (2 steps fields per timeline) | 0.915 [0.861–0.970] | 0.94 |
| int2 (`<integer>` + calc split, 24 bits) | 0.746 [0.697–0.832] | 0.89 |
| calc2 (`<number>` + round + mod, 2 × 3 digits) | 0.742 | 0.88 |
| pack3 (3 steps fields per timeline) | 0.849 | 0.87 |

`node bench.js -r 8 pages/{one,one,pack2,int2,calc2,pack3}-768-all-s16.html pages/{one,int2}-768-one-s16.html`.
Static: one field changing, 767 static: main 0.873 (one) and 0.697 (int2) of the all-changing baseline; style
unchanged (a register costs the same changing or not); nothing moving: no passes, 0 cost (`res-768-s16.txt`).

**Animations on one element** (`res-768-s1.txt`; `node prof.js pages/one-768-all-s1.html`): 768 moving on one
element main 47.3 vs 16.9 ms spread over 16 (0.352 [0.352–0.375]); paint phase 34 (1 element), 9.2 (4), 3.0–3.5
(16) ms/frame; 96/192/384/768 on one element 0.57 / 1.97 / 7.7 / 33.9 ms (n²); 1 of 768 moving 0.33 ms.

**css-physics in situ:** 32-body page 3.74 ms/frame in the paint phase of ~69 (style 55); 16-body 1.41 ms
(`python3 src/build3d.py <dir>/cp/p.html`, `node prof.js cp/p-32.html 2500`; `cp/` deleted).

Tools: `gen_bench.py <mode> <F> <all|one|none>` (`SPLIT=k` spreads readbacks over k nested elements), `bench.js`
(interleaved, checks every field advances by stride × field 0's advance), `prof.js` (main-thread self times per
frame), `gen_min.py` (static controls: 768 animations whose subjects don't move cost ~0.4 ms of paint, no passes).

## Where the bits go (Chromium)

1. Write: `var()` cuts to 6 significant digits. 2. `Length` is float: 24 bits. 3. Layout is LayoutUnit (1/64 px,
±2^25 px), but the subject's position is read as a float `PointF`. 4. Timeline `current_time =
base::Microseconds(offset×16)`: 1/16 px; durations double; range offsets float Lengths. 5. Interpolation double.
6. Read: `var()` cuts to 6 digits except animated or literal `<integer>`. A 1e6 px scroller carries 24 bits;
position + inset, each float-exact, add in double to 29.

## Per project

- **css-physics** (424 registers at 32; 20-bit after `var()`; SC 0–49, GI 0–33): two-ended registers remove ~212
  timelines and 106 elements, ~2.5–3 µs each per pass ≈ 0.6 ms/pass (1–2% of a frame); write moves to insets,
  readback and pose keyframes get fixed px ranges. Folding only SC and GI ≈ 0.1 ms/pass: not alone.
  **Bigger and simpler: spread `#JLS`'s 422 animations over 8–16 nested wrappers**, removing most of 3.7 ms/frame
  at 32; needs an in-situ check that readbacks still reach `#JLS`'s own declarations. `<integer>` readback carries
  24–29 bits, but the write is still capped by `var()` on the next state.
- **js-minus-js** (~392 on `#cpu`): two-ended timelines hold 2 words each exactly: ~392 → 200 timelines, ~0.5
  ms/pass (~12% of the tax). Or `<integer>` readback + calc split: a 20-bit word + 9 bits, or two 14-bit tags +
  a victim bit; the 16 one-bit victim registers fit in one. Chain words stay 20-bit (calc-computed). The n² term
  is small (few move per pass); splitting `#cpu`'s list costs nothing and protects fills.
- **css-fps:** as css-physics, scaled to its bodies; the `#JLS` split applies directly.

## Dead ends

- Linear fields from iteration-count: don't snap; `var()` keeps 0.499878 (6 significant digits, not decimals).
- Steps without the half-tick shift: ~0.4% off by one.
- `<number>` readback split in calc: noise near 0 survives `var()` as −1.16415e-10; `round(down)`/`mod` give −1 and
  999.9999999, counter stuck. Needs `round()` first (calc2) or `<integer>` readback (int2).
- Fields ≥ 1e6, readbacks over 6 digits through `<number>`: cut by `var()`.
- Two-ended above 2^18 px, or 29 bits through one Length: float limits; split position and inset instead.
- Size channel via `entry`/`exit` ranges: progress is a quotient y/h (needs a division). `cover 0%`/`100%` anchored
  px ranges are linear and exact.
- Firefox: 1/16 px ticks don't align with app units; 2^25 px scrollers fail. Cross-browser: 1 px ticks over
  2^20 px (20 bits), `round()` for WebKit.
- First benchmark run's "unchanging" baseline wasn't static (oscillation at the mod boundary; a value at range end
  lost passes); fixed with `round()` and a 1 px offset; the earlier 384-field run discarded.

## Next

1. In situ: spread `#JLS`'s animations over nested wrappers; paint phase and frame at 16 and 32, and css-fps.
2. Two-ended registers in `register_css`, interleaved against main with `tools/tr.js`, checking creep.
3. js-minus-js: `<integer>` readback for tags, victim and dirty bits; word pairs on two-ended timelines; FizzBuzz `haltMs`.
4. Find the n² loop (guess, unverified: `PendingAnimations::Update` → `PreCommit` → `HasIncompatibleAnimations`
   walking the element's animations per pending one); needs a symbolized/perf profile; maybe an MRE.

Files: `cap.js`, `ext.js`, `ext2.js`, `int.js`, `types.js`, `gen_bench.py`, `gen_min.py`, `bench.js`, `prof.js`,
`pages/`. Raw results (`res-768-*.txt`) deleted 2026-12-16 (`git show af650e3:<path>`).
