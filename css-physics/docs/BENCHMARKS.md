# Benchmarks

Measured on **2026-10-17** on the Ubuntu mini PC (Intel Core i5-12600H, no GPU), headless **Chromium 153.0.8010.12**
with the `physics` profile (`../shared/README.md`), nothing else running. Replace numbers when you re-measure; dead
ends keep their one-line result in [HISTORY.md](HISTORY.md).

**Noise.** Expect about ±4% run to run on heavy pages (A-vs-A, frozen 48 pile: ratio 1.019, IQR 1.000–1.032): two
variants must differ by more than about 5% before one run of each means anything; use `ab.js` with 6 or more rounds
for smaller effects. Live 32-body runs are bimodal (16.1–16.7 or 18.0–18.8 ms). Light pages (a few ms per frame, 60
fps) are inflated by CPU frequency scaling (idle cores clock down; inferred, the governor can't be changed from the
container), so compare them only with each other, interleaved. Unpinned runs land on P-cores; E-cores are 1.9× slower.

## How to measure (tools/)

| Script | Measures |
|---|---|
| `tr.js page[,page2] [delayMs] [durMs]` | Trace: median style pass, "bigmed" (median of the big passes), fps, layout/paint per frame, `all` (style + layout per frame). `V=1` top events; `HOVER=1`/`PRESS=1`; `TOUCH=1` a phone's viewport, `TOUCHDRAG=1\|2` with one finger or two dragging; `TRACE=t.json` (+ `CAT=…`, then `../shared/py/passprof.py`) |
| `framecost.js a.html b.html …` | style + layout CPU time frame by frame, each pass by itself: Chrome is handed its frames (begin-frame control), so a frame is one step on any machine and the pages stay in step; the ratio to the first page over windows of frames (`-w 4-34,120-190`), `-dt 33.3` or `8.33` for another frame rate, `-scene rain` |
| `samestep.js a.html b.html [steps] [scene…]` | no cost: do two builds compute the same step? Every register's next place from the same states, inputs included |
| `bench.sh reps page…` | min-of-bigmed over interleaved `tr.js` repeats |
| `../shared/js/ab.js -p bigmed '…{}…' a b` | per-round ratio to the first variant (median, IQR), fresh process per run |
| `perf3.js page…` | chaos fps (first 6 s), settle time, idle / drag / hold fps |
| `freeze3.js src ms prefix tgt…` | bake the state at `ms` as wobbling constants: props recompute, gates stay fixed (`ONLYAWAKE=1`) |
| `freezegrab.js src ms out` | same while holding a grab (`BODY=k`, `TOWER=1`) |
| `ablate.py page NAME=REGEX…` | copies with families of gated blocks removed |
| `traceagg.js page delay dur` | trace events by total time; `SELF=1` main-thread self time |
| `gates.js page N ms,…`; `cen.js page ms` | active pair gates (waits cumulative); census of matched blocks with a cost model |
| `sleepy.js page N [s]` | asleep count every 0.5 s |
| `sparse.js page N [k\|c]` | drag body k (`c`: nearest the centre) through a sleeping scene for 3 s |
| `smoke.js` | physics sanity, exits 1 on failure |
| `stylebench.js page…` | median style pass of microbenchmark pages (`experiments/costs/`) |
| `xcheck.js page [ms] browser[:noif]…` | another engine against Chromium: every value on every level of one frozen state (`XFROM=` takes the state from that browser) |

**Ablation:** freeze a PLAIN page, strip gate families with `ablate.py`, compare with `bench.sh`. Removing a family
changes downstream gates, so deltas overlap. **Frozen bases are inflated:** with every gated block removed a frozen
64-body page measured 12.5 ms against 5.1 ms with static registers (2026-10-13, not re-measured): a frozen page's base
is 2–3× the live base. Freezing at a wall-clock time depends on the frame rate (one step per pass).

---

## 1. Engine performance

Pages: `COUNTS=<n> PLAIN=1 python3 src/build3d.py out/p<n>.html` (tower, half boxes, half spheres); `NBOX_FIX=4` for
4 boxes and the rest spheres.

### Build

| Bodies | Props | Groups | Levels | Registers | PLAIN CSS | Build time |
|---|---|---|---|---|---|---|
| 16 | 21,369 | 184 | 19 | 216 | 2.7 MB | ×0.89 |
| 32 | 78,970 | 624 | 35 | 424 | 9.6 MB | ×0.85 |
| 48 | 174,441 | 1,320 | 51 | 632 | 20.5 MB | 15.7 s |
| 48 (4 boxes) | 100,441 | 1,320 | 51 | 632 | 10.1 MB | 9.1 s |
| 64 | 307,002 | 2,272 | 67 | 840 | 36.0 MB | 28.6 s |
| 64 (4 boxes) | 172,042 | 2,272 | 67 | 840 | 17.0 MB | 16.1 s |
| 96 | 683,673 | 4,944 | 99 | 1,256 | 80.2 MB | 63.7 s |

