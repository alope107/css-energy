"""Integer arithmetic: the values of registered <integer> properties, with Python ints (and bools) as constants.

    from cssgraph.ints import *
    ite(gt(x, 3), add(x, 1), 0)

Every value is an integer: division is floor division by a positive constant (`fdiv`, round(down, x / k)), `mod` takes
the divisor's sign. A comparison gives a flag (0 or 1, cssgraph's FLAG kind), and so do `not_`, `and_` and `or_`, which
take flags (a value known to be 0 or 1 is read as one: the caller vouches). A value read through var() keeps 6
significant digits (cssgraph's model of Chrome), so keep values below 10^6. The short names are for programs written
as long runs of arithmetic (js-minus-js's compiler step, `seq.Seq`); the operators of `Expr` work too.
"""
from __future__ import annotations

from . import expr as X
from .expr import FLAG, Expr, equal, flag, max_, min_, round_, unequal, where

__all__ = ['K', 'lift', 'isK', 'kv', 'add', 'sub', 'mul', 'fdiv', 'mod', 'mn', 'mx', 'eq', 'ne', 'lt', 'le', 'gt', 'ge',
           'not_', 'and_', 'or_', 'ite', 'inrange', 'anyeq']


def K(v) -> Expr:
    """the constant v"""
    return X.num(int(v))


def lift(x) -> Expr:
    """x as an expression (an int or bool: a constant)"""
    return x if type(x) is Expr else X.num(int(x))


def isK(x: Expr, v=None) -> bool:
    """is x a constant (v: that constant)"""
    return x.op == 'num' and (v is None or x.value == v)


def kv(x: Expr) -> int:
    """a constant's value"""
    assert x.op == 'num', x
    return int(x.value)


def _flag(x) -> Expr:
    x = lift(x)
    return x if x.op == 'num' or x.kind == FLAG else flag(x)


def add(*xs): return X.add(*map(lift, xs))
def sub(a, b): return lift(a) - lift(b)
def mul(a, b): return X.mul(lift(a), lift(b))
def fdiv(a, k: int): return lift(a) if k == 1 else round_(lift(a) / k, mode='down')
def mod(a, k: int): return X.mod(lift(a), k)
def mn(*xs): return min_(*map(lift, xs))
def mx(*xs): return max_(*map(lift, xs))
def eq(a, b): return equal(lift(a), lift(b))
def ne(a, b): return unequal(lift(a), lift(b))
def lt(a, b): return lift(a) < lift(b)
def le(a, b): return lift(a) <= lift(b)
def gt(a, b): return lift(a) > lift(b)
def ge(a, b): return lift(a) >= lift(b)
def not_(a): return X.invert(_flag(a))


def and_(*xs):
    xs = [_flag(x) for x in xs]
    if any(isK(x, 0) for x in xs): return X.ZERO
    xs = [x for x in xs if not isK(x, 1)]
    if not xs: return X.ONE
    r = xs[0]
    for x in xs[1:]: r = X.both(r, x)
    return r


def or_(*xs):
    xs = [_flag(x) for x in xs]
    if any(isK(x, 1) for x in xs): return X.ONE
    xs = [x for x in xs if not isK(x, 0)]
    if not xs: return X.ZERO
    return xs[0] if len(xs) == 1 else max_(*xs)


def ite(c, a, b):
    """a where flag c is 1, else b"""
    return where(_flag(c), lift(a), lift(b))


def inrange(x, lo, hi): return and_(ge(x, lo), le(x, hi))
def anyeq(x, vals): return or_(*[eq(x, v) for v in vals])
