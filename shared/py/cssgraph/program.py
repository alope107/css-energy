"""A program: named values declared in stages, under gates.

    p = Program()
    clock = p.input('now')
    with p.stage('budget', '#L0'):
        live = p.let('live', clock > 0.5)
    with p.stage('step', '#L1'), p.when(live):
        p.let('x', ...)

A stage is one element of the chain: CSS can't make a property depend on itself on one element, so each round of
an iteration needs its own stage. A gate is a 0/1 flag. It lowers to a container query, which reads the flag on the
parent element, so a gate has to come from an earlier stage. The CSS semantics the evaluator implements are in
evaluate.py.
"""
from __future__ import annotations

import re
from contextlib import contextmanager
from itertools import count
from dataclasses import dataclass, field
from typing import Callable

from .expr import ANY, FLAG, INTEGER, NUMBER, Expr, lift, prop_leaf
from .vec import Vec3

_NAME = re.compile(r'^[A-Za-z0-9_-]+$')


_SERIALS = count()


@dataclass(eq=False)
class Prop:
    """A registered custom property. A value declared with let() reads as prop.leaf."""
    name: str
    kind: str
    initial: float = 0.0
    is_input: bool = False
    exported: bool = False
    inherits: bool | None = None    # let(inherits=): fixed; None: lower() decides
    leaf: Expr = field(init=False, repr=False)
    serial: int = field(init=False, repr=False)

    def __post_init__(self):
        self.serial = next(_SERIALS)     # (expr._make's key for its leaf: id(self) could be reused once it is freed)
        self.leaf = prop_leaf(self, self.kind)  # held here, so the interned leaf lives as long as the Prop

    @property
    def syntax(self) -> str:
        return {NUMBER: '<number>', ANY: '*'}.get(self.kind, '<integer>')


@dataclass(frozen=True, eq=False)
class Stage:
    name: str
    selector: str
    index: int


@dataclass(frozen=True)
class Gate:
    """On where the flag's value on the parent element is `value`. An overriding gate's declarations win over the
    property's others where both apply (its rules come after the stage's others)."""
    prop: Prop
    value: float = 1
    overrides: bool = False


@dataclass(frozen=True)
class Decl:
    prop: Prop
    expr: Expr
    stage: Stage
    gate: Gate | None
    section: str
    keep: bool
    media: str | None = None   # a media query it applies under (its rules come after the stage's others)


class ProgramError(Exception):
    pass