(16 and 32: 2026-12-22, with the support patches and no cyclic garbage collection in the build; its CPU time against
4.1 and 16.2 s before them, on a loaded machine; the larger counts predate them, and the pages stop at 32.) The deployed site (`python3 src/build3d.py`, 8–32, minified; `../deploy/assemble.sh`) builds in 18 s (at load 9.6,
2026-12-05), 17 MB in 56 files.

### perf3.js (tower)

| Page | Chaos fps (1 s windows) | Settled | Idle fps | Drag fps | Hold fps |
|---|---|---|---|---|---|
| 16 (8 + 8) | 48 49 50 62 62 62 | 6 s | 61 | 52 | 58 |
| 48 (24 + 24) | 13 11 10 11 10 13 | 11 s | 61 | 12 | 12 |
| 48 (4 boxes, 44 spheres) | 18 16 17 22 32 48 | 6 s | 61 | 25 | 27 |
| 64 (32 + 32) | 9 8 7 7 7 7 | not within 26 s | 8 | 7 | 7 |
| 64 (4 boxes, 60 spheres) | 13 11 11 10 11 12 | 19.5 s | 61 | 19 | 20 |

The 64 mixed page is still awake during the idle, drag and hold windows.

### Support patches against single-point contacts (2026-12-22)

HISTORY.md "Stability". Renderer CPU time (style + layout, thread ticks), the two pages alternating in one browser from
identical states, unleased at load 4–37 (the interquartile range of a ratio is about ±0.15):

| Measure | Before | After |
|---|---|---|
| a step with all 16 bodies awake | 13–15 ms | × 1.03 and 1.03 (two runs; the page against itself 1.03 and 1.03) |
| a step with all 32 awake | 25–32 ms | × 1.05 and 1.04 (against itself 1.01 and 1.01) |
| 16 bodies, first 300 steps, CPU: tower / rain / stack | 2.17 / 2.35 / 0.65 s | 2.17 / 1.75 / 0.43 s |
| all asleep at step: tower / rain / stack | 257 / 246 / 93 | 254 / 142 / 48 |
| boxes placed at rest, sleep off, 540 steps, 12 random scenes: farthest a box moved | 92 px | 0.9 px |
| the same, speed over the last 2 s, worst | 12 px/s | 0.09 px/s |

