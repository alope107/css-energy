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
    __slots__ = ('op', 'args', 'value', 'kind', 'id', 'memo', '__weakref__')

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
    def __sub__(self, o): return sub(self, o) if _value(o) else NotImplemented
    def __rsub__(self, o): return sub(o, self) if _value(o) else NotImplemented
    def __mul__(self, o): return mul(self, o) if _value(o) else NotImplemented
    def __rmul__(self, o): return mul(o, self) if _value(o) else NotImplemented
    def __truediv__(self, o): return div(self, o) if _value(o) else NotImplemented
    def __rtruediv__(self, o): return div(o, self) if _value(o) else NotImplemented
    def __neg__(self): return scale(self, -1)

    # comparisons give flags (0 or 1); there is no ==, which would break hashing: equal() and unequal() instead
    def __gt__(self, o): return greater(self, o)
    def __lt__(self, o): return greater(o, self)
    def __ge__(self, o): return at_least(self, o)
    def __le__(self, o): return at_least(o, self)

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


# key -> weakref to the node: a node lives as long as something holds it (a program, an expression above it). A plain
# dict of weakrefs, not a WeakValueDictionary: its get() was a tenth of a large program's build time.
_interned: dict = {}
_next_id = 0
# key -> the id its node was first given. A node the garbage collector frees and the program builds again gets its old
# id back, so ids (and the order of a product's factors, _product) follow the order the program first built its
# nodes in, not GC timing: with fresh ids, a cold build (compiling its modules first) printed some products' factors
# in another order than a warm one. Keys hold only ints, floats, strings and Fns: ~10^5 of them in a large build.
_first_id: dict = {}


def _forget(ref):
    if _interned.get(ref.key) is ref:
        del _interned[ref.key]


def _make(op, args, value, kind) -> Expr:
    """The node with these fields: the existing one if it was built before, else a new one."""
    global _next_id
    # The key names the children by id: a key holding them would keep them alive from this global table (and a child
    # keeps its parents through its memo table), so nothing would ever be freed.
    if op == 'sum':
        arg_key = tuple([(c, t.id) for c, t in args])
    elif op == 'prod':
        arg_key = tuple([(f.id, x) for f, x in args])
    else:
        arg_key = tuple([a.id for a in args])
    key = (op, arg_key, value.serial if op in ('prop', 'var') else value, kind)  # a Prop by its serial (never reused)
    ref = _interned.get(key)
    e = ref() if ref is not None else None
    if e is None:
        nid = _first_id.get(key)
        if nid is None:
            nid = _first_id[key] = _next_id
            _next_id += 1
        e = object.__new__(Expr)
        e.op, e.args, e.value, e.kind, e.id, e.memo = op, args, value, kind, nid, None
        _interned[key] = weakref.KeyedRef(e, _forget, key)
    return e


def _num_kind(v: float) -> str:
    return INTEGER if float(v).is_integer() else NUMBER


# ---- leaves ------------------------------------------------------------------------------------------------------

_NUMS: dict[float, Expr] = {}   # constants, held for good: programs reuse a few hundred of them millions of times


def num(v: float) -> Expr:
    e = _NUMS.get(v)
    if e is not None:
        return e
    v = float(v)
    if math.isnan(v) or math.isinf(v):
        raise ValueError(f'constant {v}: CSS has no literal for it')
    e = _NUMS[v] = _make('num', (), v + 0.0, _num_kind(v))  # + 0.0 turns -0.0 into 0.0
    return e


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
    if type(x) is Expr:
        return x
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return num(x)
    raise TypeError(f'not a value: {x!r}')


ZERO, ONE = num(0), num(1)



# ---- memoized constructors ---------------------------------------------------------------------------------------
# A constructor's result depends only on its arguments, which are interned nodes (ids are never reused) or numbers.
# Unrolled programs repeat the same operations many times (js-minus-js's compiler builds 140,000 equalities for 8,000
# distinct ones; without this, building took 7x longer than its older DSL), so each result is kept on the first node
# among its arguments, in a table by the operation and all its arguments. It lives and dies with that node: a result
# refers to its arguments, so the anchor and its results form a cycle, which Python's cycle collector frees once
# nothing outside refers to them (weak references, tried first, cost a sixth of the build).

