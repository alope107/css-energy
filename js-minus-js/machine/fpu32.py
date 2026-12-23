"""fpu32.py — the FPU's instructions in 32-bit calc() (FF=1): IEEE doubles, computed exactly from integers below 2^24
(below 2^23 in a declaration of its own: Firefox rounds an <integer> by adding 1/2 in 32 bits, which moves an odd one past that).

Firefox computes calc() in 32-bit floats, so gen_css.py's FPU, which lets calc() add and multiply doubles, can't run there. Here
a mantissa is five limbs of 11 bits (a product of two limbs, and a sum of four such products, is below 2^24) and every
operation carries them the way it would be done on paper; one packer (Pack) rounds half to even, once, for all of them.

  ops(op)  -> [(name, Expr)]     the declarations that turn the operands (fopnd's --fpk --fps --pw0..3 --xB, --flk --fls --lw0..3
                                 --yC) into the result: --frw0..3 (a number line, cc_ref.fenc) or --fval (a value)
  GROUPS                         the instructions that share a rule (an if() is arithmetic here, so every branch in a rule is
                                 computed: each group is an instruction class of its own)

tests/fpu32_check.py runs them in Python with 32-bit rounding after every operation against cc_ref's doubles.
Exact: FLD FADD FSUB FMUL FDIV FSQRT FFLOOR ... FTRUNC FABS FTPLO FSCALE FP10 (0 .. 308) FCONST, the values, the digits and the bitwise
operators. FMOD: exact while the quotient is below 2^132, else NaN. Approximate, to 32-bit floats' ~7 digits: FPOW FEXP FLOG FSIN FCOS
FTAN. A subnormal operand of FDIV, FSQRT, FMOD, FLOG, FLOG10 or FPOW isn't normalised (wrong)."""
import math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'shared', 'py'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'compiler'))
import cc_ref as R
from cssgraph.expr import INTEGER, Fn, abs_, clamp, cos, mod, pow_, round_, sign, sin, sqrt
from cssgraph.ints import and_, eq, fdiv, ge, gt, lift, lt, mn, mx, ne, or_
from cssgraph.program import Prop

B, LB = 2048, 11
_P = {}
def reg(n):
    if n not in _P: _P[n] = Prop(n, INTEGER)
    return _P[n].leaf

class Prog:
    """declarations in order; let() names a value (each --<tag><name>: registered, not inherited)"""
    def __init__(self): self.d, self.names = [], set()
    def let(self, name, e, raw=False):
        name = name if raw else 'fq' + name
        assert name not in self.names, name
        self.names.add(name); self.d.append((name, lift(e))); return reg(name)

def sel(x, vals, lo=0):
    """vals[x - lo], 0 outside"""
    return sum((eq(x, lo + i) * v for i, v in enumerate(vals) if not (isinstance(v, int) and v == 0)), lift(0))
def p2(n): return pow_(2, n)
def ilog2(x, n): return sum(ge(x, 1 << j) for j in range(1, n))     # floor(log2 x), 0 for 0 (x < 2^n)

class Num:
    """an operand unpacked: --k flags, sign s, exponent e, mantissa words w1 w2 w3 and limbs m[0 .. 4] (value s * M * 2^(e - 52))"""
    def __init__(self, p, t, k, s, w, v):
        i = p.let(t + 'i', eq(reg(k), 4)); val = reg(v); a = p.let(t + 'a', abs_(val) * i); ie = p.let(t + 'l', ilog2(a, 20))
        self.inf = p.let(t + 'f', eq(reg(k), 2)); self.nan = p.let(t + 'n', eq(reg(k), 3)); W = [reg(f'{w}{j}') for j in range(4)]
        self.s = p.let(t + 's', i * (1 - 2 * lt(val, 0)) + (1 - i) * reg(s))
        self.w1 = p.let(t + 'x', i * round_(a * p2(16 - ie), mode='down') + (1 - i) * W[1])
        self.w2 = p.let(t + 'y', i * mod(a * p2(34 - ie), 1 << 18) + (1 - i) * W[2]); self.w3 = p.let(t + 'w', (1 - i) * W[3])
        fin = 1 - self.inf - self.nan
        self.z = p.let(t + 'z', fin * (1 - mn(1, self.w1 + self.w2 + self.w3)))
        self.e = p.let(t + 'e', i * ie + (1 - i) * (abs_(W[0]) - 1100) - self.z * 1099 * i)
        w1, w2, w3 = self.w1, self.w2, self.w3
        self.m = [p.let(t + 'm0', mod(w3, B)), p.let(t + 'm1', fdiv(w3, B) + 128 * mod(w2, 16)), p.let(t + 'm2', mod(fdiv(w2, 16), B)),
                  p.let(t + 'm3', fdiv(w2, 1 << 15) + 8 * mod(w1, 256)), p.let(t + 'm4', fdiv(w1, 256))]