A step costs 0–5% more (the edge × edge test and the planes' tipping torque) and there are fewer of them. The first
version, 8 corners summed in world space, cost 13–21% more (HISTORY.md "Stability"; × 1.14 and 1.08 at 16 and 32 in the
same interleaved runs). css-fps, with few boxes, is
unchanged with every body moving (`movecost.js`, `ab.js` 4 rounds: × 0.993, IQR 0.985–1.004).

**Planes one after the other, and bodies held by the planes they touch** (2026-12-23, `tools/stepcost.js`, rain, every
body awake, Claude Code Cloud: a step of each page in turn from the same states, median of 480 ratios ± its standard error)
cost 4% of a step:

| against the solver before them | 16 bodies | 32 bodies |
|---|---|---|
| itself | × 1.001 ± 0.019 | × 1.000 ± 0.019 |
| with them | × 1.038 ± 0.018 | × 1.038 ± 0.017 |
| and css-fps's `KEEPS` | × 1.047 ± 0.018 | × 1.088 ± 0.019 |

`KEEPS` is off here (`solver/state.py`). It is 0.5% more declarations a step, so most of the 5% it seems to cost at 32 is
probably noise. The CSS grew by 13% and 18% (3.1 → 3.5 MB, 10.8 → 12.7 MB, before compression): `Solve.pressed`'s values, for
both bodies of every pair. What it buys: HISTORY.md "Bodies pushed into floors and walls".

### A frame, pass by pass (2026-12-23)

The lock (ARCHITECTURE.md §1) and what came with it, against the page before: `framecost.js`, 2 or 3 reps, one step a frame (60 fps),
interleaved, unleased at 80–90% CPU pressure. The ms are CPU time on that crowded machine (34 for a step with all 16 awake, which took
13–15 the day before, above): read the ratios. The page before against itself: 0.97–1.04.

| Page, frames | Awake | Before [first pass, second] | After | Ratio |
|---|---|---|---|---|
| 8 tower, 4–30 / 30–60 | 8 / 6–8 | 31.0 [20.3, 10.2] / 37.6 [24.9, 12.0] ms | 22.8 [16.9, 5.3] / 26.9 [19.5, 6.7] ms | 0.74 / 0.72 |
| 16 rain, 4–34 / 34–64 | 16 / 13–16 | 56.3 [33.8, 21.6] / 68.6 [46.4, 21.1] ms | 37.1 [24.7, 11.4] / 46.6 [35.3, 10.4] ms | 0.66 / 0.68 |
| 16 tower, 4–34 / 34–64 | 7–9 / 9 | 45.1 [28.7, 15.6] / 50.5 [33.0, 16.6] | 30.7 [23.5, 6.4] / 33.9 [25.5, 7.6] | 0.68 / 0.67 |
| 16 tower, 120–190 | 1–3 | 21.9 [11.2, 10.0] | 8.9 [5.9, 2.5] | 0.41 |
| 16 tower, 290–330 | 0 | 3.8 [1.8, 1.8] | 2.3 [1.1, 1.1] | 0.60 |
| 32 rain, 4–34 / 34–60 | 32 / 31–32 | 142.9 [91.9, 49.5] / 164.0 [114.4, 48.2] | 99.6 [73.7, 24.2] / 116.5 [92.8, 21.9] | 0.70 / 0.71 |
| 32 tower, 4–34 / 34–64 | 11–17 / 13–17 | 94.4 [61.7, 31.2] / 96.9 [63.4, 32.5] | 63.9 [52.1, 10.8] / 64.9 [52.5, 11.4] | 0.68 / 0.67 |
| 32 tower, 150–200 | 0 | 5.3 [2.4, 2.7] | 2.4 [1.0, 1.2] | 0.46 |
| 16 tower at 120 fps (`-dt 8.33`), 8–60 / 60–120 | 7–9 | 26.4 [17.6, 8.4] / 30.4 [20.1, 9.7] | 15.1 [11.5, 3.3] / 16.5 [12.5, 3.6] | 0.57 / 0.54 |
| 16 tower at 30 fps (`-dt 33.3`), 4–30 / 30–60 | 5–9 | 63.3 [31.2, 31.5] / 53.1 [25.9, 26.6] | 58.8 [28.7, 29.1] / 50.8 [24.7, 25.2] | 0.93 / 0.96 |
| 32 tower at 30 fps, 4–26 | 13–17 | 160.3 [78.5, 80.7] | 149.2 [73.3, 74.6] | 0.93 |

With the solver's changes of the same day as well (the 4% above; 3e004f8 against main, Claude Code Cloud, nothing beside it, `-r 3 -n 240`):

| Page, frames | Awake | Main → now, ms | Ratio | Main again |
|---|---|---|---|---|
| 16 tower, 0–60 / 60–120 / 120–240 | 7–9 / 5–9 / 0–3 | 24.0 → 17.9 / 23.2 → 14.6 / 8.9 → 4.1 | 0.75 / 0.63 / 0.46 | 1.01 / 1.00 / 1.01 |
| 16 rain, 0–60 / 60–120 | 13–16 / 8–13 | 32.4 → 22.9 / 28.4 → 18.4 | 0.71 / 0.65 | 0.99 / 0.98 |
| 32 tower, 0–60 / 60–120 / 120–240 | 7–17 / 0–15 / 0 | 46.2 → 32.1 / 34.9 → 21.2 / 2.9 → 1.3 | 0.70 / 0.61 / 0.45 | 1.02 / 1.02 / 1.00 |
| 32 rain, 0–60 / 60–120 / 120–240 | 31–32 / 16–31 / 5–25 | 66.7 → 48.7 / 66.3 → 45.2 / 53.2 → 35.0 | 0.73 / 0.68 / 0.66 | 1.00 / 1.00 / 1.00 |

Again on 2026-12-24 (1c0c23c, another VM): 16 tower 0.72 / 0.64 / 0.42 (main again 1.01 / 1.05 / 1.01), 16 rain 0.65 / 0.61 (0.91 / 0.97).

(16 rain's last window is left out: 19.2 → 1.7 ms, because the bodies come to rest sooner with the new solver, not because a step costs less.)

**Where frames are slow there is little to gain.** At 30 fps and below both passes step, so neither is there to skip, and
what is left is the second cascade of the animated elements and the sleepers' registers (between 60 and 30 fps a part of the
frames step twice). That is a big pile on a slow machine, where it would matter most, and the live page says the same (Claude Code Cloud, 4 CPUs, no other load;
`ab.js -r 6 -p all 'node tools/tr.js {} <ms from load> <ms>'`, style + layout per frame, median ratio and its interquartile range):

| Page, from / for | Before | Before, again | After |
|---|---|---|---|
| 16 tower, 1300 / 1500 ms | 22.5 ms | 0.993 (0.973–0.997) | 0.644 (0.558–0.668) |
| 16 tower, 3200 / 2000 ms | 4.5 ms | 1.017 (1.013–1.063) | 0.377 (0.354–0.414) |
| 16 rain, 1300 / 1500 ms | 33.0 ms | 0.975 (0.893–1.032) | 0.729 (0.640–0.829) |
| 32 tower, 1300 / 1500 ms | 80.6 ms | 1.010 (0.977–1.037) | 0.952 (0.882–1.012) |
| 32 tower, 3500 / 1500 ms | 13.5 ms | 0.951 (0.906–1.023) | 0.385 (0.328–0.442) |

Counted by Blink itself (`blink_style` trace, medians), first pass + second:

| | Elements styled, before → after | Rules matched |
|---|---|---|
| 16 bodies, 9 awake | 179 + 204 → 112 + 74 | 881 + 979 → 575 + 432 |
| 16 bodies, 1 awake | 151 + 151 → 64 + 21 | 674 + 654 → 357 + 103 |
| 32 bodies, 17 awake | 327 + 344 → 200 + 75 | 1,604 + 1,613 → 1,026 + 439 |
| 16 bodies, all asleep | 8 + 5 → 8 + 5 | 26 + 26 → 27 + 27 |

Asleep the same 13 elements are styled, with fewer declarations: the bodies' flags are declared only in a pass that steps. What
a frame with 1–3 of 16 awake is still made of (symbolized Chromium, `git show chromium-cl:engine/chromium-cl/README.md`): the style recalc 71% (the
cascades 43%, second cascades 10.5%, comparing old and new styles 8.3%, matching rules 5.9%, `if()` 4.8%), paint 8.8%, reading the timelines 6.3%.

### One physics step, frozen (`freeze3.js` + `bench.sh 3`, bigmed)

| Page | Step |
|---|---|
| 48 mixed, frozen at 2.5 s / 4 s / 8 s | 43.1 / 43.3 / 30.2 ms |
| 48 sphere-heavy, frozen at 3 s / 8 s | 21.3 / 8.8 ms |
| 32 mixed, frozen at 6 s | 5.7 ms |
| 16 mixed, frozen at 6 s (asleep) | 4.5 ms |

**Live 48 at 2.5 s** (`V=1 tr.js out/p48.html 2500 3000`): 48.8 ms style pass, 2 passes per frame, 9 fps; layout
0.37 ms and paint 0.47 ms per frame. **Idle 32, all asleep** (`tr.js out/p32.html 20000 2000`): 2 passes of about
1.8 ms, 3.6 ms of style per frame at 61 fps (3.3 ms with `HOVER=1`), 0.46 of that since the lock (above).

### Ablation of the frozen 48-body pile (at 4 s)

| Removed | Step | Implied cost |
|---|---|---|
| nothing | 46.3 ms | — |
| all pair-gated blocks (np, tcp, uA, uB, ov: 3,360 blocks) | 28.8 ms | pairs ≈ 17 ms |
| per-body awake blocks (`ac`, 144 blocks, 5,088 decls) | 12.7 ms | ≈ 34 ms (overlaps with pairs) |
| tcp only (1,130 blocks) | 36.0 ms | ≈ 10 ms |
| np only (1,403 blocks) | 30.6 ms | ≈ 16 ms |
| uA/uB only (552 blocks) | 40.4 ms | ≈ 6 ms |
| plane groups (nw, 192 blocks) | 39.2 ms | ≈ 7 ms |
| every gated block (4,014) | 7.3 ms | base (ungated, registers, render) |

Read implied costs to the nearest few ms (the same page measured 43.3 ms above). Active gates (`gates.js`) at 2.5 /
4 / 8 s: np 64 / 63 / 41, tcp 16 / 15 / 11, ov 4 / 4 / 2, uA 2 / 2 / 1. Static declarations at 48 bodies: about 141
per pair (≈47 tcp + 28 np + 30 uA + 30 uB + 6 ov) and about 106 per body.

### N² costs, all awake, 48 bodies

| Item | Cost |
|---|---|
| 1,128 broadphase near tests `calc(sign(max(0, R − hypot(dx, dy, dz))))` | ≈ 3.8 ms per step, about 3.3 µs each (`mk_flags.py`: 5.58 vs 1.82 ms) |
| Pair rules with present owner name, style() false | ≈ 1.07 µs each (§2), × 3,360 ≈ 3.6 ms |
| Together | ≈ 7.4 ms, about 17% of the 43 ms frozen step. *(projected)* ≈ 13 ms at 64 bodies, ≈ 53 ms at 128 |

### Timestep vs settling (32 bodies, `sleepy.js … 32 25`; before the stability fixes of 2026-12-22)

| RATE | Result |
|---|---|
| 90 (the default then) | all 32 asleep at 3.5 s |
| 60 | 27 of 32 asleep from 11.5 s; bodies 0–3 and 18 never sleep |
| 45 | 12–20 of 32 asleep throughout |

Since those fixes, with the sleep limits and `MAXCORR` scaled to the step (2026-12-22, physics time until all 32 sleep):

| Scene | RATE 60 (default) | RATE 90 |
|---|---|---|
| default | 2 s | 2 s |
| rain | 3.5 s | 2.5 s |
| stack (the scene before `_stacks()`) | 2.5 s | 2 s |
| tower | 2 s | not measured |

`tools/invariants.js`, seeds 1–40 (about 240 scenes): 8 scenes break a depth limit at 60; 3 do at 90, and one gains
energy. All are squeezes or landings that overlap 2–5 px for a few steps (HISTORY.md "RATE 60").

Cost of one awake step, 32 bodies (`ab.js -r 12 -p bigmed 'node tools/tr.js {} 300 1500'`, Claude Code Cloud, 2026-12-22;
median ratio and its interquartile range, against RATE 60 without `STANDS`):

| Scene | RATE 60, `STANDS` (default) | RATE 90, no `STANDS` (as before) |
|---|---|---|
| rain | 1.06 (0.96–1.19) | 0.95 (0.92–1.03) |
| stack | 1.16 (1.04–1.33) | 1.12 (1.05–1.26) |

At two-thirds of the steps, that is about 0.7–0.75× the old page's style work per second of physics (worked out from
the medians, not measured directly).

