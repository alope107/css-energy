"""Symbolic values: an expression graph that lowers to calc() and evaluates in Python.

Expressions are immutable and hash-consed: building the same expression twice returns the same object, so identity
is equality and shared subexpressions are shared nodes. Constructors normalise as they build:

- a sum is a constant plus coefficient * term pairs, with like terms merged (x + 2 * x is 3 * x, a*b - b*a is 0);
  a constant times a sum of several terms stays factored (2 * (a + b)), except for -1;
- a product is a list of factors, each with exponent +1 or -1, in a canonical order; constants become the
  coefficient of a sum term, so 2 * x / 4 is 0.5 * x;
- a function of constants is folded with the same Python model the evaluator uses.

Nothing is distributed and repeated factors aren't merged: both would change how many tokens Chrome parses.
"""
from __future__ import annotations

import math
import re
import weakref
from dataclasses import dataclass
from typing import Callable, Iterable

NUMBER, INTEGER, FLAG = 'number', 'integer', 'flag'
ANY = 'any'   # a property's kind only: syntax '*', a value's tokens, no initial value


class Expr:
    """A node. Build with the operators and the functions below, never with Expr(...) directly."""
    __slots__ = ('op', 'args', 'value', 'kind', 'id', '__weakref__')

    # op       args                                value
    # 'num'    ()                                  the float
    # 'prop'   ()                                  the Prop (program.py) it reads
    # 'var'    (fallback,)                         the Prop: var(--x, fallback)
    # 'sum'    terms: ((coef, Expr), ...)          the constant
    # 'prod'   factors: ((Expr, +1 | -1), ...)     None   (a constant only as a divisor: x / 10)
    # 'fn'     argument Exprs                      the Fn

    def __bool__(self):
        raise TypeError('an Expr has no truth value at build time: use where(), a Flag, or max_/min_')

    def __repr__(self):
        from .css import to_css
        return f'<{self.kind} {to_css(self)}>'

    # arithmetic (an operand that isn't a value, such as a Vec3, gets its own turn: NotImplemented)
    def __add__(self, o): return add(self, o) if _value(o) else NotImplemented
    def __radd__(self, o): return add(o, self) if _value(o) else NotImplemented
    def __sub__(self, o): return add(self, scale(o, -1)) if _value(o) else NotImplemented
    def __rsub__(self, o): return add(o, scale(self, -1)) if _value(o) else NotImplemented
    def __mul__(self, o): return mul(self, o) if _value(o) else NotImplemented
    def __rmul__(self, o): return mul(o, self) if _value(o) else NotImplemented
    def __truediv__(self, o): return div(self, o) if _value(o) else NotImplemented
    def __rtruediv__(self, o): return div(o, self) if _value(o) else NotImplemented
    def __neg__(self): return scale(self, -1)

    # comparisons give flags (0 or 1); there is no ==, which would break hashing
    def __gt__(self, o): return greater(self, o)
    def __lt__(self, o): return greater(o, self)
    def __ge__(self, o): return invert(greater(o, self))
    def __le__(self, o): return invert(greater(self, o))

    # flag logic
    def __invert__(self): return invert(self)
    def __and__(self, o): return both(self, o)
    def __or__(self, o): return either(self, o)

    @property
    def is_const(self) -> bool:
        return self.op == 'num'

    def walk(self) -> Iterable[Expr]:
        """This node and every node below it, each once, children first."""
        seen, order = set(), []

        def visit(e):
            if e.id in seen:
                return
            seen.add(e.id)
            for c in e.children():
                visit(c)
            order.append(e)
        visit(self)
        return order

    def children(self) -> tuple[Expr, ...]:
        if self.op == 'sum':
            return tuple(t for _, t in self.args)
        if self.op == 'prod':
            return tuple(f for f, _ in self.args)
        return self.args


_interned: weakref.WeakValueDictionary = weakref.WeakValueDictionary()
_next_id = 0


def _make(op, args, value, kind) -> Expr:
    """The node with these fields: the existing one if it was built before, else a new one."""
    global _next_id
    if op == 'sum':
        arg_key = tuple((c, t.id) for c, t in args)
    elif op == 'prod':
        arg_key = tuple((f.id, x) for f, x in args)
    else:
        arg_key = tuple(a.id for a in args)
    key = (op, arg_key, id(value) if op in ('prop', 'var') else value, kind)  # a Prop by its identity
    e = _interned.get(key)
    if e is None:
        e = object.__new__(Expr)
        e.op, e.args, e.value, e.kind, e.id = op, args, value, kind, _next_id
        _next_id += 1
        _interned[key] = e
    return e


