# Dead ends and open leads

What was tried and didn't work, so nobody retries it, and what is still worth trying. The design's story is in git
history. Removed code: the first VMs and generators (`gen_vm.py`, `ccpage.py`, `cpu.py`, …) are at `git checkout
91d73bc -- js-minus-js/archive`; the stack machine (its `cc_ref` / `cc_dsl`, `jsc.js`, `libbuild.js`, the hand-written
ROM routines) at `212175a`; the font CPU (`gen_fvm4.py`, `cpu4.py`, `cpugen.py`, `otl.py`, `fvm_build.py`,
`uarch4.py`, `hbtest.py`, `traps.py`, L4) at `181cbb7`; the REPL (`machine/replui.py`, `tests/repl*`, the compiler's
`repl` / `rdone` mode, `dist/repl.xhtml`; ARCHITECTURE §3.10 there says how it worked) at `00a0be1`; the
register-machine proof of concept (`exp/regvm/`), the CSS CPU's toy and the `RAMDEC` RAM at `af650e3`.

## Dead ends

Numbers are stable (docs cite them); gaps are rows about removed machines.

| # | Tried | What happened | Replaced by |
|---|---|---|---|
| 2 | One `@container` rule per RAM cell per write channel | 70 ms style + layout per pass | decode tree, ~20 ms |
| 8 | Unsigned 20-bit words in registered properties | 1048575 → 1048580 through `var()` | signed words |
| 9 | jsc compiling at run time on the CPU | ~365 s compiling vs ~14 s running | compiler in CSS |
| 10 | Whole compiler step per character | 8.5 s recalc | lexer/parser split |
| 11 | One generic parser per token level | 3.1 s recalc | container-query variants |
| 12 | Specialising on every punctuation value (46 MB CSS) | slower (1,813 vs 914 ms) | class-bucketed lexers |
| 13 | Variant ids ≥ 256 in style queries | never match | small fields |
| 14 | Symbol and function tables as parser state | every level copies them | delayed writes via ports |
| 15 | Animating each character level | ~3 ms per level | one source per line |
| 16 | 13k registered temps | animations very slow | pooled names (~2.6k) |
| 17 | HTML documents | nesting stops at 512 | XHTML |
| 18 | Pausing or freezing the chain's animations after the read | play-state from the base style; paused-created animations miss the timeline | sources keep running; `display: if()` |
| 19 | Time-driven editor scan | skipped columns | frame-locked scan |
| 20 | Scan range from the editor's width | flickers | fixed 64 columns |
| 21 | Inherited per-frame driver state | restyles every cell | non-inherited state |
| 22 | Two end-of-input levels | redundant | one NUL slot |
| 23 | Line sources paused after the read | unreliable capture | sources keep running |
| 24 | Strings as bare pointers | printed as numbers (4352) | tagged pointers |
| 25 | Tag offset 2^19 | untag overflowed 20 bits | 2^18 |
| 29 | A fresh wrapper per `else if` | 8 branches overflowed the control stack | reuse the `else`'s wrapper and label |
| 30 | Label ports per possible deflab site | 26–35 ports per level | collected labels, pruned blocks (22) |
| 32 | Readers with value, scroller, spacer and pad per size container | ~1,300 restyles inside layout per pass | one scroller, positioned subjects |
| 33 | 3 or 4 issues per frame | wrong output | 2 issues |
| 35 | Read-decoded anchors (read block down the trees) | whole trees restyled: 90 ms per recalc at 16K (2026-10-24: likely an unmasked address; masked, with explicit `inherit`, only the paths restyle: `exp/ram`, ENGINE_NOTES 87) | sparse RAM groups |
| 36 | 13-bit addresses, ROM 0 … 4095 for a 93-word lib | RAM capped at 4K words | 15-bit, 1K ROM |
| 40 | Every identifier writing its bytes to the string area | FizzBuzz compiled ~7% slower | only after `.`, `{` or `,` |
| 41 | A trap's frame written by one instruction | the CPU writes one word (one cache set) per execution | the frame word by word, `--pst` counting |
| 42 | PRINT writing a trap frame for an array or object | a memory write in the out class would cost every PRINT | `pstub` (TENTER), `ptrap` decodes the PRINT |
| 43 | SETX / SETP frames at a fixed fp + 48 | a function's live temps could reach it | TRAPOFF 60; `TBMAX` bounds the live frame |
| 44 | Call arguments as operand descriptors | `[1, [2, [3, [4, [5]]]]]` overflowed the 10 descriptors | arguments leave the stack in their temps (`tb`) |
| 45 | `tb` only as the current base | a snapshot under a call copied a global over a collapsed argument (fuzz) | each descriptor keeps the `tb` it was pushed at |
| 46 | The 511-word code area, 6 instructions per token | 22% / 7% of generated programs rejected (main: 14% / 0%) | 1,023 words, `EMAX` 7, `PIECES` 4 |
| 47 | Inlining every single-use DSL temp | a ternary's else operand appears twice in css2's text: nested ones doubled, 344 KB declarations, out of memory | uses weighted by occurrences in the text |
| 48 | The operand stack's top in its own DSL variable | no smaller: pushes still write a slot, pops then read one | slots only |
| 49 | One-hot index flags shared between the slot selects | −1.5% CSS text, +7% declarations | inline selects |
| 50 | `pow2` by a loop in the collector's bitmap | 22% of the suite's steps (`mapbuild` 14% more) | a 16-word table of powers of two |
| 51 | One output instruction per pass, 8 columns | every line starts in bank 0: one short line per pass | a mask of the banks written, 9 columns |
| 52 | The runtime's `join` and `repeat` calling `cat` | the ROM copy loop and allocation per piece (stars: 5,205 steps) | `__dadd`, the cat class (1,082) |
| 53 | The picker's per-line checks as `:has()` on `#app`, per editor | 264 searches of ~10,000 elements: compile +1.7 s | `:has(> .frame > …)` on the editors' section |
| 54 | The collector's bitmap built at each collection by walking from-space by its headers | a miss per block: 21–31% of the GC programs' passes; a grown array's raw block has no header, and a negative first element looped the walk (`gc_rawblock.js` never halted) | the map kept as blocks are made (ALLOC, NEW, the cat class, the copies) |
| 55 | User code fetched through the data cache | 23% of the suite's passes ended on code misses: a loop's code (two words an instruction) evicted by its data | a 16-line code cache of its own (8 lines thrash: `obj_gc` 9,350 passes against 4,015) |
| 56 | HP and GCLIM as registers instead of memory cells (model) | 2–4% fewer passes in the GC programs, for an access path the ROM's collector would need | not done |
| 57 | A line written whole into a clean victim without a fill (model) | ~0%: allocation writes rarely cover a line, and their victims are dirty | not done |
| 58 | SETX's full chunk trapping from the obj class, as SETP's does | its trap's steps (pst 1 … 3) would route it back to the arr class | the chunk handed back (pst 512), the arr class's trap from its first step |
| 59 | A 32-line code cache | caesar 24% and bank 13% faster, the other 23 timed programs 0–12% slower: every register costs every pass (~20 µs; 80 dummy registers alone +2.3% on FizzBuzz) | 16 lines (`ICACHE=32,1` builds 32) |
| 60 | Code kept in the data cache by its replacement (evict the data way when the victim is code; model) | data starved: caesar 454 passes against 314, `obj_gc` 8,111 against 6,397 | a separate code cache |
| 61 | The code cache's register subjects outside the chain (in `.fl`, where they change) | no faster (1,046 against 1,040 ms on FizzBuzz): the cost isn't the subjects' depth | not done |
| 62 | `<object>`s as the request primitive, toggled by `display` | each fetches once; showing it again reuses its frame (ENGINE_NOTES 53) | a self-reloading modem iframe |
| 63 | An SVG `<object>`'s natural size as the return channel | set by the `width` / `height` attributes, not CSS; SVG is XML (no quirks) | responsive iframes, then fragment scroll |
| 64 | Responsive iframes as the return channel | a flag in 153; the height never shrinks (mod-4096 answers, 12 bits); every load relays the page out | fragment scroll (ENGINE_NOTES 56) |
| 66 | Acting on a request seen in two consecutive loads | one more load per word | one clean load (each digit once) |
| 67 | 4 modems' answers unpacked by the lib | ~250 steps per READ; its cells evicted the stack and code (sets 9, 10) | NET writes the bytes; cells in sets 11–14 |
| 68 | The modems' boxes inside `#clk`, shown by a transition latch | Edit hid them, Run restored stale answers; the latch didn't hold | outside `#clk`, the register `rlive` |
| 69 | Modems that reload all the time (0 s refresh), the request read at the next load | each word waited for a load to finish and another to start; the reloads cost the page a third of its frames | loads the gateway holds until there is an answer; the request read live (ENGINE_NOTES 62) |
| 70 | The answer as a quirks-mode stylesheet (`rx`, `application/json`) per load | one more request per load; the gateway writes the documents anyway | the answer in the document (`#t`'s position) |
| 71 | 4 modems, one answer each | each document costs the page two forced style passes (ENGINE_NOTES 63): 8 per word | 2 modems, two answers each (x and y) |
| 72 | A render-blocking stylesheet arriving after the parse, to skip `FinishedParsing`'s forced update | still forced, at 0 and 15 ms | — |
| 73 | `const` assignment as a run-time TypeError through a getter-like slot | +91 temps in the hottest variants | compile error 64, as before |
| 74 | An arrow's expression body closed by S_OPER's own closer variants | the close's code in every `)` `;` `,` level of every program | modes of their own (S_OPERC / S_NAMEEC) whose other variants share S_OPER's rules (ccpage5 merges identical CSS across modes) |
| 75 | The global object as a static chunk outside the heap | `isobj` is a heap-range test: GETP / SETP saw no object | a heap object made on first use, kept in global 1 |
| 76 | The lexer's `this` / `new` test on one combined hash (h1 × 65519 + h2) | exact in Python (L2 passed), but a registered integer keeps 6 significant digits (ENGINE_NOTES 2): the page took `this` for a name | each half compared |
| 77 | GETP's string trap with its arguments in its frame at A | the frame (and the routine's locals) overwrite the slot above A, a method call's `this` | no arguments (the key decoded from the instruction) and one unused parameter (the locals start a slot higher) |
| 78 | Inner functions' calls through the library's `callv` every time | closure_gc +5% passes, func_expr +15% after `this` added cases to `callv` | open lead: a CALLV fast path for them |
| 79 | A 40 × 32 console for every program | FizzBuzz +24% on the page: the console box lays out every reader on each write | 9 × 16 for a program |
| 80 | The console's RAM as 1,312 words (the removed REPL's) | its trees decoded in radix 82 × 4: every console write restyled 82 group nodes per bank, FizzBuzz's CPU-only page +17.6% | 1,536 words, radix 6 × 4 × 4 × 4; now 144, radix 9 × 4 |
| 82 | A newline token's line as a property of each line's compile levels (`--lnum`, inline or on the line source) | the levels of different lines no longer shared Chrome's matched properties cache: FizzBuzz compiled 29% slower | no line on a token (only the removed REPL needed it) |
| 86 | Chain levels without parity copies, through `inherit()` (`--x: f(inherit(--x))`) | not in Chromium 153 (ENGINE_NOTES 82) | the copies |
| 87 | The line sources' codes not inherited, copied into inherited `--mc<j>` by one child each | no faster (pass 1 280 against 257 ms): the levels' cost wasn't the animated inherited values | per-line sources |
| 88 | One source at the chain's top for every line's codes (`--lc<k>_<j>`, 1,536 animations), kept alive across runs | the lexer's pass 255 → 215 ms, but every paint lifecycle 170–280 ms (ENGINE_NOTES 83) | a source per line |
| 89 | `timeline-scope: all` on the chain's root, to shorten each animation's named-timeline walk (timing only) | no change (115 against 112 ms) | — |
| 90 | Two columns a frame: one sentinel W = (a − 31) + 96 (b − 31) px (`mkfont2.py` pair mode, in `4783a53`) | half the frames, but 2.4 passes a frame against 1.5 and dearer layouts: Run → compiled 0.874× of main against 0.798× for one column (ENGINE_NOTES 84) | until 2026-12-22, when three characters in one width worked: in passes that never paint, with a font of their own (BENCHMARKS §31) |
| 91 | A reset frame for the latch cells (every cell to 0 or −1 at the sweep's start) | to the hold's target: no effect (ENGINE_NOTES 85); to 0: a 210 ms layout (86); as a container query on the cells: every cell restyled every frame, +30% | the chain reads columns past the scan's end as spaces (`--rbe`) |
| 92 | Read paths down the RAM trees, the miss address through layout, unnamed leaves (`RAMDEC`) | the size container around the RAM is resolved in layout, and the tree under it restyled there each pass: 0.95–1.29 on CPU-only pages (arr_gc layout 9.8 → 16.7 ms) | the named leaves and the read ports' mux |
| 93 | Two or three fill stages (`STAGE=11,22`, `8,16,24`) | fewer passes, but each stage costs every pass: the GC programs 0.85–0.95 against one stage's 0.80–0.82, the compile 1.05× | one stage at level 16 |
| 94 | `#cpu`'s 392 read-backs over 6 nested readers (`RDRS=auto`, 2026-12-16) | paint phase −0.8 ms a frame, wall time unchanged (round 2: 0.986 vs 0.971 without, FizzBuzz; `primes` 0.868 vs 0.879): few registers move a pass, and each level restyles | kept behind the flag (BENCHMARKS §28) |
| 95 | Edit zeroing every RAM cell, the globals too | hoisting and the function cache need `undefined`: `new F` / `var g = f` on a declared function saw a number, on the editor page only (C2 builds pages from images) | Edit sets the global cells to `undefined` (cc_ref `GINIT`) |
| 96 | A data fill with no check that its block is absent (the prefetch had one) | a pending miss seen again after its fill (a register landing a frame late under load) filled the other way too: two ways holding one block stalled C2 pages, always at one LDI | the fill skips a block already in its set |
| 97 | A latched read kept when only its own address read hit | GETX's element read at a garbage address that hit was latched while the array's header missed (`ops[i]` read another array) | a read is good only if every read its address came from was, transitively (`deps`; `tests/suite/latch_chain.js`) |
| 98 | The program's lines as contenteditable `<style>`s, their text in a custom property, 64 copies read in one layout (`exp/stylesrc`) | a CSS string can't hold JavaScript's quotes and backslashes, and the caret reaches the hidden start: concessions the user rejected | the editor's own text, three columns a pass |
| 99 | A sweep that stops at the last column (E, and H for a second sentinel a row; `jmj-pump`, 2026-12-16) | six registers and two extra sentinels' worth of bookkeeping, and stale cells to mask in every character level | 22 passes for any text |
| 100 | Six columns a pass: three characters in the sentinel's width, three in the row's text's (`5835b5d`, 2026-12-22) | a character from a fallback font (CJK, an emoji) adds its own width to the text's, so `x = 25; // 漢` read as other code before the comment and didn't compile | the sentinel alone, three columns a pass: twice the reading passes, still one frame (BENCHMARKS §31) |
| 106 | `#cpu`'s declarations on a plain child, off the element its 392 animations are on (css-fps's second cascade: an animated element's declarations are applied twice; 2026-12-23) | measured first: the second cascade is 5.4% of a CPU-only run, 6.0% of FizzBuzz's on the page (13.4% of a compile, two thirds of it ENGINE_NOTES 124); a child would restyle as often as `#cpu` does | not split; the lookups and the queries were the cost (BENCHMARKS §33) |
| 107 | 48 or 64 levels a pass, with two fill stages, once a stopped level cost nothing (`K=48 STAGE=16,32`, `K=64 STAGE=21,42`; 2026-12-23) | 15% and 24% fewer passes on `animals` (the model: 27% and 38% over the samples), each longer: the same CPU time, 1.054 (1.046–1.110) and 0.984 (0.961–1.047), 5 rounds; a second stage is 32 more registers | 32 and one stage |
| 108 | Hidden editors as empty `content-visibility: hidden` boxes (branch `samples-free`, 2026-10-24: a `display: none` editor was restyled 68 times a compile) | gone by itself with the scan that reads in one frame (§31): each hidden editor is resolved once a run, at Run, all of `.frame` 221 times (`node tools/edstyle.js page`) | the branch isn't needed; the tool is kept |
| 109 | A CPU-only page whose machine runs from its load (every C2 page in Chrome until 2026-12-23) | Chrome draws frames while it parses. In one with the registers in the document and the read ports, its last elements, not yet, the first fill read 0s, and the program went wrong: `compare` stopped after 345 steps with `6`, `big` after 1,106 (2 of 155 pages, load ~100; 60 loads at 60–80 drew no such frame). The ports held back for one frame give `compare`'s failure to the step; held back at any port, for one frame or for seconds, all 49 runs were wrong. Most likely the "intermittent early HALT" that was open here since October (`tree`, 110 of 2,273 steps; `obj_keys`, once in ~370 runs) | the machine is there once the document's last element is (`#parsed`, as on Firefox's pages from the start): 16 of 16 right with the same cuts. The editor's page runs on a press of Run, which shows with the last 3% of its markup |
| 110 | The console's text for a screen reader (Chrome; it was a counter's text per cell until the letters became pictures, 2026-12-23) | reading the leaves (a size container and a counter per cell) in every pass was 13% of FizzBuzz's style time, so it should only happen at HALT; the console's box is outside `#cpu` and doesn't know of it | the pictures have a label. A lead: `jmj-responsive` brings `--halt` out to `#clkw`; readers shown by it, put in order by `aria-owns` (the cells are in four trees, not in reading order) |

## Open leads (untried)

- **Two strings' equality in the machine.** `==`, `===` and `switch` on two strings always trap (`jcmp` or `deq`, then
  `leqr` / `deqr`: ~37 steps; `primes` +30% passes). Same address is equal and different lengths unequal: a stage after
  the dyn class that reads both length words (as the cat class does) would decide most of them.