48 bodies settle at 11 s and stay asleep (`sleepy.js out/p48.html 48 40`). `smoke.sh 16` tower: 679 frames in 12 s,
floor penetration 0.35 px, sphere overlap 0.09 px.

### The sparse regime (field scene)

`SCENE=field` packs every body at rest on the floor (`FIELD_GAP` apart; `TRAY=2` doubles the floor), so it loads
asleep; `sparse.js page N c` drags the body nearest the centre for 3 s. Two runs each:

| Page | Awake during the drag | Style pass | fps |
|---|---|---|---|
| 64, gap 6 (dense pile) | 9 | 53.6–55.8 ms | 8–9 |
| 64, gap 6, double tray | 17 | 44.3–44.7 ms | 10 |
| 64, gap 30, double tray (one body alone) | 2 | 16.1–17.2 ms | 23–25 |
| 96, gap 30, double tray | 4 | 33.7–34.3 ms | 12 |
| 32, gap 6 | 7 | 12.9–13.0 ms | 27–28 |

How many bodies wake depends on how far the dragged body gets, so on the frame rate.

Frozen mid-drag (`BODY=k freezegrab.js … 1500`, 64 bodies, `bench.sh 3`), step / without pair blocks / without `ac`
blocks / without sleeping-body (`as`) blocks / without any gated block: dense pile (gap 6, body 40) 61.1 / 36.9 / 21.5
/ 61.3 / 9.5 ms; one body awake (gap 30, double tray, body 59) 16.2 / 12.2 / — / 15.8 / 9.1 ms. In the dense pile the awake cluster has about 90 near and 40 touching pairs: about 24 ms of narrowphase and solves.
In the one-body drag the 6,016 pair rules cost 4 ms (0.67 µs each), nearly all rejected by an absent owner name.

