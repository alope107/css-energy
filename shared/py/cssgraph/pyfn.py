"""A compiled Python backend: straight-line declarations as one Python function that computes what Chrome would.

    src = python_source(values, results)       # values: [(Prop, Expr)] in order; results: [(name, kind, Expr)]
    f = load(src)                              # f(env) -> ({name: value}, env + {key(prop): value})

Each value is stored as a declaration of its property computes it (evaluate.finish: an <integer> rounds, NaN becomes
0) and read by later values as var() substitutes it (evaluate.through_var: 6 significant digits). Every other
property an expression reads is an input, taken from env (and read through var() too). A program's evaluator
(evaluate.compute) is the reference: interpret() runs the same declarations through it, and check=True compares.

The arithmetic is evaluate.compute's, in the printed order (css.py), so doubles round alike. Integer nodes (kind
INTEGER or FLAG: built from integer constants and <integer> properties without division) are exact in either order
while they stay below 2^53 (Python ints never round, doubles do past that), so they compile to plain Python operators
and builtins; everything else calls the functions' models (Fn.python, which
propagate NaN as CSS does). The source is self-contained (it imports its helpers from this module), so callers may
cache its compiled code (js-minus-js marshals it).
"""
from __future__ import annotations

import math
from typing import Callable, Hashable, Sequence

from . import expr as X
from .evaluate import UNSET, compute, finish, through_var
from .expr import ANY, FLAG, INTEGER, NUMBER, Expr, Fn

Key = Callable[[object], Hashable]
Result = tuple[Hashable, str, Expr]

# the functions whose models the source may call, by name (a custom op gives its own spelling: Fn.source)
MODELS: dict[str, Fn] = {f.name: f for f in (X._max, X._min, X._sign, X._abs, X.clamp, X.hypot, X.sqrt, X.pow_,
                                             X.mod, X.rem, X.sin, X.cos, X.atan2, *X._ROUND.values())}
_INLINE = {'max': 'max', 'min': 'min', 'abs': 'abs'}   # integer arguments: Python's builtins agree with CSS
_ROUNDERS = {'round-down': 'math.floor', 'round-up': 'math.ceil', 'round-to-zero': 'math.trunc'}
_BIG = 1e6   # an integer below this in magnitude reads back through var() unchanged (6 significant digits)
_EXACT = 2.0 ** 53   # integers below this are exact as doubles, so Python ints compute what Chrome's doubles do


def _name(prop) -> Hashable:
    return prop.name


def python_source(values: Sequence[tuple[object, Expr]], results: Sequence[Result] = (), key: Key = _name,
                  name: str = 'f', nest: int = 40) -> str:
    """The source of `def <name>(env)`, returning ({result name: value}, dict(env) + {key(prop): value}).
    values: (Prop, Expr) declarations in order (a value reads only earlier ones and inputs); results: (name, kind,
    Expr), stored as a declaration of that kind would store them. A node used more than once (or nested deeper than
    `nest`) is computed once into a local, before the statement that first needs it."""
    return _Source(values, results, key, nest).build(name)


def load(src: str, name: str = 'f') -> Callable[[dict], tuple[dict, dict]]:
    g: dict = {}
    exec(compile(src, '<cssgraph.pyfn>', 'exec'), g)
    return g[name]


def compile_fn(values, results=(), key: Key = _name, check: bool = False):
    """python_source, loaded. check=True: every call also runs interpret() and raises on any difference."""
    f = load(python_source(values, results, key))
    if not check:
        return f

    def checked(env):
        got, want = f(env), interpret(values, results, env, key)
        if got != want:
            diff = sorted(str(k) for k in set(got[1]) | set(want[1]) if got[1].get(k) != want[1].get(k))
            diff += sorted(str(k) for k in set(got[0]) | set(want[0]) if got[0].get(k) != want[0].get(k))
            raise AssertionError(f'cssgraph.pyfn differs from evaluate.compute at {", ".join(diff[:8])}')
        return got
    return checked


def function(e: Expr, params: Sequence[Expr], kind: str = INTEGER) -> Callable[..., float]:
    """e as a Python function of the properties params (what Prop.leaf gives), positional: f(*values) -> e's value,
    stored as a declaration of `kind` would store it (an <integer> rounds). For a model that runs one definition
    millions of times, e.g. an instruction's result."""
    names = [p.value.name for p in params]
    f = compile_fn([], [('r', kind, e)])
    return lambda *vals: f(dict(zip(names, vals)))[0]['r']


def interpret(values, results, env: dict, key: Key = _name) -> tuple[dict, dict]:
    """What python_source's function returns, through evaluate.compute: the reference."""
    e = dict(env)
    stored: dict = {}

    def read(p):
        v = stored[p] if p in stored else env[key(p)]
        return v if p.kind == ANY or v is UNSET else through_var(v)

    for p, ex in values:
        stored[p] = e[key(p)] = finish(compute(ex, read), p)
    out = {n: _finish_kind(compute(ex, read), kind) for n, kind, ex in results}
    return out, e