def operands(p, y=True):
    x = Num(p, 'x', 'fpk', 'fps', 'pw', 'xB')
    return (x, Num(p, 'y', 'flk', 'fls', 'lw', 'yC')) if y else x

def shr(p, t, L, r, n):
    """limbs L >> r (r < 0: << -r): n limbs, and whether a 1 fell off"""
    a = p.let(t + 'a', fdiv(r, LB)); c = p.let(t + 'c', r - LB * a); lo = p.let(t + 'p', p2(c)); hi = p.let(t + 'q', p2(LB - c))
    G = [p.let(f'{t}g{j}', sum((eq(a, i - j) * l for i, l in enumerate(L)), lift(0))) for j in range(n + 1)]
    T = [p.let(f'{t}t{j}', round_(G[j] / lo, mode='down') + mod(G[j + 1], lo) * hi) for j in range(n)]
    return T, p.let(t + 's', mn(1, mod(G[0], lo) + sum((clamp(0, a - i, 1) * l for i, l in enumerate(L)), lift(0))))

def ripple(p, t, v):
    """limbs v (any integers below 2^23 in size) carried into 0 .. 2047; the last carry (negative: the whole number is)"""
    out, cy = [], lift(0)
    for j, x in enumerate(v):
        s = p.let(f'{t}u{j}', x + cy); out.append(p.let(f'{t}r{j}', mod(s, B))); cy = p.let(f'{t}k{j}', fdiv(s, B))
    return out, cy

def words(p, t, T):
    """five limbs shifted right by one bit, as a line's words (w3, w2, w1)"""
    return (fdiv(T[0], 2) + 1024 * mod(T[1], 256), fdiv(T[1], 256) + 8 * T[2] + (1 << 14) * mod(T[3], 16), fdiv(T[3], 16) + 128 * T[4])

class Pack:
    """the double nearest (sum L[j] 2^(11 j) + a bit less than 1 if stk) * 2^e0, ties to even: exponent e, words w1 .. w3, over, zero"""
    def __init__(self, p, t, L, e0, stk=0):
        h = p.let(t + 'h', mx(0, *[i * mn(1, l) for i, l in enumerate(L) if i])); lh = p.let(t + 'j', sel(h, L))
        q = p.let(t + 'e', mx(LB * h + ilog2(lh, LB) + e0 - 52, -1074)); self.r = p.let(t + 'b', q - e0)
        T, s = shr(p, t + 's', L, self.r - 1, 5)
        a, b, c = words(p, t, T)
        self.inc = p.let(t + 'i', mod(T[0], 2) * mn(1, s + lift(stk) + mod(fdiv(T[0], 2), 2)))
        self.exact = 1 - mn(1, s + mod(T[0], 2) + lift(stk)); self.T = T
        a = p.let(t + 'c', a + self.inc); b = p.let(t + 'd', b + fdiv(a, 1 << 18)); c = p.let(t + 'g', c + fdiv(b, 1 << 18)); up = p.let(t + 'u', fdiv(c, 1 << 17))
        self.w1, self.w2, self.w3 = c - up * (1 << 16), mod(b, 1 << 18), mod(a, 1 << 18)
        self.e = p.let(t + 'o', q + 52 + up); self.over = p.let(t + 'v', gt(self.e, 1023)); self.zero = p.let(t + 'z', 1 - mn(1, a + b + c))

def line(p, s, e, w, nan=0, inf=0, zero=0):
    """--frw0 .. 3 (cc_ref.fenc)"""
    nan = p.let('on', mn(1, lift(nan))); inf = p.let('of', (1 - nan) * mn(1, lift(inf))); zero = p.let('oz', (1 - nan) * (1 - inf) * mn(1, lift(zero)))
    fin = p.let('ok', 1 - nan - inf - zero); s = p.let('os', s)
    p.let('frw0', nan * 4000 + s * (inf * 3000 + zero + fin * (e + 1100)), raw=True)
    for j, x in enumerate(w): p.let(f'frw{j + 1}', fin * x, raw=True)

def packed(p, s, r, nan=0, inf=0, zero=0, over=1):
    line(p, s, r.e, (r.w1, r.w2, r.w3), nan, lift(inf) + r.over * (1 - mn(1, lift(zero))), lift(zero) + r.zero)

# ---- the instructions
def f_ld(p, op):
    x = operands(p, False); line(p, x.s if op == 'FLD' else 1, x.e, (x.w1, x.w2, x.w3), x.nan, x.inf, x.z)

