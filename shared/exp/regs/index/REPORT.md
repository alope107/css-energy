# Dynamic register indexing: read register k of N, k computed this pass

Chrome 153.0.8010.12, `physics` profile, `taskset -c 6,7`; interleaved in one browser, unleased, other agents
running. Light pages (0.3 ms/frame) are inflated by frequency scaling: read ratios first, absolute µs indicative.
A-vs-A floor ±1.5 µs per read at R=32. (Written by the lead from the agent's hand-back.)

## Verdict

- **Lookup in style:** N ≤ ~16: flat `if()` chain. N 32–256: **fn2** (outer `if()`, the inner level one `@function`
  per group). N ≥ 512: **fn3** (three `@function` levels) or tree8 (8-ary function tree): ~17–19 µs per read even at
  2,048, against flat ~650 µs and today's one-declaration two-level `if()` (nest2, js-minus-js's mux) ~220 µs.
- **Layout O(1) lookup (new): grid.** The file is `grid-template-rows: calc(var(--r0)*1px) …`; the reader sits at
  `grid-row: calc(var(--k) + 1)`, is `container-type: size`, and its child reads `calc(100cqh / 1px)`. ~0.6 µs per
  register per pass fixed (N tracks relaid) + ~4 µs per reader. Beats style lookups past about
  0.66·N / (c_style − 4 µs) readers: ~13 at N=128, 35 at 512, 90 at 2,048. Value arrives in layout (consumers under
  the reader), ≥ 0, 1/64 px, sum of tracks above the reader < ~2²⁵ px (else 0/garbage). Two values per reader
  (row height and column width).
- **Dead ends:** keyframe tables are O(N) per reader whenever k changes (a changed `animation-delay` re-creates the
  effect model, `css_animations.cc:1997-2017`); timeline-offset tables (kft) O(N), unreliable, need a second
  lifecycle pass; one `@container style()` rule per entry ~2 µs per rule per reader; `anchor-size()` ~3.4 µs per
  anchor per pass once sizes change.

## µs per read, R = 32 readers (run 1 / run 2)

Each frame `--t` advances ~16; all N registers `--ri = (t mod 1000) + i` change; reader j's
`k = floor((t² + 3t + 101j)·0.618…) mod N` changes on > (1 − 1/N) of frames. Cost = median per-frame top-level
`UpdateLayoutTree` + `Layout` minus the `none` page (registers and k, no read), median of 5 interleaved rounds.

| method | N=8 | 32 | 128 | 512 | 2048 |
|---|---|---|---|---|---|
| direct `var(--r0)` (static floor) | 0.1 | 0.2 | 0.5 | ~0 | 0.4 |
| flat `if(style(--k: i): var(--ri); …)` | 3.1 / 4.0 | 11.4 / 11.8 | 41 / 39 | 156 / 161 | 674 / 648 |
| nest2 (two-level `if()`, one declaration) | 5.2 | 10.2 | 21.8 | 66 | 223 |
| **fn2** | 4.7 / 5.7 | 7.3 / 6.9 | 12.0 / 9.8 | 19.8 / 16.4 | 36 / 33 |
| **fn3** | 7.5 | 9.2 / 7.9 | 12.5 / 10.3 | 14.9 / 12.6 | 18.7 / 16.8 |
| tree8 / tree4 | 5.5 / 6.5 | 8.3 / 9.9 | 12.5 / 12.8 | 14.3 / 17.6 | 20.0 / 23.2 |
| cq: `@container style(--k: calc(i))` per entry | 15 | 56 | 217 | 1,188 | 4,747 |
| cqn: same with owner name | 15 | 57 | 221 | 1,201 | 3,870 |
| anchor: `anchor-size()`, name by fn2 | 27 | 33 | 51 | 109 | 292 |
| anchorf: name by flat `if()` | 22 | 40 | 104 | 365 | 1,656 |
| **grid** (incl. fixed cost / 32) | 5.9 / 6.6 | 7.0 / 6.1 | 8.6 / 7.1 | 17.7 / 15.0 | 49 / 47 |
| kf: paused, `animation-delay: -(k+.5)s`, step-end | 23 | 53 | 167 | 704 | 3,724 |
| kfu: kf, unregistered registers | 27 | 64 | 205 | 1,073 | 4,652 |
| kft: view-timeline-inset sets progress | 40 | 64 | 176 | 824 | 3,397 |
| kf.s: kf, k static, registers changing | 7.5 | 6.9 | 5.3 | 7.4 | 9.3 |

R = 256, µs per read: grid 4.1 (N=128) / 9.7 (2,048); fn3 10.7 / 18.7; tree8 12.7 / 18.2; fn2 11.9 / 32.1;
flat 41.8 / 623. Fitted: grid fixed ≈ 110 µs (N=128), 1.36 ms (2,048) + 3.6–4.4 µs per reader; fn3 ≈ 0 fixed,
10.8–19 µs per reader.

R = 1, whole extra µs per frame (noise ±20 µs, ±200 at 2,048): grid 82 / 100 / 167 / 438 / 1,254; anchor 149 /
251 / 565 / 1,904 / 7,140; kf 51 / 89 / 205 / 731 / 2,733 (N = 8 … 2,048).

