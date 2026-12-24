# js-minus-js

JavaScript compiled and run by CSS. `dist/js_in_css.xhtml` is a static page (its stylesheets in `dist/js_in_css/`):
CSS reads back the text typed into its editor (or a sample picked above it), CSS compiles it to register code, and a
CPU made of style rules executes it, a chain of instructions per layout pass. `README.md` has the language, limits and
error codes; `docs/` has ARCHITECTURE (how it works), ENGINE_NOTES (the Chrome behaviour it depends on), BENCHMARKS
(measurements) and HISTORY (dead ends, open leads, where removed code lives).

## Hard rules (the project's constraints, not preferences)

- **No JavaScript in the product pages, ever.** Harness scripts that drive or measure a page are fine.
- **Chrome / Chromium first.** Firefox has a build of its own (`make ff-page`, `FF=1`; user, 2026-12-22), on the same sources, shown at the same address in a frame (`gen_css.py` `ONE`; `make one-page`): a change must
  leave the Chrome page as it was unless it's meant for it (`FF` / `ffox.ON` guards; compare the two builds' files), and nothing is given up in
  Chrome for Firefox. No other browser.
- **Speed over size.** Optimise compile speed and execution speed; payload size doesn't matter.
- **Compilation happens at run time, in CSS.** Building the compiled program into the page at build time is not
  an acceptable shortcut.
- **Test in a headless browser yourself.** Don't hand pages to the user to check; run the harnesses.
- **Don't claim a speed-up without a measurement.** `machine/csssim.py` predicts passes, but only Chrome confirms
  run time. (csssim models the page's fill stage at level 16 only with `MIDS=16 MIDW=2 MIDPF=0 MIDIC=0`; by default it
  counts passes as if there were none.)

## Commands

```
make -C .. setup     # once: the npm and Python packages (or npm ci && pip install --user --break-system-packages -r requirements.txt)
make page            # build/js_in_css.xhtml + its sheets build/js_in_css/*.css, and Firefox's page in build/ff/ (~15 s cold; ~1 s if the compiler didn't change)
make test            # fast gate, no browser (~5 s): Node oracle, L1, quick fuzz, L2, C1
make fuzz            # differential tests vs Node on ~10,000 programs: L1, L2, C1 (~30 s; tests/fuzz/fuzz.py)
make l3              # the generated CSS compiler in Chrome vs the reference (~40 s)
make l5-smoke        # the real page typed like a user, 6 programs + 2 errors, then zoomed, in a short window, pressed by a hand (tests/screen.js) (~40 s)
make l5              # every program under 1,500 steps (~5.5 min; run in the background)
make l5-input        # the editor under user input: edits, pastes, selection (~30 s)
make c2              # a CPU-only page per program under 1,500 steps runs to HALT (~2 min: 155 pages, 6 browsers)
make c2-all          # the same for every program, the collector tests too (~5 min; before merging a runtime change)
node tests/picker.js build/js_in_css.xhtml [sample...]   # the sample picker on the page (default: three quick ones)
make l5-net          # the network programs (tests/suite/net_*) on the page, served with the gateway (~1 min)
node net/server.js .. 8767   # serve the repo root with the network gateway (fetch / read need it; README Network)
make one-page        # the page in both browsers: each loads only its own files; programs typed in Firefox through the frame (~1 min)
make ff-page         # build/ff/js_in_css.xhtml, the page for Firefox alone (docs/ARCHITECTURE.md §7); make ff-<l3|c2|l5-smoke|l5|l5-input>: that check, in Firefox
make ff-fpu          # its FPU, each instruction in Firefox's own calc() against the reference's doubles (~40 s)
make nodecss         # build/nodecss/: the page + node.css (the network answered by CSS in a stock headless Chrome, no gateway)
make l5-nodecss      # the network programs and net/nodecss/tests against node.css, forwarding to the internet included (~15 min)
make dist            # copy the built page, its stylesheets and Firefox's (ff/) to dist/
python3 machine/csssim.py tests/suite/fizzbuzz.js  # steps and passes, how passes end (no browser)
python3 tools/romprof.py tests/suite/x.js          # where the passes go: user code, the ROM routine it called, the innermost
python3 compiler/cc_ref.py prog.js                 # compile and run one program
SPEC=1 python3 tests/cmp_dsl.py tests/suite/x.js   # L2 on one program
```