def _memo_call(tag, build, xs):
    """build(*xs), kept on xs's first node that isn't a constant, under (tag, *xs). (One function: this runs on every
    constructor call.)"""
    anchor = None
    for x in xs:
        t = type(x)
        if t is Expr:
            if anchor is None and x.op != 'num':
                anchor = x
        elif t is not int and t is not float:
            return build(*xs)   # (a Vec3, a bool: computed, not kept)
    if anchor is None:
        return build(*xs)
    key = (tag,) + xs
    m = anchor.memo
    if m is None:
        m = anchor.memo = {}
    else:
        r = m.get(key)
        if r is not None:
            return r
    r = m[key] = build(*xs)
    return r


def _memoized(f):
    def wrapper(*xs):
        return _memo_call(f, f, xs)
    wrapper.__name__, wrapper.__doc__, wrapper.__wrapped__ = f.__name__, f.__doc__, f
    return wrapper


# ---- sums and products -------------------------------------------------------------------------------------------

def _linear(e: Expr) -> tuple[float, list[tuple[float, Expr]]]:
    """e as constant + sum of coef * term."""
    if e.op == 'num':
        return e.value, []
    if e.op == 'sum':
        return e.value, list(e.args)
    return 0.0, [(1.0, e)]


def _clean(c: float) -> float:
    """Coefficients accumulate float noise (0.1 + 0.2); keep 12 significant digits. (Whole numbers are exact: integer
    programs build millions of coefficients, and formatting each one was most of their build time.)"""
    c = float(c)
    if c.is_integer() and -1e12 < c < 1e12:
        return c + 0.0
    return float(f'{c:.12g}') + 0.0


_WHOLE = frozenset((INTEGER, FLAG))


def _sum_kind(parts: Iterable[Expr]) -> str:
    return INTEGER if all(p.kind in (INTEGER, FLAG) for p in parts) else NUMBER


def add(*xs) -> Expr:
    return _sum_of([(1, x) for x in xs])


def sub(a, b) -> Expr:
    """a - b, as add(a, scale(b, -1)) builds it, without building -b."""
    return _sum_of([(1, a), (-1, b)])


def _sum_of(items, kind=None) -> Expr:
    """The sum of coef * x over items, each coef 1 or -1 (-1: as scale(x, -1) would give it). kind=FLAG: the caller
    vouches it is a flag (flag() of the sum, without building the sum twice)."""
    # (A node's constant and coefficients are already clean, and so is their negation: only sums of them need
    # _clean.)
    const, terms, whole, merged = 0.0, {}, True, False
    for sgn, x in items:
        if type(x) is not Expr:
            x = lift(x)
        op = x.op
        if x.kind not in _WHOLE:
            whole = False
        if op == 'num':
            const += sgn * x.value
        elif op == 'sum':
            const += sgn * x.value
            for coef, t in x.args:
                if t in terms:
                    merged = True
                    terms[t] += sgn * coef
                else:
                    terms[t] = sgn * coef   # first-seen order: sums print as written
        elif x in terms:
            merged = True
            terms[x] += sgn
        else:
            terms[x] = float(sgn)
    const = _clean(const)
    pairs = []
    for t, c in terms.items():
        if merged:
            c = _clean(c)
        if c != 0:
            pairs.append((c, t))
            if whole and not c.is_integer():
                whole = False
    if not pairs:
        return num(const)
    if const == 0 and len(pairs) == 1 and pairs[0][0] == 1:
        return pairs[0][1] if kind is None else flag(pairs[0][1])
    if kind is None:
        kind = INTEGER if whole and const.is_integer() else NUMBER
    return _make('sum', tuple(pairs), const, kind)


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
    # A canonical order, so a*b and b*a are one node: by id, the order the program first built its factors in
    # (_first_id). That is the same wherever the program is built as long as its leaves are its own (a Program's are),
    # not shared with programs built before it in the process.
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


_COMPOUND = frozenset(('num', 'sum', 'prod'))


