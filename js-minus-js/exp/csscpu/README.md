# What the CSS CPU's style costs, and the tools that time it

The CPU is `machine/gen_css.py` (ARCHITECTURE §3). These are the per-element style costs it was designed around,
measured on headless Chromium 153 (2026-10-19, the mini PC), and the tools that time the chain alone and per pass.

## What things cost in Blink

Per element, every chain level distinct (identical levels hit the matched-properties cache and time as free):

- **A container-query rule tested costs ~1–3 µs, matched or not.** A rule per opcode (~50) and per cache word (128)
  made a stalled level cost 269 µs, 16 µs without those rules. Classes and set commits: 47 µs.
- **A declaration costs ~1.3 µs**; an executing level has ~60 and costs ~340 µs (`chainbench.js`).
- **An `if()` costs ~70 ns for every entry it contains (~7 ns a token), taken or not, nested ones included, plus ~0.45 µs per
  condition tested** (1,024 entries: 75 µs with the first branch taken, 525 µs with the last; as 32 × 32 nested,
  75 µs and 100 µs). So a large table belongs in `@function`s, whose bodies cost only when called (~2 µs a call; ENGINE_NOTES 121), or in a rule that only matches when needed: the ROM table inside the fetch
  cost 40 µs on every RAM fetch; 4,352-way read-port muxes cost ~5.5 ms a pass on `#cpu`.
- **Size containers above a subtree that inherits what they read restyle it once per container whose size
  changes.** With the eight read ports nested above the chain, one fill pass restyled the chain and the register
  subjects 7 times inside a single Layout (33 ms).
- A register subject costs ~4.5 µs of style a pass; the register animations little (128 fewer: ~0.3 ms). Measured
  on the whole page, every register costs ~20 µs a pass (BENCHMARKS §15).

**Measuring pitfall.** Blink stops restyling where computed values stop changing. A trial must change every later
state, and the harness must check that it did: a harness that varied a value the program overwrites in its first
instructions timed some pages at 8 µs per instruction.

## Tools

- `chainbench.js page.html` times the chain alone from a real pass's start state: build the page with
  `BENCH=1 PROG=prog.js python3 machine/gen_css.py img.json page.html` (`STALL=1`: start from a stalled pass;
  `DUP=name,…` copies a declaration under a new name to price it without changing results). The program needs a pass
  that runs all K levels (`primes.js` does, FizzBuzz doesn't).
- `passcost.js page.html [waitMs] [secs]`: Layout and UpdateLayoutTree per frame on a running CPU page.
- `stylecount.js page.html [waitMs] [secs]` (`PER=1`): which elements a pass restyles, inside Layout or not
  (ENGINE_NOTES 34).
- `chainab.js a.html b.html …` (`-n` rounds): `BENCH=1` pages against each other, a pass of each in turn, in the main thread's CPU time.
- `runab.js a.html b.html …` (`-n` rounds, `IMG=img.json` checks the console): whole runs, CPU-only pages or editor pages (Run → compiled → HALT), in CPU time. Both
  print the ratio to the first page per round (median, IQR): give the first page twice to see the noise.

**Why CPU time, and a random order** (2026-12-23). With other sessions at load 50–90 on 16 threads the wall clock moved a pass from 16 to 112 ms, and a page's Run → HALT
from 7 to 17 s; the main thread's own time (CDP `Performance`, `timeDomain: threadTicks`) moved by ±10–20%. In a fixed rotation in one browser the same page came out 1.18× of
itself: the page after a slow one inherited its garbage. So: a context (a process) per page, a new random order each round.

The CSS CPU replaced the font CPU on 2026-10-19 (CPU-only pages 2.8–7.3× faster); the toy and the font-CPU
comparisons last exist at `af650e3`.