def _num_kind(v: float) -> str:
    return INTEGER if float(v).is_integer() else NUMBER


# ---- leaves ------------------------------------------------------------------------------------------------------

def num(v: float) -> Expr:
    v = float(v)
    if math.isnan(v) or math.isinf(v):
        raise ValueError(f'constant {v}: CSS has no literal for it')
    return _make('num', (), v + 0.0, _num_kind(v))  # + 0.0 turns -0.0 into 0.0


def prop_leaf(prop, kind: str) -> Expr:
    return _make('prop', (), prop, kind)


def _value(x) -> bool:
    return isinstance(x, Expr) or (isinstance(x, (int, float)) and not isinstance(x, bool))


def var_or(prop: Expr, fallback) -> Expr:
    """var(--x, fallback): x's value, or the fallback where x has none (a '*' property nothing declared)."""
    if prop.op != 'prop':
        raise TypeError(f'var_or() takes a property, not {prop!r}')
    fallback = lift(fallback)
    return _make('var', (fallback,), prop.value, prop.kind)


def lift(x) -> Expr:
    if isinstance(x, Expr):
        return x
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return num(x)
    raise TypeError(f'not a value: {x!r}')


ZERO, ONE = num(0), num(1)


# ---- sums and products -------------------------------------------------------------------------------------------

def _linear(e: Expr) -> tuple[float, list[tuple[float, Expr]]]:
    """e as constant + sum of coef * term."""
    if e.op == 'num':
        return e.value, []
    if e.op == 'sum':
        return e.value, list(e.args)
    return 0.0, [(1.0, e)]


def _clean(c: float) -> float:
    """Coefficients accumulate float noise (0.1 + 0.2); keep 12 significant digits."""
    return float(f'{c:.12g}') + 0.0


def _sum_kind(parts: Iterable[Expr]) -> str:
    return INTEGER if all(p.kind in (INTEGER, FLAG) for p in parts) else NUMBER


def add(*xs) -> Expr:
    xs = [lift(x) for x in xs]
    const, terms = 0.0, {}
    for x in xs:
        c, ts = _linear(x)
        const += c
        for coef, t in ts:
            terms[t] = terms.get(t, 0.0) + coef  # dicts keep first-seen order: sums print as written
    const = _clean(const)
    pairs = tuple((_clean(c), t) for t, c in terms.items() if _clean(c) != 0)
    if not pairs:
        return num(const)
    if const == 0 and len(pairs) == 1 and pairs[0][0] == 1:
        return pairs[0][1]
    kind = _sum_kind(xs) if all(c.is_integer() for c, _ in pairs) and float(const).is_integer() else NUMBER
    return _make('sum', pairs, const, kind)


def scale(x, c: float) -> Expr:
    x = lift(x)
    if c == 0:
        return ZERO
    if c == 1:
        return x
    const, ts = _linear(x)
    if (len(ts) > 1 or (ts and const != 0)) and abs(c) != 1:
        # c * (a + b) stays factored: distributing would repeat c in every term (more tokens to parse each pass).
        # So does c * (k + x): k*c + c*x can cancel badly where calc() is float32 (Firefox): 1e9 * (1 - hit) as
        # 1e9 - 1e9 * hit, added to hit * t, lost t entirely. A coefficient of ±1 distributes, which costs nothing
        # and lets terms cancel.
        whole = float(c).is_integer() and x.kind in (INTEGER, FLAG)
        return _make('sum', ((_clean(c), x),), 0.0, INTEGER if whole else NUMBER)
    pairs = tuple((_clean(c * k), t) for k, t in ts)
    if not pairs:
        return num(c * const)
    if const == 0 and len(pairs) == 1 and pairs[0][0] == 1:
        return pairs[0][1]
    whole = float(c).is_integer() and x.kind in (INTEGER, FLAG)
    return _make('sum', pairs, _clean(c * const), INTEGER if whole else NUMBER)


def _monomial(e: Expr) -> tuple[float, list[tuple[Expr, int]]]:
    """e as coef * product of factors, if it is one; a sum with a constant or several terms is a single factor."""
    if e.op == 'num':
        return e.value, []
    if e.op == 'sum' and e.value == 0 and len(e.args) == 1:
        coef, t = e.args[0]
        c2, fs = _monomial(t)
        return coef * c2, fs
    if e.op == 'prod':
        return 1.0, list(e.args)
    return 1.0, [(e, 1)]