def mul(a, b) -> Expr:
    a, b = lift(a), lift(b)
    if a.op not in _COMPOUND and b.op not in _COMPOUND and a is not b:   # two plain factors (the usual case)
        if b.id < a.id:
            a, b = b, a
        ka, kb = a.kind, b.kind
        kind = FLAG if ka == FLAG and kb == FLAG else INTEGER if ka in _WHOLE and kb in _WHOLE else NUMBER
        return _make('prod', ((a, 1), (b, 1)), None, kind)
    if b.op == 'num':   # (what the product of monomials below gives, without building them)
        return scale(a, b.value) if a.op != 'num' else num(a.value * b.value)
    if a.op == 'num':
        return scale(b, a.value)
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
    source: Callable[[list[str]], str] | None = None   # its model as Python text, for the compiled backend (pyfn.py)
    rules: tuple[str, ...] = ()                         # rules its text needs in the sheet (tree's @functions)

    def __call__(self, *args) -> Expr:
        return _memo_call(self, self._build_args, args)   # (keyed by the Fn itself: a lookup() table's Fn is made per call)

    def _build_args(self, *args) -> Expr:
        return self._build(args)

    def _build(self, args) -> Expr:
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


@_memoized
def abs_(x) -> Expr:
    """abs(x); abs(-2 * x) is 2 * abs(x), exactly."""
    return _abs_of(lift(x))


def _abs_of(x: Expr) -> Expr:
    # (Constructors call each other's bodies, not the memoized entry points: an inner call on a node just built
    # would only miss, and the outer call's result is kept anyway.)
    if x.op == 'sum' and x.value == 0 and len(x.args) == 1:
        coef, t = x.args[0]
        return scale(_abs._build((t,)), abs(coef))
    return _abs._build((x,))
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
    return Fn('lookup', lambda v: values.get(float(round(v)), default), css=css,
              source=lambda a: f'{values!r}.get(float(round({a[0]})), {float(default)!r})')(x)



def tree(digits, table: dict, default: float = 0, name: str = 't') -> Expr:
    """table[k] for k given by its digits, as css.fn_tree() prints it: an if() over the first digit in the declaration,
    and an @function per node for each lower level (the rules go into the stylesheet, css.functions()). lookup()'s
    if() costs ~0.66 µs per test it evaluates, so a big table is cheaper this way: 512 entries in 3 digits ~13–15 µs.
    **Chrome only** (Firefox has neither if() nor @function).

    digits: (property, radix) pairs, most significant first; each a property read by name, as for lookup(), with
    values in [0, radix); k = the sum of each digit times the radices after it (css.tree_radices, css.tree_digits).
    name: the functions' prefix (--<name>_…), unique in the sheet."""
    from .css import fn_tree, number
    props = [lift(d) for d, _ in digits]
    if any(d.op != 'prop' for d in props):
        raise ValueError('tree() reads its digits by name: give it what let() returns')
    radices = tuple(int(r) for _, r in digits)
    values = {int(k): float(v) for k, v in table.items()}
    names = [d.value.name for d in props]
    rules, call = fn_tree(name, list(zip(names, radices)),
                          lambda k: number(values[k]) if k in values else None, number(default))
    spans = [math.prod(radices[i + 1:]) for i in range(len(radices))]

    def css(args):
        for a, n in zip(args, names):
            if a != f'var(--{n})':
                raise ValueError(f'tree() digit {a}: its property was inlined or renamed (declare it with keep=True)')
        return call

    def model(*ds):
        return values.get(sum(int(round(d)) * s for d, s in zip(ds, spans)), float(default))
    return Fn('tree', model, css=css, rules=tuple(rules),
              source=lambda a: f'{values!r}.get({" + ".join(f"int(round({x})) * {s}" for x, s in zip(a, spans))}, '
                               f'{float(default)!r})')(*props)


class Query:
    """A container-style condition for cond(): style(x, k) (the integer property x is k), combined with & (and), | (or)
    and ~ (not). x must be a property read by name (what let() returns), or a constant (the query is then decided)."""
    __slots__ = ('op', 'args')

    def __init__(self, op: str, args: tuple):
        self.op, self.args = op, args

    def __and__(self, o): return Query('and', (self, o))
    def __or__(self, o): return Query('or', (self, o))
    def __invert__(self): return Query('not', (self,))

    def props(self, out: list) -> list:
        """the properties the query reads, in order, each once"""
        if self.op == 'style':
            if self.args[0].op == 'prop' and all(p is not self.args[0] for p in out): out.append(self.args[0])
        else:
            for q in self.args: q.props(out)
        return out

    def decide(self):
        """True or False where every property it reads is a constant (or enough of them are), else None"""
        if self.op == 'style':
            x, k = self.args
            return None if x.op != 'num' else float(round(x.value)) == k
        vs = [q.decide() for q in self.args]
        if self.op == 'not': return None if vs[0] is None else not vs[0]
        if self.op == 'and': return False if False in vs else None if None in vs else True
        return True if True in vs else None if None in vs else False

    def shape(self, props: list):
        """the query with each property as its index in props (a cache key, and what the printer and models walk)"""
        if self.op == 'style': return ('style', next(i for i, p in enumerate(props) if p is self.args[0]), self.args[1])
        return (self.op,) + tuple(q.shape(props) for q in self.args)


