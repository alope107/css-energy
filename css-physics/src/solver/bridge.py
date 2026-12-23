"""Between rigid3d.py's Gen and cssgraph, while the solver moves over stage by stage (shared/py/cssgraph/DESIGN.md §8).

The model's one cssgraph Program, which every stage of the solver and both generators declare into, and which
rigid3d.lower_model() lowers for engine_rules(): the Gen's levels as stages (#L<n> is stage L<n>), reads of the
generators' registered inputs (with the syntax they registered), and read() for values given as CSS text (the
solver's tests). (The name is from the port, when it bridged rigid3d's string-built Gen and cssgraph.)
"""
from __future__ import annotations

from contextlib import nullcontext

from cssgraph import ANY, FLAG, INTEGER, NUMBER, Expr, Program, ProgramError, Vec3
from cssgraph.expr import lift
from cssgraph.parse import parse


class Bridge:
    def __init__(self, g):
        self.g = g
        self.program = Program()
        self._levels: dict[str, int] = {}  # stage name -> the Gen's level
        self.holds = ('GIr',)       # each pointer's held body (state.held); css-physics: one per finger

    @staticmethod
    def of(M) -> 'Bridge':
        """The model's bridge (one per generator run, so stages share their values)."""
        if not hasattr(M, 'bridge'):
            M.bridge = Bridge(M.g)
        return M.bridge

    # ---- values in -----------------------------------------------------------------------------------------------

    def read(self, value) -> Expr:
        """A value the unported code made: CSS text, or a number (or a ported stage's value, as it is)."""
        if isinstance(value, (int, float, Expr)):
            return lift(value)
        return parse(value, self._resolve)

    def read3(self, values) -> Vec3:
        return Vec3(*(self.read(v) for v in values))

    def prop(self, name: str) -> Expr:
        """What var(--name) reads."""
        return self._resolve(name, None)

    def flag(self, name: str) -> Expr:
        """What var(--name) reads, for an input the generator registered as a <number> that only holds 0 or 1 (a
        flag to gate on: rst, ps)."""
        known = self.program.props.get(name)
        if known is None:
            return self.program.input(name, FLAG)
        if known.kind not in (FLAG, INTEGER):   # (an <integer> input gates as well)
            raise ProgramError(f'--{name} was read as {known.kind} already')
        return known.leaf

    def _resolve(self, name: str, fallback) -> Expr:
        if fallback is not None:
            raise ProgramError(f'var(--{name}, …): fallbacks are not bridged yet')
        known = self.program.props.get(name)
        if known is not None:
            return known.leaf
        syntax = self.g.props.get(name, ('<number>',))[0]
        return self.program.input(name, {'<integer>': INTEGER, '*': ANY}.get(syntax, NUMBER))

    def reserve(self, name: str, kind: str = NUMBER) -> Expr:
        """A property declared later (by let()), read before."""
        return self.program.prop(name, kind)

    def pe(self, name: str, value, kind: str = NUMBER) -> Expr:
        """let(), unless the value is a constant or a (negated) property, which rigid3d's PE declares nowhere."""
        value = lift(value)
        negated = value.op == 'sum' and value.value == 0 and len(value.args) == 1 and value.args[0][0] == -1
        if value.op == 'prop' or (negated and value.args[0][1].op == 'prop'):
            return value
        return self.program.let(name, value, kind=kind)

    def pe3(self, name: str, v: Vec3) -> Vec3:
        return Vec3(*(self.pe(name + c, x) for c, x in zip('xyz', v)))

    # ---- context -------------------------------------------------------------------------------------------------

    def level(self, level: int):
        """The stage for one of the Gen's levels. Stages are created in level order (the levels below first), so the
        program's stages nest as the Gen's levels do whichever a stage uses first."""
        for lev in range(level + 1):
            if f'L{lev}' not in self.program.stages:
                self._levels[f'L{lev}'] = lev
                self.g.levels = max(self.g.levels, lev + 1)
                with self.program.stage(f'L{lev}', f'#L{lev}'):
                    pass
        current = self.program._stage
        if current is not None and current.name == f'L{level}':
            return nullcontext(current)   # (a generator's hook called from inside a stage, at its level)
        return self.program.stage(f'L{level}')
