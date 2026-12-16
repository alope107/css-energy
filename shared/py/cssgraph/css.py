"""Printing: expressions as calc() text, and a sheet as a labelled stylesheet (shared/py/csslabel.py)."""
from __future__ import annotations

import math
from decimal import Decimal
from typing import Callable, Sequence

import csslabel

from .expr import FLAG, INTEGER, NUMBER, Expr
from .lower import Registration, Rule, Sheet
from .program import Gate, Prop, Stage


def number(v: float) -> str:
    """Shortest text that reads back as v, without exponents: 0.000000001, not 1e-09."""
    s = repr(float(v))
    if 'e' in s:
        s = format(Decimal(s), 'f')
    if s.endswith('.0'):
        s = s[:-2]
    return '0' if s == '-0' else s


Ref = Callable[[Prop], str]


def _var(p: Prop) -> str:
    return f'var(--{p.name})'


def to_css(e: Expr, ref: Ref | None = None, canonical: bool = False) -> str:
    """e as text inside calc(). ref(prop): how a read of prop is spelled (default var(--<name>)): a generator that
    prints one expression on several elements under different names (a chain's alternating levels) or minified.

    canonical=True: an integer product's factors in the order of their text, not of the nodes' construction (the
    default, which is stable only within one program). Generators that print many programs and merge those whose
    text is identical want this: two programs that build the same products in different orders print alike. (Only
    integers: a product of numbers is evaluated in the order printed, and float multiplication's rounding depends on
    it.)"""
    return _Printer(ref or _var, canonical).text(e)


class _Printer:
    def __init__(self, ref: Ref, canonical: bool = False):
        self.ref, self.canonical = ref, canonical

    def text(self, e: Expr) -> str:
        if e.op == 'num':
            return number(e.value)
        if e.op == 'prop':
            return self.ref(e.value)
        if e.op == 'var':
            read = self.ref(e.value)
            if not (read.startswith('var(') and read.endswith(')')):
                raise ValueError(f'var_or() of --{e.value.name}: its reference {read!r} is not a var()')
            return f'{read[:-1]}, {self.text(e.args[0])})'
        if e.op == 'fn':
            return e.value.print([self.text(a) for a in e.args])
        if e.op == 'prod':
            return self.product(e)
        return self.sum(e)

    def factor(self, e: Expr) -> str:
        """An operand of * or /: a sum needs parentheses, everything else binds tighter."""
        return f'({self.text(e)})' if e.op == 'sum' else self.text(e)

    def product(self, e: Expr) -> str:
        top = [self.factor(f) for f, x in e.args if x == 1]
        if self.canonical and e.kind in (INTEGER, FLAG):
            top.sort()
        bottom = [f'({self.text(f)})' if f.op in ('sum', 'prod') else self.factor(f) for f, x in e.args if x == -1]
        return ' / '.join([' * '.join(top) or '1'] + bottom)

    def term(self, coef: float, t: Expr, first: bool) -> str:
        body = self.text(t) if t.op != 'sum' else f'({self.text(t)})'
        mag = abs(coef) if not first else coef
        if mag == 1:
            return body
        if mag == -1:
            return f'-1 * {body}'
        return f'{number(mag)} * {body}'

    def sum(self, e: Expr) -> str:
        terms = list(e.args)
        const = e.value
        lead_const = const != 0 and terms[0][0] < 0  # 1 - x reads better than -1 * x + 1
        out = number(const) if lead_const else ''
        for i, (coef, t) in enumerate(terms):
            first = i == 0 and not lead_const
            text = self.term(coef, t, first)
            out = text if first else f'{out} {"-" if coef < 0 else "+"} {text}'
        if const != 0 and not lead_const:
            out += f' {"-" if const < 0 else "+"} {number(abs(const))}'
        return out


def value(e: Expr, syntax: str = '<number>', ref: Ref | None = None, small: bool = False,
          canonical: bool = False) -> str:
    """A declaration's value: calc() around anything that isn't a single token or function call.

    An <integer> property also needs calc() around a bare var() or a non-integer constant: the token var()
    substitutes is only a valid <integer> if it has no fraction and no exponent, and Chrome serializes values from
    10^6 up with an exponent (1.04858e+06). calc() takes any number and rounds it. small=True: the generator keeps
    every integer below 10^6 in magnitude (js-minus-js's words), so a bare var() is a valid <integer> as it is.
    canonical: as for to_css()."""
    text = to_css(e, ref, canonical)
    if e.op in ('sum', 'prod') or (e.op == 'fn' and e.value.compound):
        return f'calc({text})'
    if syntax == '<integer>' and ((e.op == 'prop' and not small) or (e.op == 'num' and e.kind == NUMBER)):
        return f'calc({text})'
    return text


# ---- tree lookups as @function levels (Chrome only) ----------------------------------------------------------------

def style_value(v: int) -> str:
    """A literal to test an integer property against in style(): calc(v) outside 0-255 (Chrome bug 571450199, below)."""
    t = number(v)
    return t if 0 <= v < 256 else f'calc({t})'