def _finish_kind(v: float, kind: str) -> float:
    class _P:   # finish() wants a property; only its kind matters
        pass
    p = _P()
    p.kind = kind
    return finish(v, p)


# ---- runtime: what the generated source calls --------------------------------------------------------------------

def _tv(v):
    """A <number>'s read: var() substitutes 6 significant digits."""
    return through_var(v)


def _ti(v):
    """An <integer>'s read (an input's: a computed one is checked inline). <integer> values are Python ints: callers
    use them as indices and keys."""
    return v if -_BIG < v < _BIG else _tvi(v)


def _tvi(v):
    v = through_var(v)
    return int(v) if -_EXACT < v < _EXACT else v   # (beyond 2^53 a double isn't an exact integer: keep doubles)


def _fi(v):
    """An <integer> declared from a non-integer expression: NaN is 0, halves round up."""
    if v != v:
        return 0
    v = math.floor(max(-1.7976931348623157e308, min(v, 1.7976931348623157e308)) + 0.5)
    return v if -_EXACT < v < _EXACT else float(v)


def _fn(v):
    """A <number> declared from a non-integer expression: NaN is 0, infinities clamp."""
    if v != v:
        return 0.0
    return max(-1.7976931348623157e308, min(v, 1.7976931348623157e308))


def _div(a, b):
    from .evaluate import _divide
    return _divide(a, b)


def _fb(v, fallback):
    return fallback if v is UNSET else v


# ---- code generation ---------------------------------------------------------------------------------------------

def _whole(e: Expr) -> bool:
    return e.kind in (INTEGER, FLAG)


def _const(v: float) -> str:
    if float(v).is_integer() and abs(v) < 2 ** 53:
        return repr(int(v))
    return repr(float(v))


