# Registers: faster or denser (2026-12-07)

Exploration for css-physics, js-minus-js and css-fps: cheaper register store/lookup, or more data per register.
Microbenchmarks only; no project source changed. `BRIEF.md` = shared context; one directory per avenue, each with
`REPORT.md`; generated pages are git-ignored (each directory's generator rebuilds them). All timings Chromium 153,
interleaved, unleased, agents on separate CPU pairs.

## What a register costs (anatomy, confirmed by inset and pack)

| Piece | Cost | Notes |
|---|---|---|
| Readback animations on one element | **~49–56 ns × (moving) × (animations on that element) per frame** | in `RunPaintLifecyclePhase` (`CancelIncompatibleAnimationsOnCompositor` loops over the element's animations): invisible to style+layout metrics. css-physics `#LS` 422 → 3.7 ms/frame at 32 bodies |
| Subject restyle | 4.4 µs per element per pass | full re-resolve even when constant: `top` has a `var()`, which blocks Blink's inherited-only fast path |
| Readback animation + timeline | ~2.2–2.3 µs per register per pass | |
| Writeback declaration | ~1.5 µs | |
| Being an inherited registered prop on the restyled chain | ~3.7 µs | |
| One scroller per register (js-minus-js) | +~5.5 µs per scroller per pass (style + layout) | |

No effect: `timeline-scope` arrangement, keyframe count, `animation-range`, scroller size, `@property` count, `contain`.

## Results by avenue

- **anatomy:** split the readback animations over K nested readers (K ≈ N/50–N/70); js-minus-js: one shared
  scroller with 2 registers per subject; drop the offset clamp. css-physics-like 424 all moving 18.3 → 9.6
  µs/reg/pass; js-minus-js-like 392 (1 in 16 moving) 11.4 → 7.5. In situ p32 split 6 ways: frame ×0.970, smoke 6/6.
  With 768 warm-start slots added, register cost roughly halves.
- **pack:** a timeline carries 29 bits end to end (`top` + inset, 2^25 px), or 2 × 22-bit values (two-ended: one
  value moves the start, the other the end). `var()` is where bits die (6 significant digits), except an **animated
  or literal `<integer>`, which crosses `var()` exactly** (Chromium, Firefox). Packing 2 fields per timeline saves
  10–25% (int2 0.75×), not more: the animation, registered prop and declarations stay.
- **index:** dynamic read of register k of N: flat `if()` ≤ 16; **`@function` levels** (fn2 32–256, fn3 ≥ 512, ~17
  µs even at 2,048 vs today's nested `if()` 220 µs); an evaluated `style()` test in `if()` is ~0.66 µs, not 70 ns.
  New O(1) layout lookup: a grid whose row heights are the registers, reader at `grid-row: k+1` under a size
  container (~0.6 µs/register fixed + ~4 µs/reader). Keyframe tables indexed by delay: O(N) re-creation, dead.
- **inset:** many registers on one fixed subject via a `view-timeline-inset` list: works in Chrome, but each changed
  inset makes a new `ViewTimeline` serviced until GC (2–4× dearer, growing), and Firefox's taint rule freezes it.
  Dead. Found a Chrome bug: animation taint conflated through the style cache (`bugs/chrome-taint-leaks-through-style-cache.html`).

## Recommended next steps (ports, in order of value/effort)

1. css-physics/css-fps: split `#LS` into ~6 nested readers (−2 to −3% today at 32; prerequisite for warm-start
   slots and render-once). Drop the offset clamp (−0.5 µs/reg/pass).
2. js-minus-js: shared two-axis scroller (−2.7 ms/frame at 392) + `#cpu` readers split ~8 ways; `mux()` inner
   levels as `@function` (≈ −0.4 ms per filling pass).
3. js-minus-js: `<integer>` readbacks to pack tags/victim/dirty bits; two-ended timelines for word pairs (~−0.5 ms/pass).
4. Then re-price what the tax blocked: 32-line code cache (js-minus-js), warm-start slots (css-physics).
