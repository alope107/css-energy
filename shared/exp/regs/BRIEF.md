# Register exploration: shared context for every agent

Goal (user, 2026-12-07): make looking up / storing registers faster, or get more data per register, in css-physics,
js-minus-js and css-fps (css-fps runs css-physics's solver). Incremental and radical ideas. **Microbenchmark first**;
no full ports of the projects.

## What a register is today
- css-physics (`css-physics/docs/ARCHITECTURE.md` §1 "Registers"): an `<i>` in a 1,000,000 px `overflow` scroller,
  `top`/`left` = f(next state) from `var()` inherited from the solver's last level; `view-timeline: --tA block, --tB inline`
  (2 registers per element); `#LS` holds one animation per register (`@keyframes qK { from {--X: lo} to {--X: hi} }`)
  on the named timeline, hoisted by `timeline-scope` on nested `.ts` wrappers (24 names each). ~26 bits.
- js-minus-js (`js-minus-js/docs/ARCHITECTURE.md` §3.1, `machine/gen_css.py`): `#cpu` holds ~392 view-timeline
  registers (a subject at `value` px); 20-bit signed words because a registered number crossing `var()` keeps
  6 significant digits (ENGINE_NOTES 2). Dynamic reads (RAM, read ports) use `anchor-size()` with names picked by
  `if()`/style queries. Its style-cost tables: `js-minus-js/exp/csscpu/README.md`, ENGINE_NOTES.
- **The known cost:** every register costs ~12.5 µs (css-physics, 768 extra slot registers at 32 bodies:
  +9.6 ms per active pass, changing or not; "constants instead of registers +1.2 ms; registers without readback
  animations +6.8 ms", so most is restyling the register elements under the last level plus the timelines) to
  ~20 µs (js-minus-js: 80 unused registers +2.3% on FizzBuzz; "about four times the style cost measured for a subject
  alone"). This tax killed a code cache, warm-start contact slots and render-once. A cheaper or denser register would
  unblock all three.
- Other relevant measured costs (mini PC): `@container` test with present name 0.2 µs, `style(--f)` 0.5 µs,
  `style(--f: 1)` 0.8 µs, range query 1.7 µs; a declaration ≈ 1.0 + 1.3 (calc) + 0.25–0.45 per operator µs;
  `if()` ~70 ns per entry; `mod`/`round` digit extraction ~5 µs; each rendered anchor ~1.5 µs per layout pass; a
  size container restyles its dependent subtree inside layout every pass its size is dirty (ENGINE_NOTES 34, 40);
  every registered `@property` costs time on every animated element (ENGINE_NOTES 4; js-minus-js has ~4,200).
  Survey of Chromium internals: `survey/chromium/`. `ident()` work (Canary 160 flag only): memory note in
  `survey/chromium/09-roadmap.md` §2.1.

## A result already in hand (2026-12-07, `shared/exp/regs/probe/inset.html`, `run.js`)
One subject element can carry **several registers**: `view-timeline` is a list, and each timeline gets its own
`view-timeline-inset`. With the subject fixed (top 0, height 0) in a 1e6 px scroller and insets
`calc(-1px*v) calc(1px*v)`, progress = (V − v)/V, so `@keyframes q { from {--x: 1e6} to {--x: 0} }` reads back v.
Three counters on one `<i>` advanced independently by +1, +7, +0.25 per pass, two passes per frame, in Chromium.
Unknown: cost per register, precision (Blink `Length` is float?), list limits, other browsers.

## Rules for every agent
- Work only in your own directory `/workspaces/css-energy/.claude/worktrees/reg-explore/shared/exp/regs/<yours>/`.
  Don't commit, don't touch the projects' sources or other agents' directories, never anything under `.auberon/`.
  Building a project page into your directory to measure it in situ is fine.
- Browser: `require('/workspaces/css-energy/shared/js/browser.js').profile('physics')` with
  `NODE_PATH=/workspaces/css-energy/css-physics/node_modules` (or `fontcpu` for js-minus-js-style numbers). Tracing
  helpers: `shared/js/trace.js`, `shared/py/passprof.py`; examples: `css-physics/tools/tr.js`, `stylebench.js`,
  `js-minus-js/exp/csscpu/passcost.js`, `chainbench.js`. Find per-pass style and layout time from a trace
  (`Document::recalcStyle`/`UpdateStyle`, `Layout`, `Animation` events), not frame rate alone.
- **Timing:** other agents benchmark at the same time. Pin your browser runs to your assigned CPUs
  (`taskset -c <cpus> node …`). Always compare variants **interleaved in one process or with `shared/js/ab.js`**
  (alternating rounds), include an A-vs-A noise floor, and report ratios plus absolute µs per register as indicative
  ("interleaved, unleased, other agents running"). Light 60 fps pages are inflated by frequency scaling: make the
  workload heavy enough (hundreds of registers) or compare only interleaved.
- Make every value change every pass in at least one variant (counters), and include an unchanging variant.
- Check correctness, not only speed: a register that reads back the wrong value or skips a pass doesn't count.
- If you find a browser bug, follow `/workspaces/css-energy/CLAUDE.md` "Browser bugs" (MRE in your dir; don't file).
- Deliver `REPORT.md` in your directory: verdict first, then a table of measurements (with the command that made
  each), what it means for each project (css-physics, js-minus-js, css-fps), dead ends with reasons, and the next
  experiment you'd run. Keep the microbenchmark pages and scripts there. Terse.