def f_add(p, op):
    x, y = operands(p); ys = p.let('ys2', y.s * (1 - 2 * eq(reg('op'), R.OP['FSUB'])))
    # A, the larger, at limbs 5 .. 9 of ten; the smaller below it by the exponents' difference d (past 55: only a sticky bit)
    lt_ = p.let('lt', lt(8 * clamp(-1, x.e - y.e, 1) + 4 * sign(x.w1 - y.w1) + 2 * sign(x.w2 - y.w2) + sign(x.w3 - y.w3), 0))
    pick = lambda n, a, b: p.let(n, (1 - lt_) * a + lt_ * b)
    s, e = pick('gs', x.s, ys), pick('ge', x.e, y.e); d = p.let('gd', abs_(x.e - y.e)); far = p.let('gf', gt(d, 55))
    A = [pick(f'ga{j}', a, b) for j, (a, b) in enumerate(zip(x.m, y.m))]; C = [pick(f'gb{j}', b, a) for j, (a, b) in enumerate(zip(x.m, y.m))]
    sub = p.let('gm', ne(x.s, ys)); cn = p.let('gn', mn(1, sum(C[1:], C[0])))
    Y, _ = shr(p, 'v', [lift(0)] * 5 + C, mn(d, 120), 10); stk = p.let('gk', far * cn); sg = p.let('gg', 1 - 2 * sub)
    v = [((A[j - 5] if j >= 5 else 0) + sg * (1 - far) * Y[j]) - (sub * stk if j == 0 else 0) for j in range(10)]
    L, cy = ripple(p, 'w', v); r = Pack(p, 'r', L + [cy], e - 107, stk)
    both = p.let('gz', x.z * y.z); inf = or_(x.inf, y.inf); eqs = eq(x.s, ys)
    zero = p.let('g0', r.zero * (1 - stk))
    packed(p, p.let('gt', x.inf * x.s + (1 - x.inf) * (y.inf * ys + (1 - y.inf) * (both * (eqs * x.s + 1 - eqs) + (1 - both) * (zero + (1 - zero) * s)))),
           r, x.nan + y.nan + x.inf * y.inf * (1 - eqs), inf, zero)

def product(p, a, b, t=''):
    """the ten limbs of a * b (five each, the top one below 2^9)"""
    c = [p.let(f'{t}c{k}', sum((a[i] * b[k - i] for i in range(5) if 0 <= k - i < 5), lift(0))) for k in range(9)]
    d = [mod(c[0], B)] + [mod(c[k], B) + fdiv(c[k - 1], B) for k in range(1, 9)] + [fdiv(c[8], B)]
    return ripple(p, t + 'n', d)[0]

def f_mul(p, op):
    x, y = operands(p); r = Pack(p, 'r', product(p, x.m, y.m), x.e + y.e - 104); zero = or_(x.z, y.z)
    packed(p, x.s * y.s, r, x.nan + y.nan + x.inf * y.z + y.inf * x.z, or_(x.inf, y.inf), zero)

def f_tplo(p, op):
    # the product minus its double: the bits the packer dropped, less one unit where it rounded up
    x, y = operands(p); P = product(p, x.m, y.m); r = Pack(p, 'r', P, 0)
    U = [p.let(f'ub{j}', r.inc * eq(fdiv(r.r, LB), j) * p2(mod(r.r, LB))) for j in range(10)]     # (one unit: 2^r)
    keep = [p.let(f'ud{j}', mod(l, p2(clamp(0, r.r - LB * j, LB)))) for j, l in enumerate(P)]
    v = [p.let(f'uv{j}', (1 - 2 * r.inc) * k + u) for j, (k, u) in enumerate(zip(keep, U))]
    q = Pack(p, 't', ripple(p, 'w', v)[0], x.e + y.e - 104)
    nf = p.let('nf', x.nan + y.nan + x.inf + y.inf)
    packed(p, q.zero + (1 - q.zero) * x.s * y.s * (1 - 2 * r.inc), q, nf, 0, or_(x.z, y.z))

def norm(p, t, v, twice=False):
    """signed limbs v (the last one the top) with their carries passed up once"""
    k = [p.let(f'{t}k{j}', round_(x / B)) for j, x in enumerate(v[:-1])]
    r = [p.let(f'{t}r{j}', (x - B * k[j] if j < len(k) else x) + (k[j - 1] if j else 0)) for j, x in enumerate(v)]
    return norm(p, t + 'b', r) if twice else r

def quotient(p, digits, rem):
    """signed base-2048 digits (first the top) and the remainder -> their limbs, whether anything is left"""
    L, cy = ripple(p, 'rm', rem); neg = p.let('rn', lt(cy, 0)); stk = p.let('rs', mn(1, sum(L, neg)))
    d = list(reversed(digits)); Q, top = ripple(p, 'rq', [d[0] - neg] + d[1:-1]); return Q + [p.let('rt', d[-1] + top)], stk

def lead(m): return m[4] * B + m[3] + m[2] / B
def divide(p, X, D, dv):
    """the limbs of X / D * 2^55 (five each, D's bit 52 set; dv: lead(D)), and whether anything is left"""
    q = [p.let('q0', round_(lead(X) / dv))]; r = norm(p, 'd0', [a - q[0] * b for a, b in zip(X, D)] + [lift(0)])
    for i in range(1, 6):
        q.append(p.let(f'q{i}', round_((r[5] * B * B + lead(r)) * B / dv)))
        r = norm(p, f'd{i}', [(r[j - 1] if j else 0) - q[i] * D[j] for j in range(5)] + [r[4] + B * r[5]])
    return quotient(p, q, r)
