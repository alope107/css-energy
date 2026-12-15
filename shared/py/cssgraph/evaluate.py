"""The Python backend: what Chrome computes for a sheet, element by element.

The model, for one element per stage, each the child of the one before (the first one's parent is the root, which
holds the inputs):

- a rule applies if its gate's flag has the gate's value on the parent element (a container style query);
- a declared property takes its expression's value. Inside calc() arithmetic is in doubles. At the top level NaN
  becomes 0 and infinities clamp, and an <integer> property rounds to the nearest integer (halves upward);
- an undeclared property takes the parent's value if it inherits, else its initial value;
- reading a registered property through var() keeps 6 significant digits (engine/README.md, var-6-digits), and the
  token it substitutes is clamped to a float's range (an infinite result is stored as a double's maximum, but reads
  back as 3.40282e+38);
- a '*' property (kind ANY) holds its expression's tokens: its value is computed where it is declared (its var()
  reads round there), and reading it rounds nothing more. Where nothing declares it, it has no value (None here):
  var(--x, fallback) then gives the fallback, and a plain var(--x) makes its declaration invalid at computed-value
  time, which leaves that property as if undeclared;
- two different applicable declarations of one property on one element are an error here. In CSS the later rule
  would win; in a program it means two gates that were meant to exclude each other didn't. The same declaration
  under several gates is fine (a pair's flag, computed if either body is awake).
"""
from __future__ import annotations

import math
import struct
from typing import Callable

from .expr import ANY, NUMBER, Expr
from .lower import Rule, Sheet
from .program import Prop

_BIGGEST = 1.7976931348623157e308  # where Chrome clamps an infinite calc() result (chrome/check.py)
_BIGGEST_TOKEN = 3.4028234663852886e38  # and a number token it parses: a float's range

Values = dict[str, float]


class EvaluationError(Exception):
    pass


class _Invalid(Exception):
    """A plain var() of a '*' property that has no value: the declaration is invalid at computed-value time."""


UNSET = None   # a '*' property's value where nothing declares it


def serialize(v: float) -> float:
    """A registered value as Chrome serializes it (getComputedStyle, var()): 6 significant digits; -0 is 0."""
    return float(f'{v:.6g}') + 0.0


def through_var(v: float) -> float:
    """A registered value as var() substitutes it: serialized, then parsed back as a token, in a float's range."""
    return max(-_BIGGEST_TOKEN, min(serialize(v), _BIGGEST_TOKEN))


def finish(v: float, prop: Prop) -> float:
    """A top-level calc() result stored as prop's computed value ('*': the tokens, as they are)."""
    if prop.kind == ANY:
        return v
    if math.isnan(v):
        v = 0.0
    v = max(-_BIGGEST, min(v, _BIGGEST))
    return v if prop.kind == NUMBER else float(math.floor(v + 0.5))


def compute(e: Expr, read: Callable[[Prop], float | None], single: bool = False) -> float:
    """e's value, with read(prop) giving what var(--prop) substitutes (None: the property has no value).

    The arithmetic follows the printed text (css.py), left to right, so the doubles round as Chrome's do:
    `2 * a * b / c` is ((2a)b)/c, not 2(ab/c). A fallback is only evaluated when it is used. single=True rounds
    every intermediate to a float, as Firefox's calc() does (not a model of Firefox: a check that a spelling
    doesn't lose a value to cancellation there)."""
    memo: dict[int, float] = {}
    r = _single if single else (lambda v: v)

    def val(n: Expr) -> float:
        if n.id not in memo:
            memo[n.id] = r(node(n))
        return memo[n.id]

    def product(coef: float, n: Expr) -> float:
        v = r(coef)
        for f, x in n.args:
            if x == 1:
                v = r(v * val(f))
        for f, x in n.args:
            if x == -1:
                v = r(_divide(v, val(f)))
        return v

    def term(coef: float, t: Expr) -> float:
        return product(coef, t) if t.op == 'prod' else r(r(coef) * val(t))

    def node(n: Expr) -> float:
        if n.op == 'num':
            return n.value
        if n.op in ('prop', 'var'):
            v = read(n.value)
            if v is not UNSET:
                return v
            if n.op == 'var':
                return val(n.args[0])
            raise _Invalid(n.value.name)
        if n.op == 'sum':
            const, terms = n.value, n.args
            lead_const = const != 0 and terms[0][0] < 0  # printed first: 1 - x
            v = r(const) if lead_const else term(*terms[0])
            for c, t in (terms if lead_const else terms[1:]):
                v = r(v + term(c, t))
            if const != 0 and not lead_const:
                v = r(v + r(const))
            return v
        if n.op == 'prod':
            return product(1.0, n)
        return n.value.compute(*(val(a) for a in n.args))

    return val(e)


def _single(v: float) -> float:
    try:
        return struct.unpack('f', struct.pack('f', v))[0]
    except OverflowError:
        return math.copysign(math.inf, v)


def _divide(a: float, b: float) -> float:
    if b == 0:
        return math.nan if a == 0 or math.isnan(a) else math.copysign(math.inf, a) * math.copysign(1, b)
    return a / b


def evaluate(sheet: Sheet, inputs: dict[str, float] | None = None, media=()) -> dict[str, Values]:
    """Every registered property's computed value on each stage's element: {stage name: {property name: value}}
    (None for a '*' property nothing declares there). media: the media queries that match."""
    regs = {r.prop: r for r in sheet.registrations}
    root = {p: (UNSET if p.kind == ANY else p.initial) for p in regs}
    declared = {p.name: p for p in sheet.inputs}
    for name, v in (inputs or {}).items():
        if name not in declared:
            raise EvaluationError(f'--{name} is not an input of this sheet')
        if declared[name] in root:  # else nothing reads it
            root[declared[name]] = float(v)

    out: dict[str, Values] = {}
    parent = root
    for stage in sheet.stages:
        rules = [r for r in sheet.rules if r.stage is stage and _applies(r, parent) and (r.media is None or r.media in media)]
        element = _element(stage.name, rules, parent, regs)
        out[stage.name] = {p.name: v for p, v in element.items()}
        parent = element
    return out


def _applies(rule: Rule, parent: dict[Prop, float]) -> bool:
    return rule.gate is None or parent[rule.gate.prop] == rule.gate.value


def _element(stage_name, rules, parent, regs) -> dict[Prop, float | None]:
    declared: dict[Prop, Expr] = {}
    for r in rules:
        for p, e in r.decls:
            if p in declared and declared[p] is not e and not ((r.gate is not None and r.gate.overrides) or r.media):
                raise EvaluationError(f'--{p.name} has two different applicable declarations on stage '
                                      f'{stage_name!r}: their gates were meant to exclude each other')
            declared[p] = e
    base = {p: (parent[p] if regs[p].inherits else (UNSET if p.kind == ANY else p.initial)) for p in regs}
    done: dict[Prop, float | None] = {}

    def read(q: Prop) -> float | None:
        v = value(q)
        return v if q.kind == ANY or v is UNSET else through_var(v)

    def value(p: Prop) -> float | None:
        if p not in declared:
            return base.get(p, UNSET)   # (not registered: a property nothing declares, read with a fallback)
        if p not in done:
            try:
                done[p] = finish(compute(declared[p], read), p)
            except _Invalid:
                done[p] = base[p]   # invalid at computed-value time: as if undeclared
        return done[p]

    return {p: value(p) for p in regs}