- `l2`, `fuzz-quick`, `fuzz`, `fuzz-l3`, `l3`, `l5*`, `c2` skip while nothing they depend on changed (`up to date`);
  `RERUN=1` forces a run (`../shared/README.md#checks-in-make`). Every level prints `PASS name: …` / `FAIL name: …`
  per program (L1, C1 and the fuzzers only the failures) and ends `PASS n/n` or `FAIL k of n: names`, its exit status
  the same (`../shared/README.md#passfail`); `make test`'s parts each end with their own.
- The Python levels use every CPU (`tests/par.py`, `JOBS=N`) and the browser levels 6 browsers (`SHARDS=N`), with the
  serial run's verdicts. The harness scripts run alone default to 1 browser: time with them, not through make
  (`../shared/README.md#parallel-runs`).
- Browser setup: `tools/browser.js`, the shared launcher (profile `fontcpu`, `CHROME=/path` overrides;
  `../shared/README.md`). After changing it or `tools/page.js`: repo-root `make test-shared`, then `make test`,
  `make l3`, `make l5-smoke`.
- After a Chrome upgrade run `make engine-check` at the repo root (re-checks ENGINE_NOTES' probes).
- Long browser runs exceed tool timeouts: run them in the background, write to a file, poll it.
- `exp/csscpu/README.md` has the CSS CPU's measurements and Blink's style costs (what a rule test, a declaration and
  an `if()` cost); its tools time the chain alone and per pass (`chainbench.js`, `passcost.js`, `stylecount.js`) and compare pages in CPU time, which
  other sessions' load moves far less than the clock (`chainab.js`, the chain; `runab.js`, whole runs, the editor page's too).

## Layout

```
compiler/  cc_ref.py (reference compiler + simulator)  cc_dsl.py (same step as CSS: a cssgraph Seq, ../shared/py/cssgraph)
           ccpage5.py (compile chain)
           lib_src.js (the runtime) + rtlib.py (builds the ROM: cc_ref in rom mode, then pstub) -> lib.json
           layout.json (the memory map, the runtime cells)
           mkimage.py (machine images: the page's, or `--ram` with the program in RAM)
           ffox.py (FF=1: the page's CSS without if(), for Firefox)
machine/   gen_css.py (page: CSS CPU, RAM, console; UI=1 adds editor and compiler)  csssim.py (its pass-by-pass model)
           alu.py (operands, ALU, predicates, dynamic operators as cssgraph expressions: gen_css prints, csssim runs)
           cssref.py (machine states for csssim)  memtree.py (RAM)  uipage.py (editor page parts)  uarch.py (ISA constants)
           fpu32.py (the FPU in 32-bit calc(), for the Firefox page; tests/fpu32_check.py)
           ui_seq.js halttime.js trace.js (browser harnesses)
readback/  ui_rb.py (editor scan)  mkfont2.py (its two fonts)  fontcheck.py (the scan font vs HarfBuzz)  readtrace.js scantime.js (the read's cost)
tests/     suite/*.js + .out (Node oracle)  suite_err/*.js (must be rejected)  fuzz/ (differential tests)  level harnesses
           picker.js (the sample picker on the page)  screen.js (zoomed, in a short window, pressed: part of l5-smoke)
samples/   the picker's programs (at most 24 lines, the editor's; output = Node's, 9 columns)
tools/     browser.js page.js (harness helpers)  edstyle.js (how often each editor is restyled)  vsz.py (compiler size)  skipcheck.py (dead blocks)  romprof.py (passes by ROM routine)
net/       server.js (web server + network gateway: the modem's documents and protocol)  device.py shim.js (the same
           protocol for the models and Node)  probe/ (network timing: pagenet.js, runs.js; probe3.js the gateway alone)  xhtml-tests/ (the user's tests)
           nodecss/ (node.css: build.py writes the server's and the modems' documents, run.sh launches Chrome, test.sh)
           demo.js (`make net-demo`: the modems shown)
exp/       csscpu/ (Blink's style costs; chainbench.js passcost.js stylecount.js chainab.js runab.js)  ram/ (the RAM catalog and its probes)
```