class _Source:
    def __init__(self, values, results, key, nest):
        self.values, self.results, self.key, self.nest = list(values), list(results), key, nest
        self.body: list[str] = []
        self.local: dict[int, str] = {}      # node id -> local holding it
        self.leaf: dict[object, str] = {}    # prop -> local holding its read
        self.models: dict[str, str] = {}     # Fn name -> global bound to its model
        self.finite: dict[int, bool] = {}
        self.uses = self._count_uses()

    def _roots(self):
        return [ex for _, ex in self.values] + [ex for _, _, ex in self.results]

    def _count_uses(self) -> dict[int, int]:
        uses: dict[int, int] = {}
        seen: set[int] = set()
        stack = self._roots()
        for x in stack:
            uses[x.id] = uses.get(x.id, 0) + 1
        while stack:
            x = stack.pop()
            if x.id in seen:
                continue
            seen.add(x.id)
            for c in x.children():
                uses[c.id] = uses.get(c.id, 0) + 1
                stack.append(c)
        return uses

    def build(self, name: str) -> str:
        computed = {p for p, _ in self.values}
        if len(computed) != len(self.values):
            raise ValueError('a property is declared twice')
        read_later = {n.value for ex in self._roots() for n in ex.walk() if n.op in ('prop', 'var')}
        inputs = []
        for ex in self._roots():
            for n in ex.walk():
                p = n.value if n.op in ('prop', 'var') else None
                if p is not None and p not in computed and p not in self.leaf:
                    self.leaf[p] = f'v{len(self.leaf)}'
                    rd = '' if p.kind == ANY else '_ti' if p.kind in (INTEGER, FLAG) else '_tv'
                    get = f'env.get({self.key(p)!r}, _UNSET)' if p.kind == ANY else f'env[{self.key(p)!r}]'
                    inputs.append(f' {self.leaf[p]} = {rd}({get})' if rd else f' {self.leaf[p]} = {get}')
        for p, ex in self.values:
            text = self._finish(self.expr(ex, 0, True), ex, p.kind)
            k = self.key(p)
            if p in read_later:
                v = self.leaf[p] = f'v{len(self.leaf)}'
                self.body.append(f' {v}_ = e[{k!r}] = {text}')
                if p.kind in (INTEGER, FLAG):
                    self.body.append(f' {v} = {v}_ if -{_BIG:.0f} < {v}_ < {_BIG:.0f} else _tvi({v}_)')
                elif p.kind == ANY:
                    self.body.append(f' {v} = {v}_')
                else:
                    self.body.append(f' {v} = _tv({v}_)')
            else:
                self.body.append(f' e[{k!r}] = {text}')
        ret = ', '.join(f'{n!r}: {self._finish(self.expr(ex, 0, True), ex, kind)}' for n, kind, ex in self.results)
        head = ['import math', 'from cssgraph.pyfn import _tv, _ti, _tvi, _fi, _fn, _div, _fb, MODELS as _M',
                'from cssgraph.evaluate import UNSET as _UNSET']
        head += [f'{g} = _M[{fn!r}].compute' for fn, g in self.models.items()]
        return '\n'.join(head + [f'def {name}(env):', ' e = dict(env)'] + inputs + self.body
                         + [f' return {{{ret}}}, e'])

    def _finish(self, text: str, ex: Expr, kind: str) -> str:
        if kind == ANY or (_whole(ex) and self._finite(ex)):   # an integer already, and not NaN
            return text
        return f'_fi({text})' if kind in (INTEGER, FLAG) else f'_fn({text})'

    def expr(self, x: Expr, depth: int, top: bool = False) -> str:
        if x.op == 'num':
            return _const(x.value)
        if x.op == 'prop':
            return self.leaf[x.value]
        if x.id in self.local:
            return self.local[x.id]
        if not top and (self.uses.get(x.id, 0) > 1 or depth > self.nest):
            text = self.expr(x, depth, True)
            name = self.local[x.id] = f'h{len(self.local)}'
            self.body.append(f' {name} = {text}')
            return name
        sub = lambda e: self.expr(e, depth + 1)
        if x.op == 'var':
            return f'_fb({self.leaf[x.value]}, {sub(x.args[0])})'
        if x.op == 'sum':
            return self._sum(x, sub)
        if x.op == 'prod':
            return self._product(1.0, x, sub)
        return self._fn(x, sub)

    def _sum(self, x: Expr, sub) -> str:
        const, terms = x.value, x.args
        lead_const = const != 0 and terms[0][0] < 0   # evaluate.compute's order: 1 - x starts from the constant
        parts = [_const(const)] if lead_const else []
        for i, (c, t) in enumerate(terms):
            first = not parts
            mag = c if first else abs(c)
            text = self._product(mag, t, sub) if t.op == 'prod' else self._scaled(mag, sub(t))
            parts.append(text if first else f'{"-" if c < 0 else "+"} {text}')
        if const != 0 and not lead_const:
            parts.append(f'{"-" if const < 0 else "+"} {_const(abs(const))}')
        return f'({" ".join(parts)})'

    @staticmethod
    def _scaled(c: float, text: str) -> str:
        if c == 1:
            return text
        if c == -1:
            return f'(-{text})'
        return f'({_const(c)} * {text})'

    def _product(self, coef: float, x: Expr, sub) -> str:
        top = [sub(f) for f, e in x.args if e == 1]
        text = ' * '.join(([_const(coef)] if coef not in (1, -1) else []) + top) or _const(coef)
        if coef == -1:
            text = f'-{text}' if top else '-1'
        for f, e in x.args:
            if e == -1:
                text = f'({text}) / {_const(f.value)}' if f.is_const and f.value != 0 else f'_div({text}, {sub(f)})'
        return f'({text})'

    def _fn(self, x: Expr, sub) -> str:
        fn, args = x.value, x.args
        whole = all(_whole(a) and self._finite(a) for a in args)   # (sign(NaN) has integer kind too)
        if whole and fn.name in _INLINE and MODELS.get(fn.name) is fn:
            return f'{_INLINE[fn.name]}({", ".join(sub(a) for a in args)})'
        if whole and fn is X.clamp:
            lo, v, hi = (sub(a) for a in args)
            return f'max({lo}, min({v}, {hi}))'
        if whole and fn is X._sign and args[0].op == 'prop':   # (a name: read twice)
            v = sub(args[0])
            return f'(({v} > 0) - ({v} < 0))'
        if whole and fn is X.mod and args[1].is_const and args[1].value != 0:
            return f'({sub(args[0])} % {_const(args[1].value)})'
        if len(args) == 1 and fn.name in _ROUNDERS and MODELS.get(fn.name) is fn and self._finite(args[0]):
            return f'{_ROUNDERS[fn.name]}({sub(args[0])})'
        if len(args) == 1 and fn.name == 'round-nearest' and MODELS.get(fn.name) is fn and self._finite(args[0]):
            return f'math.floor({sub(args[0])} + 0.5)'
        if getattr(fn, 'source', None):
            return fn.source([sub(a) for a in args])
        return f'{self._model(fn)}({", ".join(sub(a) for a in args)})'

    def _model(self, fn: Fn) -> str:
        if MODELS.get(fn.name) is not fn:
            raise ValueError(f'{fn.name}(): a custom op needs a Python spelling (Fn.source) for the compiled backend')
        return self.models.setdefault(fn.name, f'_m_{fn.name.replace("-", "_")}')

    def _finite(self, x: Expr) -> bool:
        """x can't be NaN or infinite (math.floor would raise, and Python's min and max order NaN differently): reads
        and constants are finite, and so are sums, products whose divisors are nonzero constants, and the functions
        below of finite arguments."""
        r = self.finite.get(x.id)
        if r is None:
            if x.op in ('num', 'prop'):
                r = True
            elif x.op == 'sum':
                r = all(self._finite(t) for _, t in x.args)
            elif x.op == 'prod':
                r = all(self._finite(f) and (e == 1 or (f.is_const and f.value != 0)) for f, e in x.args)
            elif x.op == 'fn':
                fn, args = x.value, x.args
                r = all(self._finite(a) for a in args) and MODELS.get(fn.name) is fn and (
                    fn.name in _INLINE or fn in (X.clamp, X._sign) or (fn.name.startswith('round-') and len(args) == 1)
                    or (fn is X.mod and args[1].is_const and args[1].value != 0))
            else:
                r = False
            self.finite[x.id] = r
        return r