def style(x, k: float) -> Query:
    """the query style(--x: k): the integer property x equals k"""
    x = lift(x)
    if x.op not in ('prop', 'num'):
        raise ValueError('style() reads a property by name: give it what let() returns')
    return Query('style', (x, float(k)))


def _shape_css(sh, names) -> str:
    from .css import number
    if sh[0] == 'style': return f'style(--{names[sh[1]]}: {number(sh[2])})'
    part = lambda c: f'({_shape_css(c, names)})' if c[0] in ('and', 'or') and c[0] != sh[0] else _shape_css(c, names)
    if sh[0] == 'not': return f'not {"(" + _shape_css(sh[1], names) + ")" if sh[1][0] != "style" else _shape_css(sh[1], names)}'
    return f' {sh[0]} '.join(part(c) for c in sh[1:])


def _shape_test(sh, vals) -> bool:
    if sh[0] == 'style': return float(round(vals[sh[1]])) == sh[2]
    if sh[0] == 'not': return not _shape_test(sh[1], vals)
    if sh[0] == 'and': return all(_shape_test(c, vals) for c in sh[1:])
    return any(_shape_test(c, vals) for c in sh[1:])


def _shape_py(sh, args) -> str:
    if sh[0] == 'style': return f'(round({args[sh[1]]}) == {sh[2]!r})'
    if sh[0] == 'not': return f'(not {_shape_py(sh[1], args)})'
    return '(' + f' {sh[0]} '.join(_shape_py(c, args) for c in sh[1:]) + ')'


_COND: dict = {}


def cond(cases, default) -> Expr:
    """CSS if(): the value of the first case whose query holds, else default. cases: [(query, expression)], queries
    from style() and & | ~: if(style(--a: 1) and style(--b: 2): <e>; style(--c: 0): <f>; else: <default>). Chrome
    computes only the branch taken, and tests the cases in the order given: put the frequent first. A branch that is a
    sum or a product prints in calc(): if() substitutes its branch's tokens, so 2 * if(…: a + 1) would read as
    2 * a + 1. Cases a constant property decides fold away, and so does an if() whose branches are all equal."""
    kept = []
    default = lift(default)
    for q, e in cases:
        d = q.decide()
        if d is False: continue
        if d is True: default = lift(e); break
        kept.append((q, lift(e)))
    branches = tuple(e for _, e in kept) + (default,)
    if not kept or all(b is default for b in branches):
        return default
    props = []
    for q, _ in kept: q.props(props)
    shapes = tuple(q.shape(props) for q, _ in kept)
    key = (len(props), shapes)
    fn = _COND.get(key)
    if fn is None:
        np_ = len(props)

        def css(args):
            names = []
            for a in args[:np_]:
                m = re.fullmatch(r'var\(--([\w-]+)\)', a)
                if not m:
                    raise ValueError(f'cond() reads {a} by name: its property was inlined (declare it with keep=True)')
                names.append(m.group(1))
            arms = ''.join(f'{_shape_css(sh, names)}: {b}; ' for sh, b in zip(shapes, args[np_:]))
            return f'if({arms}else: {args[-1]})'

        def model(*v):
            vals, bs = v[:np_], v[np_:]
            return next((b for sh, b in zip(shapes, bs) if _shape_test(sh, vals)), bs[-1])

        def source(a):
            out = a[-1]
            for sh, b in reversed(list(zip(shapes, a[np_:]))):
                out = f'({b} if {_shape_py(sh, a[:np_])} else {out})'
            return out

        fn = _COND[key] = Fn('cond', model, css=css, kind=lambda kinds: _flags_or_ints(kinds[np_:]), source=source)
    return fn(*props, *(_branch(b) for b in branches))