def _product(coef: float, factors: list[tuple[Expr, int]]) -> Expr:
    if coef == 0:
        return ZERO
    factors.sort(key=lambda fe: (fe[0].id, -fe[1]))
    if not factors:
        return num(coef)
    if len(factors) == 1 and factors[0][1] == 1:
        core = factors[0][0]
    else:
        ints = all(f.kind in (INTEGER, FLAG) and x == 1 for f, x in factors)
        flags = all(f.kind == FLAG and x == 1 for f, x in factors)
        core = _make('prod', tuple(factors), None, FLAG if flags else INTEGER if ints else NUMBER)
    return scale(core, coef)


def mul(a, b) -> Expr:
    a, b = lift(a), lift(b)
    ca, fa = _monomial(a)
    cb, fb = _monomial(b)
    return _product(ca * cb, fa + fb)


def div(a, b) -> Expr:
    a, b = lift(a), lift(b)
    if b.is_const and b.value == 0:
        raise ZeroDivisionError('division by the constant 0')
    if b.is_const and math.frexp(b.value)[0] in (0.5, -0.5):
        return scale(a, 1 / b.value)  # dividing by a power of two is exact as a multiplication
    # Otherwise it stays a division: x / 10 and 0.1 * x differ in the last bit, and digit extraction
    # (round(down, x / 100000)) depends on the exact quotient.
    ca, fa = _monomial(a)
    if b.is_const:
        return _product(ca, fa + [(b, -1)])
    cb, fb = _monomial(b)
    return _product(ca / cb, fa + [(f, -x) for f, x in fb])


# ---- functions ---------------------------------------------------------------------------------------------------

@dataclass(frozen=True, eq=False)
class Fn:
    """A CSS math function, or a custom op: how it prints and what it computes.

    css(args) receives the printed arguments; python(*values) computes the value the evaluator and constant folding
    use. kind(arg_kinds) gives the result's kind. compound: what css() prints is more than one function call (a
    declaration's value then needs calc() around it)."""
    name: str
    python: Callable[..., float]
    css: Callable[[list[str]], str] | None = None
    kind: Callable[[list[str]], str] = lambda kinds: NUMBER
    compound: bool = False

    def __call__(self, *args) -> Expr:
        args = tuple(lift(a) for a in args)
        kind = self.kind([a.kind for a in args])
        if all(a.is_const for a in args):
            v = self.compute(*(a.value for a in args))
            if not (math.isnan(v) or math.isinf(v)):
                return num(v)
        return _make('fn', args, self, kind)

    def compute(self, *values: float) -> float:
        """The value, with a domain error giving NaN as it does in CSS."""
        try:
            return float(self.python(*values))
        except (ValueError, OverflowError, ZeroDivisionError):
            return math.nan

    def print(self, args: list[str]) -> str:
        return self.css(args) if self.css else f'{self.name}({", ".join(args)})'


def _same_kind(kinds):
    return INTEGER if all(k in (INTEGER, FLAG) for k in kinds) else NUMBER


def _flags_or_ints(kinds):
    return FLAG if all(k == FLAG for k in kinds) else _same_kind(kinds)


def _nan_or(f):
    """CSS math functions return NaN if any argument is NaN; Python's min/max would skip it."""
    def model(*v):
        return math.nan if any(math.isnan(x) for x in v) else f(*v)
    return model


def _signed(x: float) -> tuple[float, float]:
    """A sort key in which -0 comes before 0, as CSS's min() and max() order them."""
    return (x, math.copysign(1.0, x))


def _css_sign(v: float) -> float:
    return v if v == 0 or math.isnan(v) else math.copysign(1.0, v)


def _css_mod(a: float, b: float) -> float:
    """mod(): the result takes the divisor's sign (Python's % for floats does the same)."""
    return math.nan if b == 0 else a % b


def _css_round(mode: str):
    def model(x: float, step: float = 1.0) -> float:
        if step == 0:
            return math.nan
        q = x / step
        if math.isinf(q):
            return q * step  # round(up, infinity) is infinity
        r = {'nearest': math.floor(q + 0.5), 'up': math.ceil(q), 'down': math.floor(q),
             'to-zero': math.trunc(q)}[mode] * step
        return r if r != 0 else math.copysign(0.0, q)  # round(-0.2) is -0
    return model