### 64 and 96 bodies, live (tower)

| Page | Style pass at 3 s | fps | Active gates at 3 s |
|---|---|---|---|
| 48 | 47.7 ms | 9.5 | np 62, tcp 15, ov 4 |
| 64 | 86–89 ms | 6 | np 117, tcp 27, ov 10 |
| 96 | 159 ms | 3.5 | nothing asleep for 24 s |

Frozen at 3 s, 64 bodies: 73.2 ms; without pair blocks 36.7 (pairs ≈ 36 ms); without `ac` blocks 20.7; without any
gated block 9.4. Owner names off (`OWNSET=`) changes nothing with everything awake (82.6 vs 86.9 ms).

### Firefox

Chrome cost of the Firefox changes (ARCHITECTURE.md §6), frozen 48 pile, `ab.js` ratio to the build without them:
everything 1.057 (IQR 1.035–1.093) against an A-vs-A control of 1.037 (1.002–1.162), i.e. within that day's noise;
`BOOLQ=0` alone 1.033; `1 * hypot` alone 0.980; the Firefox-only blocks alone 0.987.

Firefox 157 against Chrome, same machine, 32 bodies (`perf3.js`): chaos 28 28 34 57 62 62 vs 25 22 24 35 62 62 fps;
idle / drag / hold 61 / 29 / 31 vs 61 / 31 / 26. Simulated seconds per second (free fall, rain 16): 0.44–0.59 vs
0.91, because Firefox runs one step per frame.

