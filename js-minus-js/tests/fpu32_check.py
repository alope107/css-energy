"""fpu32_check.py [--page] [n] — machine/fpu32.py (the FPU in 32-bit calc(), the Firefox page's) against cc_ref's doubles: every instruction on
n operand pairs (default 150) made of random bits, integers, neighbours of powers of two, halves, specials and pairs that nearly cancel,
each operation rounded to a 32-bit float as Firefox's calc() does (cssgraph.evaluate, single=True).
--page: the browser computes them instead (BROWSER=firefox python3 tests/fpu32_check.py --page), so its calc() is checked, not the model's.
QUIET=1: only the failures and the verdict."""
import json, math, os, random, struct, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('compiler', 'machine', 'tests')]
import cc_ref as R, fpu32 as F
from cssgraph.evaluate import compute
from par import pmap
ARGS = [a for a in sys.argv[1:] if a != '--page']; PAGE = '--page' in sys.argv; N = int(ARGS[0]) if ARGS else 150
def single(x): return struct.unpack('f', struct.pack('f', x))[0]
SPECIAL = {R.NAN: math.nan, R.INF: math.inf, R.NINF: -math.inf, R.MZERO: -0.0}

APPROX = {'FPOW', 'FEXP', 'FLOG', 'FSIN', 'FCOS', 'FTAN'}     # (~7 digits: FPOW exact for an integer power that fits a double)

def pool(rnd):
    k = rnd.randrange(9); sg = rnd.choice((-1.0, 1.0))
    if k == 0: return rnd.choice((0.0, -0.0, math.inf, -math.inf, math.nan, 1.0, -1.0, 0.5, -0.5, 1.5, 2.5, 5e-324, 1.7976931348623157e308, 2.2250738585072014e-308))
    if k == 1: return float(rnd.randrange(-300, 300))
    if k == 2: return float(rnd.randrange(-2 ** 53, 2 ** 53))
    if k == 3: return sg * math.ldexp(1.0, rnd.randrange(-60, 60)) * (1 + rnd.choice((0, 1, -1, 2, -2)) * 2.0 ** -rnd.choice((52, 53, 30, 11)))
    if k == 4: return sg * (rnd.randrange(1000) + 0.5)
    if k == 5: return round(sg * rnd.random() * 10 ** rnd.randrange(8), rnd.randrange(6))
    if k == 6: return sg * math.ldexp(1 + rnd.random(), rnd.randrange(-1021, 1023))
    if k == 7: return sg * float(rnd.randrange(1 << 20)) * 2 ** rnd.randrange(30)
    return sg * math.ldexp(1 + rnd.random(), rnd.randrange(-40, 60))

def operand(x, rnd, k, s, w, v):
    """fopnd's declarations for the double x: a line, or (an integer or a special) the value itself"""
    if x == x and not math.isinf(x) and x == int(x) and R.SMI_LO <= x <= R.SMI_HI and not (x == 0 and math.copysign(1, x) < 0) and rnd.random() < .7:
        return {k: 4, s: 1, v: int(x), **{f'{w}{j}': rnd.randrange(-9, 9) for j in range(4)}}
    L = R.fenc(x); kind = 3 if x != x else 2 if math.isinf(x) else 1 if x == 0 else 0
    return {k: kind, s: (L[0] > 0) - (L[0] < 0), v: 1 - R.DBLTAG + 8, **{f'{w}{j}': L[j] for j in range(4)}}

def run(decls, env):
    env = dict(env); rd = lambda p: env[p.name]
    for n, e in decls:
        x = compute(e, rd, single=True)
        if x != x or math.isinf(x): raise ValueError(f'--{n} is {x}')
        if abs(x) > 2 ** 31: raise ValueError(f'--{n} is {x}: past a 32-bit integer')
        env[n] = math.floor(single(x + .5))      # (as Firefox rounds an <integer>: in 32 bits, so an odd one past 2^23 goes up by one)
    return env
same = lambda a, b: (a != a and b != b) or (a == b and math.copysign(1, a) == math.copysign(1, b))

