"""Reading calc() text back into expressions: for code that still builds CSS as strings, and for comparing builds.

    parse('max(0, var(--a) - 2 * var(--b))', resolve)

resolve(name, fallback) gives the Expr for var(--name) or var(--name, fallback); fallback is None or an Expr.
"""
from __future__ import annotations

import re
from typing import Callable

from . import expr as X
from .expr import Expr

Resolve = Callable[[str, 'Expr | None'], Expr]


class ParseError(ValueError):
    pass


_TOKEN = re.compile(r'\s*(?:'
                    r'(?P<num>(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)'
                    r'|var\(\s*--(?P<var>[A-Za-z0-9_-]+)'
                    r'|(?P<rad>/\s*1rad\b)'                     # (after atan2(): its angle as a number)
                    r'|(?P<mode>nearest|up|down|to-zero)\s*,'   # round()'s first argument
                    r'|(?P<kw>and|or|not|else)\b'                  # if()'s conditions and last branch
                    r'|--(?P<prop>[A-Za-z0-9_-]+)'                 # style(--x: k)
                    r'|(?P<fn>[a-z][a-z0-9-]*)\('
                    r'|(?P<op>[-+*/(),:;])'
                    r')')

_FUNCTIONS = {
    'min': X.min_, 'max': X.max_, 'clamp': X.clamp, 'abs': X.abs_, 'sign': X.sign, 'hypot': X.hypot,
    'sqrt': X.sqrt, 'pow': X.pow_, 'mod': X.mod, 'rem': X.rem, 'sin': X.sin, 'cos': X.cos, 'atan2': X.atan2,
}


def _tokens(text: str) -> list[tuple[str, str]]:
    out, i, text = [], 0, text.strip()
    while i < len(text):
        m = _TOKEN.match(text, i)
        if not m or m.end() == i:
            raise ParseError(f'cannot read {text[i:i + 30]!r} in {text[:80]!r}')
        out.append((m.lastgroup, m.group(m.lastgroup)))
        i = m.end()
    return out


class _Parser:
    def __init__(self, text: str, resolve: Resolve):
        self.toks, self.i, self.resolve, self.text = _tokens(text), 0, resolve, text

    def error(self, what: str) -> ParseError:
        return ParseError(f'{what} in {self.text[:100]!r}')

    def peek(self) -> tuple[str, str] | None:
        return self.toks[self.i] if self.i < len(self.toks) else None

    def take(self, op: str | None = None) -> tuple[str, str]:
        t = self.peek()
        if t is None or (op is not None and t != ('op', op)):
            raise self.error(f'expected {op or "more"}')
        self.i += 1
        return t

    def sum(self) -> Expr:
        e = self.product()
        while self.peek() in (('op', '+'), ('op', '-')):
            plus = self.take()[1] == '+'
            rhs = self.product()
            e = e + rhs if plus else e - rhs
        return e

    def product(self) -> Expr:
        e = self.signed()
        while self.peek() in (('op', '*'), ('op', '/')):
            times = self.take()[1] == '*'
            rhs = self.signed()
            e = e * rhs if times else e / rhs
        return e

    def signed(self) -> Expr:
        """A number token may carry a sign (-1 * x); nothing else may."""
        if self.peek() in (('op', '-'), ('op', '+')):
            sign = -1.0 if self.take()[1] == '-' else 1.0
            kind, text = self.take()
            if kind != 'num':
                raise self.error('a sign must start a number')
            return X.num(sign * float(text))
        return self.atom()

    def atom(self) -> Expr:
        kind, text = self.take()
        if kind == 'num':
            return X.num(float(text))
        if kind == 'var':
            fallback = None
            if self.peek() == ('op', ','):
                self.take()
                fallback = self.sum()
            self.take(')')
            return self.resolve(text, fallback)
        if kind == 'fn':
            e = self.call(text)
            if text == 'atan2' and self.peek() and self.peek()[0] == 'rad':
                self.take()     # (X.atan2 is the angle in radians already)
            return e
        if (kind, text) == ('op', '('):
            e = self.sum()
            self.take(')')
            return e
        raise self.error(f'unexpected {text!r}')

    def call(self, name: str) -> Expr:
        if name == 'if':
            return self.if_()
        mode = self.take()[1] if name == 'round' and self.peek() and self.peek()[0] == 'mode' else 'nearest'
        args = [self.sum()]
        while self.take()[1] == ',':
            args.append(self.sum())
        if name == 'calc' and len(args) == 1:
            return args[0]
        if name == 'round':
            return X.round_(args[0], args[1] if len(args) > 1 else 1, mode)
        if name not in _FUNCTIONS:
            raise self.error(f'unknown function {name}()')
        return _FUNCTIONS[name](*args)

    def if_(self) -> Expr:
        """if(<condition>: <value>; …; else: <value>) as cond(); its conditions style() queries"""
        cases = []
        while True:
            if self.peek() == ('kw', 'else'):
                self.take(); self.take(':'); default = self.sum()
                if self.peek() == ('op', ';'): self.take()
                self.take(')')
                return X.cond(cases, default)
            q = self.condition(); self.take(':'); cases.append((q, self.sum()))
            if self.peek() == ('op', ';'): self.take()
            if self.peek() == ('op', ')'):
                raise self.error('if() without else (a value nothing matches is invalid)')

    def condition(self):
        q = self.conjunct()
        while self.peek() == ('kw', 'or'):
            self.take(); q = q | self.conjunct()
        return q

    def conjunct(self):
        q = self.test()
        while self.peek() == ('kw', 'and'):
            self.take(); q = q & self.test()
        return q

    def test(self):
        t = self.take()
        if t == ('kw', 'not'):
            return ~self.test()
        if t == ('op', '('):
            q = self.condition(); self.take(')')
            return q
        if t == ('fn', 'style'):
            kind, name = self.take()
            if kind != 'prop':
                raise self.error('style() takes a custom property')
            self.take(':'); k = self.signed(); self.take(')')
            if k.op != 'num':
                raise self.error('style() compares with a number')
            return X.style(self.resolve(name, None), k.value)
        raise self.error(f'unexpected {t[1]!r} in a condition')


def parse(text: str, resolve: Resolve) -> Expr:
    """The expression in text (a declaration value, with or without calc())."""
    p = _Parser(text, resolve)
    e = p.sum()
    if p.peek() is not None:
        raise p.error(f'unexpected {p.peek()[1]!r} after a complete expression')
    return e