### WebKit

Playwright's WebKit 27.2 (WPE, headless) against Chromium 153, one bench lease, 2026-10-21 (`perf3.js`; "noif" is the
page with `if(` renamed, as Safari 27.0 sees it; its names never drop, so `perf3` can't see it settle):

| Page | Chromium | WebKit | WebKit, no `if()` |
|---|---|---|---|
| 16, chaos fps | 36 31 36 36 52 62 | 36 39 37 38 47 42 | 38 39 38 39 49 41 |
| 16, settled / idle / drag / hold | 6 s / 61 / 35 / 49 | 8 s / 63 / 38 / 37 | — / 63 / 38 / 38 |
| 32, chaos fps | 18 18 17 19 25 62 | 17 17 14 17 16 16 | 19 17 15 16 17 17 |
| 32, settled / idle / drag / hold | 6 s / 61 / 23 / 23 | 17 s / 63 / 15 / 16 | — / 63 / 16 / 18 |

Steps per frame (free fall, rain 16): 1.97 against 0.97 in WebKit with or without `if()`, so WebKit simulates 0.38–0.43
s per second at 31–34 fps against Chromium's 0.60–0.81 at 26–28. Settling takes longer in real time for that reason.
Every body named (no `if()`) costs WebKit nothing measurable at 16 and 32. The Chrome-visible changes (the sleep tests'
margins, a feature query in place of `-moz-appearance`) add no property or rule: not timed.

`xcheck.js` (WebKit against Chromium on one frozen state): largest difference 1e-4 to 8e-3 on 16-body piles of each
scene at 1–3.5 s and on a 48-body rain pile; a state where rounding flips a box corner's clip shows 1–7 of 168,000
values beyond 1e-2, up to 0.17. Firefox: up to 2.7e-3.

### Safari (macOS)

