#!/usr/bin/env python3
"""gen_css.py image.json out.html [image.json out.html]... — the pure-CSS CPU: a CPU-only page (one per image: they differ in RAM and in the
source they show, and share the rest), or with UI=1 the editor page. Style alone runs the instructions; layout only fills the cache and moves the registers. The design is csssim.py's, which is its oracle.

A pass (ISSUE passes per frame):
  #cpu      the registers (view timelines; RDRS: read back by #rd1 > … > #cpu), the frame gate, the pending miss's victim lines
  .fl       the fill: the victim line takes the block the last pass missed, whose words the read ports left in registers
            (a dirty victim's words go to the write set first); the next block is prefetched if it is absent and its
            victim is clean. A fetch's miss fills the code cache instead (and prefetches the next line there)
  K levels  .f fetch (ROM from a static table, user code through the code cache) and decode > .x execute > .c commit. An instruction
            runs only if every word it touches is cached (and, for output, the write set is free); the first that can't
            stops the chain, noting its missing block (--pend) for the next pass's fill. The levels below a stop cost next to nothing in Chrome:
            their rules' queries ask the element that stopped it, and one answer does for all of them (ON, below)
  .ex       the registers' view-timeline subjects at the chain's final state (one shared scroller, two to a subject: SHREG); the write set goes to the RAM channels;
            eight read ports (readers) read the missing block's words and the next block's (one port per bank and block)
            from the RAM leaves into registers for the next pass's fill
Nothing above the chain is a size container, so a pass styles the chain once. (Ports above it, as first built, restyled
the whole chain once per port whose size changed: 7 times in a fill pass.)
Cache: 16 sets x 2 ways x 4 words, set (b + b / 16 + b / 256) mod 16 of block b; --T<line> = 2 * (block + 1) + dirty
(0: empty), --F<set> the next victim way, --W<line>_<word> the words, line = 2 * set + way. RAM is memtree.py's. Code
cache: ISET (16) direct-mapped lines, line b mod ISET, --IT<i> = block + 1, --IW<i>_<word>.

The instructions (compiler/cc_ref.py) are two words at an even address, so .f takes both from one cache lookup (or the ROM
table: a tree of @functions over the pc's digits in Chrome). A class per group of instructions (alu, mov, jump, test, call, mem, dyn, arr, obj, out, the runtime's primitives:
alloc, apush, mcpy, mcmp; and the cat class), each reading only what its instructions read, and the class is arithmetic on
the opcode (cc_ref orders them by class; a DADD's or GETX / SETX's pst hands over to the cat or obj class). An operand is a global, an fp slot or a constant; pc starts at
code_base, fp at sp0.

Cost model (measured: exp/csscpu/README.md, ENGINE_NOTES 121): a container-query test ~2 us, a declaration ~1.3 us, an if() test ~0.6 us and
every token of an if() ~7 ns, the untaken branches' too, per element. So what a lookup doesn't take sits in @functions, whose bodies are read only when called
(~2 us a call). A rule evaluates every declaration in it whether the instruction needs it or not, so a class reads only what its
instructions read; .c commits a whole cache set (16 rules) rather than a word (128).
Env: K (levels, default 32), ISSUE (passes per frame, default 2), UI=1: the editor page (XHTML; the image's RAM is
empty: the compile chain's overlays hold the program): Run starts the scan, the compiler, then the CPU;
Edit zeroes the registers and RAM. BENCH=1 PROG=prog.js (STALL=1): the chain alone, for exp/csscpu/chainbench.js.
RDRS, SHREG, MUXFN: the registers' readers and scroller and the leaf-name lookups (below, BENCHMARKS §28)."""
import sys, os, json, re, zlib, html as _h
from urllib.parse import quote
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, "machine"), os.path.join(ROOT, "compiler"), os.path.join(ROOT, "readback"), os.path.join(ROOT, "..", "shared", "py"), HERE]
UI = os.environ.get("UI") == "1"
import memtree, csslabel as lbl, cc_ref as R
import ffox   # FF=1: the Firefox page (no if() or @function, two passes a frame at most, 32-bit calc(): docs/ARCHITECTURE.md §7)
FF = ffox.ON
import alu     # the CPU's arithmetic as cssgraph expressions (machine/alu.py): printed here, run by csssim
from cssgraph.expr import mod as _mod
from cssgraph.ints import or_ as _or
from cssgraph.css import fn_tree, tree_digits, tree_radices
from cssgraph.readback import Readback, SCROLLER, SUBJECT, declarations, direct_keyframes, direct_offset, pack, reader_count, scroller, spread
from cssgraph import ints as I
from cssgraph.expr import Expr, abs_, clamp, cond, pow_, round_, select, style, var_or
from cssgraph.parse import parse as _parse
V = alu.reg               # var(--name) as a value (cssgraph: gen_css.py's CSS moves there class by class)
def X(x):
    """a value from a cssgraph value, a number or (not yet ported) CSS text"""
    if isinstance(x, Expr): return x
    if isinstance(x, (int, float)): return I.K(x)
    return _parse(x, lambda n, fb: V(n) if fb is None else var_or(V(n), fb))
def T(x): return alu.text(X(x))
def D(name, x): return f"--{name}: {T(x)};"
def selx(key, n, val, default=None):
    """select() over --key = 0 .. n-1 (val(i) each); the last case is the else branch"""
    return select(V(key), {i: X(val(i)) for i in range(n - 1)}, X(val(n - 1) if default is None else default))
def setofx(b): return I.mod(b + I.fdiv(b, 16) + I.fdiv(b, 256), 16)
def pos(z): return I.ge(z, 1)        # (clamp(0, z, 1) of an integer)
class _State:
    """S.name: the property --name as a value"""
    def __getattr__(self, n): return V(n)
S = _State()
def IF(*arms):
    """if(): arms (property, k, value) (or (query, value)) in order, then the else value"""
    *cases, default = arms
    return cond([(a[0], X(a[1])) if len(a) == 2 else (style(a[0], a[1]), X(a[2])) for a in cases], X(default))
from uarch import STRTAG, STR_LO, STRP_HI, HEAP0, HEAP_HI, OBJTAG, ARRTAG, HP
OP = R.OP; RC = R