_max = Fn('max', _nan_or(lambda *v: max(v, key=_signed)), kind=_flags_or_ints)
_min = Fn('min', _nan_or(lambda *v: min(v, key=_signed)), kind=_flags_or_ints)
_sign = Fn('sign', _css_sign, kind=lambda k: INTEGER)

_abs = Fn('abs', abs, kind=_same_kind)


def abs_(x) -> Expr:
    """abs(x); abs(-2 * x) is 2 * abs(x), exactly."""
    x = lift(x)
    if x.op == 'sum' and x.value == 0 and len(x.args) == 1:
        coef, t = x.args[0]
        return scale(_abs(t), abs(coef))
    return _abs(x)
clamp = Fn('clamp', _nan_or(lambda lo, x, hi: max(lo, min(x, hi, key=_signed), key=_signed)), kind=_same_kind)
hypot = Fn('hypot', lambda *v: math.hypot(*v))
sqrt = Fn('sqrt', math.sqrt)
pow_ = Fn('pow', lambda x, y: math.pow(x, y))
mod = Fn('mod', _css_mod, kind=_same_kind)
rem = Fn('rem', math.fmod, kind=_same_kind)
def _sin_cos_degrees(degrees: float) -> tuple[float, float]:
    """Chromium's gfx::SinCosDegrees (ui/gfx/geometry/sin_cos_degrees.h): exact at multiples of 90, range-reduced
    by octants below 9e7 degrees, by fmod(360) above. Its results differ from math.sin's by up to tens of ulps."""
    if -90000000.0 < degrees < 90000000.0:
        n45 = degrees / 45.0
        octant = int(n45)  # truncates, as static_cast<int> does
        if octant == n45:
            h = math.sqrt(2) / 2
            return ((0, 1), (h, h), (1, 0), (h, -h), (0, -1), (-h, -h), (-1, 0), (-h, h))[octant & 7]
        if degrees < 0:
            octant -= 1
        degrees -= octant * 45.0
        if octant & 1:
            degrees = 45.0 - degrees
        rad = degrees * (math.pi / 180)
        s, c = math.sin(rad), math.cos(rad)
        if (octant + 1) & 2:
            s, c = c, s
        if octant & 4:
            s = -s
        if (octant + 2) & 4:
            c = -c
        return s, c
    rad = math.fmod(degrees, 360.0) * (math.pi / 180)
    return math.sin(rad), math.cos(rad)


def _radians(x: float) -> float:
    """A number argument of sin() or cos() is in radians; Blink converts it to degrees first."""
    return x * (180 / math.pi)


sin = Fn('sin', lambda x: _sin_cos_degrees(_radians(x))[0])
cos = Fn('cos', lambda x: _sin_cos_degrees(_radians(x))[1])
# atan2() is an angle; divided by 1rad it is the number of radians (a register holds a number)
atan2 = Fn('atan2', math.atan2, css=lambda a: f'(atan2({a[0]}, {a[1]}) / 1rad)', compound=True)


def _round_fn(mode: str) -> Fn:
    word = '' if mode == 'nearest' else f'{mode}, '
    return Fn(f'round-{mode}', _css_round(mode), css=lambda a: f'round({word}{", ".join(a)})',
              kind=lambda k: INTEGER if len(k) == 1 else NUMBER)


_ROUND = {m: _round_fn(m) for m in ('nearest', 'up', 'down', 'to-zero')}


def round_(x, step=1, mode: str = 'nearest') -> Expr:
    """round(<mode>, x, step); with step 1 CSS's default, so the step is left out."""
    fn = _ROUND[mode]
    return fn(x) if lift(step) is ONE else fn(x, step)


def lookup(x: Expr, table: dict, default: float = 0) -> Expr:
    """table[x] for the integer property x: if(style(--x: k): v; …; else: default), a branch per entry (cheaper than
    a sum of tests, Chrome substituting nothing in a branch without var()). The if() reads x by name on the element
    itself, so x must be a property of the same stage that stays one (declare it with keep=True)."""
    if x.op != 'prop':
        raise ValueError('lookup() reads a property by name: give it what let() returns')
    entries = tuple(sorted((float(k), float(v)) for k, v in table.items()))
    values = dict(entries)

    def css(args):
        from .css import number
        m = re.fullmatch(r'var\(--([\w-]+)\)', args[0])
        if not m:
            raise ValueError(f'lookup() of {args[0]}: its property was inlined (declare it with keep=True)')
        arms = ''.join(f'style(--{m.group(1)}: {number(k)}): {number(v)}; ' for k, v in entries)
        return f'if({arms}else: {number(default)})'
    return Fn('lookup', lambda v: values.get(float(round(v)), default), css=css)(x)