- **Compile time.** `popops` chooses a dynamic operator in each of its ten iterations (`dop`, `bty`, `picmp`: ~80 temps
  an operator token), and `(` after an operand carries value and method calls in every variant: choosing the operator
  once at push time, or variants for the common binary operators (a smaller `popcap`), would cut the temps; new variants
  cost more than their temps (BENCHMARKS §14), so measure both. The operand-descriptor slots (selects and conditional
  updates over 10 slots) and the 7 instruction slots' muxes are most of a token level's text. The table writes' 160
  container rules are ~16% of a token level, the overlay and label-port children ~8% (BENCHMARKS §21).
- **The scan** is ~60–130 ms of main-thread time (BENCHMARKS §31): 22 reading passes and one that gives every
  cell its box back. Half the passes: the row's text's width carries three more columns (row 100), if what fallback fonts
  add to it is read once at SCAN 0 and taken off. The compile chain's first pass is what's left of Run → compiled; it could start at the
  mousedown too, once the text is read, or while the editor is idle.
- **What a register costs**: ~20 µs a pass each, changing or not (BENCHMARKS §15), about four times a subject's style
  cost alone. A cheaper register would pay for a 32-line code cache (caesar 24% faster) on everything else. Which
  instruction classes' declarations every pass pays for is unmeasured.
