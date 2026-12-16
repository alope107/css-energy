# Registers through `view-timeline-inset` (many registers on one fixed subject)

Chrome 153.0.8010.12 (image), `physics` profile, `taskset -c 2,3`; `cost.js` interleaves variants in one browser,
rotating order each round. Ratios matter; µs indicative; noise floor (A vs A, top-512-const) 13.1 vs 11.9 ms/frame,
~±5%. Interleaved, unleased, other agents running. (Written by the lead from the agent's hand-back.)

## Verdict: not a cheaper register. Don't switch either project.

- Correct in Chrome up to 2,048 registers on one element; every register steps every pass.
- **Changing values cost 2–4× today's `top`/`left` register**, and the extra grows until the next GC: every inset
  change creates a new `ViewTimeline`, and dead timelines are serviced every frame until Oilpan collects them.
- Unchanged values ~25% cheaper (8–9 vs 11 µs per register per pass: one subject restyled instead of R/2).
- **Firefox: doesn't work** (animation taint invalidates the write). **Chrome: fragile** (works because two engine
  deviations cancel).
- Precision as today's at 10⁶ px: 1/16 px on the timeline; `var()`'s 6 significant digits bind first.

## Mechanism (Blink main 22b3b159)

- Subject at top 0, height 0, in a V px scroller; insets `calc(-1px*v) calc(1px*v)` → progress (V − v)/V;
  `@keyframes { from {--x: V} to {--x: 0} }` reads v exactly (affine, no V+1 term).
- No layout needed: with the clock also through an inset, 0 `Layout` events and still 2 passes per frame
  (`t/none-clkinset`, `t/inK1-128-count-clkinset`).
- Every changed inset allocates a `ViewTimeline`: `CSSAnimations::CalculateChangedViewTimelines`
  (css_animations.cc:1195) keeps the old one only if `ViewTimeline::Matches` holds, which compares `inset_`
  (view_timeline.cc:657). Dead ones stay in `DocumentAnimations::timelines_` (weak set, serviced every frame) until
  GC; a script-free page rarely collects: embedder heap 97 → 338 MB in 8 s, then a sawtooth to ~700 MB, GC every 10–16 s.
- Precision: inset is a float `Length` rounded to `LayoutUnit` (1/64 px); timeline current time is int64 µs at
  16 µs per px (scroll_timeline.cc:173) → 1/16 px. With the subject at 0 there's no float `PointF` of a large
  position, which is what caps today's `top` form at large V.

## Measurements

| What | Result | Command |
|---|---|---|
| Correctness, R = 8…2,048 on one subject (also K = 16, 64) | every register +1 per pass, 2 passes/frame; 0 skewed, fractional or NaN over R×29 reads; +60 over 30 frames with no reads between | `count.js pages/c-inset-<R>.html 30 1500` |
| Today's `top` form | in step, but 1/16 px strides drift (233.96 for 234): V/(V+1) mapping not exact | `count.js pages/c-top-<R>.html` |
| Timeline path alone (literal insets), V = 10⁶ | both within 1/16 px | `precread.js pages/prec-{inset,top}-1000000-px-lit.html` |
| Same, V = 2²⁴ | inset 1/16 px up to 2²³ px, then 0.25–0.5 (float `Length`); `top` off 0.3–0.5 px everywhere | `prec-*-16777216-px-lit` |
| Percentage insets | same as px | `prec-inset-*-pct-lit` |
| Through `var()` (a real write) | 6 significant digits, errors up to 0.5 between 10⁵ and 10⁶, both forms | `prec-*-px-var` |

Cost, ms per frame (`none` = solver chain alone, 1.23):