## How to make changes

### Language or compiler change (details: `.claude/skills/language-feature`)

1. Test first: `tests/suite/<name>.js` (at most 24 lines × 64 columns) or `tests/suite_err/`; `make expect`.
2. Change `cc_ref.py` until `make l1` passes, then mirror it in `cc_dsl.py` (same state, order of effects, failure
   codes; new state in `parse_state_names()` / `LEX_STATE` and `ref_state()` in `tests/cmp_dsl.py`) until `make l2`
   ends `PASS n/n`. Teach the program generators the feature, within what the language guarantees
   (`tests/fuzz/progen.py`; its odd arguments and corners in `edges.py`), and run `python3 tests/fuzz/fuzz.py gen -n
   2000`, `edge -n 2000 --gc`, `fmt` and `mut -n 2000`.
3. Note `tools/vsz.py` before and after (now 492 variants, 149,035 temps). Every temp (a declaration: its text size
   counts too, BENCHMARKS §14), every rule (applied or not) and every label port costs on each of 400 token levels.
4. `make fuzz` and `make l3` (`make fuzz-l3` too if the lexer or the page changed), then `make page && make l5-smoke`,
   then `make dist`. After a `cc_dsl.py` change, `python3 tools/skipcheck.py` (~1.5 min).

### Instructions and runtime (`machine/gen_css.py`, `machine/csssim.py`, `compiler/rtlib.py`)

- Every instruction is defined three times: `cc_ref.run()` (the reference), `csssim.py` (the CSS CPU's model, pass by
  pass) and `gen_css.py`'s instruction classes. Operand decoding, the ALU, the value predicates and the dynamic
  operators' and user jumps' fast paths are defined once for the last two, in `machine/alu.py` (cssgraph expressions:
  gen_css prints them, csssim runs them); `tests/alu_check.py` (in `make c1`) checks them against cc_ref's. Change all three; `make test` (C1: csssim against Node on every suite
  program) and `make c2` (the pages in Chrome) check them.
- An instruction writes one word per execution (two in one block for SETP's new pair, up to a line for the primitives
  and the cat class: `write_line`). One that writes more repeats with pc unchanged and `--pst` counting (a trap's frame,
  NEW, SETP's new pair, ALLOC, the primitives, the cat class); only its last execution counts as a step, and csssim must
  take the same executions and reads in the same order (C1 compares steps, C2 the pages; passes only the model shows,
  so compare a page's frames with csssim's passes after changing a class).
- A block the runtime makes must be marked in the collector's map (ARCHITECTURE §3.6) unless it is raw (an array's
  elements): ALLOC, NEW and the cat class do it, and the collector's copies.
- `gen_css.py`'s arithmetic is cssgraph values (its helpers at the top: `S.name` / `V(name)` a property, `IF` an `if()`,
  `selx`, `D(name, value)` a declaration, `T(value)` its text; the FPU, layout lengths and counters stay text). After
  changing how it's written, not what it computes, compare the built sheets by meaning: `python3 -m cssgraph.same
  old/cpu.css build/js_in_css/cpu.css` (from `../shared/py`; `../shared/py/cssgraph/README.md#checking-a-port-samepy`).
