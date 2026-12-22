# Anatomy of the register tax (today's channel: top/left subjects in a scroller, read by view timelines)

Chromium (`physics` profile), `taskset -c 0,1`, interleaved, unleased, other agents running. Per frame = two passes
(style + layout each) + one paint phase. Every microbenchmark page checks its counters advance exactly 2 × stride per
frame. (Written by the lead from the agent's hand-back.)

## Verdict

1. **The largest piece is quadratic and outside UpdateLayoutTree.** Each frame every scroll-driven animation whose
   timeline moved goes compositor-pending: `PendingAnimations::Update` → `Animation::PreCommit` →
   `CompositorAnimations::CancelIncompatibleAnimationsOnCompositor` (`compositor_animations.cc:679`) loops over
   **every animation on the same element**: ~49 ns × (moving) × (animations on that element) per frame, in
   `LocalFrameView::RunPaintLifecyclePhase` (pack measured 56 ns). css-physics has all ~422 readbacks on `#LS`,
   js-minus-js all ~392 on `#cpu`. N=512 all moving: 12.4–13.6 ms/frame on top of ~11 ms of style.
   **Fix keeping the channel:** split the animations over K nested readers (N²/K + K levels). In situ css-physics 32:
   −2 to −3% of the whole main-thread frame; +256 registers: −15%; for the planned +768 slots the register cost halves.
2. **Style ≈ 7.5–9 µs per register per pass, and nearly nothing in the layout moves it:** subject restyle 4.4 µs
   per element (2.2 per register at two per element), writeback declaration 1.5 µs, readback animation + timeline
   2.2 µs, rest from values changing. Constant registers cost almost as much (−8%): every subject is re-resolved
   because its `top` has a `var()`; Blink's inherited-only fast path (`Element::PropagateInheritedProperties`)
   refuses styles with variable references. No effect (within ±3% A-vs-A): `timeline-scope` layout (flat, 8, 24, 48,
   128 per wrapper), keyframe count, `animation-range`, scroller size, `contain` on subject/scroller (−2 to −3%),
   `.regs` position or visibility, `@property` count (+0 to +6%), inherited set size (8–96 per level).
3. **Worth making:** (a) split readers, K ≈ 4–8 today, ~N/48 when registers are added; (b) js-minus-js: one shared
   scroller with two registers per subject (top + left) instead of a scroller and subject per register: −2.7
   ms/frame at 392; (c) drop the clamp: linear `calc(HSpx - v*kpx)` −4% (`fill-mode: both` already clamps the read).
   Together: css-physics-like, 424 all moving 18.3 → 9.6 µs/reg/pass; js-minus-js-like, 392 with 1 in 16 moving
   11.4 → 7.5. The remaining ~7.5 µs is the channel's floor (subject re-resolve + writeback declaration + one
   animation and timeline per register).

## Measurements

µs/reg/pass = (page − no-register baseline) / N / 2, from whole-frame main-thread time (`ProxyMain::BeginMainFrame`)
unless "style". `NODE_PATH=/workspaces/css-energy/css-physics/node_modules taskset -c 0,1 node bench.js -r 4..6
--json res_X.json <pages>`.

| What (result file) | Result |
|---|---|
| Calibration, N=0/128/512, today's layout (res_e) | style 7.7 µs/reg/pass at 128 and 512; total 21.7 at 512 (paint phase N²) |
| css-physics p16 real page, 216 registers (res_real16) | paint phase 2.25 ms/frame; predicted 216² × 49 ns = 2.3 ms |
| In situ: p16 + 256 injected registers laid out like gen3d (`inject.py`, res_inj) | style +8.5 µs/reg/pass (+7.6 constant); total +13.3 ms/frame (+27 µs/reg/pass), 7.8 ms in paint |
| Same, `#LS` split 16 ways (`split_readers.py`) | +5.7 ms/frame (+11.7 µs/reg/pass): −57% of the added cost; frame 44.3 → 37.6 ms |
| One reader, N = 64/128/256/392/512 (res_e) | paint 0.31/0.94/3.52/8.09/12.86 ms/frame ≈ 49 ns·N² |
| N=512 over K = 1/2/4/8/16/32/64 (res_e, res_g) | paint 12.9/7.0/4.1/2.6/1.8/1.4/1.2 ms; style +0.35 ms/frame at K=16, +1.6 at 64 (~13 µs per extra level per pass; 21 with 4,000 non-inherited registrations) |
| N=512, 1 in 8 moving, K=1 vs 16; all constant (res_k) | paint 1.75 vs 0.28 ms; all constant 0.19: the term is moving × total |
| Decomposition N=512, K=16, style ms/frame (res_a) | no registers 3.0; base 12.5; constant values 11.6; subjects without timelines/animations 8.0; timelines + animations, static subjects outside the solver 5.3; no writeback declarations 10.9 |
| 1 register per subject instead of 2 (res_b) | +2.25 ms/frame style for 256 more elements: 4.4 µs per element per pass |
| One scroller per subject (res_b) | +0.7 ms style + 0.7 ms layout per frame per 256 scrollers |
| +1,000 / +4,000 inherited, +4,000 non-inherited registrations (res_b) | +1% / +1% / +6.6% style |
| Inherited set 8/32/96 props per level (res_d) | 7.5/8.3/7.6 µs/pass: independent |
| `timeline-scope` flat / 8 / 24 / 48 / 128 per wrapper (res_c) | all ±3% (A-vs-A 1.6%) |
| 4 keyframes; explicit range; `top: var(--P)` precomputed `<length>` (res_c) | +1%, 0%, +4% (worse) |
| `contain: strict` subject / scroller; 1e5 px scroller; `.regs` absolute; visible (res_d) | −2.5%, −3.3%, +1%, ±0, ±0 (floor ±3%) |
| Clamp-free offset; inline style; both (res_f) | −3.7%, +4.8%, −7.3% style (inline no gain) |
| js-minus-js-like N=392, 1 in 16 moving (res_j) | today 12.50; K=8 12.44; shared scroller + 2 per subject 9.77; both 9.57 ms/frame (no registers 2.79). All moving: 20.29 → 10.92 |
| Real p32 (424), `#LS` split K = 4/6/8/16 (res_real32, res_real32b) | frame 53.7 → 52.5/51.9/52.6 (×0.974/0.970/0.980); paint 4.33 → 2.38/2.15/2.09; K=16 ×0.99 (each extra level ~47 µs/pass in the real page) |
| Real p16, K = 4/8/16 (res_real16, res_inj) | ×1.016/1.015/1.057: neutral to worse at 216 |
| Proposals, ms/frame, no-register baseline 2.91 (res_h) | 424 all moving 18.42 → 11.02 (K=8 + clamp-free); 1,192 (424 + 768 slots), 1 in 4 moving 45.45 → 24.40 (K=24 + clamp-free); js-minus-js-like 392, 1 in 16 moving 11.85 → 8.76 (shared scroller, 2 per subject, K=8, clamp-free) |

