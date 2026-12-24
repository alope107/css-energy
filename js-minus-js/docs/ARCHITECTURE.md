# Architecture

`make page` builds one XHTML file and its stylesheets, and no script runs. The user types JavaScript (or picks a sample) and presses Run;
CSS reads the text back, CSS compiles it to register code, and CSS executes it: a chain of instructions per layout
pass. Output goes to a 9 × 16 console. (Until 2026-10-21 the machine was a stack machine, last at commit `212175a`;
until 2026-10-19 the CPU was a GSUB font run while Chrome shaped text, last at `181cbb7`; ENGINE_NOTES 25–33 are what it
relied on.)

```
 editors (contenteditable; #ed and the samples, one shown)              readback/ui_rb.py
   │  font axis SCAN copies one column's character into a sentinel glyph's width;
   │  a pass-clocked sweep, three columns a pass; one latch cell per line × 3 columns holds the codes
   ▼
 character chain: 24 × 65 + 1 nested levels, one per source character    compiler/ccpage5.py
   │  lexer step (cc_dsl.LexProg) per level; finished tokens → token registers (view timelines)
   ▼
 token chain: up to 400 nested levels, one per token                      compiler/ccpage5.py
   │  parser step (cc_dsl.Prog) per level, one specialised variant per (mode, token)
   │  emits instructions as overlays named after their RAM cells (--c<index>)
   ▼
 CSS CPU: registers in view timelines; each layout pass runs up to 32    machine/gen_css.py, csssim.py (model)
   instructions as nested elements (fetch > execute > commit) out of a   machine/memtree.py (RAM)
   2-way cache in custom properties; a data miss in levels 0–15 is
   filled at level 16 in the same pass; any other stops the chain and
   read ports at its end fetch the block for the next pass
   ▼
 console: 9 × 16 RAM cells shown with a counter-style font
```

Run and Edit are one checkbox (`#run`, first in `body`), read through sibling selectors (`#run:checked ~ …`). Edit
clears the CPU's registers and zeroes RAM, but for the globals, which it sets to `undefined` (cc_ref `GINIT`, as the
CPU-only images start them: hoisting and the function cache's sentinel). The picker's radio buttons (`#pk<i>`) sit in
`.frame`, each right before its editor.

---

## 1. Memory map and ISA

Addresses are 15-bit words; a word is a 20-bit two's-complement integer. The map is `compiler/layout.json`, read by
`cc_ref.LAYOUT`, `uarch.py`, `rtlib.py` and the page generator.

