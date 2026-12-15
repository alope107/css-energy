"""Vectors of expressions. Components are plain Exprs, so everything simplifies per component."""
from __future__ import annotations

from dataclasses import dataclass

from .expr import Expr, add, hypot, lift, mul, scale


@dataclass(frozen=True)
class Vec3:
    x: Expr
    y: Expr
    z: Expr

    def __init__(self, x, y, z):
        object.__setattr__(self, 'x', lift(x))
        object.__setattr__(self, 'y', lift(y))
        object.__setattr__(self, 'z', lift(z))

    def __iter__(self):
        return iter((self.x, self.y, self.z))

    def __getitem__(self, i: int) -> Expr:
        return (self.x, self.y, self.z)[i]

    def __add__(self, o: Vec3) -> Vec3:
        return Vec3(*(add(a, b) for a, b in zip(self, o)))

    def __sub__(self, o: Vec3) -> Vec3:
        return Vec3(*(add(a, scale(b, -1)) for a, b in zip(self, o)))

    def __neg__(self) -> Vec3:
        return Vec3(*(scale(a, -1) for a in self))

    def __mul__(self, s) -> Vec3:
        if isinstance(s, Vec3):
            raise TypeError('Vec3 * Vec3 is ambiguous: use dot() or cross()')
        return Vec3(*(mul(a, s) for a in self))

    __rmul__ = __mul__

    def __truediv__(self, s) -> Vec3:
        return Vec3(*(a / s for a in self))


ZERO3 = Vec3(0, 0, 0)


def dot(a: Vec3, b: Vec3) -> Expr:
    return add(*(mul(x, y) for x, y in zip(a, b)))


def cross(a: Vec3, b: Vec3) -> Vec3:
    return Vec3(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x)


def norm(a: Vec3) -> Expr:
    return hypot(*a)
