"""Printing: expressions as calc() text, and a sheet as a labelled stylesheet (shared/py/csslabel.py)."""
from __future__ import annotations

from decimal import Decimal
from typing import Callable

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