- In `gen_css.py` an instruction belongs to one class (a container-query rule); inside it, `if()` on `--op` picks
  addresses and results. An operand whose address comes from another read must name that read in the class's
  `deps`, exactly: latches (a stalled instruction's operands kept for its re-execution) are what guarantee progress.
- A value of a registered `<integer>` must be one term (`calc((a) * b)`, not `(a) * b`): Chrome takes the latter as
  invalid and uses 0, silently. `gen_css.py` refuses to write such a page.

### Runtime-library change (`compiler/lib_src.js`, `compiler/rtlib.py`)

- The lib is the ROM, a static table in the page's fetch rules (a tree of `@function`s in Chrome); `make page` rebuilds
  lib → image → page. `rtlib.py` compiles `lib_src.js` with `cc_ref` in rom mode (so a compiler change rebuilds it).
- The dialect has no short-circuit `&&` / `||`, no `break`, blocks after every `if` / `while`, `//` comments only;
  `peek` / `poke` / `p[i]`, `__fp()`, `prn`, `halt` are the intrinsics, with the machine's primitives (`cc_ref.INTR`,
  ARCHITECTURE §3.5): `__kind`, `__alloc`, `__mcpy` / `__mupper` / `__mlower` / `__mfill` / `__nput`, `__mcmp` / `__mfeq` /
  `__mfref` / `__mwalk`, `__apush`. Work on memory belongs in them (a cache line per execution); a loop here takes an
  instruction per word. No globals or string literals (they would land in the program's data area): fixed cells are
  `layout.json` `rt_cells`.
  Frames are roots: a tagged value in a local survives a collection (it is updated); a raw address must not be held
  across anything that allocates. Keywords are recognised by a 13-bit hash, so a new identifier can collide with one.
- Values are told apart by range (`cc_ref.isstr` / `isarr` / `isobj`): the tags are multiples of 2^15, so `peek(x - 1)`
  is the length of a string or an array.
- Compare `python3 machine/csssim.py tests/suite/fizzbuzz.js` (and the `tests/programs/t*.js`) before and after:
  passes track wall time, steps don't. Data sits in RAM behind a 32-line cache of 4-word lines (2-way); user code
  behind a 16-line code cache of its own (direct-mapped, prefetching the next line); instructions in ROM never miss.

### Machine or page change (`machine/`, `readback/`)

- Run `make l5-smoke`, and `make l5-input` for anything touching the editor or the scan.
- Run `make c2` for anything touching the CPU.
- Speed claims: time FizzBuzz to HALT with `machine/ui_seq.js` before and after, back to back, or interleave with
  `../shared/js/ab.js` after an A-vs-A run (`.claude/skills/benchmark`).
- Frame profiles: keep the trace window inside the run, `RUN=1 RUNWAIT=<ms> node machine/trace.js page 1`; a window
  past HALT shows idle frames and flatters everything.
- To separate machine costs from the UI's, time a CPU-only page (`gen_css.py` without `UI=1` on a `mkimage.py --ram`
  image; `POLL=30 IMG=img.json node machine/halttime.js out.html`, which never presses Run): FizzBuzz ~1.0 s from
  load. **Without `UI=1` the page is HTML: name it `.html`.** As `.xhtml` Chrome parses it as XML, there is no
  `#cpu`, and every harness fails on its first read.

### The Firefox page (`FF=1`; docs/ARCHITECTURE.md §7)

- A change to the CPU, the scan or the compiler page needs its Firefox check too: `make ff-c2`, `ff-l5-input`, `ff-l3` (and `ff-l5-smoke` for
  anything on the page). `BROWSER=firefox` runs any harness script in it (`FIREFOX=/path`; default the newest in `~/pw166/browsers`).
- New CSS with `if()` goes through `ffox.lower` by itself where every branch is a number; a keyword branch becomes a style query, which asks
  the *parent*, so the property tested must be the parent's (the build fails otherwise).
- Keep every declaration's value below 2^23 and don't count on a double: calc() is 32-bit floats there.
- Don't read an anchor's *size* where the reader's own style doesn't change with it, and count frames, not passes.

## Done means

- `make test` passes; `make l3` and `make fuzz` for any compiler change; `make l5-smoke` for any change that reaches
  the page; `make l5-net` for any change to `NET`, the modem (`gen_css.py`'s net class and slot) or `net/`, and `make l5-nodecss`
  for one that reaches node.css (the modem, the words, `net/nodecss/`).
- `dist/` is rebuilt if the page changed. CI rebuilds it and warns when it differs; `requirements.txt` pins fontTools
  and uharfbuzz exactly because the readback font's bytes depend on their versions (fontTools packs GSUB with HarfBuzz's
  repacker, which `mkfont2.py` requires; upgrade a pin and `dist/` together, after `make l5-smoke` and `make l5-input`).