image = json.load(open(sys.argv[1])); outp = sys.argv[2]
LK = not FF     # Chrome's lookups, queries and console (below)
K = int(os.environ.get('K', 32)); ISSUE = int(os.environ.get('ISSUE', 2))
ROM, RAMN, WB = image['romSize'], image['ramSize'], 4
BANKN = RAMN // WB; BLKS = (ROM + RAMN) // WB; RB0 = ROM // WB
OUT_BASE, ROWS, COLS = image['outBase'], image['rows'], image['cols']; OUT_SIZE = ROWS * COLS
assert OUT_BASE % 4 == 0 and ROM % 4 == 0
WOFF = M20 = 1 << 20; A15 = 32768
COFF, CPX = (4, 240) if LK else (WOFF, 1)     # a console leaf is CPX x (its code + COFF) px wide: in Chrome the strip's px a character (GLYPH)
NSET, NWAY = 16, 2; NL = NSET * NWAY
CH = 'ABCDEFGHIJKL'[:2 * ISSUE]; sp0 = image['sp0']; CODE0 = image['codeBase']; DB = R.LAYOUT['data_base']
# The RAM trees' properties don't inherit (explicit inherit per node: the restyle stops one level off a write's path,
# ENGINE_NOTES 87).
# STAGE=s[,s2...] (csssim MIDS=... MIDW=<stages + 1> MIDPF=0 MIDIC=0): a fill stage between levels s - 1 and s. A data
# miss above it is filled there in the same pass: two fixed size containers as wide and tall as the missing block's four words
# (anchor-size() of its leaves, the names picked by a style query on the block's high digit), then .fl's line update; the
# stalled instruction re-executes at level s with its latches. Stage j's dirty victim leaves through write set j (CHS[j]).
# The default is one stage at level 16 (K/2; none for K < 4); STAGE=0 for none (BENCHMARKS §22).
STAGES = [int(x) for x in os.environ.get('STAGE', str(K // 2) if K >= 4 and not FF else '0').split(',') if x and x != '0']
CHS = ['MNOPQRST', 'UVWXYZab', 'cdefghij'][:len(STAGES)]; CHS = [c[:2 * ISSUE] for c in CHS]
# Registers (shared/exp/regs, BENCHMARKS §28): RDRS=n spreads #cpu's read-back animations over n nested readers, #rd1 > … >
# #cpu (RDRS=auto: cssgraph.readback.reader_count, 6; default 1: all on #cpu): Chrome's per-frame animation work on an element
# grows as (its moving read-backs) x (its read-backs), but few of the CPU's move in a pass, and 6 readers measured no faster. SHREG=1 (default): every register with a subject in one shared scroller, two to
# a subject (top and left); 0: a scroller per register. MUXFN=L (default 3): the read ports' and the fill stage's leaf names
# as tree lookups of L levels, the lower ones @functions (cssgraph.css.fn_tree); 0: the ports' two-level if() in one
# declaration and a container-query rule per group of 64 blocks in the stage
RDRS = os.environ.get('RDRS'); SHREG = os.environ.get('SHREG', '1') == '1'; MUXFN = int(os.environ.get('MUXFN', '3'))
CHW = CH + ''.join(CHS)

# the FPU's text helpers (the FPU stays text: its error-free transforms must print as written, not simplified)
def eq(x, c): return f"calc(1 - min(1, max(({x}) - ({c}), ({c}) - ({x}))))"     # 1 iff x == c (integers)
def by_op(cases, default):
    """if() on the instruction: {op name: expression}, default for the class's other ops"""
    return "if(" + " ".join(f"style(--op: {OP[o]}): {e};" for o, e in cases.items()) + f" else: {default})"

# the latchable reads and their bits: the fetch (f, and g, its second word, under the same bit), the operands B (x) and C (y),
# a third word (z: RET's return word, a string's length; h: the word after it, under the same bit), a string chunk (p), a fourth
# word (e: an array's element, SETX's C)
LATCH = {"f": 1, "g": 1, "x": 2, "y": 4, "z": 8, "h": 8, "p": 16, "e": 32, "k": 64, "j": 64, "s": 128}
# ---------------- registers: (name, H, OFF), value range [-OFF, H - OFF); the subject's expression at the chain's end
regs = [("rpc", A15, 0, V("pc")), ("rfp", A15, 0, V("fp")), ("optr", 256, 0, V("optr")),
        ("pst", A15, 0, V("pst")), ("steps", 1 << 21, 0, V("steps")), ("halt", 2, 0, V("halt")), ("pend", 8192, 0, V("pend")),
        ("init", 2, 0, 1), ("k", 16, 0, V("nk")), ("par", 2, 0, V("npar")), ("tprev", 65536, 0, V("t"))]
regs += [(f"T{k}", 16384, 0, V(f"T{k}")) for k in range(NL)] + [(f"F{s}", 2, 0, V(f"F{s}")) for s in range(NSET)]
regs += [(f"W{k}_{j}", M20, M20 // 2, V(f"W{k}_{j}")) for k in range(NL) for j in range(4)]
WREGS = [(f"wa{w}{c}", BANKN + 1, 0, V(f"nwa{w}{c}")) for w in range(WB) for c in CHW] + \
        [(f"wd{w}{c}", 1 << 21, 1 << 20, V(f"nwd{w}{c}")) for w in range(WB) for c in CHW]
KN = OUT_SIZE // WB     # the console's cells a bank
WREGS += [(f"wak{w}{c}", KN + 1, 0, V(f"nwak{w}{c}")) for w in range(WB) for c in CH] + \
         [(f"wdk{w}{c}", 2048, 0, V(f"nwdk{w}{c}")) for w in range(WB) for c in CH]     # (a character)
regs += [(f"mv{i}", 2 * M20, M20, None) if FF else (f"mv{i}", M20, M20 // 2, None) for i in range(2 * WB)]
if UI: regs.append(("ccok", 2, 0, None))     # compiled without error: a reader of the compile chain's done anchor, in .ex
regs += [("rLm", 256, 0, V("Lm"))] + [(f"rL{n}", M20, M20 // 2, V(f"L{n}")) for n in LATCH if n != "p"] + \
        [(f"rLp{j}", M20, M20 // 2, V(f"Lp{j}")) for j in range(4)]
# the code cache (csssim.py): user code (code_base .. init) is fetched through ISET direct-mapped lines of its own (line b mod
# ISET), --IT<i> = block + 1 (0: empty), --IW<i>_<word>; a fetch's miss fills it (--pic: the pending miss is a fetch's) and
# prefetches the next line. Data never evicts code, and code isn't written
ISET, _IW = (int(x) for x in os.environ.get('ICACHE', '16,1').split(','))
assert _IW == 1 and ISET % 8 == 0
CODE1 = R.LAYOUT['init'] // 4
regs += [(f"IT{i}", 8192, 0, V(f"IT{i}")) for i in range(ISET)] + [(f"IW{i}_{j}", M20, M20 // 2, V(f"IW{i}_{j}")) for i in range(ISET) for j in range(4)]
regs += [("pic", 2, 0, V("pic"))]
def isel(key, val):
    """select() over a code line --<key>hi * 8 + --<key>lo (two levels of at most 8: an if() costs per entry)"""
    lo = lambda h: selx(f"{key}lo", 8, lambda l: val(8 * h + l))
    return lo(0) if ISET == 8 else select(V(f"{key}hi"), {h: lo(h) for h in range(ISET // 8 - 1)}, lo(ISET // 8 - 1))
def wrote(x, n):
    """1 if .fl or one of the first n fill stages wrote block x back this pass (its leaf holds the old words until the channels
    apply, next pass)"""
    if n == 0: return S.fd * I.eq(x, S.fvb)
    return I.mn(1, I.add(S.fd * I.eq(x, S.fvb), *[V(f"sfd{j}") * I.eq(x, V(f"sfvb{j}")) for j in range(n)]))
# (a block a stage wrote back is stale for the next pass's fill too)
# (FF: held through an idle pass, the second of a frame: Chrome's ports read the new words in it, Firefox's keep the old ones until a pass that executes moves them)
regs += [(n, 2, 0, S.go * e + (1 - S.go) * V(n) if FF else e) for n, e in (("stale", wrote(S.pend - 1, len(STAGES)) * I.mn(1, S.pend)),
                                                                           ("pstale", wrote(S.pend, len(STAGES)) * I.mn(1, S.pend)))]
# NET: the request a waiting NET leaves at the chain's end (the modem iframe's height), and the clock (--t, 600 a second)
# when this request began: a new request takes the time (consecutive words always differ, by the sequence bit, even when
# a read() loop's next NET stalls in the pass the last one completed). NWAIT ticks without an answer give -1 (no gateway:
# a file: URL, a static server). (Counting passes was too slow a clock: a waiting page settles to ~10 passes a second.)
# node.css's page (NODECSS=1) times the NET on a clock of its own, --tn, 60 a second over 1,000 s, and waits 590 s: a
# forwarded GET of a long URL builds its fetch chain first (~50 s at 331 bytes, the square of the length)
TCLK = 'tn' if os.environ.get('NODECSS') == '1' else 't'
NWAIT = 35400 if TCLK == 'tn' else 12000   # 20 s (590 s on node.css's page)
_new = I.mn(1, S.req) * I.eq(S.req, S.rreq)     # (a request, the one this run began)
regs += [("rreq", 524290, 0, S.go * S.req + (1 - S.go) * S.rreq),    # (held on passes that don't run the chain)
         ("rlive", 2, 0, S.go * I.mx(S.rlive, I.mn(1, S.req)) + (1 - S.go) * S.rlive),   # a NET has waited this run
         ("rnt0", 60000, 0, S.go * (_new * S.rnt0 + (1 - _new) * I.mod(V(TCLK), 60000)) + (1 - S.go) * S.rnt0)]
# The machine status's numbers, held between updates, ten a second and at HALT: they are counters, and when one changes Chrome walks
# the whole document for counters (StyleEngine::UpdateCounters), 7.5% of FizzBuzz's run on the page when they changed each pass (ENGINE_NOTES 123)
SHOWN = {"shs": "steps", "shp": "pc", "shf": "fp"} if LK else {}
regs += [(n, 1 << 21 if v == "steps" else A15, 0, IF((S.halt, 1, V(v)), (S.tick, 1, V(v)), V(n))) for n, v in SHOWN.items()]
regs += WREGS
WNAMES = [r[0] for r in WREGS]

# ---------------- #cpu: effective state, frame gate, the fill's victims (all from the registers)
_fresh = S.fresh
_way_has = lambda s, blk: 1 - I.eq(I.fdiv(V(f"T{2 * s}"), 2), blk) - I.eq(I.fdiv(V(f"T{2 * s + 1}"), 2), blk)     # (block blk - 1 not in set s)
cpu = [D("first", 1 - S.init),
       D("pc", S.init * S.rpc + S.first * CODE0), D("fp", S.init * S.rfp + S.first * sp0),
       D("fresh", I.mn(1, abs_(S.t - S.tprev))), *([D("tick", I.mn(1, abs_(I.fdiv(S.t, 60) - I.fdiv(S.tprev, 60))))] if LK else []),
       D("go", (S.ccok * S.run if UI else 1) * I.mn(1, _fresh + I.mn(1, I.mx(0, ISSUE - S.k)))), D("isHALT", S.halt),
       D("chan", ISSUE * S.par + (1 - _fresh) * S.k),
       D("nk", _fresh + (1 - _fresh) * I.mn(ISSUE, S.k + 1)),   # saturates, so frames settle (ENGINE_NOTES 16)
       D("npar", _fresh * (1 - S.par) + (1 - _fresh) * S.par),
       # the fill: block fb into set fs's victim way fv (line fk); a dirty victim (block fvb) is written back
       D("fon", S.go * I.mn(1, S.pend) * (1 - S.stale)), D("fb", I.mx(0, S.pend - 1)),
       D("fs", setofx(S.fb)),
       D("fv", selx("fs", NSET, lambda s: V(f"F{s}"))),
       D("fk", 2 * S.fs + S.fv),
       D("fT", selx("fk", NL, lambda k: V(f"T{k}"))),
       D("dfon", S.fon * (1 - S.pic)), D("ifon", S.fon * S.pic),
       # (no fill when the block is already in its set: a pending miss seen again after its fill, as a register can land a
       # frame late under load, would put it in the other way too, and a lookup that matches both ways neither hits nor
       # misses: the CPU stalls with nothing pending. csssim's passes are atomic, so it never sees one)
       D("fabs", selx("fs", NSET, lambda s: _way_has(s, S.fb + 1))),
       D("fd", S.dfon * S.fabs * I.mod(S.fT, 2)), D("fvb", I.fdiv(S.fT, 2) - 1),
       D("fk1", S.dfon * S.fabs * (S.fk + 1)), D("pend0", (1 - S.fon) * S.pend),
       # a fetch's miss: its line in the code cache, and the next (if absent there, and code)
       D("ik1", S.ifon * (I.mod(S.fb, ISET) + 1)), D("igb", S.fb + 1),
       D("igblo", I.mod(S.igb, 8)), D("igbhi", I.mod(I.fdiv(S.igb, 8), ISET // 8)),
       D("igp", isel("igb", lambda i: I.eq(V(f"IT{i}"), V("igb") + 1))),
       D("ig1", S.ifon * pos(CODE1 - S.igb) * (1 - S.igp) * (I.mod(S.igb, ISET) + 1)),
       # the prefetch: block fb + 1 into its set's victim way (line gk), if absent there and the victim is clean
       D("gs", setofx(S.fb + 1)), D("gv", selx("gs", NSET, lambda s: V(f"F{s}"))), D("gk", 2 * S.gs + S.gv),
       D("gT", selx("gk", NL, lambda k: V(f"T{k}"))),
       D("gabs", selx("gs", NSET, lambda s: _way_has(s, S.fb + 2))),
       D("gk1", S.dfon * (1 - S.pstale) * S.gabs * (1 - I.mod(S.gT, 2)) * pos(BLKS - 1 - S.fb) * (S.gk + 1))]
cpu += [D(f"fwd{w}", selx("fk", NL, lambda k, w=w: V(f"W{k}_{w}"))) for w in range(WB)]
cpu += [D(f"Lb{n}", I.mod(I.fdiv(S.rLm, b), 2)) for n, b in LATCH.items()]
HOT = range(R.LAYOUT["data_base"] // 4, (R.LAYOUT["data_base"] + 2048) // 4)     # the blocks runs mostly read: globals, strings, code (read ports, below)

# ---------------- reads: a word through the cache. For read n of address A: block b, word u, set z, hits h (way 0) and
# H (way 1), each one if() over the set comparing that way's tag, and the word v (set, then way, then word).
# In Chrome (LK) an if() over the set calls an @function per set, which compares the tags and gives the word: Chrome reads every token of
# an if(), the untaken branches' too, but a function's body only when it is called (ENGINE_NOTES 121). There --tg<n> is the tag to find,
# 2 b + 2 (a dirty line's --T is one more), a word that isn't cached reads as MISS, which no machine word is (|v| < 2^19), and the
# lookups of a line (p, l, and the write's, w) give the way, --H<n>, or 2 for a miss
MISS, FNS = 600000, []     # (FNS: the @function rules)
def per_set(n, name, body):
    """if()'s arms over read n's set, each calling --<name><set>(), whose result is body(set)"""
    rules = [f"@function --{name}{s}() {{ result: {body(s)}; }}" for s in range(NSET)]
    if rules[0] not in FNS: FNS.extend(rules)
    return " ".join(f"style(--q{n}: {s}): --{name}{s}();" for s in range(NSET - 1)) + f" else: --{name}{NSET - 1}()"
def in_way(n, s, val, miss):
    """val(line) for the line of set s that holds read n's block, clean or dirty; else miss"""
    hit = lambda k: f"style(--T{k}: var(--tg{n})) or style(--T{k}: calc(var(--tg{n}) + 1))"
    return f"if({hit(2 * s)}: {val(2 * s)}; {hit(2 * s + 1)}: {val(2 * s + 1)}; else: {miss})"
def address(n, A):
    """--tg<n>, --u<n> and --q<n> of address A (the set, setofx(b), from the tag: b = tg / 2 - 1)"""
    A, t = X(A), V(f"tg{n}")
    return [D(f"tg{n}", 2 * I.fdiv(A, 4) + 2), D(f"u{n}", I.mod(A, 4)), D(f"q{n}", I.mod(t / 2 - 1 + I.fdiv(t - 2, 32) + I.fdiv(t - 2, 512), 16))]
def blk(n): return V(f"tg{n}") / 2 - 1 if LK else V(f"b{n}")
def latch_arm(n, reg): return f"style(--lat: 1) and style(--Lb{n}: 1): var(--{reg}); " if n in LATCH else ""
def lookup(n, A):
    if LK: return address(n, A) + [f"--H{n}: if({per_set(n, f'H{n}', lambda s: in_way(n, s, lambda k: k % 2, 2))});"]
    A, b = X(A), V(f"b{n}")
    hit = lambda way: selx(f"q{n}", NSET, lambda s: I.eq(I.fdiv(V(f"T{2 * s + way}"), 2), b + 1))
    return [D(f"b{n}", I.fdiv(A, 4)), D(f"u{n}", I.mod(A, 4)), D(f"q{n}", setofx(b)), D(f"h{n}", hit(0)), D(f"H{n}", hit(1))]
def word(n, k): return selx(f"u{n}", 4, lambda j: V(f"W{k}_{j}"))
def word2(n, k): return cond([(style(V(f"u{n}"), 0), V(f"W{k}_1"))], V(f"W{k}_3"))     # the word after an even one
# A stalled instruction's operands are kept (latches: registers rL<n>, valid if bit n of rLm) for its re-execution as the
# next pass's first instruction (--lat: 1 until the first commit), so it needs only its written line resident at the end
# (csssim.py: without them three blocks in one set evicted each other forever). The write's own lookup (w) isn't latched.
def latched(n, e, reg=None): return cond([(style(V("lat"), 1) & style(V(f"Lb{n}"), 1), V(reg or f"rL{n}"))], X(e))
def way_word(n, w):
    """the word w(k) of read n's line: its set's way 1 if --H<n>, else way 0"""
    return selx(f"q{n}", NSET, lambda s: cond([(style(V(f"H{n}"), 1), w(2 * s + 1))], w(2 * s)))
def gate(need):
    """a read's first arm in Chrome when what needs it is one flag: 0 without a lookup (a constant operand's, an integer's length)"""
    m = re.fullmatch(r'(calc\()?(1 - )?var\(--(\w+)\)\)?', T(X(need)))
    return f"style(--{m.group(3)}: {1 if m.group(2) else 0}): 0; " if m else ""
def read(n, A, need="1"):
    if LK: return address(n, A) + [f"--v{n}: if({gate(need)}{latch_arm(n, f'rL{n}')}{per_set(n, f'R{n}', lambda s: in_way(n, s, lambda k: T(word(n, k)), MISS))});"]
    return lookup(n, A) + [D(f"v{n}", latched(n, way_word(n, lambda k: word(n, k))))]
def missx(n):
    if LK and n not in "wpl": return pos(V(f"v{n}") - (MISS - 1))     # (a latched word is none)
    m = pos(V(f"H{n}") - 1) if LK else 1 - V(f"h{n}") - V(f"H{n}")
    return m * (1 - V("lat") * V(f"Lb{n}")) if n in LATCH else m
LOOKUP = ("tg", "u", "q", "H") if LK else ("b", "u", "q", "h", "H")
READS = ("f", "x", "y", "z", "e", "k", "s", "w", "p", "r", "l")      # (r: the map's word, l: MCMP's second line; neither latched)
def read_pair(n, A, m, need="1"):
    """read n of an even address A and the word after it (latch m)"""
    if LK: return read(n, A, need) + [f"--v{m}: if({latch_arm(m, f'rL{m}')}{per_set(n, f'R{m}', lambda s: in_way(n, s, lambda k: T(word2(n, k)), 0))});"]
    return read(n, A) + [D(f"v{m}", latched(m, way_word(n, lambda k: word2(n, k))))]

def line_read(n, A):
    """a whole line through lookup n: --<n>w0 .. 3 (p: --pw0 .. 3, latched like PRINT's; l isn't latched)"""
    words = lambda j: way_word(n, lambda k: V(f"W{k}_{j}"))
    return lookup(n, A) + [D(f"{n}w{j}", latched(n, words(j), f"rL{n}{j}") if n in LATCH else words(j)) for j in range(4)]
def pick(n, ix):
    """word var(--<ix>) (0 .. 3) of line n"""
    return selx(ix, 4, lambda j: V(f"{n}w{j}"))
def commit(n, wx):
    """a write's commit, in Chrome: .c's rule for the set (--wz) gives each of its 8 words and 2 tags the new value or the old. --wx: the word
    written (4 * way + u), which takes --wval, or 8 + way: the words of that way with --wm<j>, which take --wv<j>; --wh: the way, whose tag is --nT"""
    return [D("wx", wx), f"--wh: var(--H{n});", D("nT", V(f"tg{n}") + 1)]
def _new_line(n, word_case):
    """the written set's 8 new words (word_case(way, j): the cases that write word j of that way) and 2 tags"""
    if LK: return commit(n, 8 + V(f"H{n}"))
    d = []
    for i in range(8):
        way, j = divmod(i, 4)
        d.append(D(f"n{i}", cond(word_case(way, j), selx(f"q{n}", NSET, lambda s: V(f"W{2 * s + way}_{j}")))))
    for way in range(2):
        d.append(D(f"nT{way}", cond([(style(V(f"H{n}"), way), 2 * V(f"b{n}") + 3)], selx(f"q{n}", NSET, lambda s: V(f"T{2 * s + way}")))))
    return d
def write_line(n, val, en, k):
    """a write through lookup n of words u<n> .. u<n> + k - 1 of its line, word j taking val(j) (k may be 0: nothing)"""
    u = V(f"u{n}")
    d = [D(f"wm{j}", I.and_(I.le(u, j), I.gt(u + X(k), j))) for j in range(4)]
    d += [D(f"wv{j}", val(j)) for j in range(4)]
    d += _new_line(n, lambda way, j: [(style(V(f"H{n}"), way) & style(V(f"wm{j}"), 1), V(f"wv{j}"))])
    return d + [D("wz", V("ok") * X(en) * (V(f"q{n}") + 1))]
# a write of value V through lookup n (a read of the same address, or the write's own): the set's 8 new words and 2 tags,
# and --wz = set + 1, which picks the commit rule on .c (0: no write, as on a stall). V2: also the next word (an even address;
# --w2 = 1 when it is written)
def write(n, V_, en="1", V2=None):
    d = [D("wval", V_)] + ([D("wval2", V2)] if V2 is not None else [])
    H, u = V(f"H{n}"), V(f"u{n}")
    if LK:
        if V2 is not None: d += [D(f"wm{j}", I.eq(u, j - j % 2)) for j in range(4)] + [f"--wv{j}: var(--{'wval2' if j % 2 else 'wval'});" for j in range(4)]
        return d + commit(n, 4 * H + u if V2 is None else IF((S.w2, 1, 8 + H), 4 * H + u)) + [D("wz", V("ok") * X(en) * (V(f"q{n}") + 1))]
    d += _new_line(n, lambda way, j: [(style(H, way) & style(u, j), V("wval"))] +
                   ([(style(V("w2"), 1) & style(H, way) & style(u, j - 1), V("wval2"))] if V2 is not None and j % 2 else []))
    return d + [D("wz", V("ok") * X(en) * (V(f"q{n}") + 1))]

# ---------------- instruction classes: (ops, reads [(name, address, the ops needing it or None for all)], write (address
# or None to reuse read `reuse`, value, reuse, enable) or None, next registers {pc, fp, steps, pst}). A class is one rule on .x.
xB, yC = "var(--xB)", "var(--yC)"
A_ = alu.reg('A')
# operands B and C: constant (o >= 768: o - 896, and from 1016 the specials, cc_ref.kval) or a cell's value (read x / y)
OPND = [f"--{n}: {alu.css(e)};" for n, e in alu.OPND]
BINOPS = ['MOD', 'ADD', 'SUB', 'MUL', 'LT', 'EQ', 'LE', 'GT', 'GE', 'NE', 'DIV']    # the suite's most frequent first
XBACK = 512                    # a SETX's pst: its probe found the chunk full, so the arr class's trap (setx), from its first step
ENT = image.get('entries') or json.load(open(os.path.join(ROOT, 'compiler', 'lib.json')))['entries']
TRAPOFF, HS = R.TRAPOFF, R.LAYOUT['heap_size']
def kv(o, n):
    """operand o's value: a constant, or read n's word"""
    return alu.css(alu.opval(o, f'v{n}'))
OPNDA = [f"--{n}: {alu.css(e)};" for n, e in alu.OPNDA]
# A trap writes its frame one word per execution (csssim.py): with n arguments, step s (pst, but SETP's first is in its probe)
# writes argument n - 1 - s at F + n - s, and step n the return word at F, fp = F, pc = the routine (tr: a trap's execution,
# tlast: its last). ARGS(s): the argument step s writes
pcv, fpv, A_v, opv, xv, yv = V("pc"), V("fp"), V("A"), V("op"), alu.xB, alu.yC
userv = I.ge(pcv, CODE0)
def opis(*ops): return sum(I.eq(opv, OP[o]) for o in ops)
def opinx(lo, hi): return I.inrange(opv, OP[lo], OP[hi])
by_opx = alu.by_op
# A trap writes its frame one word per execution (csssim.py): with n arguments, step s (pst, but SETP's first is in its probe)
# writes argument n - 1 - s at F + n - s, and step n the return word at F, fp = F, pc = the routine (tr: a trap's execution,
# tlast: its last). ARGS(s): the argument step s writes
def trap(tr, s, n, F, args, retw):
    return [D("tr", tr), D("ts", s), D("tlast", S.tr * I.eq(S.ts, X(n))), D("tF", F),
            D("taddr", I.mod(S.tF + X(n) - S.ts, 32768)), D("tval", IF((S.tlast, 1, retw), args))]
# The dynamic operators (cc_ref.dyn_fast): two integers here (a result in range, not -0), DEQ / DNE identities, DLEQ / DLNE
# that and null == undefined and booleans as 1 / 0; a string's + to the cat class; anything else traps to the library, its
# frame at TRAPDEF, and returns to the instruction with pst WBACK, which moves the routine's value (read z) into A
DYNOPS = list(R.DYNOPS)
TRAPDEF, WBACK = R.TRAPDEF, R.WBACK
# A string's + (no array or object, pst 0) goes to the cat class: pst CAT0 from the next execution (dcat)
CATT, CAT0 = 1024, 2048
_anyao = _or(alu.isarr(xv), alu.isobj(xv), alu.isarr(yv), alu.isobj(yv), alu.isdbl(xv), alu.isdbl(yv),
             alu.isfun(xv), alu.isfun(yv))     # (a double or a function too: the library)
# the comparisons user code makes (D... and J...) and the jumps: fast (the machine decides) and the condition (alu.py)
CMP_PRE = [D(n, e) for n, e in alu.CMP_PRE]
# NUMLIT A, word1 (a number literal: A its cache, a global): A read as x; defined, it stays (written back as it is); undefined, the library's
# numlit parses the string word1 (the trap's arguments: word1, 0) and the instruction moves its value into A; word1 >= 16 (a function
# expression's value) always traps
DYNC = DYNOPS + ['NUMLIT']
DYN_PRE = (OPND + CMP_PRE + [D("aA", alu.oaddr(I.mod(A_v, 1024))), D("dwb", I.eq(S.pst, WBACK)), D("dnl", opis('NUMLIT')),
                             D("dr", by_opx({o: alu.DR[o] for o in list(alu.DR)[:-1]}, alu.DR['DNEG'])),
                             D("dok", by_opx({o: alu.DOK[o] for o in DYNC[:-1]}, alu.DOK[DYNC[-1]])),
                             D("dcat", opis('DADD') * (1 - I.mn(1, S.pst)) * (1 - S.dok) * S.cqs * (1 - _anyao)),
                             D("dval", by_opx({o: alu.DVAL[o] for o in DYNC[:-1]}, alu.DVAL[DYNC[-1]]))] +
           trap((1 - S.dwb) * I.mn(1, S.pst + (1 - S.dok) * (1 - S.dcat)), S.pst, 2, I.mod(fpv + TRAPDEF, 32768),
                IF((S.dnl, 1, IF((S.pst, 0, 0), S.vg)), (S.pst, 0, yv), xv), TRAPDEF * 8192 + pcv / 2))
DYN_NX = {'pc': IF((S.dcat, 1, pcv), (S.tr, 0, pcv + 2), (S.tlast, 1, by_opx({**{o: ENT[R.TRAPS[o]] for o in DYNOPS}, 'NUMLIT': ENT['numlit']}, 0)), pcv),
          'fp': IF((S.tlast, 1, S.tF), fpv), 'steps': S.steps + 1 - S.tr + S.tlast - S.dcat,
          'pst': IF((S.dcat, 1, CAT0), (S.tr, 0, 0), (S.tlast, 1, 0), S.pst + 1)}
# the collector's map of block starts (cc_ref.MAP): a block's word and bit, and the word with the bit set
pst = "var(--pst)"
MAPB = R.MAP
def mapword(base): return MAPB + I.fdiv(X(base) - HEAP0, 128)
def mapbitv(base): return pow_(2, I.mod(I.fdiv(X(base) - HEAP0, 8), 16))
def mapset(v_, bit):
    v_, bit = X(v_), X(bit)
    return v_ + bit * (1 - I.mod(round_(v_ / bit, mode='down'), 2))     # (bit set: unchanged)
# The cat class (DADD with pst >= CATT; csssim.Sim.cat): pst CAT0 + k: k 0 HP += nw (the heap full: the ROM's
# gccat through a trap, pst CATT + its step), 1 the header and the length, 2 + i the characters from i (a line of them, from X or
# from Y: to the end of the source, of the written line, of a string's line; the NUL with the last if it fits), n + 2 the NUL,
# n + 3 the map's bit, n + 4 A. Reads: x, y; z, e: X's and Y's length words (strings); k, j: HP and GCLIM; line p: a string's
# characters; r: the map's word
def ndig(v_):
    """the length of integer v_'s decimal form"""
    v_ = X(v_)
    return alu.neg(v_) + 1 + sum(I.ge(abs_(v_), 10 ** d) for d in range(1, 6))
def numch(v_, g):
    """character g of number v_'s decimal form"""
    v_, g = X(v_), X(g)
    ng = alu.neg(v_) * I.eq(g, 0)
    return ng * 45 + (1 - ng) * (48 + I.mod(round_(abs_(v_) / pow_(10, ndig(v_) - 1 - g), mode='down'), 10))
_aA = D("aA", alu.oaddr(A_v))
CAT_PRE = OPND + [_aA, D("cX", alu.catv(xv)), D("cY", alu.catv(yv)), D("csx", alu.isstr(S.cX)), D("csy", alu.isstr(S.cY)),
    D("cla", IF((S.csx, 1, S.vz), ndig(S.cX))), D("clb", IF((S.csy, 1, S.ve), ndig(S.cY))),
    D("ctn", S.cla + S.clb), D("cnw", I.fdiv(S.ctn + 10, 8) * 8), D("cfull", I.ge(S.vk + S.cnw - S.vj - HS, 1)),
    D("ck", S.pst - CAT0), D("cbase", HEAP0 + S.vk - S.cnw),
    # the characters from i = k - 2: of X (i < la), or of Y from i - la; a chunk of cc to the written line's end (uw), X's or Y's end
    # and a string's line's end (up); cnul: the NUL too
    D("ci", S.ck - 2), D("cfx", I.ge(S.cla - S.ci, 1)), D("cj", S.ci - (1 - S.cfx) * S.cla),
    D("cvv", IF((S.cfx, 1, S.cX), S.cY)), D("cvs", IF((S.cfx, 1, S.csx), S.csy)), D("clv", IF((S.cfx, 1, S.cla), S.clb)),
    D("cin", I.ge(S.ck - 1, 1) * I.ge(S.ctn - S.ci, 1)),
    D("cc", I.mx(0, I.mn(S.clv - S.cj, 4 - S.uw, 4 - S.cvs * S.up))),
    D("cnul", S.cin * I.eq(S.ci + S.cc, S.ctn) * I.ge(4 - S.uw - S.cc, 1))] + \
    [D(f"cq{j}", clamp(0, j - S.uw + S.up, 3)) for j in range(4)] + \
    trap(I.ge(CAT0 - S.pst, 1) + I.eq(S.pst, CAT0) * S.cfull, I.ge(CAT0 - S.pst, 1) * (S.pst - CATT),
         2, I.mod(fpv + R.TRAPDEF, 32768), IF((S.ts, 0, yv), xv), R.TRAPDEF * 8192 + pcv / 2) + [
    D("cnull", (1 - S.tr) * I.eq(S.ci, S.ctn)), D("cmap", (1 - S.tr) * I.eq(S.ci, S.ctn + 1)), D("clast", (1 - S.tr) * I.eq(S.ci, S.ctn + 2)),
    D("cmw", mapword(S.cbase)), D("cmb", mapbitv(S.cbase)),
    D("caddr", IF((S.tr, 1, S.taddr), (S.ck, 0, HP), (S.ck, 1, S.cbase), (S.cin, 1, S.cbase + 2 + S.ci), (S.cnull, 1, S.cbase + 2 + S.ctn),
                  (S.cmap, 1, S.cmw), S.aA)),
    D("ckk", IF((S.ck, 1, 2), (S.cin, 1, S.cc + S.cnul), 1))]
def cat_val(j):
    r = j - S.uw
    ch = I.ge(S.cc - r, 1) * IF((S.cvs, 1, pick('p', f'cq{j}')), numch(S.cvv, S.cj + r))
    hdr = [-2 - S.cnw, S.ctn, 0, 0][j]
    return IF((S.tr, 1, S.tval), (S.ck, 0, S.vk + S.cnw), (S.ck, 1, hdr), (S.cin, 1, ch), (S.cnull, 1, 0), (S.cmap, 1, mapset(S.vr, S.cmb)),
              S.cbase + 2 - STRTAG)
CAT_NX = {'pc': IF((S.clast, 1, pcv + 2), (S.tlast, 1, ENT['gccat']), pcv), 'fp': IF((S.tlast, 1, S.tF), fpv),
          'steps': S.steps + S.clast + S.tlast,
          'pst': IF((S.clast, 1, 0), (S.tlast, 1, 0), (S.tr, 1, CATT + S.ts + 1), S.pst + IF((S.cin, 1, S.cc + S.cnul), 1))}
_rx, _ry = ("x", S.aB, 1 - S.kB), ("y", S.aC, 1 - S.kC)
CAT_CLASS = dict(ops=[], pre=CAT_PRE,
                 reads=[_rx, _ry, ("z", I.mod(S.cX + STRTAG - 1, 32768), S.csx), ("e", I.mod(S.cY + STRTAG - 1, 32768), S.csy),
                        ("k", HP, 1), ("r", S.cmw, S.cmap)],
                 lines=[("p", I.mod(S.cvv + STRTAG + S.cj, 32768), S.cin * S.cvs * (1 - S.tr))],
                 pair={'k': 'j'}, write=(S.caddr, None, None, 1), wline=(S.ckk, cat_val), nx=CAT_NX,
                 deps={'z': [('x', None)], 'e': [('y', None)], 'p': [('x', None), ('y', None), ('z', None)]})
# GETX / SETX: X the array (B / A), Y the index (C / B); z its length and h its ptr (the words before and at its value's address,
# read only for an array); e the element (GETX, inside the length) or C (SETX)
kvx = alu.opval
ARR_PRE = OPND + OPNDA + [
    D("X", by_opx({'GETX': kvx('B', 'vx')}, kvx('A', 'vx'))), D("Y", by_opx({'GETX': kvx('C', 'vy')}, kvx('B', 'vy'))),
    D("xarr", (1 - I.mn(1, S.pst)) * alu.isarr(S.X)),
    D("xin", S.xarr * I.ge(S.Y + 1, 1) * I.ge(S.vz - S.Y, 1)),
    D("E", by_opx({'GETX': S.xin * S.ve + (1 - S.xin) * R.UNDEF}, kvx('C', 've'))),
    D("xhand", I.eq(S.pst, 0) * alu.isobj(S.X) * I.mn(1, alu.smi(S.Y) + alu.own(S.Y)))] + \
    trap((1 - S.xhand) * by_opx({'GETX': 1 - S.xarr * alu.smi(S.Y)}, 1 - S.xin), I.mod(S.pst, XBACK), by_opx({'GETX': 2}, 3),     # (GETX: no array and an integer index: the library)
         by_opx({'GETX': S.aA}, I.mod(fpv + TRAPOFF, 32768)),
         by_opx({'GETX': IF((S.ts, 0, S.Y), S.X)}, IF((S.ts, 0, S.E), (S.ts, 1, S.Y), S.X)),
         by_opx({'GETX': (A_v - 256) * 8192}, TRAPOFF * 8192) + (pcv + 2) / 2)
ARR_NX = {'pc': IF((S.xhand, 1, pcv), (S.tr, 0, pcv + 2), (S.tlast, 1, by_opx({'GETX': ENT['getx']}, ENT['setx'])), pcv),
          'fp': DYN_NX['fp'], 'steps': S.steps + 1 - S.tr + S.tlast - S.xhand,
          'pst': IF((S.xhand, 1, I.mod(S.X + OBJTAG, 32768)), (S.tr, 0, 0), (S.tlast, 1, 0), S.ts + 1)}
# GETP / SETP / NEW. A probe reads the pair at q (z: the key, h: the value): pst the pair's address, 0 the object's first. The
# case oc: GETP 1 done (the value or 0), 2 the next pair, 3 a string's (the library's getps: its frame at A, no arguments);
# SETP 3 a trap's execution (pst 1 ... 3, or the first: a full chunk),
# 4 the new pair (pst: its address + 1; the terminator is written), 5 not an object, 6 the key's value, 7 the new pair's
# terminator, 8 the next pair; NEW 9 the heap is full (the collector, NEW again), 10 one of its four writes (pst 0 the key word, 1
# A, 2 the map's bit, 3 HP); 11 SETX's chunk is full (back to the arr class's trap: pst XBACK). GETX and SETX come here (cls_of,
# pst a pair's address) for an object with a number or the program's own string as its key, and probe as GETP and SETP do
oq = S.oq
_oc = lambda *ks: sum(I.eq(S.oc, k) for k in ks)
OBJ_PRE = OPND + OPNDA + [
    D("O", by_opx({'GETP': kvx('B', 'vx'), 'GETX': kvx('B', 'vx')}, kvx('A', 'vx'))), D("ob", alu.isobj(S.O)),
    D("okey", by_opx({'GETX': alu.s20(kvx('C', 'vy') + STRTAG), 'SETX': alu.s20(kvx('B', 'vy') + STRTAG)}, DB + S.C)),
    D("sst", opis('SETP') * I.mn(1, S.pst) * I.ge(HEAP0 - S.pst, 1)),
    D("oq", by_opx({'NEW': HP}, I.mn(1, S.pst) * (S.pst - I.mod(S.pst, 2)) + (1 - I.mn(1, S.pst)) * I.mod(S.O + OBJTAG, 32768))),
    D("ohit", I.eq(S.vz, S.okey)),
    D("oend", I.eq(S.vz, 0) + by_opx({'SETP': 1, 'SETX': 1}, 0) * I.ge(-OBJTAG - S.vz, 1)),     # (SETP / SETX: a prototype's link ends the keys too)
    D("onext", alu.neg(S.vz) * I.mod(S.vz + OBJTAG, 32768) + (1 - alu.neg(S.vz)) * (oq + 2)),
    D("oc", by_opx({'GETP': 1 + S.ob * (1 - S.ohit - S.oend) + 2 * alu.isstr(S.O), 'GETX': 1 + S.ob * (1 - S.ohit - S.oend),
                    'NEW': 10 - I.eq(S.pst, 0) * I.ge(S.vz - S.vh - (HS - 8), 1)},
                   IF((S.sst, 1, 3), (S.sodd, 1, 4), (S.ob, 0, 5), (S.ohit, 1, 6), (S.oend, 1, 3 + 4 * S.oroom + 8 * (1 - S.oroom) * opis('SETX')), 8))),
    D("sodd", opis('SETP') * (1 - S.sst) * I.mod(S.pst, 2) + opis('SETX') * I.mod(S.pst, 2)),
    D("oroom", I.ge(6 - I.mod(oq - HEAP0, 8), 1)), D("V", by_opx({'SETX': kvx('C', 've')}, kvx('B', 'vy'))),
    D("omw", mapword(HEAP0 + S.vz))] + \
    trap(I.eq(S.oc, 3), S.sst * S.pst, by_opx({'GETP': 0}, 3), by_opx({'GETP': S.aA}, I.mod(fpv + TRAPOFF, 32768)),
         IF((S.ts, 0, S.V), (S.ts, 1, S.okey), S.O),
         by_opx({'GETP': (A_v - 256) * 8192 + (pcv + 2) / 2}, TRAPOFF * 8192 + (pcv + 2) / 2)) + [
    D("oaddr", IF((S.oc, 1, S.aA), (S.oc, 3, S.taddr), (S.oc, 4, oq), (S.oc, 6, oq + 1), (S.oc, 7, oq + 2), (style(S.oc, 9) | style(S.oc, 11), S.aA),
                  (S.pst, 0, HEAP0 + S.vz), (S.pst, 1, S.aA), (S.pst, 2, S.omw), HP)),
    D("oval", IF((S.oc, 1, S.ob * S.ohit * S.vh + (1 - S.ob * S.ohit) * R.UNDEF), (S.oc, 3, S.tval), (S.oc, 4, S.okey), (S.oc, 6, S.V),
                 (S.oc, 7, S.vz), (S.oc, 9, (A_v - 256) * 8192 + pcv / 2), (S.pst, 0, 0), (S.pst, 1, S.vz + HEAP0 - OBJTAG),
                 (S.pst, 2, mapset(S.vr, mapbitv(HEAP0 + S.vz))), S.vz + 8)),
    D("oen", IF((style(S.oc, 2) | style(S.oc, 5) | style(S.oc, 8) | style(S.oc, 11), 0), 1)), D("w2", I.eq(S.oc, 4)),
    D("odone", _oc(1, 4, 5, 6) + I.eq(S.oc, 10) * I.eq(S.pst, 3)),
    D("ojump", S.tlast + I.eq(S.oc, 9))]
OBJ_NX = {'pc': IF((S.odone, 1, pcv + 2), (S.ojump, 1, IF((S.oc, 9, ENT['gcnew']), by_opx({'GETP': ENT['getps']}, ENT['setp']))), pcv),
          'fp': IF((S.ojump, 1, IF((S.oc, 9, S.aA), S.tF)), fpv),
          'steps': S.steps + S.odone + S.ojump,
          'pst': IF((style(S.oc, 2) | style(S.oc, 8), S.onext), (S.oc, 7, S.oq + 1), (S.oc, 3, IF((S.tlast, 1, 0), S.ts + 1)),
                    (S.oc, 10, IF((S.pst, 3, 0), S.pst + 1)), (S.oc, 11, XBACK), 0)}
# KIND A, B, k: k (--kk) picks the test of B (cc_ref.KINDS): its kind's code, string, array, object, array or object, a string
# not the program's own, its decimal length, any reference, a heap string
_isstr, _isarr, _isobj, _isfun, _isdbl = alu.isstr(xv), alu.isarr(xv), alu.isobj(xv), alu.isfun(xv), alu.isdbl(xv)
_nul, _tru, _fal = I.eq(xv, R.NULL), I.eq(xv, R.TRUE), I.eq(xv, R.FALSE)
KINDE = select(V("kk"), dict(enumerate([
    _isstr + 2 * _isarr + 3 * _isobj, _isstr, _isarr, _isobj, _isarr + _isobj, _isstr * (1 - alu.own(xv)), ndig(xv), alu.isref(xv),
    _isstr * I.ge(xv, HEAP0 - STRTAG),
    # typeof: its name, BSTRS[BS_TYPE + type code] (cc_ref.typecode)
    R.BSTRV(R.BS_TYPE) + 12 * (4 * _isstr + _isarr + _isobj + _nul + 2 * (_tru + _fal) + 5 * _isfun
                               + 3 * (1 - _isstr - _isarr - _isobj - _nul - I.eq(xv, R.UNDEF) - _tru - _fal - _isfun)),
    alu.special(xv), alu.smi(xv), _isdbl, _isfun])),
    alu.smi(xv) + I.eq(xv, R.INF) + I.eq(xv, R.NINF) + I.eq(xv, R.NAN) + I.eq(xv, R.MZERO) + _isdbl)     # (num)
# JZ / JNZ / NOT: 0 and the empty string are false (a string's length, the word before its address: read z, only for a string);
# in user code also false, null, undefined, NaN and -0 (the specials from FALSE on)
_tz = V("tz")
FALSY = [D("tz", V("tstr") * I.eq(V("vz"), 0) + (1 - V("tstr")) * (I.eq(xv, 0) + userv * I.ge(xv, R.FALSE)))]
# A class's rule evaluates all its declarations whether an instruction needs them or not, and a read costs a cache lookup,
# so each class reads only what its instructions read: x (B), y (C), z (a third word), w (the written word's set)
_jc = V("jc")
CLASSES = {
    'alu': dict(ops=BINOPS, pre=OPND + [_aA], reads=[_rx, _ry],
                write=(V("aA"), by_opx({o: alu.BINE[o] for o in BINOPS[:-1]}, alu.BINE[BINOPS[-1]]), None, 1), nx={'pc': pcv + 2}),
    'mov': dict(ops=['MOV', 'NEG', 'LOADK', 'GETFP', 'KIND'], pre=OPND[0:1] + OPND[2:3] + OPND[4:5] + [_aA, D("kk", V("C") - 896)],
                reads=[("x", V("aB"), (1 - V("kB")) * (1 - opis('LOADK') - opis('GETFP')))],
                write=(V("aA"), by_opx({'MOV': xv, 'LOADK': V("vg"), 'GETFP': fpv, 'KIND': KINDE}, alu.s20(-xv)), None, 1), nx={'pc': pcv + 2}),
    # JLT ... JLNE in user code: two integers (and the identities of JEQ ... JLNE) here (CMP_FAST); else --jho hands off to the
    # jtrap class (pst CATT), which calls the library's jcmp; the runtime library's jumps compare raw words
    'jump': dict(ops=['JMP', 'JNE', 'JLT', 'JGE', 'JLE', 'JGT', 'JEQ', 'JLEQ', 'JLNE', 'JNLT', 'JNGT', 'JNLE', 'JNGE', 'HALT'], pre=OPND + CMP_PRE +
                 [D("juser", userv), D("jcr", by_opx({'JMP': 1, **{f'J{o}': alu.BINE[o] for o in ('LT', 'GT', 'LE', 'GE', 'EQ')}}, alu.BINE['NE'])),
                  D("jok", by_opx({o: alu.JFAST[o] for o in list(alu.JFAST)[:-1]}, alu.JFAST['JNGE'])),
                  D("jcu", by_opx({o: alu.JCOND[o] for o in list(alu.JCOND)[:-1]}, alu.JCOND['JNGE'])),
                  D("jho", V("juser") * opinx('JLT', 'JNGE') * (1 - V("jok"))),
                  D("jc", cond([(style(V("juser"), 1) & style(V("jok"), 1), V("jcu"))], V("jcr")))],
                 reads=[("x", V("aB"), (1 - V("kB")) * opinx('JLT', 'JNGE')), ("y", V("aC"), (1 - V("kC")) * opinx('JLT', 'JNGE'))],
                 write=None,
                 nx={'pc': by_opx({'HALT': pcv, 'JMP': 2 * A_v}, cond([(style(V("jho"), 1), pcv)], _jc * 2 * A_v + (1 - _jc) * (pcv + 2))),
                     'steps': V("steps") + 1 - V("jho"), 'pst': V("jho") * CATT}),
    'test': dict(ops=['JZ', 'JNZ'], pre=OPND[0:1] + OPND[2:3] + OPND[4:5] + [D("tstr", _isstr)] + FALSY +
                 [D("jc", by_opx({'JZ': _tz}, 1 - _tz))],
                 reads=[_rx, ("z", I.mod(xv - 1, 32768), V("tstr"))], write=None,
                 nx={'pc': _jc * 2 * A_v + (1 - _jc) * (pcv + 2)}, deps={'z': [('x', None)]}),
    # CALL A, off: the return word (off * 8192 + the return address / 2) at fp + off, fp += off, pc = 2 A (code targets and return
    # addresses count instruction pairs). RET B: B over the return word
    # (the caller's slot for the value), fp -= off. NOT A, B (reads a string's length, z, as JZ does). TENTER A: CALL A with
    # off TRAPOFF and the return address pst + 2 (PRINT's trap, through pstub)
    'call': dict(ops=['CALL', 'RET', 'NOT', 'TENTER'], pre=OPND[0:1] + OPND[2:3] + OPND[4:5] + [_aA, D("tstr", opis('NOT') * _isstr)] + FALSY,
                 reads=[("x", V("aB"), (1 - opis('CALL') - opis('TENTER')) * (1 - V("kB"))),
                        ("z", by_opx({'NOT': I.mod(xv - 1, 32768)}, fpv), opis('RET') + V("tstr"))],
                 write=(by_opx({'CALL': I.mod(fpv + V("vg"), 32768), 'NOT': V("aA"), 'TENTER': I.mod(fpv + TRAPOFF, 32768)}, fpv),
                        by_opx({'CALL': V("vg") * 8192 + (pcv + 2) / 2, 'NOT': _tz + userv * (R.FALSE - 2 * _tz),
                                'TENTER': TRAPOFF * 8192 + (V("pst") + 2) / 2}, xv), None, 1),
                 nx={'pc': by_opx({'CALL': 2 * A_v, 'RET': 2 * I.mod(V("vz"), 8192), 'TENTER': 2 * A_v}, pcv + 2),
                     'fp': by_opx({'CALL': fpv + V("vg"), 'RET': fpv - I.fdiv(V("vz"), 8192), 'TENTER': fpv + TRAPOFF}, fpv),
                     'pst': by_opx({'RET': WBACK * I.eq(I.fdiv(V("vz"), 8192), TRAPDEF)}, 0)},
                 deps={'z': [('x', ['NOT'])]}),
    # LDI A, B, C: A = mem[B + C] (z); STI A, B, C: mem[A + B] = C (z: A's value). The runtime library's raw memory
    'mem': dict(ops=['LDI', 'STI'], pre=OPND + OPNDA + [D("zA", alu.opval('A', 'vz'))],
                reads=[_rx, _ry, ("z", by_opx({'LDI': I.mod(xv + yv, 32768)}, V("aA")), by_opx({'LDI': 1}, 1 - V("kA")))],
                write=(by_opx({'LDI': V("aA")}, I.mod(V("zA") + xv, 32768)), by_opx({'LDI': V("vz")}, yv), None, 1),
                nx={'pc': pcv + 2}, deps={'z': [('x', ['LDI']), ('y', ['LDI'])]}),
    'dyn': dict(ops=DYNC, pre=DYN_PRE, reads=[("x", IF((S.dnl, 1, S.aA), S.aB), (1 - (1 - S.dnl) * S.kB) * (1 - S.dwb)),
                                              ("y", S.aC, (1 - S.kC) * (1 - S.dwb) * (1 - S.dnl)),
                                              ("z", I.mod(fpv + TRAPDEF, 32768), S.dwb)],
                write=(IF((S.tr, 1, S.taddr), S.aA), IF((S.tr, 1, S.tval), (S.dwb, 1, S.vz), S.dval), None,
                       1 - S.dcat),                 # (the hand-off to the cat class writes nothing)
                nx=DYN_NX),
    'arr': dict(ops=['GETX', 'SETX'], pre=ARR_PRE,
                reads=[("x", by_opx({'GETX': S.aB}, S.aA), by_opx({'GETX': 1 - S.kB}, 1 - S.kA)),
                       ("y", by_opx({'GETX': S.aC}, S.aB), by_opx({'GETX': 1 - S.kC}, 1 - S.kB)),
                       ("z", I.mod(S.X - (ARRTAG + 1), 32768), S.xarr),
                       ("e", by_opx({'GETX': I.mod(S.vh + S.Y, 32768)}, S.aC), by_opx({'GETX': S.xin}, 1 - S.kC))],
                pair={'z': 'h'},
                write=(IF((S.tr, 1, S.taddr), by_opx({'GETX': S.aA}, I.mod(S.vh + S.Y, 32768))), IF((S.tr, 1, S.tval), S.E), None, 1 - S.xhand),
                nx=ARR_NX, deps={'z': [('x', None)], 'e': [('z', ['GETX']), ('y', ['GETX'])]}),
    'obj': dict(ops=['GETP', 'SETP', 'NEW'], pre=OBJ_PRE,
                reads=[("x", by_opx({'GETP': S.aB, 'GETX': S.aB}, S.aA), by_opx({'GETP': 1 - S.kB, 'GETX': 1 - S.kB, 'NEW': 0}, 1 - S.kA)),
                       ("y", by_opx({'GETX': S.aC}, S.aB), by_opx({'SETP': 1 - S.kB, 'SETX': 1 - S.kB, 'GETX': 1 - S.kC}, 0)),
                       ("e", S.aC, opis('SETX') * (1 - S.kC)),
                       ("z", S.oq, by_opx({'GETP': S.ob, 'SETP': S.ob * (1 - S.sst)}, 1)),
                       ("r", S.omw, opis('NEW') * I.eq(S.pst, 2))],
                pair={'z': 'h'},
                write=(S.oaddr, S.oval, None, S.oen, S.V),
                nx=OBJ_NX, deps={'z': [('x', ['GETP', 'SETP'])]}),
}
JTRAP_CLASS = dict(ops=[], pre=OPND + trap(1, S.pst - CATT, 2, I.mod(fpv + TRAPOFF, 32768), IF((S.ts, 0, yv), xv), TRAPOFF * 8192 + (pcv + 2) / 2),
                   reads=[_rx, _ry], write=(S.taddr, S.tval, None, 1),
                   nx={'pc': IF((S.tlast, 1, ENT['jcmp']), pcv), 'fp': IF((S.tlast, 1, S.tF), fpv),
                       'steps': S.steps + S.tlast, 'pst': IF((S.tlast, 1, 0), S.pst + 1)})
def first_miss(acc):
    """the block of the first missing access (dependency order) among [(name, mask)], -1 for none"""
    e = I.K(-1)
    for n, m in reversed(acc): e = m * missx(n) * blk(n) + (1 - m * missx(n)) * e
    return e
def need(ops):
    """1 if the instruction needs an access: ops None (all), a value, or a list of opcodes"""
    return I.K(1) if ops is None else opis(*ops) if isinstance(ops, (list, tuple)) else X(ops)
def nexts(nx, done="1"):
    # (Chrome: --nfp and --npst follow fp and pst down the chain, so a class that keeps them declares nothing)
    return [D("npc", nx.get('pc', V("pc") + 2 * X(done)))] + ([] if LK and 'fp' not in nx else [D("nfp", nx.get('fp', V("fp")))]) + [
            D("nsteps", nx.get('steps', V("steps") + X(done)))] + ([D("npst", nx['pst'])] if 'pst' in nx else [])
cls_rules = {}
def build_class(c, k):
    """reads (single words, after them lines: (name, address, need)), then the write; a latched read is kept only if the reads
    its address came from (deps) were good"""
    d, acc = list(k.get('pre', [])), []
    for n, A, ops_n in k['reads']:
        d += read_pair(n, A, k['pair'][n], need(ops_n)) if n in k.get('pair', {}) else read(n, A, need(ops_n)); acc.append((n, need(ops_n)))
    for n, A, ops_n in k.get('lines', []): d += line_read(n, A); acc.append((n, need(ops_n)))
    # good: this read hit and so did every read its address came from, transitively (csssim stops at the first miss, so it
    # never keeps a read whose address came from a missed one: e from z from x, with x missing, z and e read garbage that
    # can hit; e kept that way was the bank sample's wrong ops[i] on 2026-10-24)
    good = {}
    for n, _, _ in k['reads'] + k.get('lines', []):
        g = 1 - missx(n)
        for m, ops_m in k.get('deps', {}).get(n, []):
            g = g * (1 - need(ops_m) * ((1 - good[m]) if k.get('deps', {}).get(m) else missx(m)))
        good[n] = g
    # (what a stall leaves for the next pass, --hm and --mb, is worked out only on a stall)
    stalled = (lambda e: IF((S.ok, 1, 0), e)) if LK else lambda e: e
    d.append(D("hm", stalled(I.add(1 if LK else 1 - S.mf, *[LATCH[n] * g for n, g in good.items() if n in LATCH]))))
    if k['write']:
        A, Vw, reuse, en = k['write'][:4]
        if reuse is None: d += lookup("w", A); acc.append(("w", need(None if str(en) == "1" else en))); wn = "w"
        else: wn = reuse
        d += write_line(wn, k['wline'][1], en, k['wline'][0]) if 'wline' in k else write(wn, Vw, en, *k['write'][4:])
    d += [D("ok", 1 - I.mn(1, I.add(*[m * missx(n) for n, m in acc])) if acc else 1), D("mb", stalled(first_miss(acc)))] + nexts(k['nx'])
    if c == 'jump': d += [D("nstop", opis('HALT'))] + ([] if LK else [D("nhalt", opis('HALT'))])
    if c == 'net': d += [D("ok", (1 - I.mn(1, (1 - S.kB) * missx('x') + missx('w'))) * S.nok),      # (replaces the generic --ok: it waits)
                         D("req", (1 - S.ok * S.nfin) * (1 - (1 - S.kB) * missx('x')) * (1 + I.mod(S.xB, 524288)))]
    cls_rules[c] = (k['ops'], d)
for c, k in CLASSES.items():
    if c != 'alu': build_class(c, k)          # (the alu class's opcodes come last: only the runtime library uses them)

# 'out': PRINT B, PRINTK (the value in word1) and PUTC B, as gen_css.py's print service: up to 4 console cells per execution,
# one per bank; a string chunk ends at its block (the block's line must be cached), at a NUL (the value is out) or a newline
# (taken); until the value is out the instruction repeats (npc = pc) and --pst carries the position. Output needs the pass's
# write set free. A = separator * 2 (rc_ref SEP) + 8 for a + chain's piece; a special prints its name (a built-in string). PRINT of an array or an object (ptrap)
# prints nothing here: it jumps to pstub with its own address in pst (TENTER, then the library's ptrap)
pv = S.pv
isputc = opis('PUTC')
_putc = lambda e, other: IF((opv, OP['PUTC'], e), other)
_sep = I.fdiv(I.mod(A_v, 8), 2)
pr = OPND + read("x", S.aB) + [
    D("mx", (1 - S.kB) * (1 - opis('PRINTK')) * missx("x")),
    D("pv", by_opx({'PRINTK': S.vg}, xv)),
    D("prLN", I.eq(_sep, 2)), D("prSP", I.eq(_sep, 1)),
    D("ptrap", opis('PRINT') * (alu.isarr(pv) + alu.isobj(pv) + alu.isdbl(pv) + alu.isfun(pv))),
    D("pp", pv + STRTAG + alu.special(pv) * (R.BSTR + 1 - 12 * R.SPV0 - STRTAG + 11 * pv
                                             + 12 * I.ge(I.mod(A_v, 16), 8) * I.eq(pv, R.MZERO))),       # (a special: its name; a + chain's piece's -0: "0")
    D("isStr", (1 - isputc) * I.inrange(S.pp, STR_LO, STRP_HI - 1)),
    D("isNum", 1 - S.isStr),
    D("pq", I.mn(1, S.pst) * S.pst + (1 - I.mn(1, S.pst)) * S.pp),
    D("pdone", S.isStr * I.eq(S.pq, STR_LO)), D("pj0", I.mod(S.pq, 4))]
pr += lookup("p", S.pq)
pr += [D(f"pw{j}", latched("p", way_word("p", lambda k, j=j: V(f"W{k}_{j}")), f"rLp{j}")) for j in range(4)]
pr.append(D("hm", 1 - S.mf + 2 * (1 - missx("x")) + 16 * (1 - missx("p")) * (1 - S.mx)))
pr += [D("mpp", S.isStr * (1 - S.pdone) * missx("p")),
       D("pa", abs_(pv)), D("pneg", alu.neg(pv)),
       D("pL", 1 + sum(I.ge(S.pa, 10 ** dd) for dd in range(1, 6))),
       D("ptot", S.isNum * (S.pneg + S.pL) + S.prSP),
       D("pbase", (1 - S.isStr) * S.pst)]          # (a number's characters out so far)
for i in range(4):
    g = V(f"pg{i}")
    inum, ineg = I.ge(S.pneg + S.pL - g, 1), I.ge(S.pneg - g, 1)
    digit = I.mod(round_(S.pa / pow_(10, S.pneg + S.pL - 1 - g), mode='down'), 10)
    pr += [D(f"pg{i}", S.pbase + i),
           D(f"pnb{i}", S.isNum * (ineg * 45 + (inum - ineg) * (48 + digit)) + (1 - S.isStr) * S.prSP * I.eq(g, S.ptot - 1) * 32)]
for i in range(4):
    inb = I.ge(4 - S.pj0 - i, 1); pb = V(f"pb{i}")
    pr += [D(f"pb{i}", inb * sum(I.eq(S.pj0 + i, j) * V(f"pw{j}") for j in range(4))),
           D(f"pc{i}", inb * (1 - I.eq(pb, 0)) * (1 - I.eq(pb, 10))),
           D(f"pr{i}", S.pc0 if i == 0 else V(f"pr{i - 1}") * V(f"pc{i}"))]
pr += [D("pe", (1 - S.pdone) * (S.pr0 + S.pr1 + S.pr2 + S.pr3)),
       D("pvE", I.ge(4 - S.pj0 - S.pe, 1)),
       D("pbE", sum(I.eq(S.pe, i) * V(f"pb{i}") for i in range(4))),
       D("ptNul", S.pdone + (1 - S.pdone) * S.pvE * I.eq(S.pbE, 0)),
       D("ptNL", (1 - S.pdone) * S.pvE * I.eq(S.pbE, 10)),
       # the console banks this pass has written (cw, a mask): the run of free ones from optr's (pf) takes a chunk, cut there
       # (pcut: a string's characters, or its separator, past it; a number's, by pf alone)
       ] + [D(f"pfr{j}", 1 - I.mod(round_(S.cw / pow_(2, I.mod(S.optr + j, 4)), mode='down'), 2)) for j in range(4)] + [
       D("pf", S.pfr0 * (1 + S.pfr1 * (1 + S.pfr2 * (1 + S.pfr3)))),
       D("pcut", S.isStr * (I.ge(S.pe - S.pf, 1) + I.eq(S.pe, S.pf) * S.ptNul * S.prSP)),
       D("pn0", _putc(1 - I.eq(pv, 10), S.isStr * (S.pe + S.ptNul * S.prSP) + (1 - S.isStr) * clamp(0, S.ptot - S.pbase, 4))),
       D("pn", _putc(S.pn0, S.pcut * I.mn(S.pe, S.pf) + (1 - S.pcut) * I.mn(S.pn0, S.pf))),
       D("pfin", _putc(1, S.isStr * (1 - S.pcut) * S.ptNul + (1 - S.isStr) * I.ge(S.pbase + I.mn(4, S.pf) + 1 - S.ptot, 1))),
       D("pnl", _putc(I.eq(pv, 10), S.isStr * (1 - S.pcut) * (S.ptNL + S.ptNul * S.prLN) + (1 - S.isStr) * S.pfin * S.prLN)),
       D("npst", IF((S.ptrap, 1, pcv), S.isStr * (S.pcut * (S.pq + I.mn(S.pe, S.pf)) + (1 - S.pcut) * (1 - S.ptNul) * (S.pq + S.pe + S.ptNL))
                    + (1 - S.isStr) * (1 - S.pfin) * (S.pbase + S.pn))),
       # nothing fits this pass: the chain stops (no fill)
       D("pblk", (1 - S.ptrap) * _putc(I.ge(S.pn0 - S.pf, 1), (1 - I.mn(1, S.pn)) * (1 - S.pfin) * (1 - S.pnl)))]
for i in range(4):
    ch = S.isStr * (V(f"pr{i}") * V(f"pb{i}") + I.eq(S.pe, i) * S.ptNul * S.prSP * (1 - S.pcut) * 32) + (1 - S.isStr) * I.ge(S.pn - i, 1) * V(f"pnb{i}")
    pr.append(D(f"pch{i}", _putc(pv, ch) if i == 0 else ch))
pr += [D("ok", (1 - I.mn(1, S.mx + S.mpp)) * (1 - S.pblk)),
       D("mb", S.mx * blk('x') + (1 - S.mx) * (S.mpp * blk('p') + (1 - S.mpp) * -1))]
pr += nexts({'pc': IF((S.ptrap, 1, ENT['pstub']), pcv + 2 * S.pfin), 'steps': S.steps + I.mx(S.pfin, S.ptrap)})
# cell i of the chunk goes to optr + i, bank (optr + i) mod 4 (OUT_BASE is a multiple of 4)
pr += [D("pout", S.ok * (1 - S.ptrap)),
       D("ncw", sum((1 << w) * I.mx(I.mod(I.fdiv(S.cw, 1 << w), 2), V(f"dp{w}")) for w in range(WB))),
       D("noptr", _mod(S.pnl * (round_((S.optr + S.pn) / COLS, mode='down') + 1) * COLS + (1 - S.pnl) * (S.optr + S.pn), OUT_SIZE))]
for w in range(WB):
    pi = V(f"pi{w}")
    pr += [D(f"pi{w}", I.mod(w - S.optr, 4)), D(f"dp{w}", I.ge(S.pn - pi, 1)),
           D(f"nwA{w}", V(f"dp{w}") * (I.fdiv(_mod(S.optr + pi, OUT_SIZE), 4) + 1)),
           D(f"nwD{w}", sum(I.eq(pi, i) * V(f"pch{i}") for i in range(4)))]
cls_rules['out'] = (['PRINT', 'PRINTK', 'PUTC'], pr)
# ---------------- the runtime's primitives (cc_ref.OPN's comment; csssim.py has them execution by execution). --pst holds the
# progress; MCPY's and MCMP's families take a line per execution (write_line: words u .. u + k - 1 of the write's line; line
# reads p, latched like PRINT's, and l, not latched: it is the one read that can miss last). The map's word (read r) isn't
# latched either: the execution that reads it writes it, so a miss there fills the written line
# ALLOC A, n, k: pst = the phase (cc_ref.AP_*): 0 HP += the words (the heap full: the trap, CATT + its step: galloc, then
# ALLOC again), 1 the header's line, 2 a string's NUL past it, 3 the map's bit, 4 A. Each phase re-derives the block from HP
AL_PRE = OPND + OPNDA + [
    D("ak", S.C - 896),
    D("anw", 8 * round_((xv + IF((S.ak, 0, 3), (S.ak, 1, 4), (S.ak, 4, 8), 0)) / 8, mode='up')),
    D("afull", I.eq(S.pst, 0) * pos(S.vk + S.anw - S.vj - HS)),
    D("abase", HEAP0 + S.vk - pos(S.pst) * S.anw),
    D("amw", mapword(S.abase)), D("amb", mapbitv(S.abase)), D("amap", mapset(S.vr, S.amb)),
    D("ares", IF((S.ak, 0, S.abase + 2 - STRTAG), (S.ak, 1, S.abase + 3 + ARRTAG), (S.ak, 4, S.abase + 4 - R.DBLTAG), S.abase)),
    D("anext", IF((S.pst, 0, IF((S.ak, 2, 4), (S.ak, 3, 3), 1)), (S.pst, 1, 3 - I.eq(S.ak, 0) * pos(xv - 1)), (S.pst, 2, 3), 4))] + \
    trap(pos(S.pst - (CATT - 1)) + S.afull, pos(S.pst - (CATT - 1)) * (S.pst - CATT), 1, S.aA, S.anw, (A_v - 256) * 8192 + pcv / 2) + [
    D("adone", (1 - S.tr) * I.eq(S.pst, 4)),
    D("aaddr", IF((S.tr, 1, S.taddr), (S.pst, 0, HP), (S.pst, 1, S.abase), (S.pst, 2, S.abase + 2 + xv), (S.pst, 3, S.amw), S.aA)),
    D("akk", 1 + 3 * (1 - S.tr) * I.eq(S.pst, 1))]
def alloc_val(j):
    hdr = [-2 - S.anw - I.eq(S.ak, 1) - 2 * I.eq(S.ak, 4), xv, 0, I.eq(S.ak, 1) * (S.abase + 4)][j]
    return IF((S.tr, 1, S.tval), (S.pst, 0, S.vk + S.anw), (S.pst, 1, hdr), (S.pst, 2, 0), (S.pst, 3, S.amap), S.ares)
TRAP_NX = lambda routine, done: {'pc': IF((S.tlast, 1, routine), (V(done), 1, pcv + 2), pcv),
                                 'fp': IF((S.tlast, 1, S.tF), fpv), 'steps': S.steps + S.tlast + V(done)}
NEWCLASSES = {}
# CALLV A, off: x the callee (fp + off), l its block's first line [hdr code meta env] when it is a function: one whose meta is A
# (or A - 32: a this given to one that doesn't use it; cc_ref callv_end) is entered (the return word over x); an inner one's
# (meta + 16) first takes an execution (pst 0 -> 2) to put its env (lw3) in its local 1, past the A % 32 parameters; anything
# else traps to callv (frame at TRAPOFF, its argument x)
# (gdl, gdc, gs (inner), gb (the env's execution): pooled names, the fdig class's)
CV_PRE = [D("gdl", alu.isfun(S.vx)), D("gs", S.gdl * pos(64 - S.lw2) * pos(I.mod(S.lw2, 32) - 15)),
          D("gdc", S.gdl * (I.eq(S.lw2 - 16 * S.gs, A_v) + I.eq(S.lw2 - 16 * S.gs + 32, A_v)) * (I.eq(S.pst, 0) + I.eq(S.pst, 2))),
          D("gb", S.gdc * S.gs * I.eq(S.pst, 0))] + \
    trap(1 - S.gdc, S.pst, 1, I.mod(fpv + TRAPOFF, 32768), S.vx, TRAPOFF * 8192 + (pcv + 2) / 2)
_entered = style(S.tr, 0) & style(S.gb, 0)
NEWCLASSES['callv'] = dict(ops=['CALLV'], pre=CV_PRE,
    reads=[("x", I.mod(fpv + S.vg, 32768), 1)], lines=[("l", I.mod(S.vx + R.FUNTAG - 1, 32768), S.gdl)],
    write=(IF((S.tr, 1, S.taddr), (S.gb, 1, I.mod(fpv + S.vg + 2 + I.mod(A_v, 32), 32768)), I.mod(fpv + S.vg, 32768)),
           IF((S.tr, 1, S.tval), (S.gb, 1, S.lw3), S.vg * 8192 + (pcv + 2) / 2), None, 1),
    nx={'pc': IF((_entered, 2 * S.lw1), (S.tlast, 1, ENT['callv']), pcv),
        'fp': IF((_entered, fpv + S.vg), (S.tlast, 1, S.tF), fpv),
        'steps': S.steps + (1 - S.tr) * (1 - S.gb) + S.tlast,
        'pst': IF((S.tr, 0, 2 * S.gb), (S.tlast, 1, 0), S.pst + 1)},
    deps={'l': [('x', None)]})
NEWCLASSES['alloc'] = dict(ops=['ALLOC'], pre=AL_PRE,
    reads=[_rx, ("k", HP, 1), ("r", S.amw, (1 - S.tr) * I.eq(S.pst, 3))], pair={'k': 'j'},
    write=(S.aaddr, None, None, 1), wline=(S.akk, alloc_val),
    nx=dict(TRAP_NX(ENT['galloc'], 'adone'), pst=IF((S.tr, 1, IF((S.tlast, 1, 0), CATT + S.ts + 1)), (S.adone, 1, 0), S.anext)))
# APUSH 0, x, v (the ROM's push routine's first instruction): pst 0 the element at ptr + len (no array, or a full one: on to the
# next instruction), 1 len + 1, 2 the length over the return word at fp, and return (as RET). The array's first line [hdr cap len
# ptr] is line p; z the return word
NEWCLASSES['apush'] = dict(ops=['APUSH'], pre=OPND + [
    D("uarr", alu.isarr(xv)), D("uok", S.uarr * pos(S.pw1 - S.pw2)), D("ufall", I.eq(S.pst, 0) * (1 - S.uok)),
    D("uaddr", IF((S.pst, 0, I.mod(S.pw3 + S.pw2, 32768)), (S.pst, 1, I.mod(xv - 1, 32768)), fpv)),
    D("uval", IF((S.pst, 0, yv), (S.pst, 1, S.pw2 + 1), S.pw2))],
    reads=[_rx, _ry, ("z", fpv, I.eq(S.pst, 2))],
    lines=[("p", I.mod(xv - 3, 32768), S.uarr)],
    write=(S.uaddr, S.uval, None, 1 - S.ufall),
    nx={'pc': IF((S.ufall, 1, pcv + 2), (S.pst, 2, 2 * I.mod(S.vz, 8192)), pcv),
        'fp': IF((S.pst, 2, fpv - I.fdiv(S.vz, 8192)), fpv),
        'steps': S.steps + S.ufall + I.eq(S.pst, 2), 'pst': IF((S.ufall, 1, 0), (S.pst, 0, 1), (S.pst, 1, 2), 0)},
    deps={'p': [('x', None)]})
# MCPY / MUPPER / MLOWER A, B, C: C words from B to A; MFILL A, B, C: B into C words at A; NPUT A, B: B's digits at A. pst: the words
# done; k words an execution (to the end of the run, of A's line and, copying, of B's line)
def declen(x, pa, pn, pl):
    """--pa = |x|, --pn = x < 0, --pl = its digits: x in decimal is pn + pl characters"""
    x = X(x)
    return [D(pa, abs_(x)), D(pn, alu.neg(x)), D(pl, 1 + sum(I.ge(V(pa), 10 ** dd) for dd in range(1, 6)))]
def mcpy_val(j):
    c = V(f"mc{j}")
    inr = pos(c - S.mlo + 1) * pos(S.mlo + 26 - c)
    g = S.mo + j - S.uw; ng = pos(S.mpn - g)
    nch = ng * 45 + (1 - ng) * (48 + I.mod(round_(S.mpa / pow_(10, S.mpn + S.mpl - 1 - g), mode='down'), 10))
    return S.isn * nch + S.ifl * xv + S.icp * (c + S.mdl * inr)
NEWCLASSES['mcpy'] = dict(ops=['MCPY', 'MUPPER', 'MLOWER', 'MFILL', 'NPUT'], pre=OPND + OPNDA + [D("zA", kvx('A', 'vz')),
    D("mo", S.pst), D("isn", opis('NPUT')), D("ifl", opis('MFILL')), D("icp", 1 - S.isn - S.ifl),
    D("mlo", IF((opv, OP['MUPPER'], 97), 65)),
    D("mdl", IF((opv, OP['MUPPER'], -32), (opv, OP['MLOWER'], 32), 0))] + declen(xv, "mpa", "mpn", "mpl") + [
    D("mn", S.isn * (S.mpn + S.mpl) + (1 - S.isn) * yv),
    D("mk", I.mx(0, I.mn(S.mn - S.mo, 4 - S.uw, 4 - S.icp * S.up))),
    D("mdone", pos(S.mo + S.mk - S.mn + 1))] +
    [D(f"mi{j}", clamp(0, j - S.uw + S.up, 3)) for j in range(4)] + [D(f"mc{j}", pick('p', f'mi{j}')) for j in range(4)],
    reads=[_rx, ("y", S.aC, (1 - S.kC) * (1 - opis('NPUT'))), ("z", S.aA, 1 - S.kA)],
    lines=[("p", I.mod(xv + S.mo, 32768), S.icp * pos(S.mn - S.mo))],
    write=(I.mod(S.zA + S.mo, 32768), None, None, pos(S.mk)), wline=(S.mk, mcpy_val),
    nx={'pc': pcv + 2 * S.mdone, 'steps': S.steps + S.mdone, 'pst': (1 - S.mdone) * (S.mo + S.mk)},
    deps={'p': [('x', None)]})
# MCMP / MFEQ / MFREF A, B, C: A = the first i < A where B[i] differs from C[i] / equals C / refers into the from-space at C, else
# A (a line of B, line p, and for MCMP of C, line l, per execution; pst: the words done). MWALK A, B, C: the offset from B of
# the first [len][bytes][0] string of length A, or of the first at or past C (a string per execution, read e: its length word)
def isfref(w, flo):
    """word w refers into the from-space at flo (any kind of reference, by its tag)"""
    return I.mn(1, sum(pos(w + lo - flo) * pos(flo + HS + hi - w) for lo, hi in
                       ((OBJTAG + 1, -OBJTAG), (STRTAG - 1, -STRTAG), (-ARRTAG - 2, ARRTAG), (R.DBLTAG - 3, -R.DBLTAG),
                        (R.FUNTAG, -R.FUNTAG), (R.ENVTAG, -R.ENVTAG))))
isw = opis('MWALK')
NEWCLASSES['mcmp'] = dict(ops=['MCMP', 'MFEQ', 'MFREF', 'MWALK'], pre=OPND + OPNDA + [D("zA", kvx('A', 'vz')), D("mo", S.pst),
    D("mk", I.mx(0, I.mn(S.zA - S.mo, 4 - S.up, 4 - opis('MCMP') * S.ul)))] +
    [D(f"mi{j}", clamp(0, j + S.up, 3)) for j in range(4)] + [D(f"mj{j}", clamp(0, j + S.ul, 3)) for j in range(4)] +
    [D(f"mc{j}", pick('p', f'mi{j}')) for j in range(4)] +
    [D(f"mh{j}", pos(S.mk - j) * IF((opv, OP['MCMP'], 1 - I.eq(V(f"mc{j}"), pick('l', f'mj{j}'))),
                                     (opv, OP['MFEQ'], I.eq(V(f"mc{j}"), yv)), isfref(V(f"mc{j}"), yv))) for j in range(4)] +
    [D("mr0", 1 - S.mh0)] + [D(f"mr{j}", V(f"mr{j - 1}") * (1 - V(f"mh{j}"))) for j in range(1, 4)] +
    [D("me", I.mn(S.mk, S.mr0 + S.mr1 + S.mr2 + S.mr3)),
     # MWALK: live (B + o < C), a hit (the length word is A), the next string's offset
     D("mlive", pos(yv - xv - S.mo)), D("mhit", S.mlive * I.eq(S.ve, S.zA)), D("mnext", S.mo + S.ve + 2),
     D("mdone", IF((opv, OP['MWALK'], I.mn(1, 1 - S.mlive + S.mhit + pos(xv + S.mnext - yv + 1))),
                   I.mx(pos(S.mk - S.me), pos(S.mo + S.mk - S.zA + 1)))),
     D("mres", IF((opv, OP['MWALK'], S.mo + S.mlive * (1 - S.mhit) * (S.ve + 2)), S.mo + S.me))],
    reads=[_rx, _ry, ("z", S.aA, 1 - S.kA), ("e", I.mod(xv + S.mo, 32768), isw * S.mlive)],
    lines=[("p", I.mod(xv + S.mo, 32768), (1 - isw) * pos(S.zA - S.mo)),
           ("l", I.mod(yv + S.mo, 32768), opis('MCMP') * pos(S.zA - S.mo))],
    write=(S.aA, S.mres, None, S.mdone),
    nx={'pc': pcv + 2 * S.mdone, 'steps': S.steps + S.mdone, 'pst': (1 - S.mdone) * IF((opv, OP['MWALK'], S.mnext), S.mo + S.mk)},
    deps={'p': [('x', None)], 'e': [('x', None)]})
# NET A, B (net/server.js and net/device.py have the protocol): a stall without a miss until every modem part's answer to
# the word B has come. Part j's answer R = valid + 2 seq + 4 value is a slot's scroll offset (slot j / 2; scrollLeft for an
# even j, scrollTop for an odd one), read by the scroll timeline --nans<j> on #cpu; it counts when it is valid and its seq
# is the word's bit 0 (the lib alternates it). While it waits, the class leaves --req = 1 + word for the chain's end (the
# register rreq: the modems' extra height, the request). Then it runs once per write (--pst): each part's answer d
# unpacked into its two bytes, RBUF0 … RBUF(2P-1) (byte k: (d >> 8k) & 255 if d >> 16 > k, else -1: cc_ref.netw), then
# part 0's answer into A, which completes it
from net_slot import SLOT, NW
NETSHOW = os.environ.get('NETSHOW') == '1'      # a demo page: the modems show, with their request and answers
NP = R.LAYOUT['net_parts']
NS = (NP + 1) // 2      # modems: each document answers two parts, on its slot's two axes
NETTL = ["rreq", "rlive"] + [f"nans{j}" for j in range(NP)]     # the timelines the modems and #cpu share (scoped at body)
NET_PRE = OPND[0:1] + OPND[2:3] + OPND[4:5] + [_aA, D("nws", I.mod(xv, 2)), D("nfin", I.eq(S.pst, 2 * NP)),
           D("ntime", pos(I.mod(V(TCLK) - S.rnt0, 60000) - (NWAIT - 1)))]
for j in range(NP):
    nans = V(f"nans{j}")
    NET_PRE += [D(f"nd{j}", I.fdiv(nans, 4)), D(f"nm{j}", I.mod(nans, 2) * I.eq(I.mod(I.fdiv(nans, 2), 2), S.nws))]
_nm = V("nm0")
for j in range(1, NP): _nm = _nm * V(f"nm{j}")
NET_PRE += [D("nmatch", _nm), D("nok", I.mn(1, S.nmatch + S.ntime)),
            # this execution's write: byte pst (part pst / 2, byte pst mod 2), part 0's answer on the last
            D("nsel", selx("pst", 2 * NP + 1, lambda i: S.nd0 if i == 2 * NP else
                           pos(I.fdiv(V(f"nd{i // 2}"), 65536) - i % 2) * (I.mod(I.fdiv(V(f"nd{i // 2}"), 256 ** (i % 2)), 256) + 1) - 1)),
            D("nval", S.nmatch * S.nsel - (1 - S.nmatch) * S.ntime)]
NEWCLASSES['net'] = dict(ops=['NET'], pre=NET_PRE, reads=[_rx],
                         write=(S.nfin * S.aA + (1 - S.nfin) * (R.RBUF0 + S.pst), S.nval, None, 1),
                         nx={'pc': pcv + 2 * S.nfin, 'steps': S.steps + S.nfin, 'pst': (1 - S.nfin) * (S.pst + 1)})
# The FPU (cc_ref FLOPS / FVOPS; the runtime library's only): calc() computes in IEEE doubles within one declaration, so the
# operands' doubles and the result are written out inline in each declaration that needs them (a registered <integer> keeps 6
# digits across var(): only the words and small integers cross). B and C: a scratch line (the constants FSCR ...: their line at
# fpu_base), a boxed double (its number line: lines p and l), or the number itself (an integer, or the specials NaN, +-Infinity,
# -0). FLOPS write the line at A (a scratch line, or A's value: z) from the result's flags, exponent and mantissa; FVOPS write A
FB_ = R.LAYOUT['fpu_base']
def fopnd(o, val, ln):
    """operand o's (B / C) line flag, line address and kind/sign declarations: --f<ln>l (a line), --f<ln>a, --f<ln>k (0 finite from
    the line, 1 zero, 2 infinite, 3 NaN, 4 the integer itself), --f<ln>s (the sign)"""
    w = [f"var(--{ln}w{j})" for j in range(4)]
    sc = f"calc(var(--k{o}) * clamp(0, var(--{o}) - {896 + R.FSCR - 1}, 1) * clamp(0, {896 + R.FSCR + R.NFLINES} - var(--{o}), 1))"
    return [f"--f{ln}c: {sc};", f"--f{ln}l: min(1, calc(var(--f{ln}c) + {T(alu.isdbl(X(val)))}));",
            f"--f{ln}a: if(style(--f{ln}c: 1): calc({FB_} + 4 * (var(--{o}) - {896 + R.FSCR})); else: mod({val} + {R.DBLTAG}, 32768));",
            f"--f{ln}k: if(style(--f{ln}l: 1): calc({eq(f'abs({w[0]})', 1)} + 2 * {eq(f'abs({w[0]})', 3000)} + 3 * {eq(w[0], 4000)});"
            f" else: calc(4 - 3 * {eq(val, R.MZERO)} - 2 * ({eq(val, R.INF)} + {eq(val, R.NINF)}) - {eq(val, R.NAN)}));",
            f"--f{ln}s: if(style(--f{ln}l: 1): sign({w[0]}); else: calc(1 - 2 * ({eq(val, R.MZERO)} + {eq(val, R.NINF)})));"]
def fdouble(ln, val):
    """the operand's double, inline (from its line's words, or the integer / special)"""
    w = [f"var(--{ln}w{j})" for j in range(4)]
    fin = f"calc(var(--f{ln}s) * ({w[1]} * pow(2, 36) + {w[2]} * pow(2, 18) + {w[3]}) * pow(2, abs({w[0]}) - 1152))"
    return (f"if(style(--f{ln}k: 4): {val}; style(--f{ln}k: 0): {fin}; style(--f{ln}k: 1): calc(var(--f{ln}s) * 0);"
            f" style(--f{ln}k: 2): calc(var(--f{ln}s) * infinity); else: NaN)")
FX, FY = fdouble('p', xB), fdouble('l', yC)
def _split(a): return f"calc((134217729 * ({a})) - ((134217729 * ({a})) - ({a})))"
def _tplo(a, b):
    ah, bh = _split(a), _split(b); al, bl = f"calc(({a}) - {ah})", f"calc(({b}) - {bh})"
    return f"calc(((({ah}) * ({bh}) - ({a}) * ({b})) + ({ah}) * ({bl}) + ({al}) * ({bh})) + ({al}) * ({bl}))"
_FCV = {'pi': 'pi', 'e': 'e', 'ln2': 'log(2)', 'ln10': 'log(10)', 'log2e': 'calc(log(e) / log(2))', 'log10e': 'calc(log(e) / log(10))',
        'sqrt2': 'sqrt(2)', 'sqrt1_2': 'sqrt(0.5)'}
FLR = {'FLD': f"calc({FX})", 'FADD': f"calc(({FX}) + ({FY}))", 'FSUB': f"calc(({FX}) - ({FY}))", 'FMUL': f"calc(({FX}) * ({FY}))",
       'FDIV': f"calc(({FX}) / ({FY}))", 'FMOD': f"rem({FX}, {FY})", 'FPOW': f"pow({FX}, {FY})", 'FSQRT': f"sqrt({FX})",
       'FFLOOR': f"round(down, {FX})", 'FCEIL': f"round(up, {FX})", 'FROUND': f"round(nearest, {FX})", 'FTRUNC': f"round(to-zero, {FX})",
       'FABS': f"abs({FX})", 'FTPLO': _tplo(FX, FY),
       'FSCALE': f"calc(({FX}) * pow(2, round(down, {yC} / 2)) * pow(2, {yC} - round(down, {yC} / 2)))",
       'FP10': f"pow(10, {yC})", 'FCONST': "if(" + " ".join(f"style(--yC: {i}): {_FCV[n]};" for i, n in enumerate(R.FCONSTS)) + " else: 0)",
       'FEXP': f"exp({FX})", 'FLOG': f"log({FX})", 'FSIN': f"sin({FX})", 'FCOS': f"cos({FX})", 'FTAN': f"tan({FX})"}
assert list(FLR) == R.FLOPS
FR = by_op({o: FLR[o] for o in R.FLOPS[:-1]}, FLR[R.FLOPS[-1]])
def fenc_decls(R_, p):
    """a double's number line from its value R_ (inline): --<p>f finite, --<p>i (not finite) infinite, --<p>z zero, --<p>s the sign,
    --<p>e the exponent, --<p>m1 ... 3 the mantissa's words, --<p>w0 ... 3 the line"""
    aR = f"abs({R_})"
    d = [f"--{p}f: calc(({R_}) * 0 + 1);", f"--{p}i: calc(1 / ({R_}) * 0 + 1);",
         f"--{p}z: calc(1 - min(1, {aR} * pow(2, 537) * pow(2, 537)));",
         f"--{p}s: if(style(--{p}f: 1): sign(1 / ({R_})); else: sign({R_}));",
         f"--{p}e0: round(down, log({aR}, 2));",
         f"--{p}e: clamp(-1022, var(--{p}e0) + clamp(0, sign({aR} - pow(2, var(--{p}e0) + 1)) + 1, 1) - clamp(0, sign(pow(2, var(--{p}e0)) - {aR}), 1), 1023);",
         f"--{p}k1: round(down, (52 - var(--{p}e)) / 2);"]
    M = f"({aR} * pow(2, var(--{p}k1)) * pow(2, 52 - var(--{p}e) - var(--{p}k1)))"
    d += [f"--{p}m1: round(down, {M} / pow(2, 36));", f"--{p}m2: mod(round(down, {M} / pow(2, 18)), pow(2, 18));", f"--{p}m3: mod({M}, pow(2, 18));",
          f"--{p}w0: if(style(--{p}f: 1) and style(--{p}z: 1): var(--{p}s); style(--{p}f: 1): calc(var(--{p}s) * (var(--{p}e) + 1100));"
          f" style(--{p}i: 1): calc(var(--{p}s) * 3000); else: 4000);"]
    d += [f"--{p}w{j}: if(style(--{p}f: 1) and style(--{p}z: 0): var(--{p}m{j}); else: 0);" for j in (1, 2, 3)]
    return d
FPU_LINE = f"clamp(0, {OP['FNORM']} - var(--op), 1)"      # an FLOPS op (they precede FVOPS)
# the value ops (cc_ref.fval_op)
_fint = f"calc(1 - clamp(0, sign(abs(rem({FX}, 1))), 1))"
_finr = f"calc(clamp(0, sign(({FX}) - {R.SMI_LO}) + 1, 1) * clamp(0, sign({R.SMI_HI} - ({FX})) + 1, 1))"
FVAL = {'FNORM': (f"if(style(--fpk: 3): {R.NAN}; style(--fpk: 2): if(style(--fps: 1): {R.INF}; else: {R.NINF}); style(--fpk: 1): if(style(--fps: 1): 0; else: {R.MZERO});"
                  f" style(--fpk: 4): {xB}; else: if(style(--fni: 1): round(to-zero, {FX}); else: {xB}))"),
        'FINT': f"if(style(--fpk: 0) or style(--fpk: 4): round(to-zero, {FX}); else: 0)",
        'FCMP': f"if(style(--fpk: 3) or style(--flk: 3): 2; else: sign(({FX}) - ({FY})))",
        'FEXPO': "var(--fve)",
        'FLOG10': (f"calc(round(down, log(abs({FX}), 10)) + clamp(0, sign(abs({FX}) - pow(10, round(down, log(abs({FX}), 10)) + 1)) + 1, 1)"
                   f" - clamp(0, sign(pow(10, round(down, log(abs({FX}), 10))) - abs({FX})), 1))"),
        'FDIGIT': f"calc((rem({FX}, pow(10, {yC} + 1)) - rem({FX}, pow(10, {yC}))) / pow(10, {yC}))"}
assert list(FVAL) == R.FVOPS
FPU_PRE = (OPND + OPNDA + [f"--zA: {kv('A', 'z')};"] + fopnd('B', xB, 'p') + fopnd('C', yC, 'l') +
           [f"--fdl: {FPU_LINE};", f"--fac: calc(var(--kA) * clamp(0, var(--A) - {896 + R.FSCR - 1}, 1) * clamp(0, {896 + R.FSCR + R.NFLINES} - var(--A), 1));",
            f"--fda: if(style(--fac: 1): calc({FB_} + 4 * (var(--A) - {896 + R.FSCR})); else: mod(var(--zA) + {R.DBLTAG}, 32768));",
            f"--fni: calc({_fint} * {_finr});"] +
           fenc_decls(FR, 'fr') +
           [f"--fve: var(--fxe);"] + fenc_decls(FX, 'fx')[4:6] +
           [f"--fval: {by_op({o: FVAL[o] for o in R.FVOPS[:-1]}, FVAL[R.FVOPS[-1]])};"])
# FCOK / FCDIG (numstr's search: cc_ref.fcand): B's number line (p: a scratch line or a boxed double), C the scale n; ok into A, or
# the candidate's 5-digit limbs into A's line. The candidate c = c_hi + c_lo exactly: c_hi a double, c_lo small (registered)
def _gt0(x): return f"clamp(0, sign({x}), 1)"
def _ge0(x): return f"clamp(0, sign({x}) + 1, 1)"
_pw = [f"var(--pw{j})" for j in range(4)]
_M = f"calc({_pw[1]} * pow(2, 36) + {_pw[2]} * pow(2, 18) + {_pw[3]})"
_F5 = f"pow(5, {yC})"
_NH = f"calc(({_M}) * {_F5})"; _NL = _tplo(_M, _F5)
_XH = f"calc(({_NH}) * pow(2, var(--gs0)))"; _XL = f"calc(({_NL}) * pow(2, var(--gs0)))"
_FL = f"round(down, {_XH})"; _HF = f"calc(0.5 - (({_XH}) - ({_FL})))"
_CHI = f"if(style(--gs: 1) or style(--gb: 1): {_XH}; else: calc({_FL} + var(--gu)))"
_CLO = "if(style(--gs: 1): 0; style(--gb: 1): var(--gr); else: 0)"
_D = f"calc((({_CHI}) * pow(2, 1 - var(--gs0)) - 2 * ({_NH})) + ({_CLO}) * pow(2, 1 - var(--gs0)) - 2 * ({_NL}))"
_CLOX = f"if(style(--gs: 1): {_XL}; else: {_CLO})"
def _limb(j): return f"calc((rem({_CHI}, pow(10, {5 * j + 5})) - rem({_CHI}, pow(10, {5 * j}))) / pow(10, {5 * j}))"
FD_PRE = (OPND + OPNDA + [f"--zA: {kv('A', 'z')};"] + fopnd('B', xB, 'p') +
          [f"--fac: calc(var(--kA) * clamp(0, var(--A) - {896 + R.FSCR - 1}, 1) * clamp(0, {896 + R.FSCR + R.NFLINES} - var(--A), 1));",
           f"--fda: if(style(--fac: 1): calc({FB_} + 4 * (var(--A) - {896 + R.FSCR})); else: mod(var(--zA) + {R.DBLTAG}, 32768));",
           f"--fdl: {eq('var(--op)', OP['FCDIG'])};",
           f"--gs0: calc(abs({_pw[0]}) - 1152 + {yC});", f"--gs: {_ge0('var(--gs0)')};", f"--gb: {_ge0(f'({_XH}) - pow(2, 52)')};",
           f"--gu: calc({_gt0(f'({_XL}) - ({_HF})')} + {eq(f'sign(({_XL}) - ({_HF}))', 0)} * rem({_FL}, 2));",
           f"--grf: round(down, {_XL});",
           f"--gr: calc(var(--grf) + {_gt0(f'({_XL}) - var(--grf) - 0.5')} + {eq(f'sign(({_XL}) - var(--grf) - 0.5)', 0)} * abs(rem(var(--grf), 2)));",
           f"--gdl: calc({eq(f'sign({_D})', -1)} * {eq(_pw[1], 65536)} * {eq(_pw[2], 0)} * {eq(_pw[3], 0)} * {_gt0(f'abs({_pw[0]}) - 78')});",
           f"--gdc: sign(abs({_D}) - {_F5} / (1 + var(--gdl)));",
           f"--gok: if(style(--gs: 1): 1; else: calc({eq('var(--gdc)', -1)} + {eq('var(--gdc)', 0)} * (1 - rem({_pw[3]}, 2))));",
           f"--gl0x: calc(rem({_CHI}, 100000) + ({_CLOX}));", "--gc0: round(down, var(--gl0x) / 100000);", "--gl0: calc(var(--gl0x) - 100000 * var(--gc0));",
           f"--gl1x: calc({_limb(1)} + var(--gc0));", "--gc1: round(down, var(--gl1x) / 100000);", "--gl1: calc(var(--gl1x) - 100000 * var(--gc1));",
           f"--gl2x: calc({_limb(2)} + var(--gc1));", "--gc2: round(down, var(--gl2x) / 100000);", "--gl2: calc(var(--gl2x) - 100000 * var(--gc2));",
           f"--gl3: calc({_limb(3)} + var(--gc2));"])
NEWCLASSES['fdig'] = dict(ops=list(R.FDOPS), pre=FD_PRE,
    reads=[("x", "var(--aB)", "1 - var(--kB)"), ("y", "var(--aC)", "1 - var(--kC)"), ("z", "var(--aA)", "calc(var(--fdl) * (1 - var(--kA)))")],
    lines=[("p", "var(--fpa)", "1")],
    write=("if(style(--fdl: 1): var(--fda); else: var(--aA))", None, None, "1"),
    wline=("calc(1 + 3 * var(--fdl))", lambda j: f"if(style(--fdl: 1): var(--gl{j}); else: var(--gok))"),
    nx={'pc': pcv + 2}, deps={'p': [('x', None)]})
FD_NAMES = ["gs0", "gs", "gb", "gu", "grf", "gr", "gdl", "gdc", "gok", "gl0x", "gc0", "gl0", "gl1x", "gc1", "gl1", "gl2x", "gc2", "gl2", "gl3"]
NEWCLASSES['fpu'] = dict(ops=R.FLOPS + R.FVOPS, pre=FPU_PRE,
    reads=[("x", "var(--aB)", "1 - var(--kB)"), ("y", "var(--aC)", "1 - var(--kC)"), ("z", "var(--aA)", "calc(var(--fdl) * (1 - var(--kA)))")],
    lines=[("p", "var(--fpa)", "var(--fpl)"), ("l", "var(--fla)", "var(--fll)")],
    write=("if(style(--fdl: 1): var(--fda); else: var(--aA))", None, None, "1"),
    wline=("calc(1 + 3 * var(--fdl))", lambda j: f"if(style(--fdl: 1): var(--frw{j}); else: var(--fval))"),
    nx={'pc': pcv + 2}, deps={'p': [('x', None)], 'l': [('y', None)]})
NEWCLASSES['fdig'] = NEWCLASSES.pop('fdig')       # (its opcodes follow the FPU's)
# FAND ... FUSHR (DBIT's trap, dbit): B and C as 32-bit integers in 16-bit halves (gs0 gs: B's high and low, gb gu: C's; grf gr:
# their & ; gdl gdc: & | ^'s), the result an exact double into A's line (the FPU's fr temps, fdouble's operands)
def _u32(ln, val): return f"if(style(--f{ln}k: 2) or style(--f{ln}k: 3): 0; else: mod(round(to-zero, {fdouble(ln, val)}), 4294967296))"
def _bit(x, i): return f"mod(round(down, {x} / {2 ** i}), 2)"
def _and16(a, b): return "calc(" + " + ".join(f"{2 ** i} * {_bit(a, i)} * {_bit(b, i)}" for i in range(16)) + ")"
_g = {n: f"var(--{n})" for n in ("gs0", "gs", "gb", "gu", "grf", "gr", "gdl", "gdc")}
_ua = f"calc({_g['gs0']} * 65536 + {_g['gs']})"; _bsh = f"pow(2, mod({_g['gu']}, 32))"
_shl = f"mod(({_ua}) * {_bsh}, 4294967296)"
FBR = by_op({'FSHL': f"calc({_shl} - 4294967296 * clamp(0, {_shl} - 2147483647, 1))",
             'FSHR': f"round(down, ({_ua} - 4294967296 * clamp(0, {_g['gs0']} - 32767, 1)) / {_bsh})",
             'FUSHR': f"round(down, ({_ua}) / {_bsh})"},
            f"calc({_g['gdl']} * 65536 + {_g['gdc']} - 4294967296 * clamp(0, {_g['gdl']} - 32767, 1))")
FB_PRE = (OPND + OPNDA + [f"--zA: {kv('A', 'z')};"] + fopnd('B', xB, 'p') + fopnd('C', yC, 'l') +
          [f"--fac: calc(var(--kA) * clamp(0, var(--A) - {896 + R.FSCR - 1}, 1) * clamp(0, {896 + R.FSCR + R.NFLINES} - var(--A), 1));",
           f"--fda: if(style(--fac: 1): calc({FB_} + 4 * (var(--A) - {896 + R.FSCR})); else: mod(var(--zA) + {R.DBLTAG}, 32768));",
           f"--gs0: round(down, {_u32('p', xB)} / 65536);", f"--gs: calc({_u32('p', xB)} - 65536 * var(--gs0));",
           f"--gb: round(down, {_u32('l', yC)} / 65536);", f"--gu: calc({_u32('l', yC)} - 65536 * var(--gb));",
           f"--grf: {_and16(_g['gs0'], _g['gb'])};", f"--gr: {_and16(_g['gs'], _g['gu'])};",
           f"--gdl: {by_op({'FAND': _g['grf'], 'FOR': f'calc({_g['gs0']} + {_g['gb']} - {_g['grf']})'}, f'calc({_g['gs0']} + {_g['gb']} - 2 * {_g['grf']})')};",
           f"--gdc: {by_op({'FAND': _g['gr'], 'FOR': f'calc({_g['gs']} + {_g['gu']} - {_g['gr']})'}, f'calc({_g['gs']} + {_g['gu']} - 2 * {_g['gr']})')};"] +
          fenc_decls(FBR, 'fr'))
NEWCLASSES['fbit'] = dict(ops=list(R.FBOPS), pre=FB_PRE,
    reads=[("x", "var(--aB)", "1 - var(--kB)"), ("y", "var(--aC)", "1 - var(--kC)"), ("z", "var(--aA)", "calc(1 - var(--kA))")],
    lines=[("p", "var(--fpa)", "var(--fpl)"), ("l", "var(--fla)", "var(--fll)")],
    write=("var(--fda)", None, None, "1"),
    wline=("4", lambda j: f"var(--frw{j})"),
    nx={'pc': pcv + 2}, deps={'p': [('x', None)], 'l': [('y', None)]})
FPU_NAMES = (["fpc", "fpl", "fpa", "fpk", "fps", "flc", "fll", "fla", "flk", "fls", "fdl", "fac", "fda", "fni", "fve", "fval"] +
             [f"fr{x}" for x in ("f", "i", "z", "s", "e0", "e", "k1", "m1", "m2", "m3", "w0", "w1", "w2", "w3")] + ["fxe0", "fxe"])
if FF:
    # calc() in 32-bit floats: the doubles as integer limbs (fpu32.py), a class per group of instructions, each with the reads, the write and the
    # next state of the class it was in, and that class's operand declarations
    import fpu32
    def group(name, ops_, _):
        k = dict(NEWCLASSES['fpu' if ops_[0] in R.FLOPS + R.FVOPS else 'fdig' if ops_[0] in R.FDOPS else 'fbit']); d = fpu32.ops(ops_[0])
        own = {n for n, _ in d}; keep = [x for x in k['pre'] if x[2:x.index(':')] in
                                         {*(n for n, _ in alu.OPND + alu.OPNDA), 'zA', 'fdl', 'fac', 'fda', *(f'f{l}{x}' for l in 'pl' for x in 'claks')} - own]
        out = [f'--{n}: 0;' for n in FF_OUT[k['ops'][0]] if n not in own]
        return dict(k, ops=ops_, pre=keep + [D(n, e) for n, e in d] + out)
    FF_OUT = {R.FLOPS[0]: [f'frw{j}' for j in range(4)] + ['fval'], R.FDOPS[0]: [f'gl{j}' for j in range(4)] + ['gok'], R.FBOPS[0]: []}
    FFCLASS = {n: group(n, o, f) for n, o, f in fpu32.GROUPS}; FQ = sorted({x[2:x.index(':')] for k in FFCLASS.values() for x in k['pre'] if x.startswith('--fq')})
    for c_ in ('fpu', 'fdig', 'fbit'): del NEWCLASSES[c_]
    NEWCLASSES.update(FFCLASS)
for c_, k_ in NEWCLASSES.items(): build_class(c_, k_)
build_class('alu', CLASSES['alu'])
build_class('cat', CAT_CLASS)                 # (no opcode of its own: a DADD's pst picks it, cls_of)
build_class('jtrap', JTRAP_CLASS)             # (likewise: a slow jump's pst)
CLS = {c: i + 1 for i, c in enumerate(cls_rules)}
assert sorted(RC.OPN) == sorted(o for ops, _ in cls_rules.values() for o in ops), 'every instruction in one class'
opcls = {o: CLS[c] for c, (ops, _) in cls_rules.items() for o in ops}
assert [opcls[o] for o in RC.OPN] == sorted(opcls[o] for o in RC.OPN), 'rc_ref.OPN in class order'
# the class from the opcode's range (rc_ref.OPN is in class order); 0 for no instruction (--op 255: the fetch missed)
bounds = [i for i in range(1, len(RC.OPN)) if opcls[RC.OPN[i]] != opcls[RC.OPN[i - 1]]]
_slow = I.ge(S.pst, CATT)     # (a slow path's pst: the class after the opcode's)
cls_of = (I.lt(opv, len(RC.OPN)) * I.add(1, *[I.ge(opv, b) for b in bounds]) + (CLS['cat'] - CLS['dyn']) * opinx('DADD', 'DADD') * _slow
          + (CLS['jtrap'] - CLS['jump']) * opinx('JLT', 'JNGE') * _slow + (CLS['obj'] - CLS['arr']) * opinx('GETX', 'SETX') * _slow)

# the ROM's words (fetch only; --rom: 1 for a pc in it). Chrome reads them through a tree of @functions, both words of an instruction at once (below, with the fetch)
ROMW = [w or 0 for w in image['rom']] + [0] * (ROM - len(image['rom']))
def rom_of(x): return I.lt(x, ROM)
# Firefox: the table is container-query rules in two steps. The element above picks the group of RGI instructions (--rh, or -1: not a ROM
# fetch) and .g, a level of its own between it and .f, takes the group's words into --ro<i>; .f picks its two by --rl
RGI = 16
def rh_of(x, on): return ' ' + D('rh', I.lt(x, ROM) * X(on) * (I.fdiv(x, 2 * RGI) + 1) - 1) if FF else ''

# ---------------- the page's CSS
P = ["pc", "rpc", "rfp", "fp", "optr", "pst", "steps", "halt", "pend", "init", "k", "par", "tprev", "first", "fresh", "go", "chan", "nk", "npar",
     "fon", "fb", "fs", "fv", "fk", "fT", "fabs", "fd", "fvb", "fk1", "pend0", "gs", "gv", "gk", "gT", "gabs", "gk1", "xon", "xb", "xbh", "xbl", "xbhot", "yb", "ybh", "ybl", "ybhot",
     "t", "stop", "cw", "op", "A", "B", "C", "cls", "rom", "rh", "rl", "vf", "vg", "mf", "ok", "mb", "npc", "nfp", "nsteps", "nstop", "nhalt",
     "kB", "kC", "aB", "aC", "aA", "xB", "yC", "tstr", "tz", "jc", "mx", "pv",
     "wval", "wz", "nT0", "nT1", "pout", "ncw", "noptr", "npst", "prLN", "prSP", "pp", "isStr", "isNum", "pq", "pdone", "pj0",
     "mpp", "pa", "pneg", "pL", "ptot", "pbase", "pf", "pcut", "pn0", "pblk", "pfr0", "pfr1", "pfr2", "pfr3", "pe", "pvE", "pbE", "ptNul", "ptNL", "pn", "pfin", "pnl", "lat", "hm", "Lm", "isHALT", "ptrap",
     "wval2", "vh", "vj"] + (["tn"] if TCLK == "tn" else [])
# the new classes' scratch (.x only)
XNEW = FPU_NAMES + FD_NAMES + (FQ if FF else []) + ["kA", "aA", "zA", "dcat", "dwb", "dnl", "dr", "dok", "dval", "dix", "diy", "cqs", "cao", "cbs", "cdb", "juser", "jcr", "jok", "jcu", "jho",
        "cX", "cY", "csx", "csy", "cla", "clb", "ctn", "cnw", "cfull", "ck", "cbase", "ci", "cfx", "cj",
        "cvv", "cvs", "cbyte", "cin", "clast", "caddr", "cval", "X", "Y", "xarr", "xin", "E", "tr", "ts", "tlast", "tF", "taddr", "tval", "O", "ob", "okey", "sst", "sodd",
        "oroom", "oq", "ohit", "oend", "onext", "oc", "V", "oaddr", "oval", "oen", "w2", "odone", "ojump"]
# the runtime's primitives' scratch (.x only), and write_line's
if LK: P += ["chx", "tick", "wx", "wh", "nT", "oph", "opl", "clb", "ii"] + [f"rd{k}" for k in range(4)]
XNEW += ("kk ak anw afull abase amw amb amap ares anext adone aaddr akk uarr uok ufall uaddr uval isn ifl icp mlo mdl mpa mpn mpl mn mk mdone"
         " me mhit mlive mnext mres mo clv cc cnul cnull cmap cmb cmw ckk omw xhand").split() + \
        [f"{x}{j}" for j in range(4) for x in ("mi", "mc", "mj", "mh", "mr", "cq", "wm", "wv")]
P += ["req", "nlive", "nws", "nfin", "nmatch", "ntime", "nok", "nsel", "nval"] + [f"{x}{j}" for j in range(NP) for x in ("nans", "nd", "nm")]
if FF: P += [f"ro{i}" for i in range(2 * RGI)] + [f"{q}{k}" for q in ("xq", "yq", "pd") for k in range(3)]
P += XNEW + ["dfon", "ifon", "ik1", "igb", "igblo", "igbhi", "igp", "ig1", "ib", "iblo", "ibhi", "iu", "ih", "mic"]
P += [r[0] for r in regs if r[0] not in P] + [f"L{n}" for n in LATCH if n != "p"] + [f"Lp{j}" for j in range(4)] + [f"Lb{n}" for n in LATCH]
P += [f"{x}{w}" for w in range(WB) for x in ("fwd", "wA", "wD", "cA", "cD", "nwA", "nwD", "pi", "dp", "pw")]
P += [f"{x}{i}" for i in range(4) for x in ("pg", "pnb", "pb", "pc", "pr", "pch")] + [f"n{i}" for i in range(8)]
P += [f"n{r[0]}" for r in WREGS]
if MUXFN: P += [f"{q}d{k}" for q in ["xb", "yb"] + [f"sxb{j}" for j in range(len(STAGES))] for k in range(MUXFN)]     # (the tree lookups' digits)
P += [x + n for n in READS for x in LOOKUP] + [f"v{n}" for n in READS if n not in ("w", "p", "l")] + [f"lw{j}" for j in range(4)]
for j in range(len(STAGES)):
    P += [f"{x}{j}" for x in ("son", "sstale", "sxb", "sfs", "sfv", "sfk", "sfT", "sfabs", "sfd", "sfvb", "sfk1", "sxh", "sxl")] + \
         [f"sw{j}_{i}" for i in range(4)] + [f"{x}{j}_{w}" for w in range(WB) for x in ("sfwd", "sA", "sD")]
P = list(dict.fromkeys(P))
_unreg = {m for _, d in cls_rules.values() for x in d for m in re.findall(r'(?:^|;\s*)--([\w-]+):', x)} - set(P)
assert not _unreg, f'declared by an instruction class but not registered: {sorted(_unreg)}'
props = [lbl.section('Registered properties', 'registers, the chain\'s state and temps: integers')]
# temps that only the element declaring them reads (.x's reads and scratch) don't inherit
LOCAL = {x + n for n in READS if n != "f" for x in LOOKUP} | {"uf", "qf", "hf", "Hf", "rh", "rl", "ib", "iblo", "ibhi", "iu", "ih"}
if FF: LOCAL -= {"rh", "rl"}
LOCAL |= {"nws", "nfin", "nmatch", "ntime", "nok", "nsel", "nval"} | {f"{x}{j}" for j in range(NP) for x in ("nd", "nm")}
LOCAL |= {f"{q}d{k}" for q in ["xb", "yb"] + [f"sxb{j}" for j in range(len(STAGES))] for k in range(MUXFN)}
LOCAL |= {"kB", "kC", "aB", "aC", "aA", "xB", "yC", "tstr", "tz", "jc", "mx", "pv", "ptrap"} | set(XNEW)
LOCAL |= {"pp", "isStr", "isNum", "pq", "pdone", "pj0", "mpp", "pa", "pneg", "pL", "ptot", "pbase", "pe", "pvE", "pbE", "pf", "pcut", "pn0", "pblk",
          "pfr0", "pfr1", "pfr2", "pfr3",
          "ptNul", "ptNL", "pn", "pfin", "pnl", "prLN", "prSP"}
LOCAL |= {f"{x}{i}" for i in range(4) for x in ("pg", "pnb", "pb", "pc", "pr", "pch", "pi", "dp")}
if LK: LOCAL = LOCAL - {f"{x}{j}" for j in range(4) for x in ("wm", "wv")} | {"oph", "opl", "clb", "ii"} | {f"rd{k}" for k in range(4)}     # (.c reads wm, wv)
props += [f'@property --{n} {{ syntax: "<integer>"; inherits: {"false" if n in LOCAL else "true"}; initial-value: 0; }}' for n in P]
if LK: props.append('@property --vp { syntax: "*"; inherits: false; }')     # (the two words fetched, in one number)
props += [f'@property --sR{i} {{ syntax: "<custom-ident>"; inherits: false; initial-value: --c0; }}' for i in range(2 * WB)]   # a port's leaf name
props += [f'@property --sn{j}_{i} {{ syntax: "<custom-ident>"; inherits: true; initial-value: --rom; }}' for j in range(len(STAGES)) for i in range(4)]   # the stages' leaf names

css = [lbl.section('CPU: clock, registers, frame gate, the fill\'s victims', 'on #cpu: the registers are view timelines'),
       ("#clk { animation: wc 100s linear infinite, wn 1000s linear infinite; }\n@keyframes wn { from { --tn: 0; } to { --tn: 60000; } }\n" if TCLK == 'tn' else "#clk { animation: wc 100s linear infinite; }\n")
       + "@keyframes wc { from { --t: 0; } to { --t: 60000; } }",
       ]
# the read-backs: register n's animation r-<n> on its timeline --<n>, and the modems' answers; spread over the readers
# #rd1 > … > #cpu, outermost first (a start value #cpu declared for a register would move to its reader: none today). The timelines' scope sits on the
# outermost reader (the modems' and the RAM channels' are body's)
_start = {m.group(1): m.group(2) for c in cpu for m in [re.match(r'--([\w-]+): (.*);$', c)] if m and m.group(1) in {r[0] for r in regs}}
cpu = [c for c in cpu if not any(c.startswith(f"--{n}: ") for n in _start)]     # (a register's start value goes with its animation)
_rbs = [Readback(f"r-{r[0]}", f"--{r[0]}", prop=r[0], start=_start.get(r[0])) for r in regs] + [Readback(f"r-nans{j}", f"--nans{j}", prop=f"nans{j}") for j in range(NP)]
NRD = reader_count(len(_rbs)) if RDRS == 'auto' else int(RDRS or 1)
_rdg = spread(_rbs, NRD)
RDSEL = [f"#rd{k + 1}" for k in range(NRD - 1)] + ["#cpu"]
_scope = "timeline-scope: " + ", ".join([f"--{r[0]}" for r in regs if r[0] not in WNAMES and r[0] not in ("rreq", "rlive")]) + ";"
_rdr = [f"{sel_} {{ {_scope if k == 0 else ''}{declarations(g_)}" + ("\n  " + "\n  ".join(cpu) if sel_ == "#cpu" else "") + " }"
        for k, (sel_, g_) in enumerate(zip(RDSEL, _rdg))]
css.append("\n".join(_rdr[-1:] + _rdr[:-1]))     # (one entry, #cpu's rule first: BENCH=1 drops it whole)
# register n's subject sits OFF + value px into its scroller; its keyframes map the scroller's extent back onto the value.
# SHREG: every register with a subject shares one square scroller of SREG px (the largest range), two to a subject
SREG = 1 << max(H - 1 for _, H, _, e in regs if e is not None).bit_length()
def rextent(n, H, e): return SREG if SHREG and e is not None else H
css.append(lbl.group('Register keyframes', 'each register\'s view timeline mapped onto its value range' + (f' (the shared scroller: {SREG} px)' if SHREG else '')))
css += [direct_keyframes(f"r-{n}", n, OFF, rextent(n, H, e)) for n, H, OFF, e in regs]
css += [lbl.group(f'NET: the modems ({NS}, {NP} parts)', 'slot i\'s scrollLeft and scrollTop are parts 2i and 2i + 1 (the scroll timelines --nans0, --nans1, ...); the iframes\' extra height is the request (rreq)')]
css += [f"@keyframes r-nans{j} {{ from {{ --nans{j}: 0; }} to {{ --nans{j}: {NW - SLOT}; }} }}" for j in range(NP)]
css += [# outside #clk, which Edit hides: a hidden slot's scroll offset is saved and restored when it shows again, and the
        # last run's answers would come back with it (the first word's could match by its sequence bit). Out here they go
        # on loading through Edit, see the request idle (the register's timeline is inactive: 0) and scroll back to 0.
        # They read rreq through an animation of their own; its timeline and the answers' are scoped at body (NETTL).
        # The iframes show from the run's first waiting NET on: the register rlive (a transition latch fed by rreq didn't
        # hold: it followed rreq to 0 between words, hiding the iframes). The slots always show: hiding a slot would save
        # its scroll offset and bring a stale answer back with it; hiding its content (.nclip) only leaves it nothing to
        # scroll. The iframe is NW + rreq px tall in a box of NW x NW that clips it, so both axes scroll 2^20 px whatever
        # the request.
        ".nlatch { height: 0; animation-name: r-rreq, r-rlive; animation-timeline: --rreq, --rlive; animation-duration: auto;"
        " animation-timing-function: linear; animation-fill-mode: both; }",
        f".nslot {{ position: fixed; left: 0; top: 0; width: {SLOT}px; height: {SLOT}px; overflow: hidden; visibility: hidden; }}",
        f".nclip {{ display: if(style(--rlive: 1): block; else: none); width: {NW}px; height: {NW}px; overflow: clip; }}",
        f".modem {{ display: block; border: 0; width: {NW}px; height: calc(({NW} + var(--rreq)) * 1px); }}"]
css += [f".nslot.np{i} {{ scroll-timeline: " + ", ".join(f"--nans{j} {'xy'[j % 2]}" for j in (2 * i, 2 * i + 1) if j < NP) + "; }" for i in range(NS)]
if NETSHOW:     # the panel at the top right; modem 0's slot itself at 2.4x (a transform: its scroll offsets, the answers, are unchanged)
    css += [lbl.group('NETSHOW: the modems, visible', 'a demo of the fragment-scroll answers'),
            ".nshow { animation-name: r-rreq, " + ", ".join(f"r-nans{j}" for j in range(NP)) + "; animation-timeline: --rreq, " + ", ".join(f"--nans{j}" for j in range(NP)) +
            "; animation-duration: auto; animation-timing-function: linear; animation-fill-mode: both;"
            " position: fixed; right: 16px; top: 16px; width: 400px; height: 740px; box-sizing: border-box; padding: 12px 16px;"
            " background: #fff; border: 1px solid #c9d1d9; border-radius: 8px; font: 13px/1.45 system-ui, sans-serif; color: #17212b; z-index: 5; }",
            ".nshow h2 { font-size: 15px; margin: 0 0 6px; } .nshow p { margin: 0 0 8px; color: #5b6875; }",
            ".nshow .kv { font: 12px/1.6 ui-monospace, monospace; white-space: pre; } .nshow .kv b { font-weight: 600; }",
            # the word: 2 p + seq, p = op * 65536 + arg
            ".nword { --wp: round(down, max(0, var(--rreq) - 1) / 2); counter-set: nq var(--rreq) nop mod(var(--wp), 4)"
            " nb0 mod(round(down, var(--wp) / 4), 256) nb1 mod(round(down, var(--wp) / 1024), 256); }",
            ".nword::after { content: \"request \" counter(nq) \" = op \" counter(nop) \" '\" counter(nb0, ascii) counter(nb1, ascii) \"'\\A (op 0: two URL bytes, 1: GET, 2: READ)\"; }",
            ".ntape { position: relative; height: 18px; margin: 4px 0 2px; background: repeating-linear-gradient(90deg, #c9d1d9 0 1px, transparent 1px 36px), #f3f5f7; border-radius: 3px; }",
            ".nneedle { position: absolute; top: -3px; width: 3px; height: 24px; background: #e8590c; border-radius: 2px; transition: left .3s ease-out; }",
            ".ntapel { display: flex; justify-content: space-between; font: 11px ui-monospace, monospace; color: #5b6875; margin-bottom: 4px; }",
            ".nfilml { font: 11px ui-monospace, monospace; color: #5b6875; }",
            ".nslot.np0 { left: auto; right: 296px; top: 470px; visibility: visible; transform: scale(2.4); transform-origin: 0 0;"
            " outline: 1px solid #5b6875; background: #fff; z-index: 6; }",
            ".nwait { position: absolute; left: 16px; top: 462px; width: 230px; color: #5b6875; }"]     # (the slot, opaque, covers it once the modem shows)
    for j in range(NP):
        css += [f".npart{j} {{ counter-set: r{j} var(--nans{j}) n{j} mod(round(down, var(--nans{j}) / 262144), 4) a{j} mod(round(down, var(--nans{j}) / 4), 256)"
                f" c{j} mod(round(down, var(--nans{j}) / 1024), 256); }}",
                f".npart{j}::after {{ content: \"part {j}  \" counter(r{j}) \"  \" counter(n{j}) \" bytes '\" counter(a{j}, ascii) counter(c{j}, ascii) \"'\"; }}",
                f".nneedle{j} {{ left: calc(var(--nans{j}) * 365px / {1 << 20}); }}"]
NSHOW_HTML = ('<div class="nshow"><h2>The network modems</h2>'
              f"<p>No script. A NET word sets the height of {NS} modem iframes (the request). The gateway answers it with a new "
              "document for each: the orange #t at x, y = two parts of the answer, and the load scrolls to it. That scroll moves "
              f"the iframe's 100 px box on both axes, and scroll timelines read scrollLeft and scrollTop back. A READ brings 2 bytes per part.</p>"
              '<div class="kv nword"></div>' +
              "".join(f'<div class="kv npart{j}"></div><div class="ntape"><div class="nneedle nneedle{j}"></div></div>' for j in range(NP)) +
              '<div class="ntapel"><span>0</span><span>2^19</span><span>2^20 px</span></div>'
              '<div class="nwait">(the modems appear at the program\'s first fetch)</div>'
              '<div class="nfilml" style="position: absolute; left: 16px; top: 712px">modem 0\'s real box, 2.4&#215;: it ends on #t (parts 0, 1)</div></div>') if NETSHOW else ""

# a read port's leaf name: a two-level if() on the block's 64-block group (h) and place in it (l), evaluated on the port, only
# on passes that fill, from a mux of the 512 blocks runs mostly read (HOT) unless the block is outside them (gen_css.py).
# MUXFN=L: a tree lookup of L levels over the block's index in the set (digits --<q>d0 … declared on the port), the levels
# below the first @functions (cssgraph.css.fn_tree): Chrome tests an if()'s conditions one by one and skips an untaken
# branch token by token, so one declaration's nested if() costs its whole text (shared/exp/regs/index/REPORT.md)
def mux(p, blocks, leaf, default):
    groups = sorted({b // 64 for b in blocks}); outer = []
    for j in groups:
        inner = " ".join(f"style(--{p}l: {i}): {leaf(j * 64 + i)};" for i in range(64) if j * 64 + i in blocks)
        outer.append(f"style(--{p}h: {j}): if({inner} else: {default});")
    return f"if({' '.join(outer)} else: {default})"
def muxfn(name, p, blocks, leaf, default):
    """the declarations of a tree lookup of leaf(b) over the blocks (a range), the block in --<p>: its digits, then the pick"""
    lo, n = min(blocks), len(blocks)
    assert set(blocks) == set(range(lo, lo + n))
    rad = tree_radices(n, MUXFN)
    rules, call = fn_tree(name, [(f"{p}d{k}", r) for k, r in enumerate(rad)], lambda i: leaf(lo + i) if i < n else None, default)
    FNS.extend(rules)
    return " ".join(f"--{p}d{k}: {d};" for k, d in enumerate(tree_digits(f"calc(var(--{p}) - {lo})" if lo else f"var(--{p})", rad))), call
def leafname(a): return f"--r{a}" if a < ROM else f"--c{a - ROM}"
css.append(lbl.group(f'Read ports (readers at the chain\'s end): one per bank ({WB}) for the missing block (xb) and one for the next (yb)',
                     ('a tree lookup (@function levels) picks' if MUXFN else 'a two-level if() picks') + ' the leaf, anchor-size() reads it, a view-timeline subject keeps it for the next pass'))
for i in range(0 if FF else 2 * WB):
    w, q = i % WB, "xb" if i < WB else "yb"
    leaf = lambda b, w=w: leafname(4 * b + w)
    css.append(f".rp{i} {{ width: anchor-size(var(--sR{i}) width, {WOFF}px); }}")
    for hot, blocks, dflt in ((1, HOT, f'--c{w}'), (0, range(RB0, BLKS), '--rom')):
        bset = set(blocks) - (set() if hot else set(HOT))
        if MUXFN:
            # (the non-HOT blocks: the whole RAM's range, HOT's names in it unused; a range keeps the digits plain)
            digits, call = muxfn(f"p{i}{'h' if hot else 'n'}", q, blocks, lambda b: leaf(b) if b in bset else None, dflt)
            css.append(f"@container style(--xon: 1) and style(--{q}hot: {hot}) {{ .rp{i} {{ {digits} --sR{i}: {call}; }} }}")
        else: css.append(f"@container style(--xon: 1) and style(--{q}hot: {hot}) {{ .rp{i} {{ --sR{i}: {mux(q, bset, leaf, dflt)}; }} }}")

if FF:
    # the block's index in RAM, three digits of radix 16 (.ex); .pqx / .pqy hand theirs on under one name; .pq takes the 64 names of its 16
    # blocks (one rule per group), and each port the one of its bank. --rom names nothing: the fallback, 0. The width goes
    # by another 1 to 4 px in each pass that executes (2 * --npar + --nk: a frame's first and second differ, and so do two frames'): Firefox
    # doesn't lay a reader out again when only its anchor's size changes (ccpage5.py). The register's
    # subject sits a padding of 100%, the port's width, into its scroller: no size container
    css.append(".pqx, .pqy, .pq { display: contents; } " + " ".join(f".pq{q[0]} {{ " + " ".join(f"--pd{k}: var(--{q}{k});" for k in range(3)) + " }" for q in ("xq", "yq")))
    for g in range(-(-(BLKS - RB0) // 16)):
        css.append(f"@container style(--pd0: {g // 16}) and style(--pd1: {g % 16}) {{ .pq {{ " +
                   " ".join(f"--lf{4 * k + w}: --c{4 * (16 * g + k) + w};" for k in range(16) for w in range(WB)) + " } }")
    css.append(f".rp {{ width: calc(anchor-size(var(--rn, --rom) width, {WOFF}px) + (2 * var(--npar) + var(--nk)) * 1px); }}")
    css += [f"@container style(--pd2: {k}) {{ .rb{w} {{ --rn: var(--lf{4 * k + w}, --rom); }} }}" for k in range(16) for w in range(WB)]
    css.append(f".preg {{ display: block; box-sizing: border-box; width: {2 * M20}px; height: 1px; overflow: hidden; padding-left: 100%; }}"
               " .psub { display: block; width: 1px; height: 1px; margin-left: calc((2 * var(--npar) + var(--nk)) * -1px); }")

css.append(lbl.section('The fill', 'the victim line takes the pending block (a dirty victim\'s words are the pass\'s RAM write set), and the prefetch line the next'))
# (--pic is held with --pend while no fill runs. Elsewhere an idle pass, a frame's last, drops it, and that fetch's block goes to the
# data cache first, then misses again: a wasted fill. With ISSUE=1, which the Firefox page had at first, every miss is followed by an idle pass, and nothing was ever fetched)
css.append(f".fl {{ {'container-name: f x c; --ok: 2; --npst: var(--pst); --nfp: var(--fp); ' if LK else ''}{D('stop', 1 - S.go * (1 - S.halt))} --pend: var(--pend0); {D('pic', (1 - S.fon) * S.pic) if FF else '--pic: 0;'} --cw: 0; --lat: 1; --req: 0;"
           f" {D('rom', rom_of(pcv))}{rh_of(pcv, S.go * (1 - S.halt))} {D('Lm', (1 - S.go) * S.rLm)}"
           + " ".join(f"--L{n}: var(--rL{n});" for n in LATCH if n != "p") + " ".join(f" --Lp{j}: var(--rLp{j});" for j in range(4)) + "\n  " +
           " ".join(f"{D(f'wA{w}', S.fd * (S.fvb - (RB0 - 1)))} --wD{w}: var(--fwd{w}); --cA{w}: 0; --cD{w}: 0;" for w in range(WB)) +
           "".join(f" --sA{j}_{w}: 0; --sD{j}_{w}: 0;" for j in range(len(STAGES)) for w in range(WB)) + "".join(f" --sfd{j}: 0; --sfvb{j}: 0;" for j in range(len(STAGES))) + " }")
css += [f"@container style(--fk1: {k + 1}) {{ .fl {{ {D(f'T{k}', 2 * S.fb + 2)} --F{k // 2}: {1 - k % 2}; " +
        " ".join(f"--W{k}_{j}: var(--mv{j});" for j in range(4)) + " } }" for k in range(NL)]
css += [f"@container style(--gk1: {k + 1}) {{ .fl {{ {D(f'T{k}', 2 * S.fb + 4)} --F{k // 2}: {1 - k % 2}; " +
        " ".join(f"--W{k}_{j}: var(--mv{WB + j});" for j in range(4)) + " } }" for k in range(NL)]

css += [f"@container style(--ik1: {i + 1}) {{ .fl {{ {D(f'IT{i}', S.fb + 1)} " + " ".join(f"--IW{i}_{j}: var(--mv{j});" for j in range(4)) + " } }" for i in range(ISET)]
css += [f"@container style(--ig1: {i + 1}) {{ .fl {{ {D(f'IT{i}', S.fb + 2)} " + " ".join(f"--IW{i}_{j}: var(--mv{WB + j});" for j in range(4)) + " } }" for i in range(ISET)]

css.append(lbl.section('Instructions', f'{K} levels of .f (fetch, decode) > .x (execute) > .c (commit), display: contents'))
css.append(lbl.group('.f: fetch the two words at pc unless the chain has stopped', 'one code-cache lookup (pc is even); a miss stalls'))
# Chrome: the queries name the element they ask (.x's rules .f, .c's .x, .f's .c), and only a running level's elements have the names, so a stopped
# level's 40 queries all find the .c that stopped the chain (or .fl), which has the three names and matches none of them: the first level
# after it tests them and the others take its answers (Chrome keeps a query's answer with its container). A stopped level is most of a short pass
ON = lambda name, q: f"@container {name + ' ' if LK else ''}{q}"
if not LK: css.append(".f { --op: 255; --cls: 0; --ok: 2; --pout: 0; --wz: 0; }")
_ib, _iu = V("ib"), V("iu")
_fetch = [D("ib", I.fdiv(V("pc"), 4)), D("iblo", I.mod(_ib, 8)), D("ibhi", I.mod(I.fdiv(_ib, 8), ISET // 8)), D("iu", I.mod(V("pc"), 4)),
          D("ih", isel("ib", lambda i: I.eq(V(f"IT{i}"), _ib + 1))),
          *(D(f"v{r}", latched(r, isel("ib", lambda i: cond([(style(_iu, 0), V(f"IW{i}_{w}"))], V(f"IW{i}_{w + 2}"))))) for r, w in (("f", 0), ("g", 1)))]
# In Chrome both words come from one lookup, as one number (--vp, unregistered: its tokens keep every digit), w0 * 2^20 + w1 + 2^19, and
# the class from a table of the opcodes; a pst that picks another class only then
CTR = (11, 11)
def cls_tree():
    pick = lambda k: str(opcls[RC.OPN[k]]) if k < len(RC.OPN) else None
    rules, call = fn_tree('Cl', [('oph', CTR[0]), ('opl', CTR[1])], pick, '0')
    FNS.extend(rules)
    slow = (CLS['cat'] - CLS['dyn']) * opinx('DADD', 'DADD') + (CLS['jtrap'] - CLS['jump']) * opinx('JLT', 'JNGE') + (CLS['obj'] - CLS['arr']) * opinx('GETX', 'SETX')
    return [D("oph", I.fdiv(opv, CTR[1])), D("opl", I.mod(opv, CTR[1])), f"--clb: {call};",
            f"--cls: if(style(--pst: 0): var(--clb); else: {T(S.clb + _slow * slow)});"]
PACK, FMISS = 1 << 20, 999999     # (FMISS: a fetch that misses, whose opcode, 122, is none: class 0)
if LK:
    _romp = [ROMW[2 * i] * PACK + ROMW[2 * i + 1] + PACK // 2 if ROMW[2 * i] else None for i in range(ROM // 2)]
    RRAD = tree_radices(ROM // 2, 4)
    _rules, _romcall = fn_tree('Ro', [(f'rd{k}', r) for k, r in enumerate(RRAD)], lambda i: None if i >= len(_romp) or _romp[i] is None else str(_romp[i]), str(PACK // 2))
    FNS.extend(_rules)
    _word = lambda i, w: f"calc(var(--IW{i}_{w}) * {PACK} + var(--IW{i}_{w + 1}) + {PACK // 2})"
    FNS.extend(f"@function --If{i}() {{ result: if(style(--IT{i}: calc(var(--ib) + 1)): if(style(--iu: 0): {_word(i, 0)}; else: {_word(i, 2)}); else: {FMISS * PACK}); }}" for i in range(ISET))
    _unpack = [f"--vf: round(down, var(--vp) / {PACK});", f"--vg: calc(mod(var(--vp), {PACK}) - {PACK // 2});"]
    _fetch_rom = [f"--rd{k}: {d};" for k, d in enumerate(tree_digits("(var(--pc) / 2)", RRAD))] + [f"--vp: {_romcall};"] + _unpack
    _fetch_ram = [D("ib", I.fdiv(V("pc"), 4)), D("ii", I.mod(_ib, ISET)), D("iu", I.mod(V("pc"), 4)),
                  f"--vp: if(style(--lat: 1) and style(--Lbf: 1): calc(var(--rLf) * {PACK} + var(--rLg) + {PACK // 2}); " +
                  " ".join(f"style(--ii: {i}): --If{i}();" for i in range(ISET - 1)) + f" else: --If{ISET - 1}());"] + _unpack + \
                 [D("mf", pos(S.vf - (FMISS - 1))), D("ok", 1 - S.mf), D("hm", 1 - S.mf), "--mb: var(--ib);"]
    _fetch_all = ["container-name: f; --pout: 0; --wz: 0;", D("op", I.fdiv(S.vf, 8192)), D("A", I.mod(S.vf, 8192)),
                  D("B", I.fdiv(S.vg, 1024) + 512), D("C", I.mod(S.vg, 1024))] + cls_tree()
_fetch += [D("mf", (1 - S.ih) * (1 - S.lat * S.Lbf)), "--mic: var(--mf);", D("ok", 2 - 2 * S.mf), "--mb: var(--ib);", D("hm", 1 - S.mf),
           "--npst: var(--pst);", D("op", S.mf * 255 + (1 - S.mf) * I.fdiv(S.vf, 8192)), D("A", I.mod(S.vf, 8192)),
           D("B", I.fdiv(S.vg, 1024) + 512), D("C", I.mod(S.vg, 1024)), D("cls", cls_of)]
if LK: css += [f"{ON('c', q)} {{ .f {{ {' '.join(d)} }} }}" for q, d in (("style(--stop: 0)", _fetch_all), ("style(--rom: 1) and style(--stop: 0)", _fetch_rom),
                                                                       ("style(--rom: 0) and style(--stop: 0)", _fetch_ram))]
else: css.append("@container style(--stop: 0) { .f { " + " ".join(_fetch) + " } }")
if FF:
    css.append(f".g {{ display: contents; {D('rl', I.fdiv(I.mod(pcv, 2 * RGI), 2))} }}")
    css += [f"@container style(--rh: {h}) {{ .g {{ " + " ".join(f"--ro{i}: {ROMW[2 * RGI * h + i]};" for i in range(2 * RGI)) + " } }"
            for h in range(-(-ROM // (2 * RGI))) if any(ROMW[2 * RGI * h:2 * RGI * (h + 1)])]
    css += [f"@container style(--rh: -1) {{ .g {{ --rl: -1; }} }}"]
    css += [f"@container style(--stop: 0) and style(--rl: {l}) {{ .f {{ --vf: var(--ro{2 * l}); --vg: var(--ro{2 * l + 1}); --mf: 0; --mic: 0; }} }}" for l in range(RGI)]
css.append(lbl.group('.x: execute', 'one rule per instruction class; if() on --op inside it'))
if LK: css.append(".x { container-name: if(style(--stop: 0): x; else: none); }")
css += [f"{ON('f', f'style(--cls: {CLS[c]})')} {{ .x {{ {' '.join(d)} }} }}" for c, (_, d) in cls_rules.items()]
css.append(lbl.group('.c: commit', 'registers on success; the stall (stop, the missing block); output; the written word\'s cache set'))
_stopped = "container-name: f x c; --cls: 0; --ok: 2; " if LK else ""     # (what stops the chain, a stall or HALT, answers for the levels below)
css.append(ON("x", "style(--ok: 1)") + " { .c { " + ("container-name: c; " if LK else "") + "--pc: var(--npc); --fp: var(--nfp); --steps: var(--nsteps); " +
           ("" if LK else "--stop: var(--nstop); --halt: var(--nhalt); ") + "--pst: var(--npst);"
           f" --lat: 0; {D('rom', rom_of(S.npc))}{rh_of(S.npc, 1 - S.nstop)} }} }}")
if LK: css.append(ON("x", "style(--nstop: 1)") + f" {{ .c {{ {_stopped}--stop: 1; --halt: 1; --nstop: 0; }} }}")
css.append(ON("x", "style(--ok: 0)") + f" {{ .c {{ {_stopped}--stop: 1;{' --rh: -1;' if FF else ''} {D('pend', S.mb + 1)} --pic: var(--{'mf' if LK else 'mic'}); --Lm: var(--hm);"
           + " ".join(f" --L{n}: var(--v{n});" for n in LATCH if n != "p") + " ".join(f" --Lp{j}: var(--pw{j});" for j in range(4)) + " } }")
_pout = " ".join(f"--cA{w}: if(style(--nwA{w}: 0): inherit; else: var(--nwA{w})); --cD{w}: if(style(--nwA{w}: 0): inherit; else: var(--nwD{w}));" for w in range(WB)) if LK else ""
css.append(ON("x", "style(--pout: 1)") + f" {{ .c {{ --optr: var(--noptr); --cw: var(--ncw); {_pout}{' ' if LK else ''}}} }}")
# (bank by bank: an earlier output instruction of the pass keeps the banks it wrote)
if not LK: css += [f"@container style(--pout: 1) and style(--dp{w}: 1) {{ .c {{ --cA{w}: var(--nwA{w}); --cD{w}: var(--nwD{w}); }} }}" for w in range(WB)]
def new_word(i):
    if not LK: return f"var(--n{i})"
    return f"if(style(--wx: {i}): var(--wval); style(--wx: {8 + i // 4}) and style(--wm{i % 4}: 1): var(--wv{i % 4}); else: inherit)"
css += [ON("x", f"style(--wz: {s + 1})") + f" {{ .c {{ " + " ".join(f"--W{2 * s + i // 4}_{i % 4}: {new_word(i)};" for i in range(8)) +
        " " + " ".join(f"--T{2 * s + w}: " + (f"if(style(--wh: {w}): var(--nT); else: inherit)" if LK else f"var(--nT{w})") + ";" for w in range(2)) + " } }" for s in range(NSET)]

for j, lvj in enumerate(STAGES):
    css.append(lbl.section(f'Fill stage {j} (between levels {lvj - 1} and {lvj})', 'a data miss above it filled in the same pass: .sa decides, .sr1 / .sr2 '
                           'read the block\'s words as their sizes, .sf updates the line and resumes the chain with the stalled instruction\'s latches'))
    v_ = lambda n: V(f"{n}{j}")
    css.append(f".sa{j}, .sf{j} {{ display: contents; }} .sa{j} {{ --son{j}: 0; --sfk1{j}: 0; --sfd{j}: 0; }}")
    sxb, sfT = v_('sxb'), v_('sfT')
    sa = [D(f"sxb{j}", I.mx(0, S.pend - 1)), D(f"sfs{j}", setofx(sxb)), D(f"sfv{j}", selx(f"sfs{j}", NSET, lambda s_: V(f"F{s_}"))),
          D(f"sfk{j}", 2 * v_('sfs') + v_('sfv')), D(f"sfT{j}", selx(f"sfk{j}", NL, lambda k: V(f"T{k}"))),
          D(f"sfabs{j}", selx(f"sfs{j}", NSET, lambda s_: 1 - I.eq(I.fdiv(V(f"T{2 * s_}"), 2), sxb + 1) - I.eq(I.fdiv(V(f"T{2 * s_ + 1}"), 2), sxb + 1))),
          D(f"sstale{j}", I.mn(1, wrote(sxb, j))),
          D(f"son{j}", S.go * (1 - S.halt) * I.mn(1, S.pend) * (1 - v_('sstale')) * v_('sfabs')),
          D(f"sfd{j}", v_('son') * I.mod(sfT, 2)), D(f"sfvb{j}", I.fdiv(sfT, 2) - 1),
          D(f"sfk1{j}", v_('son') * (v_('sfk') + 1))] + ([] if MUXFN else [D(f"sxh{j}", I.fdiv(sxb, 64)), D(f"sxl{j}", I.mod(sxb, 64))])
    sa += [D(f"sfwd{j}_{w}", selx(f"sfk{j}", NL, lambda k, w=w: V(f"W{k}_{w}"))) for w in range(WB)]
    css.append(f"@container style(--stop: 1) and style(--pic: 0) {{ .sa{j} {{ " + " ".join(sa) + " } }")
    css.append(f".sr1_{j}, .sr2_{j} {{ display: block; position: fixed; left: 0; top: 0; width: 1px; height: 1px; container-type: size; }}")
    if MUXFN:     # (the four words' names: a tree each, over the block's digits)
        picks = [muxfn(f"s{j}w{i_}", f"sxb{j}", range(BLKS), lambda b, i_=i_: leafname(4 * b + i_), "--rom") for i_ in range(4)]
        css.append(f"@container style(--son{j}: 1) {{ .sr1_{j} {{ {picks[0][0]} " + " ".join(f"--sn{j}_{i_}: {c_};" for i_, (_, c_) in enumerate(picks)) + " } }")
    else:
        for h in range(BLKS // 64):
            nm = lambda i_: "if(" + " ".join(f"style(--sxl{j}: {i}): {leafname(4 * (64 * h + i) + i_)};" for i in range(64)) + " else: --rom)"
            css.append(f"@container style(--son{j}: 1) and style(--sxh{j}: {h}) {{ .sr1_{j} {{ " + " ".join(f"--sn{j}_{i_}: {nm(i_)};" for i_ in range(4)) + " } }")
    css.append(f"@container style(--son{j}: 1) {{ .sr1_{j} {{ width: anchor-size(var(--sn{j}_0) width, {WOFF}px); height: anchor-size(var(--sn{j}_1) width, {WOFF}px);"
               + "".join(" " + D(f"Lb{n}", I.mod(I.fdiv(S.Lm, b), 2)) for n, b in LATCH.items()) + " } }")
    css.append(f"@container style(--son{j}: 1) {{ .sr2_{j} {{ width: anchor-size(var(--sn{j}_2) width, {WOFF}px); height: anchor-size(var(--sn{j}_3) width, {WOFF}px);"
               f" --sw{j}_0: calc(round(100cqw / 1px) - {WOFF}); --sw{j}_1: calc(round(100cqh / 1px) - {WOFF}); }} }}")
    css.append(f"@container style(--son{j}: 1) {{ .sf{j} {{ --sw{j}_2: calc(round(100cqw / 1px) - {WOFF}); --sw{j}_3: calc(round(100cqh / 1px) - {WOFF});"
               f" {'container-name: c; ' if LK else ''}--stop: 0; --pend: 0; --lat: 1; --Lm: 0;" + "".join(f" --rL{n}: var(--L{n});" for n in LATCH if n != "p") +
               "".join(f" --rLp{i}: var(--Lp{i});" for i in range(4)) +
               "".join(f" {D(f'sA{j}_{w}', v_('sfd') * (v_('sfvb') - (RB0 - 1)))} --sD{j}_{w}: var(--sfwd{j}_{w});" for w in range(WB)) + " } }")
    css += [f"@container style(--sfk1{j}: {k + 1}) {{ .sf{j} {{ {D(f'T{k}', 2 * sxb + 2)} --F{k // 2}: {1 - k % 2}; " +
            " ".join(f"--W{k}_{i}: var(--sw{j}_{i});" for i in range(4)) + " } }" for k in range(NL)]

css.append(lbl.section('Export', 'the write set into the RAM channels; the registers\' subjects'))
ex = ["--chx: if(style(--go: 1): var(--chan); else: 99);"] if LK else []     # (the channel this pass writes through, none while the chain is idle)
for w in range(WB):
    for i, c in enumerate(CHW):
        # (the console: CH only; RAM: CH for .fl's write set, CHS[j] for stage j's, the same index as the pass's channel)
        sets_all = [(f"wA{w}", f"wD{w}")] + [(f"sA{j}_{w}", f"sD{j}_{w}") for j in range(len(STAGES))]
        own = 0 if c in CH else 1 + next(j for j, cs in enumerate(CHS) if c in cs)
        for p_, wa_, wd_ in ((("", f"wA{w}", f"wD{w}"), ("k", f"cA{w}", f"cD{w}")) if own == 0 else (("", *sets_all[own]),)):
            ca, cd = V(f"wa{p_}{w}{c}"), V(f"wd{p_}{w}{c}")     # (the channel's cell and word)
            s_ = S.go * I.eq(S.chan, i % len(CH)) * I.mn(1, V(wa_))
            sets = [wa_] + ([a_ for a_, _ in sets_all if a_ != wa_] if p_ == "" else [])     # a channel lets go of a cell any set now writes
            if LK:     # (if(): most channels are idle, and one test says so)
                nm, en = f"{p_}{w}{c}", f"style(--chx: {i % len(CH)}) and (not style(--{wa_}: 0))"
                same = " or ".join(f"style(--wa{nm}: var(--{a_}))" for a_ in sets)
                ex += [f"--nwa{nm}: if({en}: var(--{wa_}); style(--wa{nm}: 0) or {same}: 0; else: var(--wa{nm}));", f"--nwd{nm}: if({en}: var(--{wd_}); else: var(--wd{nm}));"]
                continue
            rel = I.mn(1, I.add(*[I.mn(1, V(a_)) * I.eq(V(a_), ca) for a_ in sets]))
            ex += [D(f"nwa{p_}{w}{c}", s_ * V(wa_) + (1 - s_) * (1 - rel) * ca), D(f"nwd{p_}{w}{c}", s_ * V(wd_) + (1 - s_) * cd)]
ex += [D("xon", I.mn(1, S.pend))]
for q, e in (("xb", clamp(0, S.pend - 1, BLKS - 1)), ("yb", clamp(0, S.pend, BLKS - 1))):
    ex += [D(q, e), D(f"{q}h", I.fdiv(V(q), 64)), D(f"{q}l", V(q) - 64 * V(f"{q}h")), D(f"{q}hot", I.ge(V(q), HOT.start) * I.lt(V(q), HOT.stop))]
if FF: ex += [D(f"{q[0]}q{k}", S.xon * (I.mod(I.fdiv(V(q) - RB0, 16 ** (2 - k)), 16) + 1) - 1 if k else S.xon * (I.fdiv(V(q) - RB0, 256) + 1) - 1) for q in ("xb", "yb") for k in range(3)]
css.append(".ex { " + " ".join(ex) + " }")

if FNS: css += [lbl.section('Tree lookups (@function)', f'the lower levels of the read ports\' and the fill stages\' leaf-name lookups (MUXFN={MUXFN}): {len(FNS)} functions')] + FNS
css.append(lbl.section('RAM', f'memtree.py: {len(CH)} write channels per bank, each a decode tree over the bank\'s cells'))
if UI:
    import ccpage5, ui_rb, uipage
    UIL, UIP, UIT = (int(os.environ.get(k_, d_)) for k_, d_ in (('UIL', 24), ('UIP', 64), ('UIT', 400)))
    # the picker's sample programs (samples/<file>.js): (file, label, icon); #ed (the page's program) comes first
    SAMPLES = [('fizzbuzz', 'FizzBuzz', '\U0001F41D'), ('primes', 'primes', '\U0001F9EE'), ('fib', 'Fibonacci', '\U0001F41A'),
               ('stars', 'stars', '\u2728'), ('hanoi', 'Hanoi', '\U0001F5FC'), ('sort', 'sort', '\U0001F4CA'), ('tree', 'tree', '\U0001F333'),
               ('caesar', 'Caesar', '\U0001F510'), ('collatz', 'Collatz', '\U0001F300'), ('bank', 'bank', '\U0001F3E6'),
               ('counter', 'closures', '\u23F2'), ('animals', 'prototypes', '\U0001F43E')]
    if os.environ.get('NOPICK') == '1': SAMPLES = []     # (measurement: the page without the picker)
    SRC = [open(os.path.join(ROOT, 'samples', f + '.js')).read() for f, _, _ in SAMPLES]
    # (an editor's initial text starts at its line 0, so UIL lines of it are read)
    assert all(len(t.rstrip('\n').split('\n')) <= UIL and max(map(len, t.split('\n'))) <= UIP for t in SRC), 'a sample longer than the editor reads'
    EDS = 1 + len(SAMPLES)
    # each editor's radio button right before it in .frame: '.pkr:checked + .ed' is the editor that shows, for one set of
    # readback rules (ui_rb.css) and one display rule whatever the number of editors
    PKR = lambda e: f'<input type="radio" name="pk" id="pk{e}" class="pkr"{" checked=\"checked\"" if e == 0 else ""}/>'
    ui_css, ui_chain, ui_tls, ui_info = ccpage5.build(json.load(open(os.path.join(ROOT, 'compiler', 'lib.json'))), UIL, UIP, UIT, short=os.environ.get('SHORT', '1') == '1')
    print('compile chain', ui_info)
    css.append(lbl.group('Timeline scope: the RAM channels, the compiler\'s registers, the scan\'s done flag'))
    css.append("body { timeline-scope: " + ", ".join(["--" + n for n in WNAMES + NETTL] + ui_tls + ['--rbrdT']) + "; }")
else: css.append(memtree.scope(WNAMES + NETTL))
_sp, _sc = memtree.shared(); props += [lbl.group('RAM write channels')] + _sp; css += _sc
for w in range(WB):
    _mp, _mc = memtree.css(CHW, {n: (rextent(n, H, e), OFF) for n, H, OFF, e in WREGS if n[2:] in (f"{w}{c}" for c in CHW)}, BANKN, WOFF, prefix=str(w), ni=True)
    props += _mp; css += [lbl.group(f'Bank {w}')] + _mc
for w in range(WB):
    _wr = {n: (rextent(n, H, e), OFF) for n, H, OFF, e in WREGS if n[2:] in (f"k{w}{c}" for c in CH)}
    _mp, _mc = memtree.css(CH, _wr, KN, COFF, prefix=f"k{w}", unit=CPX)
    props += _mp; css += [lbl.group(f'Console bank {w}')] + _mc
# In Chrome a console cell's leaf moves its own glyph: a strip of the 96 characters after it (the last, □, a character that isn't ASCII: ccpage5 TOFU),
# one every 240 px, has a top margin of -100% of the leaf's width, 240 px x (4 + code) (a percentage margin goes by the width), and an 11 x 20 px box
# around them clips it to one character. (240 px is a whole number of device px at every zoom Chrome has times a display scale in eighths, so all letters
# are rounded alike and stand on one line. Until 2026-12-24 the leaf was 2^20 + code px wide, the margin -2000% and a character 20 px: a width is cut to
# 1/64 device px and a float holds 24 bits, and 20 times either error put letters up to 4 px off the line at 125%, 175%, 250%.) Layout alone
# does it, in the cells written. Readers (anchor-size() on every cell, each time the box was laid out) and a counter for the character took
# 13% of FizzBuzz's style time, and a changed counter makes Chrome walk the whole document (ENGINE_NOTES 123)
GLYPH = (11, 20)     # px a character
def glyph_svg(chars, w, h, pitch, style):
    """an image of the characters in a column, each in a box of w x h px, one every pitch px, as the page's own text would show them"""
    body = ("\n" * (pitch // h)).join(_h.escape(c) for c in chars)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{pitch * len(chars)}"><foreignObject width="{w}" height="{pitch * len(chars)}">'
           f'<pre xmlns="http://www.w3.org/1999/xhtml" style="margin: 0; line-height: {h}px; {style}">{body}</pre></foreignObject></svg>')
    return f'url("data:image/svg+xml,{quote(svg)}")'
def glyph_box(cell, cls, leaf):
    r_, c_ = divmod(cell - (OUT_BASE - ROM), COLS)
    return f'<div class="{cls} oc" style="left: {8 + GLYPH[0] * c_}px; top: {8 + GLYPH[1] * r_}px"><div class="cg">{leaf}</div></div>'
if LK:
    css.append(lbl.section('Console', f'{COLS} x {ROWS} cells: each leaf\'s width moves a strip of the characters behind an {GLYPH[0]} x {GLYPH[1]} px box'))
    css.append(f".oc {{ position: absolute; width: {GLYPH[0]}px; height: {GLYPH[1]}px; overflow: clip; contain: strict; }}"
               f" .cg {{ position: absolute; left: 0; top: -1px; width: max-content; }}"     # (-1px: the leaf's own height)
               f" .cg::after {{ content: \"\"; display: block; width: {GLYPH[0]}px; height: {96 * CPX}px; margin-top: calc(-100% + {CPX * (COFF + 32)}px);"
               f" background: {glyph_svg([*map(chr, range(32, 127)), '\u25a1'], *GLYPH, CPX, 'font-family: ui-monospace, monospace; font-size: 16px; color: #eee')}; }}")
else: css.append(lbl.section('Console', f'one reader per console cell ({COLS} x {ROWS}), drawn with the ascii counter style'))
for i in range(0 if LK else OUT_SIZE):
    r_, c_ = divmod(i, COLS)
    css.append(f".oc{i} {{ width: anchor-size(--c{OUT_BASE - ROM + i} width, {WOFF}px); left: calc(8px + {c_} * 11px); top: calc(8px + {r_} * 20px); }}")
if not LK or NETSHOW: css.append('@counter-style ascii { system: fixed 32; symbols: ' + " ".join('"\\""' if c == 34 else '"\\\\"' if c == 92 else f'"{chr(c)}"' for c in range(32, 127)) + '; fallback: blank; }')
if not LK or NETSHOW: css.append('@counter-style blank { system: cyclic; symbols: " "; }')

_readers = "" if LK else f"""  .oc {{ position: fixed; height: 20px; container-type: inline-size; visibility: hidden; font: 16px/20px ui-monospace, monospace; color: #eee; }}
  .oc > b {{ --code: calc(100cqi / 1px - {WOFF}); counter-set: ch var(--code); font-weight: 400; visibility: visible; display: inline-block; width: 11px; }}
  .oc > b::after {{ content: counter(ch, ascii); }}
"""
static = f"""
  {lbl.section('Page and machine layout', 'hand-written')}
  body {{ font: 15px/1.5 system-ui, sans-serif; margin: 0; color: #222; background: #fff; }}
  h1 {{ font-size: 1.1rem; font-weight: 600; margin: 0 0 .3rem; }}
  .head {{ position: fixed; left: {COLS * 11 + 48}px; top: 16px; width: 34rem; }}
  .head p {{ margin: .3rem 0; color: #444; }}
  .head pre {{ font: 12px/1.35 ui-monospace, monospace; background: #f4f4f4; padding: .5rem .7rem; border-radius: 4px; margin: .4rem 0; }}
  .status {{ font-family: ui-monospace, monospace; color: #666; font-size: 13px; }} .status b {{ color: #222; margin-right: .8em; font-weight: 600; }}
  .num {{ counter-set: v var(--v); }} .num::after {{ content: counter(v); }}
  .mem {{ height: 0; overflow: hidden; }}
  .w {{ width: fit-content; height: 1px; }}
  .cell {{ display: block; content-visibility: hidden; width: fit-content; height: 1px; contain-intrinsic-size: auto {WOFF}px; }}
  .rp {{ position: fixed; top: 0; left: 0; visibility: hidden; height: 1px;{'' if FF else ' container-type: inline-size;'} }}
  .f, .x, .c {{ display: contents; }}
  .regs {{ height: 0; overflow: hidden; }}
  .reg {{ position: relative; overflow: hidden; width: 1px; }}
  .sub {{ position: absolute; left: 0; width: 1px; height: 1px; }}
  .sreg {{ {SCROLLER} }} .ssub {{ display: block; {SUBJECT} }}
  {'.cons .mem { overflow: visible; } ' if LK else ''}.cons {{ position: fixed; left: var(--x0, 16px); top: 16px; width: {COLS * 11 + 16}px; height: {ROWS * 20 + 16}px; contain: strict; }}
  .con {{ position: absolute; inset: 0; background: #151515; border-radius: 6px; }}
{'''  %s { animation: ffj 1s linear infinite; } @keyframes ffj { to { width: %dpx; } } .con { inset: 0 auto auto 0; width: %dpx; height: %dpx; }
''' % ('#run:checked ~ #clkw .cons' if UI else '.cons', COLS * 11 + 76, COLS * 11 + 16, ROWS * 20 + 16) if FF else ''}{_readers}"""
if FF: css = [ffox.lower(c) if 'if(' in c else c for c in css]
# DUP=a,b: every declaration of --a, --b gets a copy under --dup<name> (registered alike): its cost, results unchanged
def dup_decl(text, nm):
    out, i, key = [], 0, f"--{nm}: "
    while True:
        j = text.find(key, i)
        if j < 0 or (j > 0 and text[j - 1] not in ' {;'): out.append(text[i:] if j < 0 else text[i:j + 1]); i = j + 1 if j >= 0 else None
        else:
            d, k = 0, j + len(key)
            while d or text[k] != ';': d += {'(': 1, ')': -1}.get(text[k], 0); k += 1
            out.append(text[i:k + 1] + f" --dup{nm}: " + text[j + len(key):k] + ";"); i = k + 1
        if i is None: return "".join(out)
if os.environ.get('DUP'):
    for nm in os.environ['DUP'].split(','):
        css = [dup_decl(c, nm) for c in css]
        props.append(f'@property --dup{nm} {{ syntax: "<integer>"; inherits: {"false" if nm in LOCAL else "true"}; initial-value: 0; }}')
# ---------------- BENCH=1: the chain alone (chainbench.js), started from the state of the first pass csssim runs with all
# K levels executing (STALL=1: the chain stopped at its top). The root's inline style holds the state.
if os.environ.get('BENCH'):
    import copy, csssim as sim, cssref as ref
    sm = sim.Sim(ref.load(os.environ['PROG']))
    while True:
        before = copy.deepcopy(sm); n, why = sm.run_pass(K)
        if why == 'K' or sm.st['halt']: break
    assert why == 'K', 'no pass runs all K levels'
    b0 = before; cw = b0.fill(b0.pending, 0) if b0.pending is not None else 0; b0.pending = None
    st = b0.st; stall = int(os.environ.get('STALL', '0'))
    tval = lambda k: 0 if b0.tag[k // 2][k % 2] is None else 2 * (b0.tag[k // 2][k % 2] + 1) + b0.dirty[k // 2][k % 2]
    root = ([f"--pc: {st['pc']}", f"--fp: {st['fp']}", f"--optr: {st['optr']}", f"--pst: {st['pst']}", f"--steps: {st['steps']}",
             f"--stop: {stall}", f"--cw: {cw}"] + [f"--T{k}: {tval(k)}" for k in range(NL)] + [f"--F{s_}: {b0.fifo[s_]}" for s_ in range(NSET)] +
            (["container-name: f x c", "--ok: 2", f"--nfp: {st['fp']}", f"--npst: {st['pst']}", f"--rom: {int(st['pc'] < ROM)}"] if LK else []) +
            [f"--W{k}_{j}: {b0.words[k // 2][k % 2][j]}" for k in range(NL) for j in range(4)] +
            [f"--IT{i}: {0 if b0.itag[i][0] is None else b0.itag[i][0] + 1}" for i in range(ISET)] + [f"--IW{i}_{j}: {b0.iwords[i][0][j]}" for i in range(ISET) for j in range(4)])
    chain = '<i class="end"></i>'
    for _ in range(K): chain = f'<i class="f"><i class="x"><i class="c">{chain}</i></i></i>'
    css = [c for c in css if not c.startswith('#cpu')]
    page = (f'<!doctype html><html lang="en"><meta charset="utf-8"><title>Register CSS CPU chain bench</title><style>{static}' + "\n".join(props + css) +
            f'</style><div id="root" style="{"; ".join(root)}">{chain}</div></html>')
    end = sm.st if not stall else st
    json.dump({'pc': end['pc'], 'sp': 0, 'fp': end['fp'], 'steps': end['steps'], 'K': K, 'stall': stall}, open(outp + '.json', 'w'))
    open(outp, 'w').write(page); print(outp, len(page), 'bytes; bench pass', sm.passes, 'K', K, 'stall', stall); sys.exit()

# ---------------- HTML
# the modems: one slot + iframe per two parts; net/server.js gives the page's modems a group id as it serves the page.
# NODECSS=1: modem i's documents are static files beside the page, nm<i>a.html and nm<i>b.html (net/nodecss/build.py)
NODECSS = os.environ.get('NODECSS') == '1'
MODEMS = "".join(f'<div class="nslot np{i}"><div class="nclip"><iframe class="modem" loading="lazy" src="'
                 + (f'nm{i}a.html#t"' if NODECSS else f'/net/m0.html?part={i}&amp;n={NP}{"&amp;show" if NETSHOW else ""}#t"') +
                 f' title="network modem {i}" aria-hidden="true"></iframe></div></div>' for i in range(NS))
STATIC_CELLS = set(range(R.LAYOUT['data_base'] + R.SDATA - ROM, image.get('init', R.LAYOUT['init']) + R.SDATA - ROM)) | {R.LAYOUT['data_base'] - ROM}
LIVE = (set() if UI else STATIC_CELLS) | {a - ROM for a in R.GINIT}     # on the editor page the compile chain's overlays hold code, strings and staging; the globals start undefined
mem_of = lambda im: "".join(memtree.html(im["ram"], list(range(w, RAMN, WB)), WOFF, prefix=str(w), live=LIVE) for w in range(WB))
mem_html = mem_of(image)
# the console's trees and readers in one contain: strict box: a pass that doesn't write the console doesn't lay it out
con_html = "".join(memtree.html(image["ram"], list(range(OUT_BASE - ROM + w, OUT_BASE - ROM + OUT_SIZE, WB)), COFF, prefix=f"k{w}", box=glyph_box if LK else None, unit=CPX) for w in range(WB))
# no ROM leaves: instructions come from the fetch table, and a data read below RAM gives 0 (a read port's leaf name --rom
# names nothing). ~6,000 leaves cost ~8 ms a frame, which the readback scan (one column per frame) and every pass pay
rom_html = ''
console = "" if LK else "\n".join(f'<div class="oc oc{i}"><b></b></div>' for i in range(OUT_SIZE))
_con = "" if LK else '<div class="con"></div>' + ("\n" if UI else "\n    ") + console
# (the background first: the cells draw on it. Its label is all a screen reader gets of the output, ARCHITECTURE §3.2)
if LK: con_html = f'<div class="con" role="img" aria-label="The program\'s output, drawn as pictures of letters: a screen reader can\'t read it"></div>{con_html}'
RUNX = lambda n, e: X(e) * S.run if UI and n not in ('k', 'par', 'tprev') else X(e)     # Edit (run = 0) zeroes the registers
if SHREG:     # (one scroller, two registers a subject: anatomy/REPORT.md, -2.7 ms a frame at 392 registers)
    subj = f'<div class="sreg" style="{scroller(SREG)}">' + "".join(f'<i class="ssub" style="{st}"></i>' for st in pack([(f"--{n}", direct_offset(T(RUNX(n, e)), OFF)) for n, H, OFF, e in regs if e is not None])) + '</div>'
else: subj = "".join(f'<div class="reg" style="height: {H}px"><div class="sub" style="view-timeline-name: --{n}; top: calc(({T(RUNX(n, e) + OFF)}) * 1px)"></div></div>' for n, H, OFF, e in regs if e is not None)
if UI: subj += (f'<div class="rp" style="width: anchor-size(--ccdone width, 0px){"; container-type: inline-size; height: calc(1px + var(--npar) * 1px)" if FF else ""}"><div class="reg" style="height: 2px">'
                '<div class="sub" style="view-timeline-name: --ccok; top: calc(min(1, round(100cqi / 1px)) * 1px)"></div></div></div>')
PSUB = lambda n: f'<div class="preg"><div class="psub" style="view-timeline: --{n} inline"></div></div>'
if FF: subj += "".join(f'<i class="pq{q}"><i class="pq">' + "".join(f'<div class="rp rb{w}">{PSUB(f"mv{o + w}")}</div>' for w in range(WB)) + '</i></i>' for q, o in (("x", 0), ("y", WB)))
else: subj += "".join(f'<div class="rp rp{i}"><div class="reg" style="height: {M20}px"><div class="sub" style="view-timeline-name: --mv{i}; top: calc(100cqi - {WOFF - M20 // 2}px)"></div></div></div>' for i in range(2 * WB))
chain = f'<div class="ex"><div class="regs" aria-hidden="true">{subj}</div></div>'
for lv in range(K - 1, -1, -1):
    chain = f'<i class="f"><i class="x"><i class="c">{chain}</i></i></i>'
    if FF: chain = f'<i class="g">{chain}</i>'
    if lv in STAGES: j = STAGES.index(lv); chain = f'<i class="sa{j}"><i class="sr1_{j}"><i class="sr2_{j}"><i class="sf{j}">{chain}</i></i></i></i>'

RDOPEN, RDCLOSE = "".join(f'<div id="{x[1:]}">' for x in RDSEL[:-1]), "</div>" * (NRD - 1)     # the readers around #cpu
blurb_of = lambda im: (f"<p>No font: style alone runs the bytecode, a register machine's three-address instructions. Each layout pass runs up "
         f"to {K} instructions as a chain of nested elements (fetch and decode, execute, commit) out of a 2-way, 32-line cache of RAM "
         f"held in custom properties. The first cache miss stops the chain; the next pass fills the line, and prefetches the next, "
         f"through anchor-size() read ports.</p>"
         f"<pre>{_h.escape(im.get('source', ''))}</pre>")
blurb = blurb_of(image)
# The CPU-only page runs from its load, and browsers draw frames while they parse, the more the busier the machine: a fill in such a frame
# read ports that weren't there yet, as 0s, and the program went wrong (2 of 155 pages at a load of 100; HISTORY's early HALT). So the
# machine isn't there before the document's last element is. (The editor's page runs on a press of Run, on elements before its last 3%.)
PARSED = '<i id="parsed"></i><style>#parsed { display: none; }</style>'
NUM = {v: v if FF else n for n, v in (("shs", "steps"), ("shp", "pc"), ("shf", "fp"))}
if not UI: css.append('body:not(:has(> #parsed)) > #clk { display: none; }')
UNUSED = set()
if LK:     # a registered name nothing uses (Firefox's, an untaken option's) would cost Chrome in every animation rebuild all the same (ENGINE_NOTES 4, 124)
    UNUSED = set(P) - set(re.findall(r'--([\w-]+)', "\n".join([*css, chain, mem_html, con_html])))
    props = [p for p in props if not any(p.startswith('@property --') and p[12:p.index(' {')] == n for n in UNUSED)]
if not UI:
    page = f"""<!doctype html>
    <html lang="en">
    <meta charset="utf-8">
    <title>JavaScript on a CSS CPU</title>
    <style>
    {lbl.header('js-minus-js/machine/gen_css.py', 'js-minus-js/docs/ARCHITECTURE.md')}
    {static}
    {chr(10).join(props)}
    {chr(10).join(css)}
    </style>
    {mem_html}{rom_html}{NSHOW_HTML}<div class="nlatch">{MODEMS}</div><div class="cons">{con_html}{_con}</div>
    <div id="clk">{RDOPEN}<div id="cpu">
    <div class="head">
    <h1>JavaScript on a pure-CSS CPU</h1>
    {blurb}
    <div class="status">steps <b class="num" style="--v: var(--{NUM['steps']})"></b> pc <b class="num" style="--v: var(--{NUM['pc']})"></b> fp <b class="num" style="--v: var(--{NUM['fp']})"></b>
     halt <b class="num" style="--v: var(--halt)"></b></div>
    </div>
    <div class="fl">{chain}</div>
    </div>{RDCLOSE}</div>{PARSED}
    </html>
    """
else:
    ui_props = uipage.props(WOFF, clear='#memw .cell') + [
        # (Edit: the globals back to undefined, as the CPU-only image starts them, cc_ref GINIT: hoisting, FCACHE's sentinel)
        f'#run:not(:checked) ~ #memw :is({", ".join(f".c{a - ROM}" for a in sorted(R.GINIT))}) {{ width: {R.UNDEF + WOFF}px; }}',
        f'#run:not(:checked) ~ #clkw .cons .cell {{ content-visibility: visible; width: {COFF * CPX}px; }}', '#memw { display: contents; }', *(['#run:not(:checked) ~ :is(#memw, #clkw) { --mrun: paused; }'] if FF else []),
                                     *([] if LK else ['.cons .oc { display: if(style(--ccgo: 1): block; else: none); }'])]
    edattr = ('contenteditable="plaintext-only"' if FF else 'contenteditable="true"') + ' spellcheck="false" autocapitalize="off" autocorrect="off" role="textbox" aria-multiline="true"'
    title = 'JavaScript in CSS'
    bar = (f'<div class="bar"><span class="label" id="in-label">Program</span><label class="runbtn" for="run"><span></span></label><span class="scanpos"></span>'
           f'<span class="unread">A line break from Shift+Enter or a paste isn\'t read: use Enter.</span>{"" if FF else "<span class=\"cut\"></span>"}</div>'
           f'<div class="picker" role="radiogroup" aria-label="Programs"><label for="pk0" data-icon="✎">yours</label>{"".join(f"<label for=\"pk{e + 1}\" data-icon=\"{ic}\">{_h.escape(lb)}</label>" for e, (_, lb, ic) in enumerate(SAMPLES))}</div>')
    editors = (f'<div class="fwrap"><div class="frame">{PKR(0)}<div id="ed" class="ed ed0" {edattr} aria-labelledby="in-label">{ui_rb.editor_html(image.get("source", ""))}</div>'
               + "".join(f'{PKR(e + 1)}<div class="ed ed{e + 1}" {edattr} aria-label="{_h.escape(lb)}">{ui_rb.editor_html(src)}</div>' for e, ((_, lb, _), src) in enumerate(zip(SAMPLES, SRC))) + '</div></div>')
    cons_box = f'<div class="cons">{con_html}{_con}</div>'
    app_regs = ui_rb.regs_html() + ui_rb.rhi_html(UIL) + ui_rb.pump_html()
    page_css = f"""{static}
{(ffox.lower if FF else str)(uipage.static(COLS, ROWS, UIL, UIP, WOFF, EDS))}
{chr(10).join(props)}
{(ffox.lower if FF else str)(chr(10).join(ui_props))}
{chr(10).join(css)}
{lbl.section('Editor scan', 'a font reads the editor back three columns a layout pass and latches them, three to a register')}
{(ffox.lower if FF else str)(ui_rb.css(UIL, UIP, EDS=EDS))}
{ui_css}
"""
    # the page's stylesheets: (file, the section it starts at, what writes it), in cascade order; each is a run of
    # consecutive sections, written to <page>/<file>.css beside the page (no file may pass Cloudflare's 25 MiB)
    SHEETS = [('page', 'Page and machine layout', 'machine/gen_css.py, machine/uipage.py'),
               ('machine-properties', 'Registered properties', 'machine/gen_css.py, machine/memtree.py'),
               ('cpu', 'Run / Edit', 'machine/gen_css.py, machine/uipage.py'),
               ('memory', 'RAM', 'machine/gen_css.py, machine/memtree.py'),
               ('console', 'Console', 'machine/gen_css.py'),
               ('scan', 'Editor scan', 'readback/ui_rb.py'),
               ('compiler-properties', 'Compiler: registered properties', 'compiler/ccpage5.py'),
               ('lexer', 'Lexer', 'compiler/ccpage5.py'),
               ('parser', 'Parser', 'compiler/ccpage5.py'),
               *((f'parser-{f}', f'Parser variants: {f}', 'compiler/ccpage5.py') for f, _, _ in ccpage5.FAMILIES)]
    secs = [(m.start(), m.group(1)) for m in re.finditer(r'/\* === (.*?) ===', page_css)]
    starts = []
    for name, sec_title, _ in SHEETS:     # (not `title`: the page's, used below)
        at = [i for i, (_, t) in enumerate(secs) if t == sec_title]
        assert len(at) == 1, f'sheet {name}: {len(at)} sections titled {sec_title!r}'
        starts.append(at[0])
    assert starts[0] == 0 and starts == sorted(starts), f'the sheets\' sections are out of order: {starts}'
    cuts = [secs[i][0] for i in starts] + [len(page_css)]
    sheets = [(name, lbl.header(f'js-minus-js/{gen}', 'js-minus-js/docs/ARCHITECTURE.md') + '\n' + page_css[a:b].strip() + '\n')
              for (name, _, gen), a, b in zip(SHEETS, cuts, cuts[1:])]
    sheet_dir = os.path.splitext(outp)[0]
    # One address for both browsers (ONE; ARCHITECTURE §7): Chrome's page holds Firefox's, ff/<page>, in a frame that Chrome doesn't load (lazy,
    # display: none) and that is all Firefox shows. Firefox would fetch a <link>'s sheet whatever its media; an @import whose supports() fails
    # it doesn't. A <style> holds the page back like a <link> does, so Chrome's progress bar (boot_links) goes on as before
    ONE = not FF and not NODECSS; GECKO = '(-moz-appearance: none)'
    links = [f'<style>@import url("{h}") supports(not {GECKO});</style>' if ONE else f'<link rel="stylesheet" href="{h}"/>'
             for h in (f'{os.path.basename(sheet_dir)}/{name}.css' for name, _ in sheets)]
    # The parser waits at each of them, and XML has no preload scanner to look past it: 16 round trips in a row, half the load time. So all are
    # asked for up front, page.css first (the loading screen's). Firefox's too: it starts the frame only after its first layout, with all the markup
    # here parsed. Each has a media feature only its browser knows, so neither asks for the other's (one_page.js)
    preload = ''.join(f'\n<link rel="preload" as="style" media="({only})" href="{d}{os.path.basename(sheet_dir)}/{name}.css"/>'
                      for only, d in (('device-posture', ''), ('min--moz-device-pixel-ratio: 0', 'ff/')) for name, _ in sheets) if ONE else ''
    one_css = (f'\n<style>#ff {{ display: none; }} @supports {GECKO} {{ body {{ margin: 0; }} body > :not(#ff) {{ display: none; }} '
               '#ff { display: block; position: fixed; inset: 0; width: 100%; height: 100%; border: 0; } }</style>') if ONE else ''
    one_frame = f'\n<iframe id="ff" loading="lazy" src="ff/{os.path.basename(outp)}" title="{title}"></iframe>' if ONE else ''
    h1 = 'JavaScript, compiled and run by a stylesheet'
    # (each sheet's share of the progress bar: its compressed size, as it comes over the network)
    boot = uipage.boot_html(h1) + '\n' + uipage.boot_links(links[1:], [len(zlib.compress(t.encode(), 6)) for _, t in sheets[1:]])
    page = f"""<html xmlns="http://www.w3.org/1999/xhtml" lang="en">
<head>
<meta charset="utf-8"/>
<title>{title}</title>{preload}
{links[0]}{one_css}
</head>
<body>{one_frame}
{boot}
<input type="checkbox" id="run" class="runcb" aria-label="Run"/>
<div id="memw">{mem_html}</div>{rom_html}{ui_chain}<div class="cst">{'<div class="csth"><div class="cstv"></div></div>' if FF else '<div class="cstv"></div>'}</div><div class="cst2"><b>more than {UIT} tokens</b></div>
<main id="app">
{app_regs}
<header><h1>{h1}</h1></header>
<section class="pane">
{bar}
{editors}
<div class="rbout"></div>
<p class="limit">Lines past {UIL} are not read.</p>
<p class="merged">A pasted code block shows and runs as one line. If it had several, undo (Ctrl+Z, or ⌘Z on a Mac) and paste it as plain text: Ctrl+Shift+V, or ⌥⇧⌘V on a Mac.</p>
</section>
{ui_rb.rpf_html()}{ui_rb.probes_html(UIL, UIP)}
</main>
{NSHOW_HTML}<div class="nlatch">{MODEMS}</div>
<div id="clkw">
{cons_box}
<div id="clk">{RDOPEN}<div id="cpu">
<div class="head">
<div class="status"><span>steps <b class="num" style="--v: var(--{NUM['steps']})"></b></span><span>pc <b class="num" style="--v: var(--{NUM['pc']})"></b> fp <b class="num" style="--v: var(--{NUM['fp']})"></b></span></div>
</div>
<div class="fl">{chain}</div>
</div>{RDCLOSE}</div></div>
</body>
</html>
"""
import collections
def lint(text, ints):
    """a registered <integer> whose value isn't one term (a number, or one function: calc(), if(), var(), …) is invalid at
    computed-value time and silently takes its initial value, 0: `--m: (1 - a) * b` must be `calc((1 - a) * b)`"""
    bad = []
    for m in re.finditer(r'(?:[{;]|^)\s*--([\w-]+): ', text, re.M):     # declarations only (not style(--x: v) conditions)
        if m.group(1) not in ints: continue
        i, d = m.end(), 0
        while i < len(text) and (d or text[i] not in ';}'): d += {'(': 1, ')': -1}.get(text[i], 0); i += 1
        val = text[m.end():i].strip()
        if re.fullmatch(r'-?\d+|inherit|initial', val): continue
        f = re.match(r'[a-z-]+\(', val)
        if not f: bad.append(f'--{m.group(1)}: {val[:60]}'); continue
        j, d = f.end(), 1
        while d: d += {'(': 1, ')': -1}.get(val[j], 0); j += 1
        if j != len(val): bad.append(f'--{m.group(1)}: {val[:60]}')
    return bad
_bad = lint("\n".join(css), set(re.findall(r'@property --([\w-]+) \{ syntax: "<integer>"', "\n".join(props))))
assert not _bad, f'registered integers with more than one term: {_bad[:5]}'
assert not (_lost := UNUSED & set(re.findall(r'--([\w-]+)', page_css if UI else page))), f'used, but dropped as unused: {sorted(_lost)}'
_dup = [n for n, c in collections.Counter(re.findall(r'@property (--[\w-]+)', page_css if UI else page)).items() if c > 1]
assert not _dup, f'properties registered twice (memtree.py, the compile chain and the scan have their own): {_dup}'
for path, text in [(outp, page)] + ([(f'{sheet_dir}/{n}.css', t) for n, t in sheets] if UI else []):
    assert len(text.encode()) < 20 << 20, f'{path} is {len(text.encode()) / 2**20:.1f} MiB: split it (Cloudflare serves at most 25 MiB per file)'
if UI:
    # the sheets first, then the page, so the page is the newest file (make's target)
    for name, text in sheets: lbl.check(text, f'{sheet_dir}/{name}.css')
    os.makedirs(sheet_dir, exist_ok=True)
    for f in os.listdir(sheet_dir):
        if f.endswith('.css') and f[:-4] not in {n for n, _ in sheets}: os.remove(os.path.join(sheet_dir, f))
    for name, text in sheets: open(os.path.join(sheet_dir, name + '.css'), 'w').write(text)
    print(' '.join(f'{name}.css {len(text) / 1e6:.2f} MB' for name, text in sheets))
open(outp, 'w').write(page)
if sys.argv[3:]:     # the other images' pages (tests/csscpu_pages.py): this one with their RAM and source
    assert not UI and page.count(mem_html) == page.count(blurb) == 1
    a, b = page.index(mem_html), page.index(blurb); con_ram = lambda im: im['ram'][OUT_BASE - ROM:OUT_BASE - ROM + OUT_SIZE]
    for js, path in zip(sys.argv[3::2], sys.argv[4::2], strict=True):
        im = json.load(open(js)); other = [k for k in image if k not in ('ram', 'source', 'steps', 'expected') and im.get(k) != image[k]]
        assert a < b and not other and con_ram(im) == con_ram(image), f'{js}: another machine than {sys.argv[1]} ({other})'
        open(path, 'w').write(page[:a] + mem_of(im) + page[a + len(mem_html):b] + blurb_of(im) + page[b + len(blurb):])
print(outp, len(page), 'bytes; K', K, 'ISSUE', ISSUE, '; registers', len(regs), '; properties', len(P) - len(UNUSED))