class Program:
    def __init__(self, on_declare: Callable[[Decl], None] | None = None):
        """on_declare(decl) is called for each declaration as it is made (a bridge to older code uses it)."""
        self.on_declare = on_declare
        self.props: dict[str, Prop] = {}
        self.decls: list[Decl] = []
        self.stages: dict[str, Stage] = {}
        self._stage: Stage | None = None
        self._gates: tuple[Gate | None, ...] = (None,)   # a declaration is made under each
        self._media: str | None = None
        self._declared: dict[tuple[Prop, Stage], set[tuple]] = {}   # the (gate, media) each is declared under
        self._scope = ''
        self._section: str | None = None

    # ---- declaring -----------------------------------------------------------------------------------------------

    def input(self, name: str, kind: str = NUMBER, initial: float = 0.0) -> Expr:
        """A property the graph reads but doesn't compute (a register, a hand-written rule's value)."""
        prop = self._new_prop(name, kind, initial, is_input=True)
        return prop.leaf

    def let(self, name: str, value, kind: str | None = None, keep: bool = False, inherits: bool | None = None) -> Expr:
        """Declare --<scope><name>: value in the current stage and gate, and return what reads it.

        It registers a <number>, or an <integer> for a flag (0 or 1) or with kind=INTEGER. The lowering may inline it
        instead (lower.py); keep=True forces a property. A constant isn't declared at
        all: let() returns it. The same name may be declared again under another gate (in this stage or a later
        one): one property, several declarations, of which the gates must let at most one apply per element.

        inherits=False registers it non-inherited even where lower() would make it inherit (a later stage reads it, or
        it's exported), and keeps its name: hand-written CSS passes it down with `--x: inherit` to just the elements
        that read it, so a change restyles only those (an inherited property's change restyles the whole subtree).
        inherits=True makes it inherit regardless. The Python model (evaluate()) follows the registration and sees no
        hand-written rule: a later stage reads such a property's initial value there."""
        stage = self._need_stage('let')
        value = lift(value)
        if value.is_const and not keep:
            return value
        full = self._scope + name
        # only a flag's kind is inferred: an <integer> property behaves differently in Chrome (it rounds, and a
        # style() query never matches one outside 0-255), so integer arithmetic still registers a <number>
        kind = kind or (FLAG if value.kind == FLAG else NUMBER)
        prop = self.props.get(full) or self._new_prop(full, kind, 0.0)
        if prop.is_input:
            raise ProgramError(f'--{full} is an input; it cannot also be declared')
        if prop.kind != kind:
            raise ProgramError(f'--{full} is {prop.kind}, declared again as {kind}')
        if inherits is not None:
            if prop.inherits not in (None, inherits):
                raise ProgramError(f'--{full} is declared with inherits={prop.inherits}, and again with inherits={inherits}')
            prop.inherits = inherits
        for gate in self._gates:
            conds = self._declared.setdefault((prop, stage), set())
            cond, base = (gate, self._media), (None, None)
            # (an overriding gate or a media query may override an unconditional declaration made before it)
            overriding = (gate is not None and gate.overrides) or self._media is not None
            if cond in conds or (conds and (cond == base or (base in conds and not overriding))):
                where = ' and '.join(filter(None, (gate and f'under {_gate_text(gate)}', self._media))) or 'ungated'
                raise ProgramError(f'--{full} is declared twice in stage {stage.name!r} ({where}): the later '
                                   'one would silently win; use where() or exclusive gates')
            conds.add(cond)
            decl = Decl(prop, value, stage, gate, self._section or stage.name, keep, self._media)
            self.decls.append(decl)
            if self.on_declare:
                self.on_declare(decl)
        return prop.leaf

    def prop(self, name: str, kind: str = NUMBER) -> Expr:
        """A property to read or gate on before let() declares it, in this stage or a later one, when the order of
        declarations matters (a port keeping an older generator's order). lower() checks it is declared in time."""
        full = self._scope + name
        prop = self.props.get(full) or self._new_prop(full, kind, 0.0)
        if prop.kind != kind:
            raise ProgramError(f'--{full} is {prop.kind}, not {kind}')
        return prop.leaf

    def let3(self, name: str, v: Vec3, **kw) -> Vec3:
        """let() each component, as <name>x, <name>y, <name>z."""
        return Vec3(*(self.let(name + c, e, **kw) for c, e in zip('xyz', v)))

    def export(self, *values: Expr) -> None:
        """Mark properties as read by hand-written CSS: always kept, and inherited unless let(inherits=False)."""
        for v in values:
            if v.op != 'prop':
                raise ProgramError(f'export() takes properties (what let() returns), not {v!r}')
            v.value.exported = True

    # ---- context -------------------------------------------------------------------------------------------------

    @contextmanager
    def stage(self, name: str, selector: str | None = None):
        """Declarations go to this stage's element. Stages are ordered by first use; re-entering one is allowed."""
        if self._stage is not None:
            raise ProgramError(f'stage {name!r} opened inside stage {self._stage.name!r}')
        st = self.stages.get(name)
        if st is None:
            if selector is None:
                raise ProgramError(f'new stage {name!r} needs a selector')
            st = self.stages[name] = Stage(name, selector, len(self.stages))
        elif selector not in (None, st.selector):
            raise ProgramError(f'stage {name!r} has selector {st.selector!r}, not {selector!r}')
        self._stage = st
        try:
            yield st
        finally:
            self._stage = None

    @contextmanager
    def when(self, flag: Expr, value: float = 1, overrides: bool = False):
        """Declarations inside apply only where `flag` is `value` on the parent element. overrides=True: where they
        and another declaration of the same property both apply, they win (a reset over the usual update)."""
        with self._under((self._gate_of(flag, value, overrides),)) as gates:
            yield gates[0]

    @contextmanager
    def media(self, query: str):
        """Declarations inside apply only where the media query matches ('(pointer: coarse)'), and win over the
        property's unconditional declaration there: work only some devices need, computed only on those."""
        if self._media is not None:
            raise ProgramError('nested media() is not supported')
        self._media = query
        try:
            yield
        finally:
            self._media = None

    @contextmanager
    def when_any(self, *flags: Expr):
        """Declarations inside apply where any of the flags is 1: each is declared once under each flag's gate,
        in order (the same expression, so where several apply they agree)."""
        with self._under(tuple(self._gate_of(f, 1) for f in flags)) as gates:
            yield gates

    def _gate_of(self, flag: Expr, value: float, overrides: bool = False) -> Gate:
        self._need_stage('when')
        if not isinstance(flag, Expr) or flag.op != 'prop':
            raise ProgramError('when() takes a property (what let() or input() returns), not an expression; '
                               'let() the condition first')
        if flag.kind == NUMBER and value in (0, 1):
            raise ProgramError(f'--{flag.value.name} is a number; gate on a flag or an integer')
        return Gate(flag.value, value, overrides)

    @contextmanager
    def _under(self, gates: tuple[Gate, ...]):
        if self._gates != (None,):
            raise ProgramError('nested when() is not supported yet (DESIGN.md, open question 3)')
        self._gates = gates
        try:
            yield gates
        finally:
            self._gates = (None,)

    @contextmanager
    def scope(self, prefix: str):
        """Prefix the names of everything declared inside."""
        old = self._scope
        self._scope = old + prefix
        try:
            yield
        finally:
            self._scope = old

    @contextmanager
    def section(self, title: str):
        """Label the rules declared inside (a csslabel section); the default is the stage's name."""
        old = self._section
        self._section = title
        try:
            yield
        finally:
            self._section = old

    # ---- output --------------------------------------------------------------------------------------------------

    def lower(self, inline: bool = True, share=None):
        """The sheet (lower.py); share: the stages whose local properties may share names."""
        from .lower import lower
        return lower(self, inline=inline, share=share)

    # ---- helpers -------------------------------------------------------------------------------------------------

    def _new_prop(self, name, kind, initial, is_input=False) -> Prop:
        if not _NAME.match(name):
            raise ProgramError(f'--{name}: use letters, digits, - and _ in names')
        if name in self.props:
            raise ProgramError(f'--{name} already exists')
        if kind not in (NUMBER, INTEGER, FLAG, ANY):
            raise ProgramError(f'unknown kind {kind!r}')
        prop = self.props[name] = Prop(name, kind, initial, is_input)
        return prop

    def _need_stage(self, what) -> Stage:
        if self._stage is None:
            raise ProgramError(f'{what}() outside a stage')
        return self._stage


def _gate_text(g: Gate) -> str:
    return f'--{g.prop.name} = {g.value:g}'