def tree_radices(n: int, levels: int) -> list[int]:
    """Radices, most significant first, for an index of n values in `levels` digits: the lower ones ceil(n^(1/levels)),
    the first what is left (so the outermost level, written into the declaration, is no larger than the others)."""
    if n < 1 or levels < 1:
        raise ValueError('a tree needs at least one value and one level')
    r = max(2, math.ceil(n ** (1 / levels) - 1e-9))
    while levels > 1 and r ** levels < n:
        r += 1
    inner = [r] * (levels - 1)
    return [max(1, -(-n // math.prod(inner)))] + inner


def tree_digits(index: str, radices: Sequence[int]) -> list[str]:
    """Each digit's value (CSS text) from `index` (CSS text, an integer in [0, prod(radices))): the declarations of the
    properties fn_tree() tests."""
    out = []
    for i, r in enumerate(radices):
        span = math.prod(radices[i + 1:])
        d = index if span == 1 else f'round(down, {index} / {span})'
        out.append(d if i == 0 else f'mod({d}, {r})')
    return out


def fn_tree(name: str, digits: Sequence[tuple[str, int]], leaf: Callable[[int], str | None],
            default: str) -> tuple[list[str], str]:
    """leaf(k) for the index k given by its digits: an if() per level, the first in the declaration, each lower level
    an @function per node. **Chrome only: Firefox has neither if() nor @function** (Safari from 27.2).

    digits: (property, radix) pairs, most significant first; each an integer property in [0, radix) that the element
    computing the declaration has, its own or inherited (style() in an @function sees the caller's properties); k = the
    sum of each digit times the radices after it. leaf(k): the branch's text (any tokens: a number, a var(), a
    <custom-ident>), or None (the default). Returns (the @function rules, the declaration's value). The functions are
    named --<name>_<digit>_<digit>…: give each tree its own name.

    Why: Chrome tests an if()'s conditions in order (~0.66 µs each: it parses and evaluates each style() test) and skips
    an untaken branch token by token, so a nested if() in one declaration costs its whole text. An @function call
    costs ~1.5–2 µs, and each level then costs only the tests it evaluates. Reading one of 512 values: two levels in one
    declaration ~66 µs, two levels with the inner one an @function per group ~17–20 µs, three levels ~13–15, ~17 µs
    still at 2,048 (shared/exp/regs/index/REPORT.md)."""
    radices = [r for _, r in digits]
    rules: list[str] = []

    def node(level: int, base: int, fname: str) -> str | None:
        prop, radix = digits[level]
        span = math.prod(radices[level + 1:])
        arms = []
        for d in range(radix):
            k = base + d * span
            if level == len(digits) - 1:
                text = leaf(k)
            else:
                child = f'{fname}_{d}'
                body = node(level + 1, k, child)
                text = None if body is None else f'{child}()'
                if body is not None:
                    rules.append(f'@function {child}() {{ result: {body}; }}')
            if text is not None:
                arms.append(f'style(--{prop}: {style_value(d)}): {text};')
        return f'if({" ".join(arms)} else: {default})' if arms else None

    top = node(0, 0, f'--{name}')
    return rules, default if top is None else top


# ---- stylesheets -------------------------------------------------------------------------------------------------

GateQuery = Callable[[Gate, Stage], str]


def style_query(gate: Gate, stage: Stage) -> str:
    """The default gate: an ordinary style query on the parent.

    Chrome never matches a calc()-computed <integer> against a literal outside 0-255 (bugs/README.md, 571450199);
    against calc(N) it does, and will after the fix."""
    v = number(gate.value)
    return f'style(--{gate.prop.name}: {v if 0 <= gate.value < 256 else f"calc({v})"})'


def registration(r: Registration) -> str:
    p = r.prop
    head = f"@property --{p.name}{{syntax:'{p.syntax}';inherits:{'true' if r.inherits else 'false'}"
    return head + ('}' if p.syntax == '*' else f';initial-value:{number(p.initial)}}}')   # '*': no initial value


def rule(r: Rule, gate_query: GateQuery = style_query) -> str:
    body = f'{r.stage.selector}{{{";".join(f"--{p.name}:{value(e, p.syntax)}" for p, e in r.decls)}}}'
    if r.gate:
        body = f'@container {gate_query(r.gate, r.stage)}{{{body}}}'
    return f'@media {r.media}{{{body}}}' if r.media else body


def stylesheet(sheet: Sheet, generator: str, doc: str | None = None, gate_query: GateQuery = style_query) -> str:
    """The whole sheet: a header, the registrations, then each section's rules, one group per stage."""
    out = [csslabel.header(generator, doc), csslabel.section('Registered properties')]
    out += [registration(r) for r in sheet.registrations]
    fns = functions(e for r in sheet.rules for _, e in r.decls)
    if fns:
        out += [csslabel.section('Functions', 'the lower levels of tree lookups (expr.tree)')] + fns
    section = stage = None
    for r in sheet.rules:
        if r.section != section:
            section, stage = r.section, None
            out.append(csslabel.section(section))
        if r.stage is not stage and r.section != r.stage.name:
            stage = r.stage
            out.append(csslabel.group(f'stage {stage.name}'))
        out.append(rule(r, gate_query))
    return csslabel.check('\n'.join(out) + '\n', generator)


def functions(exprs) -> list[str]:
    """The @function rules the expressions' tree lookups (expr.tree) call, each once, in order."""
    seen: dict[str, None] = {}
    for e in exprs:
        for x in e.walk():
            if x.op == 'fn':
                for text in getattr(x.value, 'rules', ()):
                    seen.setdefault(text)
    return list(seen)