- Measured effects are in `docs/BENCHMARKS.md`; new Chrome behaviour is in `docs/ENGINE_NOTES.md`.
- Paste the tests' summary lines as evidence; don't just say they pass.

## Pitfalls (details in docs/ENGINE_NOTES.md; read it before touching CSS)

- `@container style()` never matches a calc()-computed integer ≥ 256. Keep dispatch values small.
- A registered `<integer>` crossing `var()` keeps 6 significant digits. Keep machine words signed (|v| < 2^19).
- Every transition restart or animation rebuild walks every registered property (~0.06 µs each). Reuse pooled temp
  names.
- `animation-play-state` driven by an animated value is ignored, and animations created paused don't take their
  timeline's value. Gate with `display` instead.
- Inherited properties that change every frame restyle the whole subtree. Make driver state `inherits: false`.
- Pages must be XHTML: the chains are ~2,000 elements deep and HTML stops nesting at 512.
- With colliding anchor names `anchor-size()` reads the last in tree order; compiler overlays override RAM this way.
  Never put an overlay on a cell the program writes.
- `cc_ref.py` and `cc_dsl.py` change together. In the DSL a local named `le` or `lt` shadows the comparison helpers
  in `token()`. A new fallthrough between modes must go in `token()`'s `FALL` map, or the block silently vanishes
  from specialised variants. A guarded block (`for _ in self.when(c):`) isn't run where its guard is the constant 0:
  a name bound inside isn't defined after it, so bind a default before it and read the name only where the block ran
  (`tools/skipcheck.py` checks every variant against a build that runs every block). A DSL `emit()` is a code record that each of the 12 output slots multiplexes: in a loop
  (`popops` runs 8 times) emit one word per iteration, not one per case.