Safari 26.6.2 on the Mac host (macOS 25G83, a 60 Hz display), driven from the devcontainer through safaridriver
(`BROWSER=safari`), 2026-10-25. Not the mini PC: compare Safari with Safari only. Published pages (`out/rigid3d*.html`),
`perf3.js` (its drag column means nothing in Safari: safaridriver runs one command at a time, so the frame count waits
for the moves; Safari has no `if()`, so its names never drop and `perf3` can't see it settle):

| Page | Chaos fps (1 s windows) | Idle fps | Hold fps |
|---|---|---|---|
| 16 | 61 62 62 62 62 59 | 61 | 61 |
| 32 | 41 41 44 50 53 48 | 61 | 45 |
| 48 | 18 16 15 14 13 15 | 61 | 22 |
| 64 | 9 9 9 8 7 7 | 8 | 7 |

One step per frame, as in WPE: 60 steps/s, so at the `RATE` 90 of these runs the physics ran at two-thirds speed
(ARCHITECTURE.md §7).
The explicit-inherit workaround (§7) costs Chrome nothing: the live 16-body tower (PLAIN), `ab.js -p bigmed 'node
tools/tr.js {} 1500 1500'`, 15 interleaved rounds without a lease: 5.90 ms against 5.89 without it (A/A 5.87).
Pencil's displacement filter on every plane in Safari (rain, first 4 s): 62 -> 29–39 fps at 16 bodies, 24–27 -> 14 at 32
(a moving face repaints, and is filtered again, every frame); on the scenery only (what ships): 62 at 16, 23–25 at
32; no filter at all (Safari before, the filter on `.view` being ignored): 62 at 16.

### Touch

Style + layout per frame while a finger drags a body on a phone's viewport (`node ../shared/js/ab.js -r 6 -p all 'TOUCH=1
TOUCHDRAG=1 node tools/tr.js {} 1200 1500' old.html new.html`), the scroller handles of before 2026-12-23 against a sensor
per finger (`../shared/py/fingers.py`); interleaved, unleased, 2026-12-23:

| | Handles | Two sensors | Ratio (IQR) |
|---|---|---|---|
| 16 bodies, one finger dragging | 14.4 ms | 12.4 ms | 0.856 (0.852–0.858); the old page against itself 1.003 |
| 16 bodies, touch screen, no finger | 10.6 ms | 10.2 ms | 0.960 (0.834–1.055) |
| 16 bodies, mouse page, no pointer | 11.0 ms | 10.0 ms | 0.915 (0.872–1.040) |
| 32 bodies, one finger dragging | 30.7 ms | 31.2 ms | 0.977 (0.944–1.009) |

A second finger dragging a second body costs 1.125 times one (1.106–1.146) at 16 bodies, 1.05–1.10 at 32. In single runs at 16
bodies the drag went from 40 to 59 fps, 55 with two fingers. Compare `all`, not the style passes: with the anchors a stack of
sensors needs, a moving finger's second pass runs inside layout (ARCHITECTURE.md "Touch"). The same page without
those anchors' animation has 13.1 ms of style and 0.3 of layout per frame where this one has 10.9 and 2.5.

### Art styles

The original page (the default style) against the page without the styles: 1.013–1.057 at 16 and 32 bodies
(`ab.js -p bigmed`, interleaved), within the noise; scoped with `:root:has(#a-NAME:checked)` it was 1.11–1.18
(HISTORY.md).

Each style at 16 bodies (tower, `ART=<name>`, `tr.js … 1500 1500`, median of 9 runs in 3 interleaved rounds,
unleased, other sessions' jobs alongside (load 3–6), 2026-11-28). Headless Chromium here composites in software, so
fps falls with what the compositor redraws on every frame in which something moves (filters, shadows, masks, backdrop
filters); on a GPU the SVG filters run as shaders: not measured (no GPU here). Style per pass: the style engine's own
work, which a GPU doesn't change.

| Style | fps | Style per pass | The compositor runs |
|---|---|---|---|
| original | 43.3 | 10.4 ms | — |
| pencil | 33.3 | 12.1 ms | a displacement over the scene, a multiply overlay |
| neon | 14.0 | 12.2 ms | bloom, light spill and reflections: 4 blurs over the whole scene (`fx3d.neon_filter`) |

In touch mode (`TOUCH=1 tr.js`, phone viewport) neon runs at 27 fps here, original at 29.

## 2. Style engine cost model (microbenchmarks)

Pages: `experiments/costs/mk*.py` in a scratch directory, then `node tools/stylebench.js <pages> 500 1500` over every
page of one generator, three interleaved rounds, median of the medians. Inputs come from an animated `--t`. "Per unit"
subtracts a baseline page (the empty `cq0.html`, 0.17 ms, unless noted) and divides by the count. Most of these pages
are light (see Noise): single rounds sometimes came in at half the median, so trust differences between pages more
than absolute values. `make engine-costs` re-checks the key rows.

| Pattern (2,000 props on one element, `mk2.py`) | Per prop |
|---|---|
| registered `<number>`, constant `5` | 1.27 µs |
| registered `calc(5 * 2 + 1)` (no var) | 2.27 µs |
| registered `calc(var(--t) * k)` | 2.61 µs |
| unregistered `--x: 5` | 0.50 µs |
| unregistered `calc(var(--t) * k)` (substitution only) | 1.38 µs |
| registered, 1 var + 10 literal ops / 5 vars, about 10 ops | 2.93 / 2.85 µs |
| chain `--b{i}: calc(var(--b{i−1}) + 1)` | 2.53 µs |
| `if(style(--t: 5): 1; else: calc(…))` | 2.70 µs |

Extra tokens (1,000 props, `mk4.py`, against `k_base`): `+ j.5` literal 0.094 µs, `+ var(--u)` 0.134 µs (0.090 into an
unregistered prop), `* 1.0001` 0.098 µs, nested paren 0.087 µs, `max(var(--u), 1)` 0.27 µs. Property count, not arithmetic, is the bottleneck; don't read small per-prop differences from these.

**Container-query gating** (`mk_gating.py`, one element, an animated parent):

| Rules (baseline 0.17–0.19 ms) | Over baseline |
|---|---|
| 10,000 / 50,000 `@container zzK {…}`, name absent | 4.9 / 8.4 ms (0.49 / 0.17 µs per rule) |
| 5,000 `@container pres style(--gK: 7)` (name present, false, container restyles each frame) | 5.4 ms ⇒ **1.07 µs per rule** |
| the same 5,000 with the name absent | 0.9 ms ⇒ 0.18 µs per rule |

Absent-name rejection is not linear in the rule count; a present name with a false `style()` still costs about 6× an
absent one.

**Rule matching at scale** (`mk_part.py`, `part_depth.py`, `part_order.py`, `part_styleform.py`; 24k rules on one
element unless noted, baseline `base0` 0.21 ms):

| Form | µs per rule |
|---|---|
| absent name, 3 named ancestors of 3 names | 0.17–0.22, linear to 300k rules (24k 5.2 ms, 100k 17.1 ms, 300k 50.0 ms) |
| absent name, D named ancestors of M names each | ≈ 0.2 + 0.6–0.9 ns × D × M (D=32, M=128: 2.7; D=100, M=32: 3.2; D=100, M=128: 7.7) |
| present name, no `style()` | 0.21 |
| present name + false `style(--g: 1)` | 0.80–0.86 (independent of depth and list length: found at the parent) |
| present name + `style(--g)` (true iff value ≠ initial), false / true | 0.50 / 0.49 |
| unregistered `style(--u: 1)` / `style(--u)` | 0.59 / 0.54 |
| unnamed `style()` false / true | 0.78–0.81 / 0.71 |
| range `style(--h > 9)` false / true; `8 < --h < 9`; bound `calc(var())` | 1.68 / 1.76; 2.28; 2.19 |
| `style(--x: var(--y))` (true; 5,000 rules) | 1.07 |
| `or` of 9 `style()` (5,000 rules) | 7.4 (0.82 per disjunct) |
| nested queries | inner first, short-circuit (outer true + inner false 0.89; outer false + inner true 1.77) |
| `and` | left to right, short-circuit (false and true 0.93; true and false 1.47) |
| outer present name, inner absent + `style()` (K such rules per pair, 8,128 pairs) | 0.18–0.21 each for K = 4–9 |
| unregistered `calc(var(--t) * k)` / 4-branch `if()` producing an ident / 12-branch (2,000 props) | 1.40 / 2.62 / 2.66 |

The absent-name rows give every rule a distinct name. Rules repeating one absent name walk the ancestors once per
element, about 0.07 µs per rule (`../../survey/chromium/02-style-engine.md`).

**Feature support in 153** (`make engine-check` probes what the engine depends on): range style
queries with literal, `var()` and `calc()` bounds, and ident equality `style(--cell: var(--cell2))` work. `style(--x)`
on a registered property is true iff the computed value differs from its initial value (`--h: 7` with initial 7 is
false, `calc(1 - 1)` is false); on an unregistered one iff it is declared at all (`--u: 0` is true).

**Read-back readers** (2026-12-15, `../shared/exp/regs/anatomy/bench.js -r 10`, whole main-thread frame per frame
(`ProxyMain::BeginMainFrame`), live tower ~1.5 s after load, interleaved, unleased): 32 bodies, 422 read-backs on #LS
→ spread over 6 readers: frame 49.3 → 46.7 ms (0.951; A-vs-A 1.049), paint phase 4.23 → 2.09 ms, style 0.986, fps
20.0 → 21.3. 16 bodies (3 readers): frame 0.966 (A-vs-A 1.022), paint 1.87 → 1.42 ms. (One reader
fewer since `#LS` runs no animation, 2026-12-23: 0.93–1.01 at 16 bodies, HISTORY.md "The frame's second pass".) The unclamped register offset
alone: 1.009 / 0.999 (within noise; kept: one operator fewer per register). The paint-phase term is ~50 ns ×
(moving read-backs) × (read-backs on the element); its anatomy: `../shared/exp/regs/anatomy/REPORT.md`.

**Register readback floor** (`mk_regs.py`: 60 levels, R register elements with two view timelines each, 2R animations
on one #LS-like element). R = 420: no timelines 4.7 ms; 7 moving registers 2.5–2.6 ms; all moving 2.9 ms (23 fps:
ticking 840 timelines costs outside style); one element per body 3.1 ms. R = 840: no timelines 4.9–5.2; 7 moving
5.2–5.7; all moving 10.5–11.4 ms (5–7 fps); per body 7.2–7.3. The no-timeline page is the most inflated by frequency
scaling. Per-body readback elements don't help.

Dead-end microbenchmarks (inheritance, paused-animation evaluators, variable fonts, compositor interpolation,
iframe processes) keep one line each in HISTORY.md.