def cases(name):
    """(x, y, n, the operands' declarations) per case"""
    rnd = random.Random(name)
    for i in range(N):
        x, y = pool(rnd), pool(rnd); n = 0
        if name in ('FADD', 'FSUB') and i % 3 == 0 and x == x and abs(x) < 1e300: y = x * rnd.choice((-1, 1)) * (1 + rnd.choice((0, 1, -1, 3)) * 2.0 ** -rnd.choice((52, 51, 40, 20, 54)))
        if name in ('FDIV', 'FSQRT', 'FMOD', 'FCOK', 'FCDIG', 'FDIGIT', 'FLOG', 'FLOG10', 'FPOW'):      # (no subnormal operands)
            x, y = (a if a == 0 or a != a or abs(a) >= 2.3e-308 else 1.25 for a in (x, y))
        if name == 'FMOD' and math.isfinite(x) and math.isfinite(y) and y and abs(x) > 2.0 ** 130 * abs(y): x = math.fmod(x, 1e9) + .25
        if name in ('FSCALE', 'FP10', 'FCONST', 'FDIGIT', 'FCOK', 'FCDIG'):
            n = {'FSCALE': rnd.randrange(-80, 80), 'FP10': rnd.randrange(309), 'FCONST': rnd.randrange(8), 'FDIGIT': rnd.randrange(17)}.get(name, 0); y = float(n)
        if name == 'FTPLO' and (abs(x) > 1e290 or abs(y) > 1e290 or math.isinf(x * y)): continue     # (Dekker's splitting overflows)
        if name == 'FINT' and math.isfinite(x) and abs(x) >= R.SMI_HI: x = math.fmod(x, 2.0 ** 18)                         # (its callers' range)
        if name == 'FPOW' and i % 2: x, y = float(rnd.randrange(-12, 13)), float(rnd.randrange(-3, 16))
        if name in ('FEXP', 'FSIN', 'FCOS', 'FTAN') and math.isfinite(x) and abs(x) > 300: x = math.fmod(x, 20)
        if name == 'FDIGIT': x = float(rnd.randrange(10 ** rnd.randrange(1, 18)))
        if name in ('FCOK', 'FCDIG'):
            x = abs(x) if x == x and 0 < abs(x) < 2.0 ** 53 else rnd.random() + .1; x = x if x > 1e-6 else x + .001
            if i % 2: x = float('%.*g' % (rnd.randrange(1, 17), x))
            n = min(22, max(0, rnd.randrange(1, 18) - 1 - math.floor(math.log10(x)))); y = float(n)
            if x * 10.0 ** n >= 1e17: continue
        env = {'op': R.OP[name], **operand(x, rnd, 'fpk', 'fps', 'pw', 'xB'), **operand(y, rnd, 'flk', 'fls', 'lw', 'yC')}
        if name in ('FSCALE', 'FP10', 'FCONST', 'FDIGIT', 'FCOK', 'FCDIG'): env.update(flk=4, yC=n)
        yield x, y, n, env

def judge(name, x, y, n, env, r):
    """what is wrong with the results r (None: nothing)"""
    if name in R.FVOPS: got, want = r['fval'], R.fval_op(name, x, y, env['xB']); ok = got == want
    elif name == 'FCOK': got, want = r['gok'], R.fcand(x, n)[1]; ok = got == want
    elif name == 'FCDIG': c = R.fcand(x, n)[0]; got, want = [r[f'gl{j}'] for j in range(4)], [c // 10 ** (5 * j) % 100000 for j in range(4)]; ok = got == want
    else:
        L = [r[f'frw{j}'] for j in range(4)]; got, want = R.fdec(L), R.fline_op(name, x, y); ok = same(got, want) and L == R.fenc(want)
        if name in APPROX and not (ok := same(got, want)) and math.isfinite(want) and math.isfinite(got):
            ok = abs(got - want) <= 3e-6 * max(abs(want), 1e-3 if name != 'FPOW' else 0) * (1 + (abs(x) if name == 'FEXP' else abs(y * math.log2(abs(x) or 1)) if name == 'FPOW' else abs(x)))
            if name == 'FPOW' and y == int(y) and abs(y) < 128 and math.isfinite(x) and abs(want) < 2.0 ** 53 and y >= 0 and x == int(x): ok = False     # (exact)
        if name == 'FMOD' and x == x and y and math.isfinite(x) and abs(x) > 2.0 ** 132 * abs(y): ok = got != got
    return None if ok else f'{x!r} {y!r}: {got!r}, want {want!r}'

def check(name):
    d = F.ops(name); bad = []
    for x, y, n, env in cases(name):
        try: bad.append(judge(name, x, y, n, env, run(d, env)))
        except ValueError as e: bad.append(f'{x!r} {y!r}: {e}')
    return name, [b for b in bad if b]

def in_browser(names):
    """the same cases computed by the browser ($BROWSER), from the declarations as gen_css.py writes them"""
    import alu, ffox
    page = {n: {'css': [(k, ffox.numbers(alu.css(e))) for k, e in F.ops(n)], 'cases': [c[3] for c in cases(n)]} for n in names}
    with tempfile.TemporaryDirectory() as t:
        f = os.path.join(t, 'cases.json'); json.dump(page, open(f, 'w'))
        out = json.loads(subprocess.run(['node', os.path.join(ROOT, 'tests', 'fpu32_page.js'), f], check=True, stdout=subprocess.PIPE).stdout)
    return [(n, [b for (x, y, k, env), r in zip(cases(n), out[n]) if (b := judge(n, x, y, k, env, r))]) for n in names]

if __name__ == '__main__':
    names = [o for _, os_, f in F.GROUPS if f for o in os_]; k = 0
    for n, bad in in_browser(names) if PAGE else pmap(check, names):
        k += bool(bad)
        if bad or os.environ.get('QUIET') != '1': print(f'{"FAIL" if bad else "PASS"} {n}' + (f': {len(bad)} of {N}; ' + '; '.join(bad[:3]) if bad else ''))
    print(f'FAIL {k} of {len(names)}' if k else f'PASS {len(names)}/{len(names)}'); sys.exit(bool(k))