def f_div(p, op):
    x, y = operands(p); bad = p.let('zd', y.z + y.inf + y.nan); dv = lead(y.m) + bad     # (no division by zero, and nothing to divide)
    Q, stk = divide(p, [(1 - bad) * a for a in x.m], y.m, dv); o = Pack(p, 'r', Q, x.e - y.e - 55, stk)
    packed(p, x.s * y.s, o, x.nan + y.nan + x.inf * y.inf + x.z * y.z, x.inf + y.z, or_(x.z, y.inf) * (1 - x.inf))

def f_sqrt(p, op):
    x = operands(p, False); od = p.let('od', mod(x.e, 2)); k = p.let('op', 8 * (1 + od))
    n, top = ripple(p, 'n', [k * m for m in x.m]); n = n + [top]     # M * 2^(3 + odd): the radicand in 1/2048^5, 1 .. 4
    y = sqrt(top + (n[4] + n[3] / B) / B)
    s = [p.let('q0', round_(y))]; s.append(p.let('q1', round_((y - s[0]) * B)))
    r = norm(p, 'd0', n[:5] + [top - s[0] * s[0], lift(0)])
    for i in range(1, 6):
        # the remainder of the root so far, times 2048: less q (2 S + q / 2048^i)
        if i > 1: s.append(p.let(f'q{i}', round_((r[6] * B * B + r[5] * B + r[4] + r[3] / B) * B / (2 * (s[0] * B + s[1] + (s[2] / B if i > 2 else 0)) + x.z + x.inf + x.nan))))
        q = s[i]; v = [(r[j - 1] if j else 0) - (2 * s[5 - j] * q if 5 - j < i and j < 6 else 0) - (q * q if j == 5 - i else 0) for j in range(6)]
        r = norm(p, f'd{i}', v + [r[5] + B * r[6]])
    Q, stk = quotient(p, s, r); o = Pack(p, 'r', Q, (x.e - od) / 2 - 55, stk); neg = lt(x.s, 0) * (1 - x.z)
    packed(p, x.s, o, x.nan + neg, x.inf, x.z)

MODT = 12
def f_mod(p, op):
    x, y = operands(p); D = y.m; bad = p.let('zd', y.z + y.inf + y.nan); dv = lead(D) + bad; g = p.let('mg', x.e - y.e); r = [*((1 - bad) * a for a in x.m), lift(0)]
    for t in range(MODT + 1):
        k = p.let(f'mk{t}', p2(clamp(0, g - LB * (t - 1), LB)) if t else 1); q = p.let(f'q{t}', round_((r[5] * B * B + lead(r)) * k / dv))
        r = norm(p, f'd{t}', [r[j] * k - (q * D[j] if j < 5 else 0) for j in range(6)], twice=True)
    L, cy = ripple(p, 'a', r); neg = p.let('mn', lt(cy, 0)); L, _ = ripple(p, 'b', [l + neg * d for l, d in zip(L, D + [lift(0)])])
    o = Pack(p, 'r', L[:5], y.e - 52); less = p.let('ml', mn(1, lt(g, 0) + y.inf + x.z))     # (|x| < |y| by the exponents: x)
    nan = x.nan + y.nan + x.inf + y.z + (1 - less) * gt(g, LB * MODT)
    line(p, x.s, less * x.e + (1 - less) * o.e, [less * a + (1 - less) * b for a, b in ((x.w1, o.w1), (x.w2, o.w2), (x.w3, o.w3))], nan, 0,
         x.z + (1 - less) * o.zero)

def integer(p, x, n=5, t='i'):
    """|x| below its point cut off: n limbs, and the half and the rest of what was cut (one bit more is kept: the half)"""
    T, s = shr(p, t, x.m, mn(51 - x.e, 90), n + 1); T1 = [p.let(f'{t}h{j}', fdiv(T[j], 2) + 1024 * mod(T[j + 1], 2)) for j in range(n)]
    return T1, mod(T[0], 2), s

def f_round(p, op):
    x = operands(p, False); T, half, rest = integer(p, x); neg = p.let('ng', lt(x.s, 0)); any_ = mn(1, half + rest); o_ = lambda n: eq(reg('op'), R.OP[n])
    inc = p.let('inc', o_('FFLOOR') * neg * any_ + o_('FCEIL') * (1 - neg) * any_ + o_('FROUND') * half * (1 - neg * (1 - rest)))
    big = p.let('big', ge(x.e, 52)); r = Pack(p, 'r', ripple(p, 'w', [T[0] + inc, *T[1:]])[0], 0)
    line(p, x.s, big * x.e + (1 - big) * r.e, [big * a + (1 - big) * b for a, b in ((x.w1, r.w1), (x.w2, r.w2), (x.w3, r.w3))], x.nan, x.inf, x.z + (1 - big) * r.zero)