| Values | Result | Per register per pass |
|---|---|---|
| Constant (subjects restyled every pass) | R=128: top 3.92, inset 3.45 (0.88×); R=512: 12.5 vs 9.39 (0.75×); R=1024: 24.5 vs 20.3 (0.83×; rerun 0.78×) | top 10.5–13 µs, inset 8.0–9.7 µs |
| All change every pass | R=128: 5.59 vs 24.9 (4.4×); R=512: 27.5 vs 66.1 (2.4×); R=1024: 105 vs 160 (1.5×; top's paint grows O(n²)) | top 17–51 µs, inset 63–93 µs (1.2–2.7 s after load) |

- Growth (inset, R=128, all changing): 12.3 ms/frame at 1 s, 40 at 8 s, 151 at 10 s in another run; after forced
  `gc()` 8.4 ms, heap 338 → 84 MB (`gccheck.js`, `heapgrow.js`).
- Partial change (R=512, vs top all-constant): 4 changing/pass inset 0.84×, top 1.06×; 32 changing inset 1.51×,
  top 1.08×. Break-even ~1–3% changing, worsening as garbage piles up. 60 s at 4/pass: both 8–11 ms/frame (sequential).
- **Where a register's cost goes** (R=512, ms/frame):

  | Step | ms/frame | adds per register per pass |
  |---|---|---|
  | `none` (chain alone) | 1.35 | |
  | + 512 inherited registered properties | 5.16 | 3.7 µs |
  | + readback animations (subjects static, outside the chain) | top 7.53, inset 6.39 | 2.3 µs |
  | + subjects restyled, values constant | top 13.35, inset 9.43 | top 5.7, inset 3.0 µs (incl. the `--n` declaration) |

- No help: more subjects at R=1024 constant (K=16 0.81×, K=64 0.86× vs 0.78× for one); two registers per subject
  (K=256, all changing) worst, 2× K=1; one 1,025-name `timeline-scope` list no worse than 24-name wrappers.
- Settling: once the clock saturates, 0 style and 0 layout passes in both forms. Exactly 2 clock steps per frame in
  every run (under load up to ~2.4 layouts/frame, never an extra step).
- CfT 161: works, exact. Firefox 157 (Playwright): each register takes its first value and freezes while `top`
  registers on the same page step; static insets work. WebKit (Playwright 2359): one step per frame, readback off
  0.03–0.17 px, so a 1/16 px stride never moves.

## Taint: why Firefox fails and Chrome is fragile (`diag-taint.html`, five ways of feeding the inset)

- scroll-animations-1 §3.4.3: `view-timeline-inset` "Animation type: by computed value type", so a tainted `var()`
  should substitute. Chrome lists it `is_animation_affecting` (tainted `var()` invalid); Firefox likewise (bug
  1817073 "Make view-timeline-inset animatable", open); WebKit lets it through.
- A register's write is always tainted (computed from an animated readback; taint is infectious, css-variables-2).
  Firefox keeps the taint → can't work until 1817073. Chrome drops taint at a registered property (deviation listed
  in `bugs/README.md`, 503630452), which cancels its own wrong treatment of the inset. If Chrome fixed taint
  propagation without making the inset animatable, inset registers would break. `top` registers don't depend on taint.

**New Chrome bug (MRE `chrome-taint-leaks-through-style-cache.html`, no script):** once any element animates `--v`
to 50, a later element whose `--v: 50` comes from a plain rule loses `var(--v)` in `view-timeline-inset` (computed
`auto`); leaks both ways; with 51 no leak. 153 6/6 loads, CfT 161 5/6, seen on 158–160; Firefox correct. Likely
`CSSVariableData::operator==` (css_variable_data.cc:153) ignores `is_animation_tainted_`, so caches keyed on it (the
MatchedPropertiesCache's `InheritedEqualIncludingInheritedVariables`) conflate tainted and plain "50".

## Per project

- **css-physics** (32 bodies, ~424 registers, all changing while awake): ruled out. +35–40 µs per changing register
  per pass (~+15 ms per active pass, growing until GC), and Firefox 159+ freezes. Warm-start slots (768, mostly
  unchanged): at most ~3 µs of the ~12.5 µs tax (−2.3 of +9.6 ms), and every changed slot write pays a new timeline.
- **js-minus-js** (~392 registers, Chrome only): −1.1 ms (380 constant × ~3 µs) against +0.4–1 ms (~12 changing ×
  35–80 µs) plus garbage (~0.26 µs per dead timeline per frame, ~1,400 new timelines/s). Break-even at best, on the
  taint deviation. Not worth porting. Sketch if GC proved frequent: one `<i>` listing all ~392 names, insets
  `calc(-1px*var(--Nk)) calc(1px*var(--Nk))` with words offset +2¹⁹ (≥ 0), keyframes V → 0.
- **css-fps:** as css-physics.
- **Precision:** inset holds 1/16 px past 2²³ px (~27 bits vs ~24 for `top`), but using it needs `<integer>`
  keyframe targets (pass `var()` as int32) and the write's arithmetic inlined into the inset's `calc()`; the same
  trick works for `top` apart from scroller size.

## Dead ends

- Several subjects: no better than one; two registers per subject worst when values change.
- Percentage insets: no difference.
- Subject outside the restyled subtree: holds only constants (the write needs the solver's values, which arrive by
  inheritance): `static` 6.39 vs 7.53 ms/frame at R=512.
- First Firefox diagnosis ("inset changes not applied") was wrong: a value set by script applies (diag case E).

## Next

- The clean case: registers that never change during a run (js-minus-js's ~80 unused) on one inset subject; no new
  timelines. Time against main over 30 s+ windows (GCs included), watch the embedder heap.
- **Bigger lever for both forms:** ~3.7 µs of every register is being a registered inherited property on a
  restyled chain. Readbacks `inherits: false`, read where needed or re-declared once below the chain, could cut it.

Files: `gen.py`, `prec.py`, `count.js`, `precread.js`, `cost.js`, `gccheck.js`, `heapgrow.js`, `drift.js`,
`frames.js`, `diag.js`, `diagE.js`, `diag-taint.html`, `mk.sh` (regenerates `pages/`, `t/`, ~15 MB), `res-*.jsonl`,
MRE `chrome-taint-leaks-through-style-cache.html`.