def max_(*xs) -> Expr:
    return _flat_minmax(_max, xs)


def min_(*xs) -> Expr:
    return _flat_minmax(_min, xs)


def _flat_minmax(fn: Fn, xs) -> Expr:
    flat = []
    for x in (lift(x) for x in xs):
        flat.extend(x.args if x.op == 'fn' and x.value is fn else [x])
    consts = [x.value for x in flat if x.is_const]
    rest = list(dict.fromkeys(x for x in flat if not x.is_const))  # drop repeats, keep order
    if consts:
        rest.insert(0, num(fn.python(*consts)))  # constants first, as in max(0, x)
    return rest[0] if len(rest) == 1 else fn(*rest)


def sign(x) -> Expr:
    return _sign(x)


def relu(x) -> Expr:
    """max(0, x)"""
    return max_(0, x)


# ---- flags -------------------------------------------------------------------------------------------------------

def _as_flag(e: Expr) -> Expr:
    if e.kind == FLAG:
        return e
    if e.op == 'fn' and e.value is _sign:
        return _make('fn', e.args, _sign, FLAG)
    return e


def greater(a, b) -> Expr:
    """1 if a > b, else 0: sign(max(0, a - b))"""
    d = lift(a) - lift(b)
    if d.is_const:
        return ONE if d.value > 0 else ZERO
    return _as_flag(sign(relu(d)))


def positive(x) -> Expr:
    """1 if x > 0 for an x known not to be negative (a sum of relus): sign(x), shorter than greater(x, 0)."""
    x = lift(x)
    return _as_flag(sign(x)) if not x.is_const else (ONE if x.value > 0 else ZERO)


def flag(e) -> Expr:
    """Declare that e only takes the values 0 and 1 (the caller vouches for it)."""
    e = lift(e)
    return e if e.kind == FLAG else _make(e.op, e.args, e.value, FLAG)


def _need_flags(*xs):
    for x in xs:
        if lift(x).kind != FLAG and not (lift(x).is_const and lift(x).value in (0, 1)):
            raise TypeError(f'{x!r} is not a flag (0 or 1); compare it, or wrap it in flag() if it is one')


def invert(f) -> Expr:
    _need_flags(f)
    return flag(ONE - lift(f))


def both(a, b) -> Expr:
    _need_flags(a, b)
    return flag(mul(a, b))


def either(a, b) -> Expr:
    _need_flags(a, b)
    return flag(max_(a, b))


def where(cond, a, b) -> Expr:
    """a where the flag cond is 1, else b, as arithmetic: b + cond * (a - b)."""
    _need_flags(cond)
    return add(b, mul(cond, add(a, scale(b, -1))))


def sum_(xs) -> Expr:
    return add(*xs)


# ---- rebuilding --------------------------------------------------------------------------------------------------

def substitute(e: Expr, mapping: dict[Expr, Expr], memo: dict[int, Expr] | None = None,
               unchanged: Callable[[Expr], bool] | None = None) -> Expr:
    """e with each node in mapping replaced, rebuilt through the constructors (so it simplifies again). memo: shared
    between calls with the same mapping; unchanged(x): x has nothing to replace (it is kept as it is)."""
    memo = {} if memo is None else memo

    def go(x: Expr) -> Expr:
        if x in mapping:
            return mapping[x]
        if x.id in memo:
            return memo[x.id]
        if x.op in ('num', 'prop') or (unchanged and unchanged(x)):
            r = x
        elif x.op == 'var':
            r = var_or(x.value.leaf, go(x.args[0]))
        elif x.op == 'sum':
            r = add(x.value, *(scale(go(t), c) for c, t in x.args))
        elif x.op == 'prod':
            r = ONE
            for f, ex in x.args:
                r = mul(r, go(f)) if ex == 1 else div(r, go(f))
        else:
            r = x.value(*(go(a) for a in x.args))
            if x.kind == FLAG:
                r = flag(r)
        memo[x.id] = r
        return r
    return go(e)