`.s` variants (k static, registers changing) cost about the same for `if()`, grid and anchor; only kf gets cheaper.

**Correctness:** all 55 dynamic pages (11 methods × 5 N, R=32) read 0 wrong values over 12 frames with k and every
register changing, also with `READ=post`; `var()` in keyframes does update when registers change. kft excepted.

Commands (in `index/`, `NODE_PATH=/workspaces/css-energy/css-physics/node_modules`): pages `python3 gen.py
<method>[.s] N R`; correctness `F=12 [READ=post] taskset -c 6,7 node check.js pages/*-32.html` → `check-32.jsonl`;
timing `./runall.sh 32 5`, `./runall.sh 1 5` → `results/bench-N-R.txt`, `./run2.sh` → `results/p2-*.txt`; tables
`python3 summarize.py results/bench-*-32.txt`; precision `node precision.js`.

## Engine facts

- **An evaluated `style(--k: i)` test in `if()` costs ~0.66 µs** (673 µs for ~1,024 tests at N=2,048), ~10× the
  "~70 ns per entry" in the brief: Blink re-parses each condition (`CSSIfParser`) and computes the query value
  (`style_cascade.cc` `EvalIfCondition` / `EvalIfStyleFeature`), stopping at the first true test. Untaken branches
  are skipped token by token, so a nested `if()` in one declaration stays O(N); moving inner levels into `@function`
  bodies pays.
- **An `@function` level costs ~1.5–2 µs.** Inside it, `style()` sees the arguments and the element's own properties.
- Known bug: `@container style(--k: 300)` never matches a calc()-computed registered `<integer>` ≥ 256 or negative
  (stored as `kNumber`; the value pool caches 0–255 as `kInteger`). Already `bugs/README.md` 571450199 (fix CL
  8559024); workaround `style(--k: calc(N))`. No new MRE.
- Support: `@function` and `if()` in WebKit 27.2, neither in Firefox 157. `inherit()` unsupported in Chrome 153.
  `sibling-index()` is the element's own position, `attr()` static: neither looks up a computed index.

## Per project

- **js-minus-js:** the read port's leaf-name mux (`gen_css.py` `mux()`, a 64×64 `if()` over the 512 HOT blocks) is
  nest2: ~66 µs per port at N=512. fn2 (~20 µs) or fn3 (~13–15 µs) saves ~50 µs × 8 ports ≈ 0.4 ms per filling
  pass; the fill stage's `.sr1`/`.sr2` leaf picks likewise. A 32-line code cache: two word reads per level × 32
  levels at N=32 ~0.7 ms per pass flat vs ~0.45 ms fn2 — the lookup never blocked it, the per-register tax did.
  Grid reads don't fit the chain (values needed in style, level after level).
- **css-physics:** a dynamic read is 6–12 µs at N=32–128 (30–60× a static `var()`). K slots reading ~13 partner
  fields: 64 × 4 × 13 × ~10 µs ≈ 33 ms per pass vs the N² floor ~4 ms at 64 bodies: break-even at several hundred
  bodies. Grid gives 2 values per reader at ~4 µs, under a size container, ≥ 0, 1/64 px. Indexed slots don't remove
  the N² rules at these sizes unless partner state packs into 2–3 values.
- **css-fps:** ≤16 bodies/platforms: flat chain (~3–6 µs) already fastest. Picking among 32–128 tiles by a computed
  index: fn2 1.6–4× cheaper than flat.

## Dead ends

- kf: changed delay re-creates the effect model, ~1.3–1.8 µs per keyframe per reader; unregistered registers no
  cheaper (cost is keyframe count). Cheap only with a static index (kf.s ~7 µs).
- kft: no re-creation but O(N) (176 µs at 128); needs the post-layout snapshot check and a second lifecycle pass;
  `getComputedStyle` in rAF always sees the initial value; at ≥ ~200 entries × 32 readers even post-frame reads
  return the initial value; at 2,048 × 256 no complete frames traced. Not chased, not filed.
- cq / cqn: every rule evaluated for every reader (~2 µs per rule); owner name no help.
- anchor / anchorf: ~3.4 µs per anchor per pass once sizes change, + ~25 µs per absolutely positioned reader, + the pick.

## Next

1. fn2/fn3 in js-minus-js `mux()` (read ports, fill stage) on a branch; A/B halt time with `ab.js`.
2. css-physics slots at 64 bodies × K=4: grid (2 values per reader) + nested-container plumbing with packed partner
   state, vs the N² pair rules.
3. kft's initial-value reads, only if view-timeline table reads get used.

Files: `gen.py` (docstring lists every method), `check.js`, `bench.js`, `summarize.py`, `runall.sh`, `run2.sh`,
`precision.js`, `feat.js`, `ver.js`; `pages/` (11 MB) rebuilt by `gen.py`. Raw results (`results/`, `check-32.jsonl`)
deleted 2026-12-16 (`git show af650e3:<path>`).