- **A cheaper fill stage** (`exp/ram/README.md`): the one stage costs every pass, since the register subjects restyle
  again in its two containers. One container holding all four words, or the registers kept outside the stage, would
  make two stages pay (the model: 0.71 of the passes against one stage's 0.78).
- **Allocation loops** (`obj_gc.js`): fresh heap lines evict the loop's code and data; writes to fresh heap lines that
  bypass the cache (no fill on allocate) would save those fills.
- **Smaller frames.** A user function's frame is `[ret][this][params][env][locals][temps]`. The env slot could exist
  only in a function that makes a closure, as the last local: in the model `deep_recursion` 963 → 760 passes, `fib`
  −4%; it needs a parser state bit. The `this` slot can't go without every caller knowing the callee.
- **Making a function value** costs ~87 steps (`mkfn`) and a closure ~230 (`newenv`, `mkfn`, two `mark`s): an ALLOC
  kind for function and env blocks (header and map bit written by the machine) would make most of it one instruction.
- **Per-iteration `let`.** `for (let i ...)` has one `i` (README Limits): a binding per iteration needs a block's own
  env chained to the frame's, and the one-pass compiler doesn't know at the loop's head whether the body captures `i`.
- **Labels**: 64 per program (6-bit fields; each level's label muxes grow with the count), 3–4 per function; the
  generator's programs hit error 20 a third of the time.
- **Names from variables**: Node prints `var f = function () {}` as `[Function: f]`; the machine names functions only
  from declarations and object keys.
- **Callbacks from the library** (`map`, `forEach`, `sort` with a function): the library can't call user code except by
  returning into it; the timers' loop (user code asking the library for the next callback) would do for these.
- **node.css**: reading window w + 1 while the page reads w would hide the reader's ~3.3 s per 32 bytes; two copies of
  each modem at opposite phases would roughly halve a word's ~1.4 s wait. More in `net/nodecss/README.md`.
- **Network, cheaper words**: a word still costs the CPU's frames (~60 steps per byte in `read()`), a frame of register
  lag on the request (`rreq`), and two forced style passes per modem document (ENGINE_NOTES 63). A document kept
  loading re-scrolls to its fragment on every layout, so it could take its answers as CSS images whose natural size
  moves `#t` (needs a fresh URL per word, ENGINE_NOTES 61). POST and headers; a gateway on the deployed site.
- **Language**: a wider console; `in` / `delete`, `instanceof`, classes, template literals, `try` / `catch`, default
  and rest parameters, destructuring; specific error codes on the page.
