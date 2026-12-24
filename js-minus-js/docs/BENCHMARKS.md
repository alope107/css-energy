# Benchmarks

What the current code costs, and what each change measured. How to measure: `.claude/skills/benchmark/SKILL.md`.
Section numbers are stable (code and docs cite them); §1–§13 measured the font CPU and the stack machine, both removed,
and are in git history (at `af650e3`), as are the comparison tables against those machines.

**Conventions.** The Ubuntu mini PC (Intel i5-12600H, no GPU), headless Chromium 153 launched by `tools/browser.js`
(profile `fontcpu`); desktop Chrome will differ. Since 2026-10-24 timings are **interleaved and unleased**
(`../shared/js/ab.js`, a fresh browser per run, ratios per round, other sessions' work alongside): read the ratios,
not the absolute times, and run an A-vs-A first (the real page's FizzBuzz is steady to ~±2%; a CPU-only page's load →
HALT to ~±2%, with an occasional +15% outlier, so take medians). The suite's GC programs were shortened on 2026-10-23:
their times before that date aren't comparable with later ones.

## Headline numbers (2026-12-23)

| What | Now | Section |
|---|---|---|
| FizzBuzz 1–15 on the editor page (`ui_seq.js`) | compiled ~1.0–1.3 s after Run (~2.1–2.5 s before 2026-12-22, same machine), nearly all of it the chain; the run after it 0.75× of the CPU time since 2026-12-23 | §31, §21, §25, §33 |
| CPU-only pages, first step → HALT (`halttime.js`) | 2026-12-16: `collatz` ~4.5 s (129 passes), `primes` ~14.5 s (362), `deep_recursion` ~36 s (963); since then 0.63× and 0.68× of the CPU time on the two programs of §33 | §28, §33 |
| Per pass | ~20 µs per register, changing or not (396 registers on the editor page); a level after the chain has stopped ~0 | §15, §33 |
| The compiler | 492 parser variants, 149,035 temps, at most 24 label ports (`tools/vsz.py`); on the page 463 variants in 227 rules, 17.3 MB of CSS | §25 |
| The pages | the editor page 4.5 MB + 21 MB of linked sheets (`parser-names.css` 8.9 MB) | §19 |
| A network word (gateway) | ~4 page frames for a URL word, ~0.6–0.9 s for an 8-byte READ word; node.css ~2× slower | §16, §23 |

**Where the time goes.** A run is passes: each is a layout pass, up to 32 instructions, ended early by a cache miss
(filled mid-chain at level 16 if it is a data miss above it, §22) or a second console write; a frame holds 2 issues
plus a settle pass. A pass's cost is mostly the levels that run (their queries, lookups and declarations, §33) and the registers (§15). A compile is the
editor scan (one frame, §31) then the compile chain in two style passes (§21).

## 4c. Every rule costs, applied or not (2026-10-17)

Each token level tests every variant's container query: 40 never-matching rules (+13% rules) cost +1.6–4.3% of the
L3 compile, so new variants cost more than their temps, and merging the 115 duplicate variants into shared rules made
the compiler ~3% faster (`ccpage5.py` merges variants whose CSS is identical, across modes too).

## 14. Compile time: what predicts it (2026-10-21)

- A compile is two frames, ~90% style recalc (a trace of `arr_methods`: 1,976 of 2,166 ms). Recompiling the same
  program hides most of a difference (Blink's caches: 1,723 vs 1,556 ms), so compare cold compiles (`suite_css.js`
  compiles each program after a different one).
- The CSS text a token level evaluates predicts it better than its declaration count (weighted by how often the suite's
  tokens hit each variant): the stack machine's compiler evaluated 349 temps and 40.7K characters per token, the
  register machine's first version 451 and 73.4K (1.08–1.13× slower), after the cuts 394 and 53.0K (1.03×).
- The biggest cuts: the 7 instruction slots' word mux had each record's `op × 8192 + A` written out in every slot (31% of
  a `)` level's text: now one temp per record); inlining single-use temps (−15% temps). Tried and dropped: HISTORY
  47–49.

## 15. Per-pass costs and the code cache (2026-10-22, the hybrid)

**Model** (`csssim.py`, K = 32, 146 programs, 21,633 passes): heap misses 10,332, stack 3,636, full (K) 1,964, the
runtime's cells and the collector's map 1,666, code 1,539, globals 1,111, strings 885. Without the code cache code misses
were 6,881 (23%: a loop's code, two words an instruction, evicted by its data). Tried in the model (HISTORY 56–61): HP
and GCLIM as registers −2–4% in the GC programs; whole-line writes without a fill ~0%; keeping code in the data cache by
its replacement +45% (data starved); 16 data lines instead of 32 +50%. The hybrid ran 25 programs 1.74× faster than the
register machine and 1.53× than the stack machine with the runtime's primitives (geometric means of CPU-only pages).

**Per-pass cost.** Every register costs every pass, whether it changes or not: FizzBuzz (the sample), run ms, five
interleaved rounds: 961 on the register machine (no code cache, no primitives); 962 with 176 more registered properties (registered properties cost
nothing here, ENGINE_NOTES 4); 993 with a 16-line code cache, 1,018 with 80 unused registers more, 1,050 with a 32-line
code cache (another 80 registers and a wider lookup). Moving the code cache's register subjects from the chain's end
into `.fl` (where they change) made no difference (1,046 against 1,040).

**Code cache size**, one interleaved round of 25 programs: 16 lines 334.8 s, 32 lines 343.5 s (geometric mean 32 / 16
1.023): 32 lines made caesar 24% and bank 13% faster (their loops are longer than 32 instructions) and 23 others 0–12%
slower. Default 16 (`ICACHE=32,1` builds 32).

## 16. The network (2026-10-21 … 22, branches `css-fetch`, `net-modem`)

The fragment-scroll modem (ARCHITECTURE §3.8); page and gateway (`net/server.js`) on one machine.

- `fetch` with no gateway (`file:`, or the repo-root `http.server`): Run → `-1` in ~23 s (the 20 s timeout).
- A word beside a trivial page (`net/probe/probe3.js`, the harness as the CPU): median 20–23 ms; the first after idle
  ~1 s.
- More modems: a word costs ~8 page frames whichever modem carries it (ENGINE_NOTES 58), but each modem document costs
  the page two forced style passes (ENGINE_NOTES 63), so 4 modems of 2 bytes took a body in half the time, not a quarter.
- Held loads (the gateway holds each modem's next load until it has the answers) against modems that reload all the
  time: 1.6–2.0× per program; then 2 modems × 2 answers (x and y) against 4 × 1: a median 0.89 (8 rounds each way).
  Now (no `requestAnimationFrame` loop in the page, ENGINE_NOTES 64; `net/probe/runs.js`): `net_fetch` (9 words)
  3.4–4.8 s and `net_long` (20 words) 9.1–12.5 s compiled → HALT; the first word ~0.3–0.5 s after Run; a URL word
  0.17–0.49 s; a READ word (8 bytes, the program sums them) 0.61–0.93 s, most of it the CPU's frames.
- The network costs programs that don't use it nothing above the noise (FizzBuzz, CPU-only and editor pages, 8–16
  rounds).

## 17. The learnxinyminutes language (2026-10-24, branch `lxym`)

JavaScript's values (doubles in a `calc()` FPU, the specials), closures, arrows, `this`, prototypes, `new`, timers,
`Math`, wrappers cost every program: CPU-only pages 1.197× (geometric mean of 16), compiles 1.178× (median of 186
programs), FizzBuzz on the page compiled 1.168× and HALT 1.164× (interleaved, against the main before it).

- Each pass costs more: `collatz` has the same steps and passes in the model and ran 1.155×. The CPU page went from
  1,137 to 1,200 registered properties, 157 to 168 instruction classes and 4,148 to 6,331 `if()`s: doubles, the
  specials, bitwise operators and calls live in classes every pass evaluates.
- More passes (+12.9% over the suite in the model): doubles past 20 bits (`big` 9 → 99 passes; a double's literal is
  parsed at run time, ~160 steps, printing one ~260); frames two words bigger (`deep_recursion` 560 → 963, its frames
  miss); a 2,048-word bigger ROM moved every RAM address and so the cache sets the GC tests share; `==` and `switch` on
  two strings trap (`primes` 284 → 369; HISTORY leads).
- The parser evaluates 454 temps per token on FizzBuzz against 374 before (+21%): an operator after a name or an
  operand grew by 250–590 temps (`popops`' iterations each choose a dynamic operator; `(` after an operand calls values
  and methods; arrows and `this` add operand-stack snapshots).
- Within the branch: CALLV entering closures itself −17.8% passes on closures; the runtime's common cases first, steps
  −6.6%; one set of the picker's readback rules for all editors (`.pkr:checked + .ed`): 0.935 of the compile.

## 18. Pasting into the editor (2026-10-23, branch `editor-paste`)

Pasting over many lines froze the page (ENGINE_NOTES 76). The probes' contents now lay out only from Run on. Paste
times, `main`'s page against this one, interleaved (`shared/js/ab.js`) in a bench lease:

| Paste | `main` | `display: none` probes while editing | `content-visibility: hidden` (kept) |
|---|---|---|---|
| 200 plain lines over 200 | 2,451 ms | 660 ms | — |
| 200 formatted lines over 200 (VS Code's HTML) | 3,251–3,509 ms | 675–730 ms | 1,212 ms |
| 2 formatted lines over FizzBuzz | 80 ms | 40 ms | — |
| Compile, FizzBuzz (`compiledMs`, ratio to `main`, median and IQR) | 1.00 | 1.02–1.04 (IQR up to 1.07; A-vs-A 1.018, 0.96–1.06) | 0.96 (0.92–1.07) |

`display: none` was faster to paste into but built ~6,000 probe boxes at Run, a few percent of the compile; the
content-visibility version keeps them and showed no compile cost above the noise.

**Rows named by where they show (ENGINE_NOTES 77).** The sentinels' names now come from a view-timeline animation, so
the positional selectors and the `:has()` rules per line are gone, and lines nested by Chrome or by a paste read as
they show. Against the content-visibility page above, interleaved in a bench lease (FizzBuzz; pastes as above):

| | before | rows named by position |
|---|---|---|
| 200 formatted lines over 200 | 1,125 ms | 211 ms (0.19×) |
| 200 plain lines over 200 | 1,174 ms | 222 ms (0.19×) |
| 8 formatted lines into FizzBuzz | 81 ms | 33 ms (0.38×) |
| Compile, FizzBuzz (`compiledMs` ratio, median and IQR; A-vs-A 0.997, 0.985–1.016) | 1.00 | 0.945 (0.924–0.974) |

The first version left every probe's 64 cells laid out, absent rows' too, and the compile took 1.37× as long (IQR
1.35–1.38): the old `:has()` rules had hidden the probes of absent lines. A probe's width now comes from its
sentinel's height (constant through the scan), and `@container (width: 0px)` drops its cells. Pausing the rows'
animations at Run, or dropping their `:has()` leaf filter, changed nothing (1.41×, 1.41×).

**Leading sentinels, shown `<br>`s, the unread-rows note (2026-10-24, branch `editor-quirks`).** Against `main`,
interleaved, unleased (other agents' runs alongside): compile of FizzBuzz 0.981 (IQR 0.923–1.062; A-vs-A 0.995), 200
formatted lines over 200 1.000 (0.926–1.067): no cost above the noise.

## 19. The page's CSS in linked stylesheets (2026-10-24, branch `css-split`)

The 13.8 MB inline `<style>` became 15 linked sheets in `js_in_css/` (ARCHITECTURE §6), and the parser variants moved
into one section per family of modes. The rules are the same (5,764, each section's in its order but the variants').
Against `main`'s inline page, three variants (A, A again, the split page), 9 rounds interleaved with `ab.js`,
unleased (other agents' runs alongside, load average ~12), FizzBuzz on the editor page (`ui_seq.js`):

| ratio to A (median, range) | A again | split page |
|---|---|---|
| load (`p.goto` to `load`; A 714 ms) | 1.020 (0.80–1.15) | 0.654 (0.55–0.75): 481 ms |
| compile (`compiledMs`; A 2,443 ms) | 0.987 (0.88–1.13) | 1.000 (0.91–1.08) |
| Run → HALT (`haltMs`; A 3,506 ms) | 0.991 (0.89–1.09) | 0.991 (0.91–1.04) |

Compile and run cost the same. The page loads in two thirds of the time, every round. Not explained: the XML parser
no longer holds 13.8 MB of CDATA, and the sheets load in parallel, but no trace separates those.

On `lxym` (merged 2026-10-24, 1d2ad55): 16 sheets (lxym's arrow functions made `parser-functions`), the largest
`parser-names.css` at 9.2 MB, the page 4.3 MB; the same 6,520 rules as lxym's inline page. Against that page, the
same three variants, 21 rounds (9 + 12) interleaved, unleased (load average 2–9):

| ratio to A (median, IQR) | A again | split page |
|---|---|---|
| load (A 987 ms) | 0.998 (0.97–1.03) | 0.709 (0.67–0.72): 703 ms |
| compile (A 2,724 ms) | 1.004 (0.98–1.07) | 1.009 (0.98–1.05) |
| Run → HALT (A 3,840 ms) | 0.998 (0.98–1.07) | 1.005 (0.98–1.05) |

**Over a network** (2026-12-23, branch `robo-load`): those loads are local ones, which hide what the sheets cost on a line: 16 round trips in a row,
since the XML parser waits at each. Now the head asks for all of them (`gen_css.py` `preload`), and for the sheets of Firefox's page, which Firefox
found only once it had parsed Chrome's. Cold loads at 9 Mbit/s and 85 ms, interleaved, unleased (CPU pressure 40–90%), quartiles in brackets; Chrome
6 rounds of `deploy/loadtime.js`, Firefox 8 on the same line:

| | before | after | ratio | same page twice |
|---|---|---|---|---|
| Chrome: all sheets in | 4,124 ms | 2,098 ms | 0.49 (0.49–0.51) | 1.04 (0.99–1.09) |
| Chrome: loaded | 6,180 ms | 3,986 ms | 0.68 (0.67–0.72) | 1.07 (0.92–1.15) |
| Chrome: the loading screen | 591 ms | 761 ms | 1.18 | 0.93 |
| Firefox: all sheets in | 4,210 ms | 2,993 ms | 0.69 (0.68–0.83) | 1.05 (0.95–1.29) |
| Firefox: loaded | 6,112 ms | 5,306 ms | 0.90 (0.85–0.96) | 0.98 (0.93–1.17) |

The loading screen is later because the test server shares the line evenly between the 16 sheets; a server that sends them in the order asked for
sends its sheet first. Firefox asks again for 12–13 of its 16 (a 304 each). Its page in an `<object>` instead of the lazy `<iframe>`: asked for
after 0.7 s, not 1.8, but loaded in 1.09 (0.98–1.18) of the time; with the preloads too, 0.87 (0.71–0.95): not worth a second way to hold it.


## 20. The REPL (2026-10-24; removed 2026-12-22)

The REPL's own measurements are in git history (at `00a0be1`). What they showed that still applies, FizzBuzz against
the page without it (pinned to the E-cores, interleaved; A against A: IQR 0.985–1.015):

| Change | Cost to a program |
|---|---|
| A 40 × 32 console on every program's page | Run → HALT 1.24 (1.08–1.28): the console box lays out every reader on each write |
| The console's RAM as 1,312 words: trees in radix 82 × 4 | CPU-only 1.176 (1.159–1.180) |
| … as 1,536 words, radix 6 × 4 × 4 × 4, groups of 16 | CPU-only 1.028–1.033 |
| A per-line value on each line's compile levels (`--lnum`) | L3: FizzBuzz 1,346 → 1,735 ms (+29%), others +2–7% |
| A second UI's parts on the same page (~200 registered properties, timeline names, `:has()`, probe rules) | ~5% of a compile |

A per-line value on the compile chain's levels (inherited, registered or not) makes the levels of different lines
differ, and Chrome stops sharing their style (the matched properties cache): FizzBuzz, with many short lines, paid most.

Removing it took the compiler from 151,270 temps to 149,035 (−1.5%).

## 21. Compile speed (2026-10-24, branch `compile-speed`)

Against `main` (`c3f6900`, built in its own worktree), headless Chromium 153, the mini PC, **interleaved and unleased**
(`../shared/js/ab.js`, fresh browser per run; other sessions' browsers ran alongside, load 2–11).

**Where a compile went** (FizzBuzz on `main`'s page, a trace from Run, unpinned): the scan 64 frames of ~25 ms (mostly
layout) to ~1.9 s; then the compile chain in two style passes: the lexer's, 851 ms (810 of it style), and the parser's,
434 ms (394). On the L3 page the same chain: pass 1, 8,913 elements, ~400 ms; pass 2, 3,785 elements, ~320 ms.

| Change | What it does | Measured |
|---|---|---|
| Padding levels pass the lexer state through (`ccpage5` `CL_PAD`) | ~1,350 of FizzBuzz's 1,561 character levels: 15 copies instead of the space lexer's 63 declarations | L3 total (11 programs) 0.933 (IQR 0.906–0.939) |
| … and token levels wait for their tokens (`--has: 0` → `display: none`) | the lexer's pass no longer runs ~110 token levels' base rules on zeros: pass 1 400 → 261 ms (5,195 elements) | L3 total 0.843 (0.828–0.845); page Run → compiled 0.919 (0.888–0.932) |
| … and the scan stops at the first column blank in every row (`ui_rb.py` `EARLY`), columns past it read as spaces (`--rbe`) | FizzBuzz ~48 frames instead of 64 | see below |
| … and the latch cells show no counter text | a scan frame 24.7 → 22.3 ms (layout 13.9 → 11.5) | (in the totals below) |

**All of it against `main`**:

| Measure | `main` | `compile-speed` | ratio (median, IQR) |
|---|---|---|---|
| The page, Run → compiled, FizzBuzz then `and_or_chain` typed after it (sum; `ui_seq.js`, 8 rounds) | 5,585 ms | 3,989 ms | 0.712 (0.694–0.718) |
| L3, the compile chain alone, 11 programs (sum; `suite_css.js`, 6 rounds) | 15.5 s | 13.0 s | 0.857 (0.840–0.867) |

Single runs on a quiet machine: FizzBuzz compiles ~2.0 s after Run against ~2.9 s (the scan ~1.5 s against ~1.9 s, the
chain ~0.4 + 0.3 s against ~0.6 + 0.35 s). The pages grew 0.2 MB (each character level's three codes masked by `--rbe`).

**Costs found on the way** (L3 traces and ablations, FizzBuzz unless named):

- A character level costs ~170 µs even as pure padding: with its rules stripped to `display: contents` ~75 µs, and without
  the line sources' animations ~10 µs. A synthetic chain of 1,561 nested `display: contents` levels styles in ~3 µs a level
  (17 µs cold), with 4,000 registered properties, 16 parity calcs a level or 3,000 inherited properties set above it
  (+15 µs a level, cold): the nesting costs nothing. Creating the 1,536 line-source animations is ~40 ms of the lexer's
  pass (kept alive across runs: 255 → 215 ms); all on one element they make every paint 170–280 ms (ENGINE_NOTES 83).
- A token level costs ~1.1 ms of plumbing (the variants' bodies stripped: pass 2 300 → 120 ms) and ~1.6 ms of its variant.
  Of the plumbing: the table writes' 160 container rules ~50 ms of the pass (−16% without them), the overlay and
  label-port children ~25 ms (−8%).
- The real page's lexer pass costs about twice L3's for the same elements (542 against ~260 ms): unexplained; not the
  inherited properties set above the chain, not the page's 36% more registered properties (4,628 against 3,392).
- Selector matching is negligible (selector stats: ~1 ms a pass).
- The scan: a frame restyles ~640 elements (the active group's cells, their registers, the probes) in 3–5 ms; its
  layout is most of the frame. Two columns a frame (one sentinel up to 9,215 px wide) halved the frames but ran 2.4
  passes a frame against 1.5 and each layout cost 18.7 against 13.1 ms: Run → compiled 0.874 against 0.798 for one
  column, both against `main`, pinned to CPUs 12–15 (ENGINE_NOTES 84). A reset of every latch cell at the sweep's start
  cost a 210 ms layout (ENGINE_NOTES 86).

## 22. RAM: non-inherited trees, read paths, fill stages (2026-10-24, branch `ram-explore`)

Then flags in `gen_css.py`; since 2026-10-25 the non-inherited trees and one stage at level 16 are the default, and
`RAMDEC` was removed (last at `af650e3`). The catalog and probes are `exp/ram/README.md`. P-cores, unpinned, interleaved with
`../shared/js/ab.js`, unleased; the stage runs had the machine quiet (load ~1, IQRs within ±3%). Ratios per round
against the default page; C2 149/149 for every variant.

| Change | CPU-only pages (`halttime.js runMs`, 9 programs) | Editor page (Run → HALT) |
|---|---|---|
| `RAMNI=1`: the RAM trees' properties not inherited | ~1.0; deep_recursion 0.85–0.89 (loaded) | |
| `RAMDEC=1`: unnamed leaves, read paths, the miss address through layout | 0.95–1.29: loses (arr_gc layout 9.8 → 16.7 ms) | |
| `STAGE=16 RAMNI=1`: one fill stage | geomean 0.836, 0.620 (deep_recursion) – 0.969 | short 0.99–1.03, deep_recursion 0.711, closure_gc 0.810 |
| `STAGE=11,22 RAMNI=1` | geomean 0.796, 0.557 – 0.962 | short 1.05–1.07, deep_recursion 0.619, closure_gc 0.809 |
| `STAGE=8,16,24 RAMNI=1` | geomean 0.787, 0.534 – 1.050 (obj_keys); GC programs 0.94–0.95 | |

A stage costs every pass: the register subjects restyle again in its two size containers, +32 registers, ~0.9 MB of
CSS. The compile chain pays that too, so compile is 1.03× (one stage) and 1.05× (two) slower. `RAMDEC` loses because
its size container is resolved during layout, and the RAM tree under it is restyled there each pass.

On top of §21's faster compile (2026-10-25, quiet, 6 rounds; the page with `STAGE=0 RAMNI=0` against the default):
FizzBuzz Run → compiled 1.031 (1.022–1.039), 1,954 → 2,011 ms; Run → HALT 1.044 (1.023–1.071).

## 23. node.css: the network answered by CSS in a stock Chrome (2026-11-06, branch `node-css`)

The network programs on the editor page (`ui_seq.js`, one browser), time to HALT (compiling included, ~2.5–3.5 s).
Each ran once with the gateway (`make l5-net`) and once with node.css (`net/nodecss/test.sh`), back to back, not
interleaved, with other sessions' work alongside. The difference is far above that noise.

| Program | Gateway | node.css | |
|---|---|---|---|
| net_fetch | 7.8 s | 15.4 s | 1.97× |
| net_long | 14.9 s | 30.1 s | 2.02× |
| net_number | 7.4 s | 14.7 s | 1.99× |
| net_status | 15.1 s | 36.0 s | 2.38× |

Per word, from the log's timestamps (106 words): the server, from a request's two lines to its commit, median 68 ms
(max 101). The client, from the commit to its next request, median 1.37 s (10th–90th percentile 1.16–6.7 s; the long
ones are the CPU's work between words, e.g. a string built a byte at a time). The modems' one-second refresh is most of
it (ENGINE_NOTES 96, 63). The log grows ~1.6 KB a word.

Forwarding (`net/nodecss/tests/forward.js`: `https://httpbin.org/base64/bm9kZS5jc3M=`, 39 URL bytes, "node.css" back):
48.6 s to HALT, ~20 URL words at ~1.4 s plus the GET. The GET on the server, from the log: 2.9 s from its start to the
reader's first line (the fetch chain's ~40 nested loads, the answer's own), then 10.0 s of reading (200 steps of 50 ms,
whatever the length), 13 s in all; a URL that doesn't load reports in 0.9 s (the object's fallback). The log grows
~110 KB a forwarded GET (600 height lines).


## 24. node.css at any length (2026-11-28, branch `node-css`)

`RERUN=1 make l5-nodecss` (`net/nodecss/test.sh`, one page and one node.css, time to HALT, compiling included), with
other sessions' work alongside, not interleaved; the old column is §23's run.

| Program | §23 | now | |
|---|---|---|---|
| net_fetch | 15.4 s | 15.5 s | |
| net_long | 30.1 s | 29.9 s | |
| net_number | 14.7 s | 13.8 s | |
| net_status | 36.0 s | 35.2 s | |
| forward (39 URL bytes, 8 back) | 48.6 s | 42.7 s | 0.88× |
| routes | 60.2 s | 66.3 s | |
| json (`https://httpbin.org/json`: 24 URL bytes, 408 back) | — | 155 s | |
| utf8 (99 URL bytes, 54 back, UTF-8) | — | 126 s | |
| long (331 URL bytes, 228 back) | — | 552 s | |

Per word (448 words, log timestamps): the server's share median 108 ms (§23: 68), the client's 1.31 s (1.37). The
ticker loads every 38 ms (34 before, same machine, back to back): its `server.css` is 1.97 MB (1.2), most of it the
writers of the URL's 960 bytes, which a `display: none` box keeps out of style but not out of the parse (41 ms before
the boxes). A forwarded GET, from `fl` in the log to the reader's first `rw`: 7.0 s at 39 bytes (§23: 13 s, the
200-step reader), 17.7 s at 99, 62.2 s at 331; the chain's cost grows with the square of its depth (ENGINE_NOTES
100, 108). A window is one attempt of 33 steps, 80 ms + 0.75 ms per frame above the answer; the run's 24 windows took 27
attempts (one retry each in forward, json and long). The reader's CSS is 2.74 MB (1.48), `x.css` 81 KB. The log grew 1.8 MB over the run.

## 25. The compiler's DSL on cssgraph (2026-12-08, branch `jmj-cssgraph`)

`dsl.py`'s values became `../shared/py/cssgraph` expressions (stage 1 of the port, `cssgraph/DESIGN.md` §8): the same
programs, printed by cssgraph (integer comparisons as one function each: `a == b` is `1 - min(1, abs(a - b))`, `a > b`
is `clamp(0, a - b, 1)`) and evaluated by its compiled backend (`cssgraph.pyfn`). Against `main` (`5885a4d`, built in
its own worktree), headless Chromium 153, the mini PC, **interleaved and unleased** (`../shared/js/ab.js`, fresh
browser per run, load ~1).

| Measure | `main` | `jmj-cssgraph` | ratio (median, IQR) |
|---|---|---|---|
| Parser variants: temps (`tools/vsz.py`; 492 variants, at most 24 label ports, both) | 154,511 | 148,971 | 0.964 |
| The compile chain's rules / CSS (`ccpage5` info) | 235 / 18,317,750 B | 235 / 17,308,736 B | 0.945 (bytes) |
| L3, the compile chain alone, 6 programs (sum; `suite_css.js`, 8 rounds; A-vs-A 1.002, 0.997–1.011) | 5,830 ms | 5,623 ms | 0.969 (0.962–0.978) |
| The page, Run → compiled, FizzBuzz (`ui_seq.js` `compiledMs`, 8 rounds; A-vs-A 1.004, 0.984–1.005) | 2,018 ms | 2,005 ms | 0.992 (0.975–0.994) |
| L2 (`make l2`): parser steps / temps evaluated per step | 23,359 / 490 | 23,359 / 479 | |

The page's Run → compiled is mostly the scan (~1.5 s), so the chain's 3% shows as ~1%.

**Build time.** A parser variant takes 0.17 s to build (0.067 s on `main`), so a cold `make page` takes ~55-60 s
(~24 s) and the first L2 run after a compiler or cssgraph change rebuilds `build/dslcache` at that rate. The old DSL
made more nodes (78,500 a variant) but one per operation and almost nothing per node; cssgraph lowers each operation
into arithmetic as it's built (an equality is four nodes, a guarded set three) and keeps kinds, coefficients and memo
tables (25,000 new nodes and 37,600 constructor calls a variant). Made general on the way: memo lookups in one function
(strong tables, freed with their node's cycle), flags built with their kind (one node, not two), a product of two
plain factors or by a constant built directly, and `and_` dropping constants: 0.23 → 0.17 s. A leak found on the way:
intern keys that held their children kept every node alive through the memo tables (1.3 M nodes after 1,600 variants,
GC passes growing to 0.9 s); the keys name children by id. Leads: 70% of the ~1,600 variants are error-only and still
run every block's Python (skipping a block under a constant-0 guard would cut ~60% of the build, on `main` too; values
computed in a dead block can flow out of it, so it needs an audit); high-level nodes in cssgraph lowered only when
printed.

**Dead blocks skipped.** A guarded block became `for _ in ctx.when(c):`, a loop that runs its body once, or not at all
where the guard is the constant 0 (Python can't skip a `with` body). Measured first: 94% of the build (341 of 364 s,
one process) ran inside such blocks, whole parser modes a specialised variant can't reach among them, not only the
error-only variants. The audit: an AST pass over the 564 blocks found no `break` / `continue` / `return` in one, and
1,646 names bound inside and read outside, nearly all sibling blocks reusing a name; the build itself is exhaustive
(its only input is the variant key), so every variant was built both ways and compared by meaning (the declarations
parsed back into cssgraph, hash-consed, so temp order doesn't count). Two values escaped: `ja`, an implicit global's
index read as `ite(undef, ja, j)` where its block hadn't run (now read under the block's own condition: the same value
wherever it's used), and `l1`, the if / while label. Every other variant computes the same; 458 of 1,593 differ in
temp order only (a temp first made in a dead block moved to its first live use). `tools/skipcheck.py` repeats this
check (~1.5 min), and a planted stale read fails it. Results (interleaved, unleased, same machine):

| | before | dead blocks skipped |
|---|---|---|
| A parser variant's build (one process; error-only / others) | 170 ms | 11.2 ms (1.7 / 32 ms) |
| Cold `make page` (16 workers; `main` 24 s) | ~55-60 s | 6 s |
| The compile chain's rules / CSS | 235 / 17,308,736 B | 235 / 17,308,082 B |
| L3 chain against `main` (`suite_css.js`, 6 programs, 8 rounds) | 0.969 (0.962–0.978) | 0.971 (0.967–0.974) |

**`dsl.py` folded into cssgraph** (stage 2): its `Ctx` is `cssgraph/seq.py`'s `Seq` (owning its leaves) and its
vocabulary `cssgraph/ints.py`. Every variant's declarations and the page are byte-identical, so nothing to time.

**Merging needs canonical text.** ccpage5 merges variants whose declarations print identically (465 variants in 235 rules). With
cssgraph's factor order (node id = construction order) the grouping depended on incidental build order: leaves shared
across variants gave 343 rules, and reordering constructor internals moved 308 variants' factors (236 rules, +1.4%
CSS). `css.value(…, canonical=True)` orders integer products by their text, which gives `main`'s grouping (262 groups,
235 rules) whatever the build order.

## 26. The CSS CPU's ALU on cssgraph (2026-12-08, branch `jmj-cssgraph2`)

`machine/alu.py` defines operand decoding and the ALU's results once, as cssgraph expressions: `gen_css.py` prints
them (cpu.css 316 bytes shorter: equality as `1 - min(1, abs(a - b))`, terms reordered), `csssim.py` runs them through
`cssgraph.pyfn.function` (equal to the old lambdas on 206,580 operand pairs). Interleaved and unleased (`ab.js`,
headless Chromium 153, the mini PC):

| Measure | `main` | `jmj-cssgraph2` |
|---|---|---|
| FizzBuzz to HALT on the page (`ui_seq.js` `haltMs`, 10 rounds; A-vs-A 0.999, 0.990–1.015) | 3,239 ms | 3,185 ms: 0.995 (0.978–0.999) |
| C1, one process (`tests/csscpu_sim.py`, `JOBS=1`) | 1.66 s | 1.71 s (a compiled function per ALU op: 0.57 µs a call, the lambdas 0.10) |

Then the value predicates (`isstr` …), user code's comparisons and jumps and the dynamic operators (`DR`, `DOK`, `DVAL`)
moved too, their per-opcode `if()`s printed by cssgraph's new `select`; csssim runs them in place of `cc_ref.dyn_fast`,
and `tests/alu_check.py` (0.9 s, in `make c1`) checks each against cc_ref's. It found a bug: DDIV took any exact
quotient, so `262143 / -1` wrote -262143, below the integers' range (`q + 1` printed NaN on main's page; new suite
program `dyn_range_edges`). cpu.css 8 KB shorter. Interleaved and unleased, as above:

| Measure | `main` | `jmj-cssgraph2` |
|---|---|---|
| FizzBuzz to HALT on the page (10 rounds) | 3,185 ms | 3,212 ms: 1.008 (0.995–1.014), within the A-vs-A spread |
| C1, one process (186 programs) | 1.66 s (185) | 1.81 s |

## 27. The rest of the CSS CPU's arithmetic on cssgraph (2026-12-08, branch `jmj-cond`)

The cache, the fetch, every instruction class, the class dispatch, the registers' subjects, the fill stage and the
export are cssgraph values (cssgraph gained `cond`, an `if()` over compound `style()` queries); the FPU, layout lengths
and counters stay text. `cssgraph/same.py` checked that every rule means what it did (cpu.css of the page and the REPL,
the subjects, and the STAGE=0, STAGE=8,16, ICACHE=8,1 and node.css builds); the other 15 sheets are byte-identical.
cpu.css 3,289,174 → 3,123,072 bytes (5% shorter), the same 179 `if()`s. Interleaved and unleased (`ab.js`, headless
Chromium 153, the mini PC):

| Measure | `main` | `jmj-cond` |
|---|---|---|
| FizzBuzz to HALT on the page (`ui_seq.js` `haltMs`, the page's own program, 10 rounds) | 3,187 ms | 3,160 ms: 0.986 (0.978–1.002), within the A-vs-A spread |

## 28. Registers: a shared scroller, `@function` lookups, nested readers (2026-12-16, branch `reg-jmj`)

From `shared/exp/regs` (anatomy, index). Three flags in `gen_css.py`, each against `reg-explore`'s page (unchanged from
`main`), built under its own name; `../shared/js/ab.js`, every run in a fresh browser under a shared lock, interleaved
and **unleased** (other sessions' work alongside, load ~4). Ratios per round to `base` (median, IQR); `base2` is a
second build of `base` (the A-vs-A floor).

- `SHREG=1` (default): every register with a subject in one 2^21 px scroller, two to a subject (`top`, `left`).
- `MUXFN=3` (default): the read ports' and the fill stage's leaf names as three-level tree lookups, the lower two
  levels `@function`s (`cssgraph.css.fn_tree`), in place of one declaration's 8 × 64 (HOT) and 56 × 64 (the rest)
  nested `if()` and the stage's 112 container-query rules of 64-entry `if()`s.
- `RDRS=auto` (off by default): #cpu's 392 read-backs over 6 nested readers.

Round 3 (15 rounds, CPU-only pages, `runMs`, first step → HALT):

| Program (passes, misses) | base2 (A-vs-A) | `SHREG` | `MUXFN=3` | both |
|---|---|---|---|---|
| `primes` (362, 322), ~14.5 s | 1.003 (0.991–1.010) | 0.970 (0.964–0.981) | 0.920 (0.907–0.927) | 0.887 (0.879–0.892) |
| `collatz` (129, 14), ~4.5 s | 1.025 (0.955–1.050) | 0.950 (0.915–1.004) | 0.972 (0.942–1.016) | 0.942 (0.907–0.971) |

Round 1 (noisier: the machine was busier; 12 rounds, `deep_recursion` 6), `rd` = `RDRS=auto` alone, `all` = the three:

| Measure | base2 | `rd` | `sh` | `fn` | `all` |
|---|---|---|---|---|---|
| FizzBuzz to HALT on the page (`ui_seq.js` `haltMs`, ~3.5 s) | 1.045 (0.996–1.184) | 1.080 (0.995–1.180) | 1.008 (0.937–1.163) | 0.993 (0.959–1.065) | 0.957 (0.911–1.016) |
| `collatz` CPU-only | 1.035 (1.004–1.053) | 1.067 (1.004–1.092) | 1.013 (0.976–1.121) | 1.015 (0.982–1.133) | 0.949 (0.918–0.992) |
| `primes` CPU-only | 0.995 (0.984–1.046) | 0.997 (0.985–1.050) | 0.978 (0.920–0.992) | 0.921 (0.877–0.931) | 0.900 (0.870–0.918) |
| `deep_recursion` CPU-only (963 passes, 961 misses, ~36 s) | 1.030 (0.950–1.083) | 1.073 (0.892–1.111) | 1.071 (0.969–1.150) | 0.936 (0.889–0.994) | 0.885 (0.855–0.953) |

Round 2 (15 rounds), the readers on top of the other two (`all` against `shfn` = `RDRS=1`):

| Measure | `all` | `shfn` |
|---|---|---|
| FizzBuzz on the page | 0.986 (0.962–1.019) | 0.971 (0.950–0.983) |
| `collatz` | 0.944 (0.859–1.021) | 0.953 (0.812–1.055) |
| `primes` | 0.868 (0.844–0.897) | 0.879 (0.837–0.936) |

- `MUXFN=3` pays on passes that fill: −8% on `primes`, −6% on `deep_recursion`, little on `collatz` (14
  misses: 0.972, within its floor). The non-HOT ports' 3,584-entry `if()` and the stage's 112 rules were the expensive part (index REPORT: a
  nested `if()` ~66 µs at 512 entries, ~220 at 2,048; fn3 ~13–17 µs).
- `SHREG` −3% on `primes`, −5% on `collatz` (its A-vs-A 1.025, IQR 0.955–1.050: at the floor); with `MUXFN` −11% on `primes`, −6% on `collatz`. The microbenchmark's −2.7 ms a
  frame is ~2.5% of a ~105 ms CPU frame (a trace of `primes`: style ~60 ms, layout ~38 ms, paint ~2.4 ms a frame).
- `RDRS=auto` doesn't pay: the paint phase drops (`primes` trace 2.38 → 1.55 ms a frame) but few registers move in a
  pass (a fill's line, the latches), so the quadratic term was small, and five more levels restyle every pass. Left
  behind the flag for passes where many move (more registers, a bigger code cache).
- Commands (in `js-minus-js/`, pages in `build/ab/`): `node ../shared/js/ab.js -r 15 -p runMs "flock <lock> env POLL=30
  IMG=build/ab/primes.json node machine/halttime.js build/ab/c-primes-{}.html 120" base base2 sh fn shfn`; the page:
  `node ../shared/js/ab.js -r 12 -p haltMs "flock <lock> node machine/ui_seq.js build/ab/{}.xhtml" base base2 rd sh fn all`.
  Variants: `SHREG=0 MUXFN=0 RDRS=auto` (rd), `MUXFN=0` (sh), `SHREG=0` (fn), defaults (shfn), `RDRS=auto` (all).

## 29. The editor scan clocked by layout passes (2026-12-16, branch `jmj-pump`)

The scan reads a column every two layout passes instead of every frame, with a pump of 16 remembered-size elements
running 18 passes a frame, and remembered-size latch cells (`exp/pumpscan`, ARCHITECTURE §4). FizzBuzz on the page,
`readback/scantime.js` (types nothing, waits 6 s past load (ENGINE_NOTES 113), clicks Run, reads only in rAF),
interleaved with `../shared/js/ab.js` against `main`'s build, unleased, unpinned, Chromium 153, other sessions'
browsers running (load 1.5–9).

| Measure | `main` | `jmj-pump` | ratio (median, IQR) |
|---|---|---|---|
| The scan, Run → `--rbready` (10 rounds) | 1,132 ms | 851 ms | 0.771 (0.752–0.777) |
| Run → compiled (12 rounds) | 2,166 ms | 1,923 ms | 0.902 (0.862–0.931) |

- A pumped pass costs ~2 ms, ~11 ms where the column changes (4.5 ms style, 6.5 ms layout, 231 boxes restyled); the
  first working version restyled ~900 boxes there (ENGINE_NOTES 112). The old scan: ~48 frames of 20–25 ms.
- The sweep is no longer the whole cost: what is left is the frame the sweep ends in and the compile chain itself.
- Holding `--rbrd` back a frame (a 1 ms `step-end` animation as a gate, so the chain wouldn't start before the cells'
  view timelines did): 1.057× without the gate taken as 1 (10 rounds, median 2,028 against 1,833 ms); FizzBuzz compiled
  either way. Dropped.
- A cell scroller whose overflow came from bottom padding (padding is part of the scrollport: 2 × HC instead of HC)
  rescaled every code: the page read the program wrong and the compile ended in a syntax error, ~0.5 s slower than
  `main`, while the cells' heights (what the harnesses read) were right. Check the page compiles, not only the latches.

## 30. The scan: two columns a pass, column-major cells, read ahead (2026-12-16, branch `jmj-pump`)

After §29: HOLD 1 from a frame's third pass (START 2), a 72-level pump (74 passes a frame), column-major latch cells
sized by `anchor-size()`, two columns a pass (the rows' trailing sentinels read column j + H, H half the longest row),
the editor's axes from the registers' timelines, and the read ahead while the editor is blurred (ARCHITECTURE §4).

Per pumped pass, single-frame medians, pinned to E-cores 12–15 (`taskset`), FizzBuzz:

| Step | boxes a pass | style ms | layout ms |
|---|---|---|---|
| HOLD 1, START 2, PUMPD 72 | — | 6.15 | 6.45 |
| no column counter (ENGINE_NOTES 114) | — | 3.9 | 6.85 |
| cells absolutely positioned, `anchor-size()` | — | 5.5 | 3.7 |
| cells column-major | 113 | 3.15–4.0 | 3.45–4.6 |
| two columns a pass | 194 | 4.9 | 4.6 |
| editor axes from the registers | 162 | 4.9–5.2 | 5.1–5.35 |

(The last two rows were taken on a busier machine than the first four: compare within a row's neighbours.) A pass's
layout is ~2 ms of reshaping the editor's lines (`ShapeTextIncludingFirstLine`) and ~3 ms for ~100 dirty boxes.

FizzBuzz's read on the Run path, one trace each, pinned (Run click → the compile chain's first pass):

| | frames | read |
|---|---|---|
| `main` | 49 (2 passes each) | ~1,840 ms |
| two columns, from Run | 1 (Run pass 82 ms, 26 sweep passes ~250 ms, the pass the cells latch in 72 ms) | ~430 ms |
| read ahead (editor blurred before Run) | — | 0: the frame after Run is the compile chain's |

The compile chain's first pass (~5,800 + ~4,100 boxes, ~1.5 s pinned) is the same in all three; it is now most of
Run → compiled.

End to end, FizzBuzz to "compiled", `readback/scantime.js`, interleaved with `../shared/js/ab.js` against `main`'s
build (6 rounds each, unleased, unpinned, other sessions running):

| How Run is pressed | `main` | `jmj-pump` | ratio (median, IQR) |
|---|---|---|---|
| a script's `click()` from a focused editor (reads at Run) | 2,272 ms | 1,284 ms | 0.588 (0.554–0.592) |
| `PRESS=100`: a 100 ms press right after typing (reads at the mousedown), from the mouseup | 1,915 ms | 1,100 ms | 0.572 (0.565–0.594) |
| `PRESS=100 BLURMS=1000`: the editor blurred a second before | 1,904 ms | 1,071 ms | 0.556 (0.541–0.570) |

- The last row is the compile alone: the read costs Run nothing there, ~30 ms after a 100 ms press, ~210 ms when Run
  reads. In `main` it is ~830 ms of Run → compiled. The read itself, the mousedown's frame (`downFrameMs`): 179 ms
  median (159–187).
- What's left is the compile chain's first pass (above), not the read.
- Traps on the way, each with right latches and a wrong page: the cells' group class `.cg` was RAM's class for global
  cells (`gen_css.py`), so the scan's `display: none` hid globals (a program's arrays came back `undefined`; FizzBuzz
  was fine); H measured every pass moved with the text of rows of pasted `<span>`s (ENGINE_NOTES 114), blanking some
  columns of every row; a row longer than 64 columns made H 33 against the font's SPLT range of 32. L3 doesn't catch
  the first (it writes its cells through its own CSS): run `make l5-smoke`, not only `rbtest.js`.

## 31. The scan: three characters to a width, one frame (2026-12-22, branch `jmj-packscan`)

After §30: a font of its own for the reading passes (`mkfont2.py` `AsciiScan`) shows three columns as the width of each
row's sentinel, in base 96; 528 latch cells instead of 1,536; every column of all 24 rows in 22 passes, the sweep in 27,
always in one frame (ARCHITECTURE §4). "Six columns" is the version before it (`5835b5d`), which read three more from the
width of the row's text and was dropped: CJK or an emoji in a row changed what was read before it. FizzBuzz,
`readback/scantime.js`, in rotation with `main` (`aaa6d72`), 6 rounds each, unleased, unpinned, Chromium 153, other sessions'
browsers running (load 8–11); medians, and the median ratio per round to `main`:

| | `main` | six columns | **three columns** |
|---|---|---|---|
| Run by a script's `click()` → compiled | 2,450 ms | 1,227 ms (0.501) | **1,278 ms (0.505)** |
| `PRESS=100` (a 100 ms press right after typing), mouseup → compiled | 2,651 ms | 1,137 ms (0.427) | **1,362 ms (0.554)** |
| `PRESS=100`: the mousedown's frame, which reads | 27 ms (no read) | 82 ms | **166 ms** |

At load 3–7, before: `main` 2,114 and 2,189 ms, `jmj-pump` (§30) 1,279 (0.582) and 1,114 (0.508), its mousedown's frame 173 ms;
six columns 1,019 (0.479), 1,060 (0.484) and 65 ms.

The read alone, in main-thread CPU time (`readback/readtrace.js`, style + layout), alternating: three columns 62–233 ms
against six columns' 47–164, median ratio 1.84 over 13 pairs (0.79–3.2: other sessions' load moved each build 2–4×);
29 passes against 18. `jmj-pump`, on the quieter machine: 168 ms (160–195), 39 passes.

- After a real press the read is done by the mouseup unless its frame outlasts the press, so what a press waits for is the
  compile chain.
- The widest glyph, 32,768 against 8,192 units: no cost measured (fastest of four, 47 against 45 ms). 32,768 read as blank
  on macOS, where an advance is signed 16-bit: every cell whose value reached it was lost and FizzBuzz ended in syntax
  error 99. Every check here passed (Linux reads it unsigned); `fontcheck.py` now checks it.
- A missing parser stylesheet also gives syntax error 99 (a token no variant takes), with the rest of the page as usual.

## 33. The CPU's lookups as functions, its stopped levels, the console (2026-12-23, branch `robo-jmj`)

Where a pass's style time went (a symbolized Chromium 162 under a sampling profiler, `primes` and FizzBuzz): container queries tested on
every level, the text of large `if()`s, registered values parsed. The second cascade of `#cpu` (its declarations applied again after its animations), 11–17%
of css-fps's style time, is 5.4% here (6.0% in the page's run). What changed, each in ARCHITECTURE §3.1 and §3.2. All in the main thread's CPU time, pages in turn,
unleased, load 30–90 on 16 threads (`exp/csscpu/README.md` says why not the clock); medians and IQR of the per-round ratio to `main` (3a44827), Chromium 153:

| The chain alone, all 32 levels running (`chainab.js`, `primes`) | ratio |
|---|---|
| `main` against itself | 0.998 (0.951–1.073) |
| reads and writes through a function per cache set | 0.799 (0.741–0.843) |
| + the fetch and the class through trees, the output rule merged | 0.708 (0.647–0.791) |
| + no lookup for a constant operand, the miss worked out only on a stall | 0.690 (0.610–0.734) |
| + a shorter set formula | 0.668 (0.616–0.737) |
| **+ queries by name (all of it)** | **0.654 (0.578–0.733)** |
| The chain stopped at its top (`STALL=1`) | 7.16 → 1.20 ms, **0.172 (0.128–0.189)** |

| Whole runs, load → HALT (`runab.js`, CPU-only pages) | all tasks | style | the same page twice, tasks |
|---|---|---|---|
| FizzBuzz (148 steps), 9 rounds | **0.682 (0.636–0.875)** | 0.751 (0.706–0.974) | 1.206 (0.668–1.306) |
| `primes` (781 steps), 5 rounds | **0.628 (0.623–0.724)** | 0.628 (0.619–0.696) | 0.968 (0.908–1.391) |

FizzBuzz's own noise is as wide as its gain: the chain, `primes` and the editor page below are the evidence. On the clock nothing shows at that load: Run → HALT on the
editor page 1.027 (0.578–1.137), `main` twice 1.052 (0.752–1.217).

| The editor page, FizzBuzz (`runab.js`) | Run → compiled | compiled → HALT | Run → HALT |
|---|---|---|---|
| `main` | 3,688 ms | 2,342 ms | 6,002 ms |
| `main` again | 0.971 (0.966–0.990) | 1.052 (0.978–1.130) | 0.999 (0.985–1.043) |
| **this** (6 rounds) | 0.940 (0.927–0.991) | **0.752 (0.729–0.771)** | **0.872 (0.853–0.888)** |

- **The console** was a reader per cell (`anchor-size()`) and a counter for its character, in the pass's own restyle: without them a FizzBuzz run took 0.757 (0.635–0.818) of `main`'s
  tasks against the chain's changes alone at 0.928 (0.810–0.956), in the same rounds (6; `main` twice 1.137, 0.988–1.332); its layout 199 → 91 ms. The status line's held numbers
  measured nothing on a CPU-only page (0.773, 0.647–0.821); on the editor page they end `UpdateCounters`, 7.5% of the run's profile.
- **The RAM trees and the channels' exports** testing an idle channel with one `if()`: nothing on a whole run (1.024, 0.893–1.070), but the trees' nodes went from 10.3% of
  the style time of FizzBuzz's run on the page to 4.0%.
- **More levels a pass** now that a stopped one costs nothing: no gain (HISTORY 107).
- FizzBuzz on the editor page is mostly the compile, which this leaves alone.
- `jmj-tofu`'s port in the same branch: characters that aren't ASCII as a code of their own and the message for the rows the scan can't read on cost one more pass of
  the scan (30 against 29) and one more latch cell.
- **Test time**: `make c2` builds its 155 pages in 16 runs of the generator, not 155: 193 → 34 s of CPU (25.7 → 6.4 s on the clock at load ~90), the pages byte for byte
  the same. `ui_seq.js` and `editor_input.js` wait for the page (its fonts, then two frames) instead of 3,000 + 300 + 500 ms and 500 + 200 ms, and the initial program runs in the first browser
  only. L3 has nothing left to cut in its harness: 85–90% of a test is the compile, the rest reading the result; each browser's load 4 s of ~50; the reference's words for every
  test take 1.2 s of CPU in all.
- **The same is caught.** Three breaks made on purpose, each under the old `ui_seq.js` and the new one: Edit leaving RAM and console as they were (6 of 10 fail, and 5 of 9), a stall's
  latches saying every operand was read (3 of 4 both), the console's strip one character off (3 of 4 both), in the same programs. The one that differs: the first program of a second
  browser now runs on a fresh page, not after the initial program. The three-program runs took 52 → 34 s on the clock at load ~60 (the console's).
- **`make c2` could fail by itself**: a page ran on frames drawn while it was parsed (HISTORY 109). It waits for its last element now, and its limit per page is 4 minutes, not one.

## 35. Right at every zoom level (2026-12-24, branch `robo-jmj`)

(§34 is `robo-jmj-responsive`'s.) What the fixes for zoomed pages, short windows and Edit's press do (ENGINE_NOTES 125 and 126), and what they cost. The page before is `ec20a02`'s.

| | before | now |
|---|---|---|
| The browser's own zoom set on the open page, FizzBuzz and a wide program at the 17 levels Chrome offers | at 33, 67, 80, 90 and 110% FizzBuzz an error and the wide one not compiled in 15 s; both compiled at the other 12 | both right at all 17 |
| `--force-device-scale-factor`, 0.5 to 5 | the default program a syntax error at 0.67, 0.8, 0.9, 1.1, 1.2, 1.6, 1.8, 2.2 | the 24 widest rows right at 16 of 16 scales; the worst cell 0.17 of a unit off (0.5 would be wrong) |
| A program typed to the last rows of a window 250 or 180 px tall | syntax error | right |
| One press on Edit while a program runs (`tests/screen.js`) | 1 of 4 stopped it | 4 of 4 |
| The console's letters at 125% | up to 0.8 px off their line | on it (the same device row at 67, 110, 125 and 262.5%) |

The cost, main-thread CPU time, pages in turn, unleased, load 5–14 on 16 threads:

| | the page before, against itself | now |
|---|---|---|
| The read (style + layout of a blur with the caches warm, 12 a visit; fastest 56.8 ms) | 0.960, fastest 1.032 | 1.023, fastest 1.031; 30 passes both |
| FizzBuzz, Run → compiled (`runab.js`, 6 rounds) | 0.988 (0.946–1.003) | 0.988 (0.908–1.009) |
| FizzBuzz, Run → HALT | 0.979 (0.880–0.991) | 0.933 (0.845–0.984) |

- The same on a cloud VM with nothing beside it, 12 rounds twice, Run → HALT: 0.982 (0.922–1.150) and 0.981 (0.971–0.988); the page before against itself 1.023 and
  0.988. And all of `robo-review` against `main` at 3a44827, 14 rounds: Run → HALT 0.803 (0.792–0.846), the compile 0.970 (0.946–0.977), the program after it
  0.534 (0.503–0.614); `main` against itself 0.975, 0.978 and 0.973.
- Single first reads (`readtrace.js`, a browser each) gave 1.23 (0.85–1.83) over 9 rounds at load 10–14, where a read of either page took 75–260 ms. Most likely the load: 12 reads a visit agree to 3%. The first read of a page wasn't measured apart from it.
- `tests/screen.js` presses with the mouse (`page.mouse`): Playwright's `click()` waits until nothing covers the button, and hid that something did.
