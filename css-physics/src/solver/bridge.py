"""Between rigid3d.py's Gen and cssgraph, while the solver moves over stage by stage (shared/py/cssgraph/DESIGN.md §8).

A ported stage builds cssgraph expressions. Values the unported code made come in through read(): their CSS text is
parsed, and each var(--x) becomes a cssgraph input named x. Each declaration the stage makes goes straight to the Gen
as g.P (the first) or g.A (the others), with its text and its gate as the Gen writes them, so rigid3d's optimizer and
emitter run unchanged, and the declarations keep their order relative to the unported code's.

This module goes away with the last unported stage.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'shared', 'py'))
from cssgraph import INTEGER, NUMBER, Expr, Program, ProgramError, Vec3  # noqa: E402
from cssgraph.css import to_css  # noqa: E402
from cssgraph.expr import lift  # noqa: E402
from cssgraph.parse import parse  # noqa: E402
from cssgraph.program import Decl  # noqa: E402


class Bridge:
    def __init__(self, g):
        self.g = g
        self.program = Program(on_declare=self._forward)
        self._levels: dict[str, int] = {}  # stage name -> the Gen's level

    @staticmethod
    def of(M) -> 'Bridge':
        """The model's bridge (one per generator run, so stages share their values)."""
        if not hasattr(M, 'bridge'):
            M.bridge = Bridge(M.g)
        return M.bridge

    # ---- values in -----------------------------------------------------------------------------------------------

    def read(self, value) -> Expr:
        """A value the unported code made: CSS text, or a number."""
        if isinstance(value, (int, float)):
            return lift(value)
        return parse(value, self._resolve)

    def read3(self, values) -> Vec3:
        return Vec3(*(self.read(v) for v in values))

    def prop(self, name: str) -> Expr:
        """What var(--name) reads."""
        return self._resolve(name, None)

    def _resolve(self, name: str, fallback) -> Expr:
        if fallback is not None:
            raise ProgramError(f'var(--{name}, …): fallbacks are not bridged yet')
        known = self.program.props.get(name)
        if known is not None:
            return known.leaf
        syntax = self.g.props.get(name, ('<number>',))[0]
        return self.program.input(name, INTEGER if syntax == '<integer>' else NUMBER)

    # ---- context -------------------------------------------------------------------------------------------------

    def level(self, level: int):
        """The stage for one of the Gen's levels."""
        self._levels[f'L{level}'] = level
        return self.program.stage(f'L{level}', f'#L{level}')

    # ---- declarations out ----------------------------------------------------------------------------------------

    def _forward(self, d: Decl) -> None:
        gate = None
        if d.gate is not None:
            value = d.gate.value
            gate = (d.gate.prop.name, int(value) if float(value).is_integer() else value)
        name, text, level = d.prop.name, to_css(d.expr), self._levels[d.stage.name]
        if name in self.g.props:
            self.g.A(name, text, level, gate)
        else:
            self.g.P(name, text, level, gate, syntax=d.prop.syntax)
