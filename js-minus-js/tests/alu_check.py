"""alu_check.py — the CSS CPU's arithmetic (machine/alu.py, which the page prints and csssim runs) against the reference
compiler's (compiler/cc_ref.py): what a word holds, the dynamic operators' fast paths, user code's jumps. Values: every
range's edges, the specials, small integers and random words; operator pairs: the same kinds of value crossed. ~1 s.

    python3 tests/alu_check.py
"""
import os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, 'machine'), os.path.join(ROOT, 'compiler'), os.path.join(ROOT, '..', 'shared', 'py')]
import alu, cc_ref as R
from cssgraph.pyfn import function
from verdict import Verdict

W = 1 << 19
rng = random.Random(1)
REF = {'isstr': R.isstr, 'isarr': R.isarr, 'isobj': R.isobj, 'isdbl': R.isdbl, 'isfun': R.isfun, 'isref': R.isref,
       'own': lambda v: R.STRP0 <= v + R.STRTAG < R.SEND, 'special': R.isspecial, 'smi': R.issmi, 'catv': R.catv,
       'neg': lambda v: v < 0, 'nz': lambda v: 0 if v == R.MZERO else v, 'nul': lambda v: v in (R.NULL, R.UNDEF),
       'norm': lambda v: 1 if v == R.TRUE else 0 if v in (R.FALSE, R.MZERO) else v}

# the values: each predicate's edges (where cc_ref's answer changes: a scan in steps of 64, then bisection; their
# intervals are thousands wide, and nul's two points are among the specials, all of which are in), the specials, small
# integers, random words
edges = set()
for name, f in REF.items():
    if name in ('catv', 'nz', 'norm', 'isref', 'nul'): continue      # (isref's edges are the others')
    for lo in range(-W, W - 64, 64):
        if f(lo) != f(lo + 64):
            a, b = lo, lo + 64                            # f(a) != f(b): the change is in (a, b]
            while b - a > 1:
                m = (a + b) // 2
                if f(m) == f(a): a = m
                else: b = m
            edges.update((b - 2, b - 1, b, b + 1))
VALUES = sorted({v for v in edges if -W <= v < W} | set(range(R.SPV0, W)) | set(range(-40, 41)) | {-W, W - 1}
                | {rng.randrange(-W, W) for _ in range(20000)})

v = Verdict(quiet=os.environ.get('QUIET') == '1')     # (QUIET=1: the failures and the last line)
x = alu.xB
for name, ref in REF.items():
    f = function(getattr(alu, name)(x), (x,))
    bad = [u for u in VALUES if f(u) != int(ref(u))]
    v.ok(f'alu.{name}', not bad, f'{len(VALUES)} values' + (f', first wrong {bad[0]}: {f(bad[0])} (cc_ref {int(ref(bad[0]))})' if bad else ''))

# operator pairs: one or two of each kind of value, the integers' edges and their neighbours, crossed; and random integers
kinds = [R.STRV_LO, R.STRP0 - R.STRTAG, R.STRV_HI - 1, R.ARRTAG + R.HEAP0, R.HEAP0 - R.OBJTAG, -R.DBLTAG, -R.FUNTAG,
         *range(R.SPV0, W), -W, W - 1]
ints = [0, 1, -1, 2, -2, 3, 5, -7, 31, 32, 33, 1000, -1000, R.SMI_LO, R.SMI_LO + 1, R.SMI_HI, R.SMI_HI - 1, 512, 511, -512]
PAIRS = [(a, b) for a in kinds + ints for b in kinds + ints]
NCROSS = len(PAIRS)
PAIRS += [(rng.randint(R.SMI_LO, R.SMI_HI), rng.choice((rng.randint(-40, 40), rng.randint(R.SMI_LO, R.SMI_HI))))
          for _ in range(3000)]

dyn = alu.dyn_fns()
for op in R.DYNOPS:
    ok, val = dyn[op]; bad = []; n = 0
    for k in (range(8) if op == 'DBIT' else (0,)):
        for a, b in (PAIRS[:NCROSS + 300] if op == 'DBIT' else PAIRS):     # (DBIT: 8 operators, each slow to model)
            if op == 'DNEG': b = 0                  # (DNEG A, B has C #0: cc_ref.dyn_fast's double test reads it)
            n += 1; r = R.dyn_fast(op, a, b, k)
            got = val(a, b, 1024 * k) if ok(a, b, 1024 * k) else None
            if got != r: bad.append((a, b, k, got, r))
    v.ok(f'alu.DOK/DVAL {op}', not bad, f'{n} pairs' + (f', first wrong (x, y, k, page, cc_ref) {bad[0]}' if bad else ''))

for op, (fast, cond) in alu.jump_fns().items():
    ng = op[1] == 'N' and op != 'JNE'; dop = 'D' + op[1 + ng:]; bad = []
    for a, b in PAIRS:
        r = R.dyn_fast(dop, a, b)
        got = None if not fast(a, b) else bool(cond(a, b))
        want = None if r is None else (r == R.TRUE) != ng
        if got != want: bad.append((a, b, got, want))
    v.ok(f'alu.JFAST/JCOND {op}', not bad, f'{len(PAIRS)} pairs' + (f', first wrong (x, y, page, cc_ref) {bad[0]}' if bad else ''))
v.done()