def select(x: Expr, cases: dict, default) -> Expr:
    """cases[x] for the integer property x, each case an expression (default where x is none of the keys): cond() of
    style(x, k) for each key, in the order given. Like lookup(), whose cases are numbers."""
    x = lift(x)
    return cond([(style(x, k), e) for k, e in cases.items()], default)


def _branch(b: Expr) -> Expr:
    """b as an if() branch: calc() around a sum, a product or a compound function"""
    if b.op in ('sum', 'prod') or (b.op == 'fn' and b.value.compound):
        return _CALC(b)
    return b


_CALC = Fn('calc', lambda v: v, css=lambda a: f'calc({a[0]})', kind=lambda kinds: kinds[0], source=lambda a: a[0])

@_memoized
def max_(*xs) -> Expr:
    return _flat_minmax(_max, xs)


@_memoized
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
    return rest[0] if len(rest) == 1 else fn._build(tuple(rest))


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


def _whole(e: Expr) -> bool:
    return e.kind in (INTEGER, FLAG)


@_memoized
def greater(a, b) -> Expr:
    """1 if a > b, else 0: sign(max(0, a - b)); between integers clamp(0, a - b, 1), one function instead of two
    (a - b > 0 means a - b >= 1)."""
    d = lift(a) - lift(b)
    if d.is_const:
        return ONE if d.value > 0 else ZERO
    if _whole(d):
        return d if d.kind == FLAG else flag(clamp(0, d, 1))
    return _as_flag(sign(relu(d)))


@_memoized
def at_least(a, b) -> Expr:
    """1 if a >= b: between integers a - b + 1 > 0 (one clamp), else 1 - (b > a)."""
    d = lift(a) - lift(b)
    if _whole(d):
        return greater(d + 1, 0)
    return invert(greater(b, a))


@_memoized
def equal(a, b) -> Expr:
    """1 if a == b, else 0: between integers 1 - min(1, abs(a - b)), else 1 - sign(abs(a - b))."""
    d = lift(a) - lift(b)
    if d.is_const:
        return ONE if d.value == 0 else ZERO
    if d.kind == FLAG:
        return invert(d)
    m = _flat_minmax(_min, (ONE, _abs_of(d))) if _whole(d) else _sign._build((_abs_of(d),))
    return _sum_of([(1, ONE), (-1, m)], FLAG)


@_memoized
def unequal(a, b) -> Expr:
    return invert(equal(a, b))


def positive(x) -> Expr:
    """1 if x > 0 for an x known not to be negative (a sum of relus): sign(x), shorter than greater(x, 0)."""
    x = lift(x)
    return _as_flag(sign(x)) if not x.is_const else (ONE if x.value > 0 else ZERO)


def flag(e) -> Expr:
    """Declare that e only takes the values 0 and 1 (the caller vouches for it)."""
    e = lift(e)
    if e.kind == FLAG or e.is_const:
        return e
    return _make(e.op, e.args, e.value, FLAG)


def _need_flags(*xs):
    for x in xs:
        if lift(x).kind != FLAG and not (lift(x).is_const and lift(x).value in (0, 1)):
            raise TypeError(f'{x!r} is not a flag (0 or 1); compare it, or wrap it in flag() if it is one')


@_memoized
def invert(f) -> Expr:
    _need_flags(f)
    return _sum_of([(1, ONE), (-1, f)], FLAG)


@_memoized
def both(a, b) -> Expr:
    _need_flags(a, b)
    return flag(mul(a, b))


@_memoized
def either(a, b) -> Expr:
    _need_flags(a, b)
    return flag(max_(a, b))


@_memoized
def where(cond, a, b) -> Expr:
    """a where the flag cond is 1, else b, as arithmetic: b + cond * (a - b). A choice between flags is a flag."""
    _need_flags(cond)
    return _sum_of([(1, b), (1, mul(cond, sub(a, b)))], FLAG if _is_flag(a) and _is_flag(b) else None)


def _is_flag(x) -> bool:
    x = lift(x)
    return x.kind == FLAG or (x.is_const and x.value in (0, 1))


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
        if x.kind == FLAG and r.kind != FLAG and not r.is_const:
            r = flag(r)   # (a flag stays one: 1 - f rebuilt is an integer sum otherwise)
        memo[x.id] = r
        return r
    return go(e)