def f_scale(p, op):
    x = operands(p, False); r = Pack(p, 'r', x.m, x.e - 52 + clamp(-2200, reg('yC'), 2200)); packed(p, x.s, r, x.nan, x.inf, x.z)

def table(p, x, rows, lo):
    """rows[x - lo] (four words each)"""
    for j in range(4): p.let(f'frw{j}', sel(x, [r[j] for r in rows], lo), raw=True)
def f_p10(p, op): table(p, reg('yC'), [R.fenc(R.cpow(10.0, n)) for n in range(309)], 0)
def f_const(p, op): table(p, reg('yC'), [R.fenc(R.FCONSTV[n]) for n in R.FCONSTS], 0)

LN2 = math.log(2)
def approx(p, s, e, m, nan, inf, zero):
    """a value s * m * 2^e known to a 32-bit float, m about 1 .. 2"""
    f = p.let('ap', round_(m * (1 << 23))); up = p.let('au', ge(f, 1 << 24) - lt(f, 1 << 23)); f = p.let('av', f * p2(-up)); e = p.let('ae', e + up)
    line(p, s, e, (fdiv(f, 128), mod(f, 128) * (1 << 11), lift(0)), nan, lift(inf) + gt(e, 1023), lift(zero) + lt(e, -1022))

# ---- the values
def f_norm(p, op):
    x = operands(p, False); T, half, rest = integer(p, x, 2); v = p.let('nv', T[0] + B * T[1]); sv = p.let('nx', x.s * v)
    ok = p.let('nk', (1 - half) * (1 - rest) * lt(x.e, 19) * ge(sv, R.SMI_LO) * ge(R.SMI_HI, sv)); i = eq(reg('fpk'), 4)
    neg = lt(x.s, 0); fin = p.let('ni', (1 - i) * (1 - x.nan) * (1 - x.inf) * (1 - x.z))
    p.let('fval', i * reg('xB') + (1 - i) * (x.nan * R.NAN + x.inf * (R.INF * (1 - neg) + R.NINF * neg) + x.z * R.MZERO * neg)
          + fin * (ok * sv + (1 - ok) * reg('xB')), raw=True)
def f_int(p, op):
    x = operands(p, False); T, _, _ = integer(p, x, 2); p.let('fval', (1 - x.nan) * (1 - x.inf) * lt(x.e, 20) * x.s * (T[0] + B * T[1]), raw=True)
def f_cmp(p, op):
    x, y = operands(p); nn = p.let('nn', mn(1, x.nan + y.nan)); X, Y = (p.let(n, a.s * (1 - a.z)) for n, a in (('cs', x), ('ct', y)))
    m = p.let('cm', sign(2 * (x.inf - y.inf) + (1 - x.inf) * (1 - y.inf) * sign(8 * clamp(-1, x.e - y.e, 1) + 4 * sign(x.w1 - y.w1) + 2 * sign(x.w2 - y.w2) + sign(x.w3 - y.w3))))
    d = eq(X, Y); p.let('fval', nn * 2 + (1 - nn) * ((1 - d) * sign(X - Y) + d * X * m), raw=True)
def f_expo(p, op):
    x = operands(p, False); p.let('fval', (1 - x.z) * (1 - x.nan) * (1 - x.inf) * mx(-1022, x.e), raw=True)
def f_log10(p, op):
    # the nearest power of ten by a float's logarithm (its error is far below the space between two powers), then compared
    x = operands(p, False)
    k = p.let('lk', round_(x.e * math.log10(2) + (x.w1 / 65536 - 1) * 0.30103 + 0)); lo = -323
    # (log10 of the mantissa by its chord is up to 0.026 low: k is the nearest power or the one next to it where that matters: both compared)
    tab = {n: R.fenc(R.cpow(10.0, n)) for n in range(lo, 309)}
    def at_least(t, k):
        w = [p.let(f'l{t}{j}', sel(k, [tab[n][j] for n in range(lo, 309)], lo)) for j in range(4)]
        return ge(8 * clamp(-1, x.e + 1100 - w[0], 1) + 4 * sign(x.w1 - w[1]) + 2 * sign(x.w2 - w[2]) + sign(x.w3 - w[3]), 0)
    p.let('fval', (1 - x.z) * (1 - x.nan) * (1 - x.inf) * (k - 1 + at_least('a', k)), raw=True)