**Correctness:** split real pages pass css-physics `tools/smoke.js` like the originals (p16 split 8 ways 9/9 with
`--pose`, p32 split 6 ways 6/6). Injected counters exact (`zcheck.js`: all 256 advance 2 × stride per frame at K=1
and 16). Bit-identical state can't be checked: two runs of one page diverge after ~3 s (`samestate.js`, the time bank
picks steps by wall time). The `check` column's "BAD" on real pages is expected (it fits only the counters).

## Per project

- **css-physics** (32 bodies, ~424): split `#LS` into K≈6 nested readers, each with its share of the animations and
  their fallback declarations (`--X0: var(--ix0)`, …); `#LS` keeps the derived declarations (`split_readers.py` does
  this to a PLAIN build). Today −1.2 to −1.8 ms/frame (−2 to −3%), growing as N² × fraction moving. **Needed before
  warm-start slots or render-once registers:** 768 slots ~17.8 µs/reg/pass with one reader, ~9 with K≈24, so
  "+9.6 ms/pass" → ~7 ms/pass plus the solver's declarations. K = N/50 to N/70 (a real-page level ~47 µs/pass; K=16
  too many at 424). Drop the clamp (−0.5 µs/reg/pass). Style per register stays ~8 µs.
- **css-fps:** same solver and `#LS`; fewer registers, a few tenths of a ms until registers are added.
- **js-minus-js** (392, mostly constant per pass): quadratic term small today (0.66 ms/frame). The win is the
  layout: one shared 2^21 px scroller (`top = OFF + v` px, keyframes over the shared range), two registers per
  subject: −2.7 ms/frame, ~3.5 µs/reg/pass. Split `#cpu`'s animations over ~8 readers too, capping passes where many
  move (7.6 → 1.5 ms/frame all moving). The ~20 µs per unused register fits ~12 µs/pass in this layout plus the
  per-scroller cost.

## Dead ends

- `timeline-scope` arrangement: no measurable difference at 512 names (the documented "3× cheaper lookup" doesn't show).
- Keyframe count, `animation-range`, scroller size, `.regs` position/visibility: no effect.
- Offset precomputed as a registered `<length>` (`top: var(--P)`): +4% (the declaration just moves).
- Non-inherited writeback props with explicit `inherit`: subjects restyled anyway; the variant also read wrong values
  (the `inherit` skipped `.regs`/`.sc`). Not pursued.
- Inline `style` instead of `#r<n>` rules: no gain.
- Too many readers: ~13 µs/pass per extra level (microbenchmark), ~47 (real page); K=64 worse than 16.

## Browser note (not filed, tracker not searched)

`CancelIncompatibleAnimationsOnCompositor` loops over all of an element's animations per pending animation even when
the effect can never be composited (custom properties): O(moving × M) main-thread work per frame. A guard ("touches
no compositable property → skip") would make it linear. A performance pathology, not a wrong result: no pass/fail
MRE. `pages/e_n512_r1.html` vs `pages/a_base.html` (same page, 16 readers) reproduces it (bench.js `paint` column).

## Next

1. Reader split in gen3d (readers between `.rz` and `#LS`, K from N); `tools/smoke.sh 16`, css-fps `make smoke`,
   interleaved chaos/drag A/B at 32; re-price warm-start slots with the split.
2. js-minus-js: shared two-axis scroller behind a flag in `gen_css.py`; A/B `haltMs` on FizzBuzz and lxym.
3. Only if style per register must drop below ~7 µs: anchors (`top: anchor(...)`, no `var()`, would take the
   inherited-only fast path; one anchor box carries 4 values).

Files: `gen.py`, `bench.js`, `pages.sh` (rebuilds every page; `REAL=1` the css-physics builds), `split_readers.py`,
`inject.py`, `zcheck.js`, `samestate.js`. Raw results (`res_*`) deleted 2026-12-16 (`git show af650e3:<path>`).
