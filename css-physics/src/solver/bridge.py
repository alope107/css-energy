"""Between rigid3d.py's Gen and cssgraph, while the solver moves over stage by stage (shared/py/cssgraph/DESIGN.md §8).

A ported stage builds cssgraph expressions. Values the unported code made come in through read(): their CSS text is
parsed, and each var(--x) becomes a cssgraph input named x. Each declaration the stage makes goes straight to the Gen
as g.P (the first) or g.A (the others), with its text and its gate as the Gen writes them, so rigid3d's optimizer and
emitter run unchanged, and the declarations keep their order relative to the unported code's.

This module goes away when the generators and the emitter move over too (DESIGN.md §8, step 6).
"""
from __future__ import annotations

from contextlib import nullcontext

from cssgraph import ANY, FLAG, INTEGER, NUMBER, Expr, Program, ProgramError, Vec3
from cssgraph.css import to_css
from cssgraph.expr import lift
from cssgraph.parse import parse
from cssgraph.program import Decl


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
        """Register a property in the Gen now, as rigid3d registered it before declaring (the registrations' order
        is the stylesheet's @property order), and return what reads it."""
        leaf = self.program.prop(name, kind)
        self.g.reg(name, syntax=leaf.value.syntax)
        return leaf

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
                with self.program.stage(f'L{lev}', f'#L{lev}'):
                    pass
        current = self.program._stage
        if current is not None and current.name == f'L{level}':
            return nullcontext(current)   # (a generator's hook called from inside a stage, at its level)
        return self.program.stage(f'L{level}')

    # ---- values out ----------------------------------------------------------------------------------------------

    @staticmethod
    def text(e: Expr) -> str:
        """e as the unported code embeds values: a sum or a product in parentheses (as rigid3d's add() makes them)."""
        t = to_css(e)
        return f'({t})' if e.op in ('sum', 'prod') else t

    def text3(self, v: Vec3) -> tuple[str, str, str]:
        return tuple(self.text(c) for c in v)

    # ---- declarations out ----------------------------------------------------------------------------------------

    def _forward(self, d: Decl) -> None:
        gate = None
        if d.gate is not None:
            # As rigid3d writes its gates: a contact flag (one the ported stages declare) by name, an input flag
            # (ac<i>, mix, …) as (name, value). The Gen keeps the two spellings in separate rules.
            value = d.gate.value
            value = int(value) if float(value).is_integer() else value
            gate = d.gate.prop.name if not d.gate.prop.is_input and value == 1 else (d.gate.prop.name, value)
        name, text, level = d.prop.name, to_css(d.expr), self._levels[d.stage.name]
        if name in self.g.props:
            self.g.A(name, text, level, gate)
        else:
            self.g.P(name, text, level, gate, syntax=d.prop.syntax)