- The editor scan reads three columns of every row a layout pass, in a font of its own (a pump of remembered-size elements
  clocks it, ARCHITECTURE §4). A pumped pass costs every box it restyles, and a restyled box restyles its children, so keep
  scan state that changes every pass non-inherited and pick cells by arithmetic, not container-query rules
  (ENGINE_NOTES 112). A sweep must end in the frame it began in (PUMPD). A latch cell holds three characters as `.c`'s width
  (base 97, 9/8 px a unit, 1/4 in Firefox's, + 1px); harnesses read them with `tools/page.js` `latchRows`. The packing is written in three
  places: `mkfont2.py`, `ccpage5.py` (`PK`, `PB`, `PU`, `SCANPX`, `CX`) and `tools/page.js`. The size it reads at must be one that no zoom makes Chrome cut (ENGINE_NOTES 125).
  Nothing that clocks or reads may have `content-visibility: auto` (126). `node readback/readtrace.js <page>` gives the
  read's cost in CPU time (compare builds in turn: load moves it 2×). The editor's page reads ahead: with Run off, a blurred editor that has been focused
  is read at once, so a real click on Run (`page.click`) reads at its mousedown and a script's `element.click()` from a
  focused editor at Run; a check that only one path is right isn't enough (`PRESS=100 node readback/scantime.js`). Time from
  Run only after ~6 s: Chrome's Translate text capture runs at the first layout after load (ENGINE_NOTES 113).
- Error 99 on the page means no parser variant accepts that token. L3 accepts any nonzero error for `suite_err`.
- `tests/suite` programs must fit the editor (24 × 64); the page truncates long lines, so `suite_ref.py` fails one
  that doesn't.
- A test that collects garbage declares its collections (`// collections: galloc gcnew`, checked by L1) and fills
  the heap with empty objects where the filler doesn't matter: filling costs a pass per line written, and the GC
  tests are the slowest pages (ARCHITECTURE §5). Size loops just past the collections they need, not to a round
  number far beyond.
- A fuzz failure is in `build/fuzz/`; `python3 tests/fuzz/show.py build/fuzz/<name>` replays it. Check it is inside
  the language (README Limits) before fixing the compiler: the shrinker drops lines, which can remove a declaration
  the generator relied on. A real one becomes a `tests/suite` regression test.
- The page links its CSS: `<page>/<sheet>.css` beside `<page>.xhtml`, one sheet per run of sections (`gen_css.py`
  `SHEETS`; ARCHITECTURE §6). A copied page still loads the original's sheets, so build each A/B page under its own
  name (`gen_css.py … a.xhtml` writes `a/`) and don't copy one. A new parser mode needs a family in
  `ccpage5.FAMILIES` (its sheet).
- Label the CSS you add (`lbl.section` / `lbl.group` in gen_css.py, ccpage5.py, ui_rb.py;
  `../shared/README.md#labels-in-generated-css`). `python3 ../shared/py/csslabel.py build/js_in_css.xhtml` prints the
  page's outline.
- Removed code (the first VMs, the stack machine, the font CPU, the register-machine proof of concept, the REPL) is in git
  history: `docs/HISTORY.md`'s first paragraph has the commits.
- The console's trees decode in radix 4 only if each bank's leaves are a small number times a power of 4 (now 36 = 9 × 4).
  A console of 1,312 words made a radix-82 level that every console write restyles: +17.6% on FizzBuzz (BENCHMARKS §20).
- The network (`NET`, ARCHITECTURE §3.8): the gateway's words exist four times, `net/server.js` (the page),
  `net/device.py` (cc_ref, csssim, the fuzzer), `net/shim.js` (Node) and `lib_src.js`; change them together.
  The modem's answer is a fragment scroll, which crosses same-origin documents only: keep the modem on the page's
  origin. The repo-root `http.server` has no gateway: there `fetch` waits ~20 s and returns -1. A network program's
  time is its round trips, not its steps: `suite_ui.py` lists every `net_*` program for `make l5-net`. The modems'
  boxes stay outside `#clk` (a hidden box restores its scroll offset: stale answers, ENGINE_NOTES 59), and the read
  path's runtime cells sit in cache sets the stack and code don't use (`layout.json` pads `rt_cells`). Time network
  programs with no `requestAnimationFrame` loop in the page: one runs them ~1.5× faster than a user sees
  (ENGINE_NOTES 64; `pagenet.js` counts frames only with `FRAMES=1`). The gateway holds each modem's next load until
  it has an answer, at most 4 per browser (Chrome opens 6 connections per host).
- node.css (`net/nodecss/README.md`): the protocol's words exist a fifth time there, as CSS (`build.py`'s server). Its
  log is one key space: one page at a time, `SHARDS=1`. A log field must not share a name with a property the
  server's CSS derives (the derived one wins: the reader's `rc<j>` were `c<j>`, which `c0`, `c1` overrode). A document
  there computes style before its linked sheets load, so its sheets `@import` the log (ENGINE_NOTES 94). Chrome binds
  the DevTools port to 127.0.0.1; anyone who reaches it controls the browser. Forwarding uses `build/nodecss/ext/`
  (rules, reader CSS and fonts, no script), built for one port (`PORT=`, default 9471: the reader writes to it from
  other origins). A value past 2 MB is dropped silently (ENGINE_NOTES 105): keep each generated `if()` below that
  (`UMAX=`, the window, the tags all grow them). `tests/{forward,json,utf8,long}.js` need the internet; `long.js` alone
  takes ~5 min (a URL byte ~0.7 s), so the page gets `RUNMS=900000`. `test.sh` runs on a copy
  (`build/nodecss-test`, its own port), so a hand test on `build/nodecss` keeps its files and log. A Chrome already on
  the port keeps answering with its old flags and extension, which looks current because it reads the directory
  afresh; `run.sh` refuses a busy port. Before handing a server over, check `pgrep -af remote-debugging-port=<port>`.
  Program lines are capped at 64 columns: a longer one is a syntax error. `make l5-nodecss-stop` (a fetch stopped
  partway, then another, ~6 min) is opt-in: don't run it unless you change how the ticker keeps a word's state (the
  slots in `build.py`); no other target runs it.