P10 = [1, 10, 100, 1000, 10000]
def dec(p, L):
    """limbs L as four digits of base 1e5, low first: six bits at a time (1e5 * 2^6 < 2^23)"""
    nb = LB * len(L); ch = []
    for i in range(-(-nb // 6)):
        a, c = divmod(6 * i, LB); v = mod(fdiv(L[a], 1 << c), 64)
        if c > 5 and a + 1 < len(L): v = v + mod(L[a + 1], 1 << (c - 5)) * (1 << (LB - c))
        ch.append(v)
    D = [lift(0)] * 4
    for i, v in reversed(list(enumerate(ch))):
        cy, N = v, []
        for j in range(4):
            if 6 * (len(ch) - i) < 16 * j: N.append(lift(0)); continue     # (still 0)
            t = p.let(f'h{i}_{j}', D[j] * 64 + cy); cy = p.let(f'j{i}_{j}', round_(t / 100000, mode='down')); N.append(t - 100000 * cy)
        D = N
    return D
def f_digit(p, op):
    x = operands(p, False); T, _, _ = integer(p, x, 6); D = [p.let(f'dd{j}', d) for j, d in enumerate(dec(p, T))]; n = reg('yC')
    p.let('fval', mod(round_(sel(fdiv_(n, 5), D) / sel(mod(n, 5), P10), mode='down'), 10), raw=True)
def fdiv_(x, k): return round_(x / k, mode='down')

# ---- numstr's candidates (cc_ref.fcand): c = B * 10^C to the nearest integer, ties to even; does it read back as B?
P5 = [[(5 ** n >> (LB * j)) % B for j in range(5)] for n in range(23)]
def candidate(p):
    x = operands(p, False); n = reg('yC'); F = [p.let(f'ff{j}', sel(n, [r[j] for r in P5])) for j in range(5)]
    P = product(p, x.m, F); t = p.let('ft', 52 - x.e - n)     # X = P / 2^t
    T, s = shr(p, 'i', P, mn(t - 1, 119), 7); C = [p.let(f'ih{j}', fdiv(T[j], 2) + 1024 * mod(T[j + 1], 2)) for j in range(6)]
    pos = p.let('fg', gt(t, 0)); inc = p.let('inc', pos * mod(T[0], 2) * mn(1, s + mod(C[0], 2)))
    return x, F, P, t, pos, inc, ripple(p, 'w', [C[0] + inc, *C[1:]])[0]
def f_cok(p, op):
    # 2 |X - c| 2^t against 5^C: what was cut from P, or what it lacks to the unit it was rounded up to
    x, F, P, t, pos, inc, _ = candidate(p)
    U = [p.let(f'ub{j}', inc * eq(fdiv(t, LB), j) * p2(mod(t, LB))) for j in range(11)]
    v = [(1 - 2 * inc) * mod(l, p2(clamp(0, t - LB * j, LB))) + U[j] for j, l in enumerate(P + [lift(0)])]
    D = ripple(p, 'e', [p.let(f'uv{j}', a) for j, a in enumerate(v)])[0]
    half = p.let('eh', (1 - inc) * eq(x.w1, 65536) * eq(x.w2, 0) * eq(x.w3, 0) * gt(x.e, -1022))
    # (B a power of two: the double below it is half as far. c below X there: the limit is half)
    G, cy = ripple(p, 'z', [F[j] - 2 * (1 + half) * D[j] if j < 5 else -2 * (1 + half) * D[j] for j in range(11)])
    gt0 = p.let('ep', ge(cy, 0) * mn(1, sum(G[1:], G[0]))); eq0 = p.let('eq', eq(cy, 0) * (1 - mn(1, sum(G[1:], G[0]))))
    p.let('gok', 1 - pos * (1 - gt0 - eq0 * (1 - mod(x.w3, 2))), raw=True)
def f_cdig(p, op):
    for j, d in enumerate(dec(p, candidate(p)[-1])): p.let(f'gl{j}', d, raw=True)

# ---- the bitwise operators: 32-bit integers as 16-bit halves
def halves(p, x, t):
    T, _ = shr(p, t, x.m, mn(52 - x.e, 90), 3); ok = p.let(t + 'o', (1 - x.nan) * (1 - x.inf)); neg = p.let(t + 'n', lt(x.s, 0))
    lo = p.let(t + 'l', ok * (T[0] + mod(T[1], 32) * B)); hi = p.let(t + 'h', ok * (fdiv(T[1], 32) + mod(T[2], 1024) * 64))
    l2 = p.let(t + 'x', (1 - neg) * lo + neg * mod(65536 - lo, 65536)); return p.let(t + 'y', (1 - neg) * hi + neg * mod(65535 - hi + eq(lo, 0), 65536)), l2
def f_bit(p, op):
    (x, y) = operands(p); (xh, xl), (yh, yl) = halves(p, x, 'v'), halves(p, y, 'w'); is_ = lambda n: eq(reg('op'), R.OP[n])
    bit = lambda a, i: mod(fdiv(a, 1 << i), 2)
    A = [p.let(n, sum((1 << i) * bit(a, i) * bit(b, i) for i in range(16))) for n, a, b in (('bh', xh, yh), ('bl', xl, yl))]
    logic = p.let('bg', is_('FAND') + is_('FOR') + is_('FXOR')); c = lambda a, b, w: is_('FAND') * w + is_('FOR') * (a + b - w) + is_('FXOR') * (a + b - 2 * w)
    n = p.let('bn', mod(yl, 32)); far = p.let('bf', ge(n, 16)); k = p.let('bk', p2(mod(n, 16))); L, S, U = is_('FSHL'), is_('FSHR'), is_('FUSHR')
    sx = p.let('bs', S * ge(xh, 32768) * 65536); H = p.let('bx', xh - sx)      # (signed for >>)
    lh = far * mod(xl * k, 65536) + (1 - far) * (mod(xh * k, 65536) + fdiv(xl * k, 65536)); ll = (1 - far) * mod(xl * k, 65536)
    down = lambda a: round_(a / k, mode='down')
    rh = p.let('br', (1 - far) * down(H) - far * mn(1, sx)); rl = p.let('bt', far * mod(down(H), 65536) + (1 - far) * (down(xl) + mod(H, k) * (65536 / k)))
    h = p.let('ch', c(xh, yh, A[0]) + L * lh + (S + U) * rh); l = p.let('cl', c(xl, yl, A[1]) + L * ll + (S + U) * rl)
    h = p.let('cj', h - 65536 * (1 - U) * ge(h, 32768)); neg = p.let('cn', lt(h, 0))     # the value: h * 65536 + l, h signed
    ml = p.let('ck', (1 - neg) * l + neg * mod(65536 - l, 65536)); mh = p.let('ci', (1 - neg) * h - neg * (h + ne(l, 0)))
    r = Pack(p, 'r', [mod(ml, B), fdiv(ml, B) + 32 * mod(mh, 64), fdiv(mh, 64)], 0); packed(p, 1 - 2 * neg, r)

# ---- floats: ~7 digits
def f32(x): return x.s * (x.w1 / 65536 + x.w2 / (1 << 34)) * p2(clamp(-126, x.e, 126))
_log2 = Fn('log', lambda a: math.log2(a) if a > 0 else -math.inf if a == 0 else math.nan, css=lambda a: f'log({a[0]}, 2)'); _tan = Fn('tan', math.tan)
def sign_(v): return 1 - 2 * mx(0, -sign(v))
def f_trans(p, op):
    x = operands(p, False); is_ = lambda n: eq(reg('op'), R.OP[n]); v = f32(x); fin = (1 - x.nan) * (1 - x.inf); neg = lt(x.s, 0)
    ex = is_('FEXP'); lg = is_('FLOG'); m = x.w1 / 65536 + x.w2 / (1 << 34)     # (m: 0 for 0 and the specials)
    # e^x = 2^(x / ln 2); ln x = e ln 2 + ln m
    l = clamp(-1100, v / LN2, 1100); le = p.let('le', ex * round_(l, mode='down'))
    val = p.let('lx', x.e * lg) * LN2 + lg * LN2 * _log2(mx(m, 1)) + is_('FSIN') * sin(v) + is_('FCOS') * cos(v) + is_('FTAN') * _tan(v)
    a = abs_(val); e = p.let('re', clamp(-126, round_(_log2(mx(a, ex)), mode='down'), 127)); z = (1 - ex) * (1 - mn(1, round_(a, mode='up')))
    approx(p, ex + (1 - ex) * ((1 - x.z) * sign_(val) + x.z * (x.s * (1 - is_('FCOS') - lg) + is_('FCOS') - lg)), e + le, a * p2(-e) + ex * p2(ex * (l - le)),
           x.nan + (1 - ex - lg) * x.inf + lg * neg * (1 - x.z), lg * (x.z + x.inf) + ex * x.inf * (1 - neg), z * fin * (1 - lg * x.z) + ex * x.inf * neg)

POWB = 7
def f_pow(p, op):
    # an integer y below 2^7: x's mantissa multiplied up, 55 bits kept at each step (exact while the result fits a double), one division for a
    # negative one. Any other y: 2^(y log2 |x|) in floats
    x, y = operands(p); T, half, rest = integer(p, y, 1); whole = p.let('pw', mn(1, (1 - half) * (1 - rest) + ge(y.e, 52)) * (1 - y.inf) * (1 - y.nan))
    yn = lt(y.s, 0); odd = p.let('pd', whole * lt(y.e, 53) * mod(fdiv(y.w3 * p2(clamp(-18, y.e - 52, 0)), 1) + fdiv(y.w2 * p2(clamp(-36, y.e - 34, 0)), 1) * lt(y.e, 35) + fdiv(y.w1 * p2(clamp(-53, y.e - 16, 0)), 1) * lt(y.e, 17), 2))
    small = p.let('ps', whole * lt(y.e, POWB)); n = p.let('pn', small * T[0]); m, e = [lift(0)] * 4 + [lift(256)], lift(0)     # 1: limbs of 2^52
    first = True
    for i in reversed(range(POWB)):
        bit = p.let(f'pb{i}', mod(fdiv(n, 1 << i), 2))
        for k, by in (('s', None), ('x', x.m)):
            if first and k == 's': continue
            a = m if by is None else [p.let(f'{i}w{j}', bit * b + (1 - bit) * o) for j, (b, o) in enumerate(zip(by, [0, 0, 0, 0, 256]))]
            P = product(p, m, a, f'{i}{k}'); up = p.let(f'{i}{k}u', ge(P[9] * B + P[8], 1 << 17))     # (a product of two in 2^52 .. 2^53: bit 104 or 105)
            m, st = shr(p, f'{i}{k}h', P, 52 + up, 5); e = p.let(f'{i}{k}e', e + (e if by is None else bit * (x.e * (1 - x.z))) + up)
        first = False
    dn = p.let('dn', yn); bad = p.let('zd', 1 - mn(1, m[4])); Q, stk = divide(p, [lift(0)] * 4 + [256 * (1 - bad)], m, lead(m) + bad)
    r = Pack(p, 'r', [dn * q + (1 - dn) * a for q, a in zip(Q, m + [lift(0)])], dn * (-e - 55) + (1 - dn) * (e - 52), dn * stk)
    # floats: y log2 |x|
    ml = x.w1 / 65536 + x.w2 / (1 << 34); l = clamp(-1200, f32(y) * (x.e * (1 - x.z) + _log2(mx(ml, 1))), 1200); le = p.let('le', round_(l, mode='down'))
    f = p.let('ap', round_(p2(l - le) * (1 << 23))); up = p.let('au', ge(f, 1 << 24)); f = p.let('av', f * p2(-up)); fe = p.let('ae', le + up)
    one = p.let('p1', mn(1, y.z + eq(x.e, 0) * eq(x.w1, 65536) * eq(x.w2, 0) * eq(x.w3, 0) * (gt(x.s, 0) + y.inf))); neg = lt(x.s, 0)
    big = p.let('pb', ge(x.e, 0) * (1 - x.z) * (1 - x.inf) + x.inf)       # |x| >= 1
    inf = (1 - one) * mn(1, x.inf * (1 - yn) + x.z * yn + y.inf * (big * (1 - yn) + (1 - big) * yn)); zero = (1 - one) * mn(1, x.inf * yn + x.z * (1 - yn) + y.inf * (big * yn + (1 - big) * (1 - yn)))
    inf, zero = p.let('pi', inf), p.let('pz', zero); nan = (1 - y.z) * mn(1, x.nan + y.nan) + neg * (1 - x.z) * (1 - x.inf) * (1 - whole) * (1 - y.inf)
    pick = lambda a, b, c=0: one * c + (1 - one) * (small * a + (1 - small) * b); g = p.let('pe', pick(r.e, fe)); free = (1 - inf) * (1 - zero)
    line(p, one + (1 - one) * (1 - 2 * neg * odd), g, (pick(r.w1, fdiv(f, 128), 65536), pick(r.w2, mod(f, 128) * 2048), pick(r.w3, 0)), nan,
         inf + free * gt(g, 1023), zero + free * (small * r.zero * (1 - one) + lt(g, -1022) * (1 - small)))

GROUPS = [('fld', ['FLD'], f_ld), ('fadd', ['FADD', 'FSUB'], f_add), ('fmul', ['FMUL'], f_mul), ('fdiv', ['FDIV'], f_div), ('fmod', ['FMOD'], f_mod),
          ('fpow', ['FPOW'], f_pow), ('fsqrt', ['FSQRT'], f_sqrt), ('fround', ['FFLOOR', 'FCEIL', 'FROUND', 'FTRUNC'], f_round), ('fabs', ['FABS'], f_ld),
          ('ftplo', ['FTPLO'], f_tplo), ('fscale', ['FSCALE'], f_scale), ('fp10', ['FP10'], f_p10), ('fconst', ['FCONST'], f_const),
          ('ftrans', ['FEXP', 'FLOG', 'FSIN', 'FCOS', 'FTAN'], f_trans), ('fnorm', ['FNORM'], f_norm), ('fint', ['FINT'], f_int), ('fcmp', ['FCMP'], f_cmp),
          ('fexpo', ['FEXPO'], f_expo), ('flog10', ['FLOG10'], f_log10), ('fdigit', ['FDIGIT'], f_digit), ('fcok', ['FCOK'], f_cok), ('fcdig', ['FCDIG'], f_cdig),
          ('fbit', list(R.FBOPS), f_bit)]

def ops(name):
    """the declarations of the group with instruction `name`"""
    g, os_, f = next(x for x in GROUPS if name in x[1]); p = Prog(); f(p, name); return p.d