| Range | Contents | Written by |
|---|---|---|
| 0 … 12287 | ROM: the runtime library (`lib_src.js` compiled by `cc_ref` in rom mode, 11,180 words), then `pstub` (2) | the page's static ROM table |
| 12288 | `data_base`: `STRTAG` = 262144, the untag constant (and the object key bias) | compiler `.fin` (an overlay) |
| 12289 | the global object (`GCELL`: `this` outside a method, `window`; made the first time, NUMLIT word1 −1) | the program |
| 12290 … 12294 | implicit globals (`IMPC`, 5: names read, assigned or under `typeof` before any declaration) | the program |
| 12295 … 12310 | `FCACHE`: the 16 functions' values, made the first time a name is read as a value | the program |
| 12311 … 12313 | the timers' queue (`TCELL`), `Math.random`'s state (`RCELL`), `String.prototype` (`SPCELL`) | the library |
| 12314 … 12543 | globals (230 words; a double literal's cache takes one) | the program |
| 12544 | `STR0`: the empty marker; then `FTAB` (16 words: each function's body pair + 8192 × (its parameters + 16 if it is an inner function)) | compiler overlays |
| 12561 … 13311 | strings and property names, `[length][bytes…][0]` each (768 words with `FTAB`) | compiler overlays (the length: the parser) |
| 13312 … 14334 | code (`code_base`, 1,023 words: 511 instructions) | compiler overlays |
| 14335 | count of global words (the collector's roots) | compiler `.fin` |
| 14336 … | `bstr`: the built-in strings (the specials' names, `typeof`'s), 12 words apart | compiler `.fin` |
| 14591 | `strend`: the string area's end | compiler `.fin` |
| 14592 … | `rt_base`: HP, GCLIM, …, G_FLO, G_FREE (`layout.json` `rt_cells`); NET's cells (NETSEQ, RLEFT, RBUF0 … RBUF7, padded into cache sets the stack and code don't use); the collector's map of block starts at 14640 (`map_base`) and its powers of two; the FPU's 14 scratch number lines at 14720 (`fpu_base`) and its digit buffer | instructions, ROM routines |
| 14848 … 20991 | stack (`sp0`, 6,144 words) | program |
| 20992 … 27135 | heap (`heap_lo`): two semi-spaces of 3,072 words | NEW, ALLOC, the cat class, ROM routines, the collector |
| 27136 … 28527 | free (the REPL's console was here; moving the heap up changes which programs' lines collide in the cache, −19% to +35% passes, about even over the suite) | |
| 28528 … 28671 | console: the grid, `cols × rows` = 9 × 16 | output instructions |

Every global word (12289 … 12543) starts `undefined` in the images (`cc_ref.GINIT`; NUMLIT's caches take undefined
for 'not made yet'), and on the page their RAM groups are live from the start (they hold a value before any write), so
a `var` read before its assignment runs is `undefined`. (The ROM was 6,144 words, then 10,240; the library outgrew that
with `Math` and the timers.)

RAM is 16,384 words from 12288; the compile chain names cell `k` = address − 12288 `--c<k>`. Everything the program
reads but never writes (code, strings, `data_base`'s constant) is an overlay, so nothing is copied at start.

**RAM on the page** (`machine/memtree.py`): one leaf per word, a `content-visibility: hidden` element whose
remembered width is word + 2^20, with `anchor-name: --c<k>`. Four bank trees (address mod 4) of radix-4 decode nodes
route the write channels (`wa` / `wd`, one per issue) to the leaf. Reads are `anchor-size(--c<k> width, 2^20px)`
through a per-bank name mux; compiler overlays come later in tree order and win for the read-only areas.

**Sparse groups.** Leaves sit in groups of 256 (`memtree.GROUP`), `display: none` until a write reaches them (the
group latches `--live`: 0 s transition, 1,000,000 s delay). A hidden cell has no anchor, so a read falls back to 0,
which is what unwritten RAM holds. The console (and on CPU-only pages the static areas) is live from the start.

### The instructions

Two words at an even address (both in one cache block, so one fetch): word0 = op × 8192 + A, word1 = (B − 512) × 1024
+ C (LOADK, PRINTK and CALL use word1 whole). A, B and C are operands: 0 … 255 a global (`data_base + o`), 256 … 767
a frame slot (`fp + o − 256`), 768 … 1023 the constant `o − 896` (−128 … 127). Instructions in a function address their
temps past the function's locals; the linker adds the frame label (its count of locals) to those fields. `cc_ref.OPN`
lists them in class order (the CSS CPU's class is a range of opcodes).

| Class | Ops | What they do |
|---|---|---|
| alu | ADD SUB MUL DIV MOD LT GT LE GE EQ NE | A = B op C (20-bit wrap; `/` truncates; x / 0 = x % 0 = 0) |
| mov | MOV NEG LOADK GETFP KIND | A = B, −B, word1, fp; KIND A, B, k: A = kind test k of B (`cc_ref.KINDS`: the kind's code, string, array, object, array or object, a string not the program's own, its decimal length, any reference, a heap string) |
| jump | JMP, JLT … JNE, HALT | to A (if B op C) |
| test | JZ JNZ | to A if B is false / true: 0 and the empty string are false (a string's length word is read) |
| call | CALL RET NOT TENTER | CALL A, off: the return word (off × 8192 + the return address / 2: targets count instruction pairs) at fp + off, fp += off. RET B: B over the return word (the caller's slot for the value), fp −= off (its A: 32 if the function uses this, for `mkfn`; a label may turn it into DBIT k7, RETC). TENTER A: CALL A with off = TRAPOFF and the return address pst + 2 (PRINT's trap) |
| mem | LDI STI | A = mem[B + C]; mem[A + B] = C (raw memory: the runtime library's `peek`, `poke`, `p[i]`) |
| dyn | DADD … DMOD, DLT … DLNE, DBIT, DNEG, NUMLIT | two integers whose result is an integer here (DBIT: `& | ^ << >> >>>` by its A's 1024s); `+` with a string goes on to the cat class; anything else (doubles, specials, strings compared) the library, whose value the instruction moves into A (pst WBACK). NUMLIT A: A's cached value, or (undefined, or word1 ≥ 16) the library's `numlit` makes it: a double literal, a function's value, a closure, the global object |
| arr | GETX SETX | A = B[C], A[B] = C: an array inside its length here; an object whose key is a number or the program's own string goes to the obj class's probe (pst: its first pair); anything else the library (an array grows, a string's character, a key built at run time) |
| obj | GETP SETP NEW | A = B.key, A.key = B (C: the key's string-area offset), probing one pair per execution and following chunk links and the prototype's link; SETP stops at the prototype's link and adds a pair in place, carrying the link on (a full chunk: the library); GETP of a string: the library's `getps` (String.prototype); NEW: a chunk |
| callv | CALLV | A = arguments + 32 if a this is given (63: apply): calls the value in slot fp + off when it is a function whose meta (parameters + 32 if it uses this) is A or A − 32, as CALL; anything else (padding, a closure's environment, this for a plain call, natives, bound functions) the library's `callv`, which enters the function through its own return word |
| out | PRINT PRINTK PUTC | up to 4 console cells per execution (§3.2); PRINT of an array or object jumps to `pstub` |
| alloc | ALLOC | A = a new block of n words (B) of kind k (C: `cc_ref.ALLOCK`: a string of n bytes, its header, length and NUL written, A its value; an array of capacity n, its first line written; n raw words; an object chunk), marked in the collector's map (but raw ones) (§3.5) |
| apush | APUSH | the ROM's `push` routine's first instruction: B.push(C) and return (no array, or a full one: on to the routine) |
| mcpy | MCPY MUPPER MLOWER MFILL NPUT | C words from B to A (A ≤ B if they overlap; mapping letters' case); B into C words at A; B's digits at A: a line per execution |
| mcmp | MCMP MFEQ MFREF MWALK | A = the first i < A where B[i] ≠ C[i] / = C / refers into the from-space at C, else A: a line per execution; MWALK: the offset from B of the first `[len][bytes][0]` string of length A, or of the first at or past C, a string per execution |
| net | NET | A = the network gateway's answer to the word B, every part's bytes in RBUF0 … (§3.8) |
| fpu | FLD FADD … FTAN, FNORM FINT FCMP FEXPO FLOG10 FDIGIT | the runtime library's FPU: the number line at A := op of the numbers B and C (an integer, a special, a double's value, or a scratch line), one `calc()` in IEEE doubles; the value ops (FNORM: a line as a value or 'box it', FCMP, …) write A |
| fdig | FCOK FCDIG | number printing: a candidate digit count tested in one instruction; the digits written as 5-digit limbs |
| fbit | FAND … FUSHR | the bitwise operators on two doubles (ToInt32), for DBIT's trap |
| cat | (a DADD with pst ≥ 1024) | a string's `+`, a line per execution (§3.6) |

**Traps.** A trapping instruction calls a ROM routine (`cc_ref.TRAPS`) as CALL would. A destination trap (the dynamic
operators, GETX, NEW) puts the routine's frame at its destination A, always a temp, so the value lands there; SETX and
SETP put it at fp + TRAPOFF (60, above any live temp: `TBMAX` keeps a frame's live words below it). The CSS CPU writes
one word per execution, so a trap is several executions (pc stays, `--pst` counts, only the last counts as a step): the
arguments last first (a destination trap's C may be the word after its frame's), then the return word, fp, pc. Once
started (pst > 0) it finishes whatever its operands then hold. PRINT of an array or an object writes nothing (the out
class has no memory write): it jumps to `pstub` with its own address in pst; `pstub`'s TENTER makes the frame and calls
`ptrap`, which decodes the PRINT's operand from the instruction itself. NEW's and ALLOC's traps (the heap full: `gcnew`,
`galloc`) return to the instruction, which executes again; a string's `+` that finds the heap full calls `gccat` (`cc_ref.CATTRAPS`),
which collects and joins.

**Values** (`cc_ref.isstr` / `isarr` / `isobj` / `isfun` / `kind`). A word's slot of 2^15 says what it is: integers
in −229,376 … 262,143 (slots −7 … 7) are numbers; a string is its first byte's address − `STRTAG` (slot −8), an array
its ptr word's address + `ARRTAG` (2^18, slot 8), an object its chunk's address − `OBJTAG` (491,520, slot −15), a
function its block's second word − `FUNTAG` (slot −14), a boxed double its number line − `DBLTAG` (slot −13), a
closure's environment cell − `ENVTAG` (slot −12); slot 15's last eight words are the specials (`SPV0`: Infinity,
−Infinity, true, false, null, undefined, NaN, −0), and words just below them are keys no probe takes (`PKPROTO`,
`PKPT`, `PKSTAT`…). Inside an object's chunks, a link to a prototype is its chunk's address − 2^19 (slot −16). The
tags are multiples of 2^15, so the 15-bit address registers untag a value for free: `LDI x, #-1` is a string's or an
array's length. The runtime library sees raw words; user code's arithmetic is JavaScript's (the dyn class).

---

## 2. The compiler

It exists twice, and the two must agree exactly (L2).

- **`compiler/cc_ref.py`**, the reference: a character-at-a-time pushdown transducer (fixed-size tables, no recursion,
  no lookahead past the next character). A completed token is parsed at once: shunting-yard for expressions, a
  control stack for statements. Unresolved addresses carry a label id until link time. `run()` simulates the code
  (wrapping to 20 bits). Its rom mode (`Compiler(..., rom=True)`) compiles the runtime library: raw memory, the
  intrinsics `peek` `poke` `__fp` `prn` `halt`, no dynamic operators, larger tables.
- **`compiler/cc_dsl.py`**, the same step as a straight-line integer program: a `Seq` of the repo's shared library
  `../shared/py/cssgraph` (`seq.py`), written in its integer vocabulary (`ints.py`: `add eq ite and_ fdiv …`).
  Predicated code (`for _ in self.when(cond): …`, a block skipped where its guard is the constant 0) over SSA temps.
  The values are cssgraph expressions (`<integer>` semantics, the comparisons as one function each: `a == b` is
  `1 − min(1, abs(a − b))`), so it prints and evaluates them: compiled to CSS each temp is one custom-property
  declaration (`seq.css`, cssgraph's printer, products in text order so that variants built alike merge); evaluated
  in Python it is L2's model of the page (each step compiled to one Python function by `cssgraph.pyfn`; `DSLEVAL=both`
  checks it against cssgraph's evaluator, the model `make cssgraph-check` compares with Chrome). `Prog` parses one
  token per call, `LexProg` lexes one character. `Seq.inline` puts a temp used once into its user's expression (a
  ternary's else operand counts twice: `ite(c, a, b)` is `b + c × (a − b)`), which takes a fifth of the declarations
  off a token level. A `Seq` owns its leaves (cssgraph keeps each result on its first argument).

**Fixed limits** (`cc_ref.py`): operator and control stacks `OD` = `CD` = 8; operand descriptors `ODN` = 10 (with the
collapsed arguments, `TBMAX` = 24); symbols `NS` = 32; functions `NF` = 16; labels `NL` = 64 (6-bit fields);
`EMAX` = 7 instructions per step; `PIECES` = 4 printed pieces; `NI` = 32 interned strings and names; `SDATA` = 256
words of globals, `str_size` = 768 of strings, 1,023 of code; the page: 24 × 64 characters, 400 tokens (`TMAX`).

**Parser structure.** 38 modes (`S_STMT`, `S_OPND`, …; `cc_ref` lists them). Control-stack kinds: bodies (`C_IFB`, `C_LOOPB`, `C_SWITCH`,
…), pending headers and statements (`C_IFC`, `C_SWITCHC`, `C_FORINIT`, `C_ASSIGN`, `C_PSET`, `C_CASE`, …), braceless
bodies (`kind + BRACELESS`, closed by `complete_stmt`). Entries pack as `kind × 4096 + a × 64 + b` and
`e × 4096 + c × 64 + d` (`e` = block-scope mark).

**Register allocation.** No register allocator: the operand stack of the stack machine became a stack of operand
descriptors (`od`, `nd` of them). An entry is `tb × 16384 + type × 4096 + descriptor`: an operand (a variable or a small
constant: no instruction yet), `TMP` (the value is in this entry's temp, `T(i)` = the frame slot past the locals),
`KBIG` (a constant LOADK must load: only on top, its value in `pk`) or `CND` (a pending comparison, B and C in `pk`:
only on top, for a branch to fuse). So `x = a + b * c` is `MUL T1, b, c` then `ADD x, a, T1`:

- An operator pops its operands' descriptors and emits one instruction into the left operand's temp, or, popped last
  in an assignment, straight into the target (`dest`). A comparison popped last before a branch stays pending and
  becomes the branch (`JLT` …); `!` likewise (`JZ` / `JNZ`).
- `popops` pops at most `popcap(minprec)` operators (`8 − minprec + UNARYRUN`): between markers the binary operators'
  precedences increase upwards, unary ones stack only on top (more than `UNARYRUN` = 4 of them: error 22).
- A variable on the stack is read when its instruction executes, so anything that could change it first copies it to
  its temp (`snapshot`): globals before a call (and the top-level function's locals once it has made a closure, which
  the call may run: `callsnap`), the variable before `x++` in an expression, every variable at the start of `&&` /
  `||` / `?:` (a copy made inside one would be made on one path only).
- Call arguments and array elements leave the descriptor stack once in their temps (`arg_end`: `tb`, the temps' base,
  moves past them until the call), so nesting is bounded by `TBMAX`, not `ODN`; an entry records the `tb` it was pushed
  at (its temp is `T(its tb + i)`, which a snapshot under a call needs).
- Static types (2 bits: 0 unknown, 1 boolean, 2 string, 3 number; in `sk_j` and each entry) choose the plain
  instruction or the dynamic one: `+` is dynamic unless both sides are numbers or booleans, a comparison unless either
  is a number or a boolean. Only a `const` keeps its value's type: any other variable can be given another one by code
  that is later in the text (a function, a loop's next turn).

**Features.**

- `&&` / `||`: `a → T(i); JZ/JNZ L, T(i); b → T(i); L:`. `c ? a : b`: `c Jfalse L1; a → T(i); JMP L2; L1: b → T(i);
  L2:`; `?` pushes `M_TERN`, `:` swaps in `M_TELSE` (lowest precedence), which defines `L2` when popped; an else branch's
  ternary reuses the outer `L2`. The value's static type merges both sides'.
- Calls: `CALL f, off` with the frame at the call's slot `T(d)`: the return word there, `this` in `T(d + 1)` (a
  reserved collapsed temp, written only when needed), the arguments in `T(d + 2)` …. A user function's frame is
  `[return word][this][parameters][local 1: an env cell][locals][temps]` (the library's functions have no this slot: a
  built-in method's receiver is its first parameter, the same slot). A call by name passes exactly as many arguments as
  the definition has parameters (error 76); a call of a value (`f(x)`, `o.m(x)`, `(e)(x)`) is CALLV, any number.
- Function values: a function is an 8-word heap block `[hdr][body pair][meta][env][name][prototype][..][..]` the
  library's `mkfn` makes from `FTAB` and the descriptor before the body (`[MOV][its name]`, after a `JMP` past the
  function). A top-level function's value is cached in `FCACHE` (NUMLIT k); a function expression's is made each time
  (NUMLIT 16 + k; an inner function's: its frame size, index and env slot, which `mkclo` uses). meta = parameters + 16
  (an inner function: its env in local 1) + 32 (it uses `this`: its last RET has A 32, or for a declaration a thunk
  after it, which its by-name calls enter: `this` := the global object).
- Nested functions and closures: the parser keeps two levels of context (`curf`; `fn_enter` saves the outer one in
  `sv0` … `sv3`; a body's stacks start above the outer's at `obase` / `dbase`). An inner function reads and writes its
  outer function's variables through the env cell in its local 1 (`LDI t, local1, #0; LDI t, t, #slot`): while the
  outer function runs, the cell's base is its frame; a top-level function that made a closure returns through RETC (its
  RETs carry a label that turns RET into DBIT k7, the library's `retc`), which copies the frame into the cell. Names
  are looked up in the current function first (its block-scoped names, then its parameters and variables), then
  outside.
- A function expression's own name is known in its body only: at the top level its entry in the function table has the
  name until the body closes; in a function it is a hidden local that gets the value, its name blanked after.
- `var x` again in a function is the parameter or variable it already has; it isn't reset.
- Arrows: `=>` is a token. `(x)` leaves `x` pending in `S_NAMEE`, so `x =>` and `(x) =>` are one case; `(a,` switches to
  a parameter list (`S_APAR1`); `()` to `S_AARROW0`. After `=>` a tentative `C_RETURN` waits: `{` drops it (a block
  body), anything else is an expression body (`ca`). In one, S_OPER / S_NAMEE are S_OPERC / S_NAMEEC (a remap at the
  end of each step), whose variants for `)` `,` `;` `}` and a line end close the function (`arrow_close`: RET, the
  function's value) before the token acts in the outer context; their other variants are S_OPER's own rules (below).
- `this`: in a function its frame slot 1 (and its entry's `d` bit: it uses this); in an arrow inside a function the
  outer frame's slot 1 through the env; elsewhere the global object. Method calls (`o.f(`, `o[k](`) copy `o` into the
  this slot and the callee into `o`'s slot, CALLV with A + 32; `f.call(t, ...)`, `f.apply(t, a)` (A 63) keep `f` as
  the callee and `t` collapses into the this slot; `f.bind` is a library method.
- Prototypes: `new F(` is F's value, then `CALL mknew` with its frame at the this slot (a new object whose prototype
  is `F.prototype`), the arguments, CALLV, and the object as the value. `x.__proto__` and `x.prototype` are `x[a
  hidden key]` (GETX / SETX, which trap to the library); `Math.PI`, `Math.min`, `Object.create` as values likewise.
  `Math.` and `Object.` lead to `S_MATHDOT`, whose methods are a table of their own (`MATHM`), not methods of anything
  else; `new Number(` / `String(` / `Object(` are library calls on a dummy receiver (wrappers).
- Timers: `setTimeout` / `setInterval` are library calls (a queue in `TCELL`); a program that sets one ends with
  `L: CALL nexttimer -> T(0); JZ T(0), end; CALLV 0, T(0); JMP L` before HALT (absolute targets: no labels).
- Methods: `x.name(` copies the receiver above its slot as the first argument; the `)` emits `CALL` of the ROM routine
  for that name and argument count (`ALLM`). `parseInt(` `Number(` `String(` pass an unused receiver. A method's name not
  followed by `(` is a property (it was interned then). If the name is already interned above the call, an object may
  have a method of its own by that name: the `(` reads the property (`GETP`) and pushes a method value marked `UMETH`,
  and the `)` branches on it, the object's method by CALLV or the library's by CALL.
- Properties: `o.x` reads `GETP T, o, key`; `o.x = e` and `o.x op= e` are `C_PSET` statements ending in `SETP`; `x[k]`
  is `GETX` / `SETX`; `++` / `--` on either reads, adds and writes.
- Array literals: the elements in consecutive temps, then `CALL mkarrN` (N ≤ 8); past the eighth, `mkarr8` and one
  `SETX arr, #k, e` each (its trap appends). Object literals: `NEW`, then each pair as `SETP` (a number key: `SETX`).
- `switch`: the value in `T(0)` while the tests run; each `case v:` is `[JMP Bk] Tk: JNE Tk+1, T(0), v; Bk:` (`DEQ` +
  `JZ` when either may be a string); `}` is `[JMP end] Tlast: [JMP default] end:`. `S_SWCASE` makes the body start with
  `case`, `default` or `}`.
- `console.log`'s `+` chains: a piece with a string on either side stays on the stack, up to `PIECES` (more: the last
  two join); the argument's end prints each (flag 8: a piece, an array prints as its string). A lower-precedence
  operator joins the pieces first with `DADD`s.
- `.length`: a string's and an array's length are the word before the value's address, `LDI T, x, #-1`.
- Semicolon insertion, block scope, `do … while`, `else if` (one control entry per chain), strings in the string area
  and interning are as in the stack machine (`212175a`).

### The CSS compiler page (`compiler/ccpage5.py`)

**Character chain** (`#cc`): one nested `display: contents` level per character slot, 24 × (64 + newline) + 1 NUL
= 1,561. One source element per line (`.ls`) animates its codes into `--lc0 … --lc63` from the latch cells' view
timelines (`--ch<line>_<m>`, three columns each); every line reuses the names, so a level inherits only its own line. `--ncl`, the next
character's class, picks one of 9 class-specialised `LexProg` variants, or a pass-through (class 9, `CL_PAD`): a space
whose next character is blank, met with the lexer idle (no string, no two-character operator pending, no identifier's NUL
to write), does nothing in `cc_ref.char`, so the parent, which knows its own output state, sends its child the rule that
copies the state over (15 declarations against the space lexer's 63). Most levels are such padding: the rest of every line
up to its 64 columns, and the empty lines (BENCHMARKS §21). A level that completes a token shows `.tr`, a
scroller whose four subjects (code, value, hash1, hash2) are view timelines `--tk<t>c/v/h/g`. String bytes become
in-flow overlays `.ovs` named after their RAM cell.

**Token chain** (`#tcr`, inside the deepest character level):

- One source element per 32 tokens animates their four values.
- Level `t + 1` parses token `t` with the variant chosen by `@container style(--vh: mode) and style(--tcq: token)`.
  A level whose token hasn't come (`--has: 0`: its register isn't laid out yet, in the style pass where the lexer
  writes it) is `display: none`, and so is every level below it: the token chain waits for its tokens instead of running
  each live level's step on zeros (that pass ran ~110 levels' base rules for FizzBuzz, ~40% of it; BENCHMARKS §21).
  `tools/vsz.py` counts 463 variants; they make 227 rules. Every rule costs time on every token level whether it
  applies or not (BENCHMARKS §4c), so variants whose CSS is identical share one rule, also across modes: a rule's
  condition lists every (mode, token codes) it serves. That makes the modes that only rename another (S_OPERC, S_NAMEEC,
  S_ABODY) cost a rule only where their CSS differs. With a known starting mode, `Prog` folds away unreachable blocks
  (`FALL`).
- State alternates between parity copies (`--p-<name>-A/B`); temps share a small pool of names (`qp<i>`).
- Tables (symbols, functions, interned strings) are delayed writes: at most one entry per table per step through a
  port (`o_y*`, `o_f*`), applied by the next level with a container query.
- Instructions: up to 7 per level, two overlays each (`.ov.k<s>`, `.ov.j<s>`: word0 and word1), `anchor-name:
  --c<index>`, width `word + 2^20` plus a label's value (`anchor-size(--l<j> width)`: a jump target, or the frame label
  times its multiplier for a temp in a function). Each code record's word0 is one temp (`ew0`), which the 7 slots mux.
- Labels: in-flow anchors `.lp<k>` (24 ports per level) named `--l<j>`, width = the label's value.
- The last live level shows `.fin`: the globals' count word, `STRTAG` at `data_base`, the `SEED` strings, the string
  area's end at `strend`, `--ccdone` and `--ccinfo` (width `done + 2·err + 1024·words`, for the status line).

---

## 3. The CSS CPU (`machine/gen_css.py`)

Measurements and the style-engine costs behind the design: `exp/csscpu/README.md`.

### 3.1 A pass

- **Registers**: view timelines, a subject at `value + OFF` px; 395 of them (a CPU-only page): pc, fp, the console cursor,
  `--pst`, steps, halt, the pending miss, the data cache (32 tags with dirty bits, 16 victim bits, 128 words), the code
  cache (16 tags, 64 words), the read ports' eight words, the latches, the fill stage's, the RAM and console write channels, the status line's held numbers (§3.2). Two passes
  per frame (prior art, Jane Ori's 2025 automatic CPU Hack and others: `../../PRIOR_ART.md`). Every register whose
  subject sits at the chain's end shares one square 2^21 px scroller, two to a subject
  (`top` one register's offset, `left` another's; `SHREG=0`: a scroller each), its keyframes spanning the shared
  scroller; the read ports' eight (`mv`), `ccok` and `ccpc` keep scrollers of their own inside their size containers.
  The read-back animations are all on `#cpu`, which declares the state derived from them. `RDRS=auto` (or `RDRS=n`)
  spreads them over nested readers `#rd1 > … > #cpu` (~70 each, `cssgraph.readback`, the timelines' scope on `#rd1`):
  Chrome's per-frame animation work on an element is (moving) × (all) of its animations (ENGINE_NOTES 109), but few of
  the CPU's registers move in a pass, and 6 readers measured no faster (BENCHMARKS §28).
- **Fill** (`.fl`): the block the last pass missed goes into its set's victim way, from the port registers, unless it is
  already in the set (a pending miss seen again after its fill under load; two ways holding one block stall the CPU:
  HISTORY 96); a dirty victim's words go out through the RAM write channels. The next block is prefetched into its own set if it is absent
  there and the victim is clean. A miss of the fetch (`--pic`) fills the code cache instead, and prefetches the next line
  there if it is absent and code.
- **Chain**: 32 levels of three nested `display: contents` elements, styled once per pass:
  - `.f` fetches both words: ROM from a static table, user code through the code cache;
    decodes op, A, B, C and the class (`cls_of`: the opcode's range; the cat class for a DADD with pst ≥ 1024, the obj
    class for a GETX / SETX with pst ≥ 1024).
  - `.x` executes: one `@container style(--cls: c)` rule per class (§1), `if()` on `--op` inside it. A class reads only
    what its instructions read (x: B, y: C, z / h: a third word or pair, e: a fourth, k / j: HP and GCLIM, p and l: a
    line, r: the collector map's word, w: the written word's set), since a rule evaluates every declaration in it.
  - `.c` commits: registers on success; on a stall, `--stop` and the missing block; output, bank by bank; a write as
    its whole cache set (16 rules on the set). SETP's new pair writes two words of one block (`--w2`); the primitives
    and the cat class up to a line (`write_line`: words u … u + k − 1).
- **How Chrome's build looks things up** (2026-12-23; `LK` in `gen_css.py`; Firefox's build, which has no `if()` and no
  `@function`, keeps the tables below as query rules). Chrome reads every token of an `if()`, the branches it doesn't take
  too, and a function's body only when it is called (ENGINE_NOTES 121), so a lookup is an `if()` over a few calls:
  - a read of address A: `--tg<n>`, the tag a clean line of its block has, and `--q<n>`, its set; `if()` on the set calls
    `--R<n><set>()`, which compares the set's two tags with it and gives the word, or MISS (600,000: no machine word is
    that large). A line's reads (p, l) and the write's own (w) look up the way instead (`--H<n>`, 2 for a miss). A read whose need is one
    flag (a constant operand, an integer's length) skips the lookup;
  - the ROM: a tree of functions over the pc's digits (`fn_tree`), both words of an instruction in one number, `--vp` = w0 × 2^20 + w1 + 2^19
    (unregistered: its tokens keep every digit); the opcode's class: a two-level tree (`cls_tree`);
  - a write: `.x` says which word (`--wx`), way (`--wh`) and tag (`--nT`), and `.c`'s rule for the set gives each of its 8 words the new value or
    `inherit`, instead of `.x` working out all eight.
- **Stopped levels** cost next to nothing in Chrome. Each rule's query names the element it asks (`@container f style(--cls: 3)`; `.x`'s rules ask `f`, `.c`'s
  ask `x`, `.f`'s ask `c`) and only a running level's elements carry the names. The `.c` that stops the chain (a stall, HALT), or `.fl`
  when nothing runs, has all three names and matches no rule, so every query below it finds that one element, and Chrome keeps a query's
  answer with its container (ENGINE_NOTES 122): the first level below evaluates them, the others read them. The fill stage's `.sf0` takes the name `c` when it
  resumes the chain.
- **Stalls**: an instruction runs only if every word it touches is cached (and, for output, its first cell's console
  bank is free this pass). The first that can't stops the chain. It keeps the operands it did read (**latches**:
  f/g, x, y, z/h, p, e, k/j) for its re-execution as the next pass's first instruction, so it needs only its written
  line resident at the end. A read is latched only if the reads its address came from were good (a class's `deps`).
  Two reads aren't latched: the map's word (r), which the same execution writes, so a miss there fills the written line,
  and MCMP's second line (l), the last read in order, which the last fill leaves resident.
- **Fill stage** (between levels 15 and 16; `STAGE=` other levels, a list, or 0 for none): an instruction above it
  that stalled on a data miss is filled there and re-executed at level 16 with its latches. Two nested fixed size
  containers (`.sr1_0`, `.sr2_0`) are as wide and tall as the missing block's four leaves (`anchor-size()`, each name
  a tree lookup over the block's three digits, the lower levels `@function`s: `cssgraph.css.fn_tree`, `MUXFN`; `MUXFN=0`:
  a style query on the block's high digit and an `if()` on the low ones). `.sf0` then updates the line as
  `.fl` does, and a dirty victim leaves through the stage's own write channels (`M`…`P`). A block written back by `.fl`
  in the same pass is stale there too. The stage costs every pass: the register subjects restyle again in its two
  containers, +32 registers; CPU-only pages 0.62–0.97 of the time without it, compile 1.03× (BENCHMARKS §22).
- **Export** (`.ex`): the registers' subjects at the chain's end; the pass's writes into the channels (an idle channel is one `if()` test, here and in the RAM trees); and eight
  **read ports** that read the missing block and the next during this pass's layout, for the next pass's fill.
- A miss on the block the same pass writes back would read its leaf before the write lands, so that fill waits a pass
  (`--stale`).

### 3.2 Memory and output

- Data cache: 16 sets × 2 ways × 4 words, set `(b + b / 16 + b / 256) mod 16` of block `b`, FIFO victims, write-allocate.
  `--T<line>` = 2 × (block + 1) + dirty, 0 for empty.
- Code cache: user code (`code_base` … `init`) is fetched through 16 direct-mapped lines of its own (line `b mod 16`,
  `--IT<i>` = block + 1, `--IW<i>_<word>`; `ICACHE=32,1` builds 32, for loops of more than 32 instructions). Only fetches fill it, and a fill prefetches the next
  line, so a loop's code stays resident while its data streams through the data cache: in the model, suite passes
  −28% (code misses 6,881 → 1,539; BENCHMARKS §15). Every register costs every pass, so 32 lines (caesar 24% faster) made
  23 of the 25 timed programs 2–12% slower (BENCHMARKS §15). Code isn't written at run time; the data cache still serves
  reads of code as data (`ptrap` decoding a PRINT).
- RAM: `memtree.py`'s leaves and decode trees, four banks. The trees' properties don't inherit: each node takes its
  parent's by explicit `inherit`, so a write restyles one level off its path (ENGINE_NOTES 87; the console's
  trees inherit). The read ports' leaf names are tree lookups over the block's digits (three levels, two
  of them `@function`s, `MUXFN`; ENGINE_NOTES 111); the most-read blocks (globals, strings, code) have their own,
  evaluated only when a block is missing.
- Console: its own four small trees and channels in a `contain: strict` box. In Chrome a cell's leaf shows its own character, by layout alone: the leaf is
  240 px × (4 + code) wide, and after it a strip of the 96 characters (an SVG image, one every 240 px) has a top margin of −100% of that width plus a constant,
  behind an 11 × 20 px box that clips it to one. 240 px are a whole number of device px at every zoom level, so all letters are rounded alike and stand on a
  line. (Until 2026-12-24 the leaf was 2^20 + code px and the margin −2000% of it: 1/64 px and a float's last bit, 20 times, put letters up to 4 px off at 125%, 175%, 250%.)
  A screen reader gets no output from pictures, only their label (`role="img"`), where the counters below were text, a node a character. Given up for now: what would
  read the leaves costs time in every pass, and the console's box doesn't know of HALT, from when on it wouldn't (HISTORY 110). Firefox's console is text. (Before 2026-12-23, and in Firefox: a reader per cell, `anchor-size()` of its leaf, and a counter for the character.
  They were 13% of FizzBuzz's style time, and a counter that changes makes Chrome walk the document: ENGINE_NOTES 123.) A pass writes at most one cell per bank
  (cell address mod 4). `--cw` is the mask of the banks this pass has written: an output instruction runs if the bank of
  its first cell is free, and its chunk (up to 4 cells: a string's bytes to its block's end, a number's or boolean's
  characters) is cut at the run of free banks; the rest goes out on the next execution (`--pst`: a string's next byte,
  a number's characters so far). With 9 columns each row starts one bank later, so short lines share a pass.
- Instructions read 0 below RAM and drop their writes there.
- The status line's steps, pc and fp are counters, so they show held copies (`--shs`, `--shp`, `--shf`), updated ten times a second and at HALT.

### 3.3 Model and checks

- `machine/csssim.py` runs the same design pass by pass (both caches, prefetch, stall rules, latches, micro-steps,
  output banks); C1 checks it on every suite program against Node and cc_ref's steps. `machine/cssref.py` gives it machine
  states.
- `gen_css.py` refuses a page in which a registered `<integer>` value is more than one term (Chrome takes it as
  invalid and uses 0), a property is registered twice, or a class declares a property that isn't registered.

### 3.4 The page around it

- `UI=1` adds the editors, the readback scan, the compile chain and Run / Edit (`uipage.py`). Gating:
  `--go = compiled (ccok) × run × …`; nothing runs until `--ccgo`. Edit sets `--run` to 0, zeroing every register and
  RAM leaf; the compile chain's overlays hold code and strings, and read ports read them as RAM.
- The picker: thirteen editors (`#ed`, the page's own program, then `samples/*.js`), one shown (`.pkr:checked + .ed`:
  each radio button is right before its editor); each keeps its edits. It is disabled while running (the scan reads the editor that shows).

### 3.5 Runtime library

`compiler/rtlib.py` builds the ROM: it fills in `lib_src.js`'s constants (upper-case names between double
underscores: the layout, the cells), compiles it with `cc_ref` in rom mode, and appends `pstub`. `lib.json` holds the
ROM and `entries` (every routine's address: the compiler calls the methods and `mkarrN`, the traps call `TRAPS`'
routines). It is a static table in the page, so a change means `make page`.

- The dialect: functions, locals, `while` / `for` / `if`, no short-circuit `&&` / `||` or `break`, `peek` / `poke` /
  `p[i]` on raw memory, `putc`, `prn` (PRINT), `halt`, `__fp()` (this frame's fp), and the primitives' intrinsics
  (`cc_ref.INTR`, below). No globals or string literals (they would land in the program's data area). A routine's frame
  holds tagged values, which the collector updates; a raw address must not be kept across an allocation.
- `lib_src.js`: the collector and its stubs (`gcnew`, `galloc`, `gccat`), strings (`newstr`, `tostr`, `cat`, `scmp`), the
  dynamic operators' routines (`arith` and the FPU, `dcmp`, `leqr`, `jcmp`, `dbit`), numbers (`numstr`: the shortest
  digits, `numscan`, `numlit`), arrays (`newarr`, `grow`, `push`, `pop`, `join`), `getx` / `setx` / `pset`, `mkarrN`,
  the methods, printing (`pval`, `ptrap`, `ins`), run-time string keys (`okey`), functions (`mkfn`, `mkclo`, `newenv`,
  `retc`, `callv`, `bind1` …, natives), prototypes (`mknew`, `getdp` / `setdp`, `getpt` / `setpt`, `ocreate`,
  `hasown`, `getps`, wrappers), the global object (`glob`), timers (`addtimer`, `nexttimer`, `cleartimer`), `Math`
  (`mabs` …, `mm`, `mrandom`), `refstub` (address 0: a function never declared, a ReferenceError) and `rstub`
  (address 2, RET: where `retc` returns).

**The runtime's primitives.** The ROM's
work on memory is instructions that take a cache line per execution, `--pst` holding their progress, where a loop of
register code takes an instruction per word; and type tests are one instruction (KIND) where they were calls. One step
in `cc_ref.run()`; executions in `csssim.py`; a class each in `gen_css.py` (KIND inside mov). Intrinsics (rom mode):

| Intrinsic | Instructions | Executions |
|---|---|---|
| `__kind(v, K)` | KIND T, v, #K | 1 |
| `__alloc(n, A)` | ALLOC T, n, #A | HP (or the trap), the header's line, a string's NUL past it, the map's bit, T |
| `__mcpy` / `__mupper` / `__mlower` (d, s, n), `__mfill(d, v, n)`, `__nput(p, v)` | MCPY … d, s, n | a line of d per execution (to the end of the run, of d's line, of s's line) |
| `__mcmp(p, q, n)` / `__mfeq(p, v, n)` / `__mfref(p, flo, n)` | MOV T, n; MCMP … T, p, q | a line of p (and of q) per execution, T at the end |
| `__mwalk(p, e, n)` | MOV T, n; MWALK T, p, e | a string per execution |
| `__apush(x, v)` | APUSH 0, x, v | the element, the length, the result over the return word (and return) |

The ROM's `newstr` is one ALLOC; `join` sums its pieces' lengths and copies them into one string (MCPY, NPUT); `repeat`
doubles its copy; `slice`, `concat`, `grow`, `shift` and the collector's copies are MCPY; `find` searches with MFEQ and
compares with MCMP; `mkarrN` copies its arguments off its frame with one MCPY; `push` is APUSH, then the slow path.

### 3.6 Strings, arrays and objects, and the collector

**Heap blocks.** 8-aligned, a multiple of 8 words. A string is `[hdr][len][bytes…][0]`, an array
`[hdr][cap][len][ptr][elements…]` (ptr points at the elements, inline until the array outgrows `cap`, then at a raw
block of its own, which has no header and isn't in the collector's map); `hdr` = −2 − words − kind (kind 0 string, 1
array).

**Objects.** An 8-word chunk `[k0 v0 k1 v1 k2 v2 L pad]`. A key is a string's address in the string area (a value +
2^18), a number `n` is `n + 2^18`; 0 ends the keys (NEW zeroes `k0`; SETP's new pair writes the end after it first);
`L` is 0 or a link to an overflow chunk (negative). **Prototypes**: instead of 0 the keys may end with a link to the
prototype's first chunk, its address − 2^19 (slot −16, below every chunk link). A probe follows any negative word
(masked to 15 bits it is the chunk's address), so GETP / GETX read inherited properties without leaving the machine;
SETP / SETX stop at it (a slot −16 word ends the keys for them) and the new pair's end word is the old one, so the link
moves on. `new`, `Object.create` and `x.__proto__ = p` write it (the library's `mknew`, `ocreate`, `setdp`); a
function's prototype object is its block's word 5, made the first time it is read. Printing, `hasOwnProperty` and the
library's `pset` walk the own keys only; `for (k in o)` lists the chain's keys, each once (a key past a link is dropped
if a nearer object has it). A wrapper object (`new Number(12)`) has the primitive under key 1 (`PKVAL`), which
ToPrimitive (`prim`) takes. GETP / SETP probe one pair per execution (`--pst`: the pair's address),
and so do GETX / SETX when the key is a number or the program's own string (SETX hands a full chunk back to the arr
class, `--pst` 512, whose trap calls `setx`). Strings and names are interned by content hash, so a key is a
compile-time constant and `o[s]` finds `o.x` when `s` is `"x"`. A key built at run time (a heap string, or one of
`SEED`'s) traps to `getx` / `setx`, whose `okey` replaces it by the object's key with its characters if it has one, else,
when it is being stored, by the program's string with them if there is one (MWALK finds the strings of its length,
MCMP compares): a key is the literal whenever one exists, so it finds the same property as a literal key.

**A string's `+` in CSS (the cat class).** A DADD whose operands are a string and a string, number or boolean (no array
or object) hands over to the cat class (pst 2048). Then, pst 2048 + k: HP += the block's words (the heap full: `gccat`
through a trap, which collects and joins), the header and the length, the characters a line per execution (from X or
from Y, to the end of the source, of the written line and of a string's line; a number's digits and `true` / `false`
computed; the NUL with the last chunk if it fits), the NUL, the map's bit, then A. Each execution re-derives the block
from HP and the operands' lengths, so nothing but pst carries state, and A is written last (it may be B). The layout is
`newstr`'s, so the collector and the routines see the same heap either way.

**The collector** (`lib_src.js` `gc`): Cheney copying between the semi-spaces, conservative on the stack. The roots: the
globals (up to the count at `init − 1`) and every word of the stack from `sp0` up to its own frame except the return
words (found by walking the frames: off = the word / 8192). A frame keeps stale words (a register machine's temps aren't
cleared), so a stack word is forwarded only if it starts a block in the **map** at `map_base` (a bit per 8 heap words,
16 to a word, both semi-spaces). The map is kept as blocks are made: ALLOC (strings, arrays, chunks), NEW and the cat
class set their block's bit, the collector's copies set theirs in to-space, and a collection clears to-space's half first;
a stale word keeps a dead block alive at worst (walking from-space by its headers instead cost a miss per block, and a
grown array's raw block, which has no header, looped the walk: `tests/suite/gc_rawblock.js`). MFREF finds the next word that refers
into from-space a line at a time, so roots and elements that are numbers cost nothing; copies are MCPY. The scan follows
an object's keys and values up to its first free pair (and its link if all three are used; a prototype's link where the
keys end, which is also how a chunk may start: `Object.create`'s, so a chunk whose first word is a slot −16 link is an
object, not a block header) and an array's elements up to its length; a function's block from its env word (a bound
function's target, this and argument); a closed env cell's copy of its frame. The global object, the timers' queue
and `String.prototype` are globals, so roots. HP and GCLIM are offsets from `heap_lo`; GCLIM is the current space's offset, so zeroed RAM is space A and
needs no setup.

### 3.8 The network: `NET` and the modems

`fetch(url)` and `read()` are ROM routines (`lib_src.js`, called like `parseInt`: cc_ref `GLOBALS`) made of one
instruction, `NET` (opcode 58). Its word is `2 p + s`: `s` a sequence bit the lib alternates (the runtime cell
`NETSEQ`), so consecutive words always differ; `p = 4 arg + op` (`net/device.py`): op 0, two URL bytes (`arg = b0 + 256
b1`); op 1, GET (the status + 1, 0 if it failed); op 2, READ. P = 4 modem parts (`layout.json` `net_parts`) answer
each word at once: part j's answer to a READ is the body's bytes 2j and 2j + 1, packed as `b0 + 256 b1 + 65536 n`. `NET`
unpacks the answers into the bytes `RBUF0 … RBUF7` (−1 where there is none: `cc_ref.netw`) and puts part 0's answer
over the word. `read()` takes the next byte from there (`RLEFT` counts what's left), so a READ brings 8 bytes.
`cc_ref.run()`, `cssref.py` and `csssim.py` answer at once from `net/device.py`, which serves `tests/net/`; in csssim a
`NET` ends its pass the first time and runs first in the next, as on the page.

On the page the CPU can't make requests, so it talks to a gateway (`net/server.js`, which has the protocol) through two
modem iframes, each answering two parts:

- **The class `net`** (`NET A, B`) reads the word B and stalls without a miss until every part's answer to it has come
  (ENGINE_NOTES 56). While it waits it leaves `--req = 1 + word` at the chain's end, the register `rreq` (held on
  passes that don't run the chain). Then it runs 2 P + 1 times (`--pst`): the 8 bytes into `RBUF0 …`, then part 0's
  answer into A, which completes it; the word stays the request until then. The ROM reaches it as `__net(word)`. `rnt0`
  holds the clock (`--t`, 600 a second) when this request began; 20 s without an answer give −1.
- **The request**: the modems, `<iframe loading="lazy" src="/net/m0.html?part=i&n=4#t">`, are `NW + rreq` px tall
  (`NW` = 2^20 + 100; a word is below 2^19), each in an `NW × NW` box that clips it (`.nclip`), so the slot around it
  scrolls 2^20 px on both axes whatever the request. The boxes show from the run's first waiting `NET` on (the register
  `rlive`); before that nothing loads.
- **The modems' documents**: the gateway serves one per word to each modem, alternating `m0.html#t` and `m1.html#t` (a
  refresh to the same URL doesn't reload). A document refreshes as soon as it has loaded, and the gateway holds that
  navigation until the modem has new answers; the old document stays and keeps working (ENGINE_NOTES 62). Modem 0's
  documents send the request: they read `100vh − NW` and send five hex digits of it plus a check digit as
  `background-image: if(style(--x: …): url(d/<doc>/<i>/<x>); …)`, `x = 16 tag + digit`. A document fetches a URL once
  (ENGINE_NOTES 61), so `tag` is 1 + the word's seq bit, which every new word flips, and 0 (nothing sent) for an idle
  request and for the word the document came with. A resize restyles the document in the frame that lays out the new
  height, so the request is at the gateway a few ms later.
- **The answer**: modem i's document puts `#t` (100 × 100 px) at x, y = the answers `R = valid + 2 seq + 4 (answer)` of
  parts 2i and 2i + 1, below 10^6 (the page reads them through `var()`, which keeps 6 digits), and its load scrolls to
  `#t`. The scroll reaches `.nslot.np<i>`, the page's 100 × 100 `overflow: hidden` box around the clip box, so its
  `scrollLeft` and `scrollTop` are the two Rs; the scroll timelines `--nans<2i>` (x) and `--nans<2i+1>` (y) read them.
  An answer counts when it is valid and its seq is the word's bit 0; a modem's later documents for the same word carry
  none (R = 0), so an answer never comes back for a later word. Fragment scrolls cross only same-origin documents, so
  the modems are in the page's process, and each of their documents costs the page two forced style updates
  (ENGINE_NOTES 63): two answers per document halve them.
- **Outside `#clk`**: the slots and the iframes sit before `#clkw`, since Edit hides `#clk`. A box that goes `display:
  none` keeps its scroll offset and gets it back when it shows (ENGINE_NOTES 59): the last run's answers came back
  with it and could pass for the first word's. Out there the slots always show and only their clip boxes hide; they
  read `rreq` and `rlive` through animations of their own (their timelines and `--nans<j>` are scoped at `body`), which
  go inactive on Edit: the clip boxes hide, and the slots scroll back to 0.
- **The gateway** gives the page's modems a group: as it serves a page it writes a group id into their URLs, each
  modem's first request is redirected to its own session `/net/s/<id>/m0.html` (the fragment carries over), and its
  URLs are relative to that, so two pages can't mix their words. It acts on a request once all six digits have come for
  one tag with a matching check digit, computes the answers once per word, and resolves relative URLs against the page
  (the first request's referrer). A held navigation holds a connection, and Chrome opens 6 per host: past 4 held in one
  browser (a cookie tells browsers apart), the gateway answers the others at once and they poll, refreshing every
  second; a navigation held 20 s is answered with no answers.
- **The runtime cells** of the read path (`RLEFT`, `RBUF0 …`) sit at `rt_base + 32 … 47`, whose blocks fall in cache
  sets 11–14: at first they shared sets 9 and 10 with the stack's and the code's hot blocks, and every byte evicted one
  of the three (`layout.json` pads `rt_cells` to put them there).

A word brings 2 URL bytes or 8 body bytes. A URL word takes about 4 page frames (0.2–0.5 s): the request leaves in the
frame that lays it out, the new documents scroll in the next, where the CPU reads them; the rest are the lib's and the
register `rreq`'s. A READ takes about 10, most of them the CPU's work on its 8 bytes (BENCHMARKS §16).

**node.css** (`net/nodecss/`, `NODECSS=1`, 2026-11-06) answers the same words with no gateway: an unmodified headless
Chrome serves the page and the modems' documents from its DevTools server, and CSS in a page it runs computes the
answers. Chrome's log, which records the names of the files requested from it, is a stylesheet both sides write by
requesting URLs and read by loading it (ENGINE_NOTES 92–94). The modems' documents are static there, so they poll once
a second instead of being held: a word takes ~1.4 s. An `http(s)` URL is forwarded: nested frames spell it, a frame a
byte, into a query that an extension with no script (declarativeNetRequest rules, a content-script stylesheet and two
fonts) adds each byte to and finally redirects to; its stylesheet reads the answer's bytes into CSS through its line
heights, 32 at a time, the window the server asks for (ENGINE_NOTES 97–107). URLs up to 960 bytes, answers up to
128 KiB. How it works, its limits and what else was tried: `net/nodecss/README.md`.

---

## 4. Editor readback (`readback/ui_rb.py`)

- The editors show in one font and are read in another (`mkfont2.py`), a layout pass at a time, in passes that never
  paint. AsciiProbe is plain monospace with an invisible sentinel, the `::before` that leads each row (named `--rbs<k>`,
  below). AsciiScan has no outlines and no widths at rest; its axis `SCAN = g` (1 … 22, through FeatureVariations) makes the
  sentinel as wide as columns 3g − 3 … 3g − 1 (0-based): three characters in base 97 (v = code − 31, 0 past the row's end)
  in units of 9/32 px (1/4 in Firefox). A width must be right to 5e-7, so the size it reads at is one that Chrome doesn't cut at any zoom level, 576 px (ENGINE_NOTES 125).
  Only the sentinel is measured: the width of the row's text could carry three more, but a character
  from a fallback font (CJK, an emoji) adds its own to it (BENCHMARKS §31).
  In the font, the sentinel becomes 21 glyphs, one a bit, each widened by one rule (the character at its column has the
  bit). Every printable character reads, quotes and backslashes included; the
  accented letters, typographic quotes and symbols read as code 127 each (`ccpage5.TOFU`): a string holds it, the console prints it as □, and outside a string or a
  comment it is a syntax error. CJK, an emoji or a letter of another script (Greek, Cyrillic) ends the shaping run (Blink cuts
  runs by script and emoji from the text alone: no style or font changes it): the rest of its row reads as spaces, and what is
  before it as typed. The page names the first such line (`.cut`): in one more pass, SCAN = 23, nothing of AsciiScan's has a
  width, so a right-aligned row whose sentinel isn't at the editor's right edge holds a glyph from another font. One more latch
  cell takes 24 − that row, and its register drives the message, which goes when the editor has focus again.
- The scan is clocked by layout passes, not frames (2026-12-16, from `exp/pumpscan`). `--rbsr` counts the passes since the
  sweep began (a register: its next value is laid out and read back by the next pass); pass START + g reads group g
  (START = 2: a frame's first two passes have no ResizeObserver step between them, and what they show isn't kept). So
  all 64 columns of all 24 rows take 22 passes (and one finds the rows it can't read on), a sweep 28, whatever the text's length: nothing stops it early and no
  cell keeps an earlier text's codes. The pump keeps Chrome running passes: PUMPD = 40 nested remembered-size elements
  (`contain-intrinsic-size: auto`), the outer one as wide as `--rbsr` says and each inner one 1px narrower than its
  parent (`pump_html`); each is a ResizeObserver step that asks for another style and layout pass, one level deeper
  (`contain`, not `content-visibility: auto`, whose levels Chrome skips once `#app` is scrolled: ENGINE_NOTES 126):
  42 passes a frame while the count moves (survey PRIMITIVES.md finding 1). A sweep must end in the frame it began in
  (the next frame's first two passes would lose their groups), hence the margin. The count stops with the sweep, and
  the pump with it.
- A latch cell (`ccpage5.cell_html`; 24 rows × 22) is a remembered-size leaf (finding 2) and holds three characters. While
  its group is read its `.c` is absolutely positioned (`#app` is the containing block) and 1px + 4 times the width it reads wide (Firefox: once);
  otherwise its group is `display: none`, which keeps the width
  `.c` had at the last ResizeObserver step. At the sweep's end (`--rbrdy`) every group shows with `.c` static,
  `content-visibility: hidden` and `contain-intrinsic-inline-size: auto 1px`, at that remembered width. The cells must
  sit deeper than the pump's nest (under PUMPD + 2 wrappers). The scroller `.cr` places its subject `.c1` right after
  `.c`, in a scrollport HC wide: the view-timeline register `--ch<k>_<m>`. A line's source in the compile chain
  animates its 22 registers and unpacks them into `--lc0 … --lc63` (`max(32, 31 + mod(round(down, v / 97^i, 1), 97))`).
  97³ < 10⁶: a registered integer keeps six digits through `var()` (ENGINE_NOTES 2).
- The cells are grouped by pass (`.rows > .rbg`, in it a cell per
  row; names no other part of the page uses: RAM's global cells are `.cg`), so a pass restyles the group it shows and
  the one it hides. The group is picked by arithmetic on an explicitly inherited, non-inherited property (`--rbgj`, by
  `sibling-index()`), not by container-query rules, which restyle every cell they could match; rows past the last named
  one (`--rbhi`, `rhi_html`) are `display: none`. The editor that shows computes its axis, font, width and alignment from
  the register itself (an animation on the `--rbsrT` timeline), so nothing on the way from `#app` restyles
  (ENGINE_NOTES 112, 114).
- Once every cell has had its box back for two passes the sweep is done; with Run on `--rbdet` raises `--rbrd` (the
  register `rd`), which shows the compile chain. The scan's state arithmetic is cssgraph values (`ui_rb.scan_state`).
  FizzBuzz's read costs ~60–130 ms of main-thread time (`readback/readtrace.js`), and none on Run's path when the editor
  was blurred first (read ahead, below; BENCHMARKS §31).
- **Read ahead** (the editor's page): with Run off, the sweep also runs while the editor is blurred, once it has been
  focused, and starts again after a focus or a pick of another sample. The register `pf` is the shown sample's
  number + 16 while `.frame` has focus: the checked radio button, a 1px box, is as tall as its sample's number and
  names itself `--rbfoc` under `.frame:focus-within` (`rpf_html`, after the editors: an absolutely positioned anchor
  in the same containing block counts only before its reader). `pl` is the sample the sweep read, `fe` whether the
  editor was ever focused (before that the first Run reads, so no sweep runs before the font loads). Text changes
  only in a focused editor or by the picker (the editor is read-only and the picker off while Run is on), so a read
  finished while blurred is current: the mousedown on Run, which blurs the editor, reads, and Run finds `--rbdet` on
  its first pass. Hovering Run can't start it: a read-only editor loses its focus (ENGINE_NOTES 114).
- While editing `SCAN` is 0 and the count is held at 0, so the pump's widths don't move. Chrome's page-text capture
  for Translate (~330 ms) runs at the first layout after load; `.rbwake` makes a few right after load, so it doesn't
  land on Run (ENGINE_NOTES 113).
- The harnesses read the cells with `tools/page.js` `latchRows`. `readback/fontcheck.py` (in `make test`) checks the scan font
  against HarfBuzz alone, and that every advance fits signed 16 bits: macOS reads it so, and Linux doesn't show it.
- Rows: line 0 is text directly in the editor, where an editor's initial text starts, and every block that holds no
  block is a row, nested or not: Chrome nests lines (Enter in line 0, pastes into an empty line) and formatted pastes
  bring wrappers (VS Code's `<div style>` around a `<div>` per line). A wrapper whose first element is a `<br>` has a
  row of its own before its lines (Enter at the end of line 0). Each row starts with a `::before` sentinel, named for
  the row it shows in, `--rbs<k>`, by a discrete `anchor-name` animation on a view timeline (ENGINE_NOTES 77); row
  `k`'s cells read `--rbs<k>`; an absent row's anchor-size is 0. `<br>` shows, so an empty line
  keeps a caret position (ENGINE_NOTES 78); a `<br>` inside a line (Shift+Enter, a paste) starts a row with no
  sentinel, and `.unread` (as tall as any gap between named rows) says so. `white-space: nowrap` with `&nbsp;`; pasted
  elements take the editor's style (`!important`, ENGINE_NOTES 75), so a `<pre>`'s newlines collapse and the page says
  the block shows as one line (`.merged`). No CSS rule may match the line divs (ENGINE_NOTES 44–49). Hidden editors
  are `display: none`, so the anchors are the shown one's; the per-editor checks (`:has`: the line limit, a `<pre>`)
  look at the editor after the checked radio button, one set for every editor, on the editors' section with child
  combinators (on `#app` each searched its ~10,000 elements: HISTORY 53). `make l5-input` checks that the scan
  reads what the editor shows; `tests/picker.js` the picker. A sample has at most 24 lines. Tab moves focus out of the
  editor: without script the page can't keep it (ENGINE_NOTES 78).

---

## 5. Tests

| Level | Command | What runs | Checked against |
|---|---|---|---|
| oracle | `make expect` | each `tests/suite/*.js` under Node, putc shimmed | writes `*.out` |
| L1 | `make l1` | `cc_ref` compile + 20-bit simulator, strict: fp back at its start at HALT | Node output |
| L2 | `make l2` | the DSL in Python level by level, with the page's specialised variants (`SPEC=1`; `make l2-generic` unspecialised) | the reference: parser state, tables, every word and label |
| L3 | `make l3`, `make fuzz-l3` | the generated CSS compiler in Chrome (`build/suite_css.xhtml`, programs written into the latch cells) | the reference, word for word; `suite_err` must be rejected (any nonzero error) |
| C1 | `make c1` | `csssim.py`, the CSS CPU pass by pass, runs every compiled image | Node output, cc_ref's steps |
| C2 | `make c2`, `make c2-all` | a CPU-only page per program under 1,500 steps (`c2-all`: every program, the collector tests too) runs to HALT in Chrome, from the moment its last element, `#parsed`, is there: browsers draw frames while they parse (HISTORY 109) | Node output on the grid, cc_ref's steps |
| L5 | `make l5` / `l5-smoke` | the real page: type, Run, read the console | Node output on the 9 × 16 grid |
| L5 screen | in `l5-smoke` (`tests/screen.js`) | the page at 90%, 110% and 125%, in a window 240 px tall, Edit pressed by a real mouse press while a program runs | what was typed, the output, each letter on its line |
| L5 net | `make l5-net` | the `net_*` programs on the real page, served over HTTP with the gateway (`net/server.js`) | Node output, with `net/shim.js`'s fetch / read |

- `make test` = oracle, L1, quick fuzz, L2, C1. `tests/suite/` has 198 programs, `tests/suite_err/` 55;
  `samples/` the picker's twelve; `tests/programs/` the demos t1–t4.
- **Collector tests** (`str_keys_gc`, `obj_gc`, `gc_rawblock`, `arr_gc`, `gc_key`, `gc_print`) fill the 3,072-word heap, which is most of
  their time: a collection needs a full half, and each new 4-word line a program writes costs a cache-miss pass. They
  fill with empty objects where the filler doesn't matter (an 8-word chunk, one line written), collect at most twice
  (A to B, then B to A, where the live data's kind needs that direction), and declare the collections they cause, in
  order, by the routine that called the collector (`// collections: galloc galloc`; galloc an ALLOC, gcnew a NEW,
  gccat a string's +). L1 fails a program whose collections differ, so a layout change can't leave one quietly
  weaker. Between them they cover every instruction of the collector the suite reaches and each trigger.
- **Differential tests** (`tests/fuzz/fuzz.py`; `make test` runs a quick fixed-seed set, `make fuzz` the full one,
  `make fuzz-l3` 300 of them through L3 in Chrome). Node is the oracle; each program goes through L1, L1 on the
  page's padded text when it fits the editor, and optionally L2 (`--l2`) and C1 (`--c1`). Sources: `fmt` (every suite
  program in 9 layouts, each of which must print the original's output in Node too, so a layout that breaks its program
  fails instead of testing nothing), `gen` (random programs from `progen.py`, inside the documented language), `edge` (`edges.py`:
  odd arguments to the built-ins, operators over mixed types, `var` twice, closures, labels, timers, a full heap), `mut`
  (suite programs with token edits). `--gc` also runs each program with a collection at every allocation
  (`cc_ref.run(gcall=True)`) and wants the same output. Failures are shrunk into `build/fuzz/`; `tests/fuzz/show.py` replays one.
- L5 runs only programs under 1,500 steps (`tests/suite_ui.py`): one browser runs the page's own program first, the others type their first program into a page that never
  ran, and every later program follows another's Run and Edit. Harnesses detect HALT by the page's `--isHALT` flag, wait for the page after a load or an edit, not for
  a time (`tools/page.js` `settled`), and read the console where its characters are laid out.
- Caches in `build/`, keyed by a hash of every input (sources, ROM entry points, settings), so they are never stale:
  `dslcache/` the parser variants compiled for L2 (`cc_dsl.compiled`; building one takes ~11 ms, loading it ~0.1 ms;
  a change to `../shared/py/cssgraph` rebuilds them),
  `ccpage5/` the compile chain (`ccpage5.build`, shared by the product page and the L3 page). `DSLCACHE=0` and
  `CCCACHE=0` build without them.

---

## 6. Build

```
make page   # compiler/lib.json (if lib_src.js or cc_ref.py changed) -> build/ccimg.json -> build/js_in_css.xhtml
make dist   # copy it and its stylesheets (build/js_in_css/) to dist/
```

- The page's CSS is in 16 stylesheets in `build/js_in_css/`, which the page links in cascade order (`gen_css.py`
  `SHEETS`). Each one is a run of consecutive `===` sections: `page`, `machine-properties`, `cpu`, `memory`, `console`,
  `scan`, `compiler-properties`, `lexer`, `parser`, then one `parser-<family>` per family of parser modes
  (`ccpage5.FAMILIES`: statements, declarations, functions, names, operands, operators, console). Cloudflare serves at
  most 25 MiB per file, and the build fails past 20 MiB. The parser variants grow with the language, so give a new mode
  a family (the build fails until it has one), and split a family that outgrows the limit. A rule shared by modes of two
  families (S_ABODY's with S_OPND's) goes in its lowest mode's, the one the others rename. The variants sit in their
  families' sections, not in the order they were built; that is safe because each (mode, token code) has one rule
  (asserted). The tokens that change nothing come before all of them, in `parser`.
- Loading ("linked" is an `@import` in a `<style>`, §7): only `page` is linked in the head. The rest are linked at the top of the body, after a loading screen
  (`uipage.boot_html`: the title, a spinner, a progress bar where the editor will be). A stylesheet in the body blocks
  only what follows it, so the loading screen paints at once (0.13 s locally, where the page was blank for ~4 s). It
  blocks the parser too, and an XML document has no preload scanner to look past it, so over a network the sheets came
  one after another, a round trip each: the head now asks for all of them at once (`gen_css.py` `preload`, `page` first
  for the loading screen; BENCHMARKS §19). After each sheet a `.bootp` (`uipage.boot_links`) shows once that sheet is in: a wider
  bar, by the sheets' compressed sizes, to 90%. The last one switches the message to "Starting up…" for the parse and
  the first style pass. The spinner is a transform animation, which the compositor runs while the main thread is busy.
  `#app`, after every sheet, hides the screen (`body:has(> #app)`).
- Layout (`uipage.static`): the console column and the editor are centred together (`--x0`, the console's left edge).
  The editor page's `#app` is one screen tall; when the window is shorter than the editor, `.fwrap` scrolls it, not
  `.frame`: the rows' names come from where each line sits in `.frame`'s scrollport (readback/ui_rb.py), so `.frame`
  must not scroll vertically (`VIEWH=520 node tests/picker.js …` runs the samples scrolled to their end).

- Reproducible (the Makefile pins `PYTHONHASHSEED` and `SOURCE_DATE_EPOCH`). The image (`mkimage.py tests/fizz.js`)
  supplies the ROM and the editor's initial program; `samples/*.js` the picker's.
- The compile chain's ~1,000 parser variants are built on every CPU (`JOBS`), and the chain is reused while the
  compiler doesn't change (`build/ccpage5/`, §5): a page takes ~7 s, or under a second after a machine-only change.
- `gen_css.py`: `UI=1` builds the product page; `UIL` / `UIP` / `UIT` set lines, columns, tokens; `SHORT=0` keeps
  the compiler's readable property names; `K` the levels per pass (32); `INLINE=0` (cc_dsl) keeps every temp.
  Without `UI=1` it builds a CPU-only page for a RAM image holding the program (HTML: name it `.html`).

---

## 7. Firefox

`FF=1` (`make ff-page`) builds the page for Firefox 162 from the same sources. It is a page of its own, not fallbacks in Chrome's: the sheets are ~20 MB and
each browser would tokenize the other's, and the markup differs (the editor's `contenteditable`, ~7,000 of ~113,000 tags).

**One address** (`gen_css.py` `ONE`; `tests/one_page.js`). `js_in_css.xhtml` is Chrome's page, with Firefox's, `ff/js_in_css.xhtml`, in an `<iframe loading="lazy">`:

- `#ff { display: none }` in an inline style: Chrome never loads a lazy frame without a box. `@supports (-moz-appearance: none)` hides everything else in
  Firefox and lets the frame fill the window. Firefox starts a lazy frame only after its first layout, so once Chrome's 4 MB of markup are parsed; the head
  asks for that frame's sheets before them (`preload`, §6). An `<object>` starts at once, but its page then waits for the same parse, and loads no sooner
  (BENCHMARKS §19).
- Chrome's sheets are `<style>@import url(…) supports(not (-moz-appearance: none));</style>`, each where its `<link>` was. Firefox would fetch a `<link>`'s
  sheet whatever its media (a `<link rel="preload">`'s it doesn't, so each browser's preloads have a media feature only it knows: `(device-posture)`,
  `(min--moz-device-pixel-ratio: 0)`); it doesn't fetch an import whose `supports()` fails. In Chrome such a style element holds the parser as the link did: the progress
  bar goes through the same steps, and the load takes as long (medians of 14 interleaved loads, two series each, unleased, 2026-12-22: 988 and 907 ms, with
  links 919 and 935).
- Firefox still downloads and parses Chrome's markup (no style, no layout). node.css's page (`NODECSS=1`) has neither: it is Chrome's alone.

What Firefox lacks or does otherwise, and what the build
does about it:

| Firefox | The build |
|---|---|
| No `if()` (bugzilla 1981485) | `compiler/ffox.py` rewrites each: numeric branches as arithmetic (`style(--f: v)` is `max(0, 1 - abs(f - v))`), a keyword or name as `@container style()` rules, which ask the parent |
| `calc()` in 32-bit floats: integers are exact to 2^24, and to 2^23 in a registered `<integer>` (`bugs/firefox-integer-round-2pow23.html`) | The machine's words (below 2^19) fit. `machine/alu.py` multiplies them in halves (`mul20`). Doubles are 11-bit limbs, `machine/fpu32.py`: every rounding done once, half to even, by integers. The transcendental functions are 32-bit floats (~7 digits) |
| One or two style and layout passes a frame, no more (a second if a timeline moved in the first); remembered sizes are kept at the frame's end | The CPU executes in both (`ISSUE=2`, as in Chrome; its write channels hold a word to the frame's end): 1.13–1.16× as fast as in one (first step to HALT, medians of 6–8 interleaved rounds, unleased, 2026-12-22: `fizzbuzz` 0.80 s against 0.92, `bubble_sort_print` 1.66 against 1.88, `arr_grow` 5.8 against 6.6): 40–50% fewer frames, each longer. The scan reads a group of columns a frame, clocked by `ui_rb.ff_clock` (Chrome: all of them in one frame, by the pump) |
| An `anchor-size()` isn't computed again when only the anchor changes (`bugs/firefox-anchor-size-stale.html`) | ROM and RAM reads are container-query rules on the address's digits, and the status line's boxes have an animation while Run is on |
| Named timelines outlive `display: none` (`bugs/firefox-timeline-display-none.html`) | The compile chain takes its names off a pass before it hides (`ccpage5.FF_HIDE`) |
| An animation of custom properties alone isn't ticked on an element out of view (`bugs/firefox-custom-property-throttled.html`) | The RAM's roots (0px high) also animate `min-height` while Run is on (`memtree.py`, `m-clock`): without it the words of a frame's second pass were lost |
| CSS transitions don't start for a value inherited from an animated ancestor | The RAM's group latch (`memtree.py`) is started by a style query on a box between |
| Text is shaped word by word unless a default feature has a rule for the space (`bugs/firefox-font-feature-variations-space.html`) | The scan font has one that changes nothing (`mkfont2.py`) |
| A run with U+00A0 and no U+0020 is shaped in pieces (`bugs/firefox-word-cache-nbsp.html`) | The editor keeps ordinary spaces (`white-space-collapse: preserve-spaces`) |
| A fragment's scroll doesn't leave its document (`PresShell::GoToAnchor`: `AnchorScrollFlags` has `ScrollNoParentFrames`) | None: the modems (§3.8) can't answer, and `fetch` gives −1. A lead: an SVG document's size in an `<object>` does reach the page (750,000 × 77 px, read back exactly), but in the one probe tried it no longer did after the document had refreshed itself |

**The editor** is `contenteditable="plaintext-only"`: Firefox keeps the lines of a plain paste in one block, split by `<br>`s, and a `<br>` takes no `::before`, so
those rows could have no sentinel. As plain text it holds text and `<br>`s whatever is done to it. The scan font makes the first character of a shaping run
the sentinel; every other glyph is 0 wide, so a row is as wide as FLAG + its value, and its `<br>` (or `.ed::after`, behind the last row) is at its end: row k's cell
spans from the editor's edge to `anchor(--rbe<k> left)`. A row shaped in two runs (CJK, then a Latin letter) is two FLAGs wide and reads as tildes, a
syntax error, not as another program. A second font, one glyph of width 0 for every character, keeps fallback fonts' widths out.

**The FPU** is a class per group of instructions, not one: an `if()` that is arithmetic computes every branch, so what shares a rule costs all of it. An operand is
unpacked to flags, sign, exponent and five 11-bit limbs (a sum of four limb products stays below 2^24); `Pack` finds the leading bit, shifts, keeps a sticky
bit and rounds. Division and the square root find a signed digit of 11 bits a step from the leading limbs, then correct by the exact remainder. `tests/fpu32_check.py`
runs every instruction on edge cases against `cc_ref`'s doubles, in Python with each operation rounded to 32 bits (`make c1`) and in Firefox (`make ff-fpu`).

