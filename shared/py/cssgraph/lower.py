"""From a program to a sheet: the declarations that become CSS, grouped into rules.

1. check: every read and every gate refers to something an earlier (or, for reads, the same) stage declares, and no
   stage has a cycle;
2. drop what nothing exported or kept depends on;
3. inline: a value used once, or a bare alias, becomes text in its one consumer, if that consumer is in the same
   stage and under the same gate (only then is the inlined text guaranteed to compute the same thing). Nesting is
   limited, since every inlined token is re-parsed on every pass. Inlining skips the 6-significant-digit rounding a
   property read would apply, so values can differ in the last digits;
4. inheritance: a property inherits only if a later stage reads it, gates on it below its own stage's child, or
   declares it again, or it is an input or exported. A non-inherited property costs less to restyle.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .expr import ANY, NUMBER, Expr, substitute
from .program import Decl, Gate, Program, ProgramError, Prop, Stage


@dataclass(frozen=True)
class Registration:
    prop: Prop
    inherits: bool


@dataclass
class Rule:
    section: str
    stage: Stage
    gate: Gate | None
    decls: list[tuple[Prop, Expr]]


@dataclass
class Sheet:
    stages: list[Stage]
    registrations: list[Registration]
    rules: list[Rule]
    inputs: list[Prop]  # all of the program's, registered or not (an input nothing reads isn't)

    def registration(self, name: str) -> Registration:
        return next(r for r in self.registrations if r.prop.name == name)


def lower(program: Program, inline: bool = True, max_depth: int = 2) -> Sheet:
    decls = list(program.decls)
    _check(decls)
    decls = _live(decls, program)
    if inline:
        decls = _inline(decls, max_depth)
    stages = sorted(program.stages.values(), key=lambda s: s.index)
    inputs = [p for p in program.props.values() if p.is_input]
    return Sheet(stages, _register(decls, program), _rules(decls), inputs)


def reads(e: Expr) -> list[Prop]:
    """The properties e reads, each once, in order."""
    return list(dict.fromkeys(n.value for n in e.walk() if n.op in ('prop', 'var')))


# ---- 1. checks ---------------------------------------------------------------------------------------------------

def _first_stage(decls: list[Decl]) -> dict[Prop, int]:
    first: dict[Prop, int] = {}
    for d in decls:
        first[d.prop] = min(d.stage.index, first.get(d.prop, d.stage.index))
    return first


def _check(decls: list[Decl]) -> None:
    first = _first_stage(decls)
    for d in decls:
        plain = [n.value for n in d.expr.walk() if n.op == 'prop']   # (var(--x, fallback) may read x before)
        for p in plain:
            if not p.is_input and first.get(p, 1 << 30) > d.stage.index:
                raise ProgramError(f'--{d.prop.name} (stage {d.stage.name!r}) reads --{p.name} before any stage '
                                   'declares it')
        if d.gate and not d.gate.prop.is_input and first.get(d.gate.prop, 1 << 30) >= d.stage.index:
            raise ProgramError(f'--{d.prop.name} (stage {d.stage.name!r}) is gated on --{d.gate.prop.name}, which '
                               'no earlier stage declares: a gate reads the parent element')
    by_stage: dict[Stage, list[Decl]] = defaultdict(list)
    for d in decls:
        by_stage[d.stage].append(d)
    for stage, ds in by_stage.items():
        _check_acyclic(stage, ds)


def _check_acyclic(stage: Stage, ds: list[Decl]) -> None:
    here = {d.prop for d in ds}
    edges: dict[Prop, set[Prop]] = defaultdict(set)
    for d in ds:
        edges[d.prop].update(p for p in reads(d.expr) if p in here)
    state: dict[Prop, int] = {}  # 1 visiting, 2 done

    def visit(p: Prop, path: list[Prop]):
        if state.get(p) == 2:
            return
        if state.get(p) == 1:
            cycle = ' -> '.join(f'--{q.name}' for q in path[path.index(p):] + [p])
            raise ProgramError(f'cycle in stage {stage.name!r}: {cycle}')
        state[p] = 1
        for q in edges[p]:
            visit(q, path + [p])
        state[p] = 2
    for p in here:
        visit(p, [])


# ---- 2. liveness -------------------------------------------------------------------------------------------------

def _live(decls: list[Decl], program: Program) -> list[Decl]:
    by_prop: dict[Prop, list[Decl]] = defaultdict(list)
    for d in decls:
        by_prop[d.prop].append(d)
    live: set[Prop] = set()
    todo = [p for p in by_prop if p.exported] + [d.prop for d in decls if d.keep]
    while todo:
        p = todo.pop()
        if p in live:
            continue
        live.add(p)
        for d in by_prop.get(p, ()):
            todo.extend(reads(d.expr))
            if d.gate:
                todo.append(d.gate.prop)
    return [d for d in decls if d.prop in live]


# ---- 3. inlining -------------------------------------------------------------------------------------------------

def _occurrences(e: Expr, leaf: Expr) -> int:
    """How many times leaf appears in e printed as text (a shared node prints once per use)."""
    memo: dict[int, int] = {}

    def go(x: Expr) -> int:
        if x is leaf:
            return 1
        if x.id not in memo:
            memo[x.id] = sum(go(c) for c in x.children())
        return memo[x.id]
    return go(e)


def _trivial(e: Expr) -> bool:
    """A leaf, or a constant times one: as cheap to inline as to read."""
    if e.op in ('prop', 'num'):
        return True
    return e.op == 'sum' and e.value == 0 and len(e.args) == 1 and e.args[0][1].op == 'prop'


def _inline(decls: list[Decl], max_depth: int) -> list[Decl]:
    count: dict[Prop, int] = defaultdict(int)
    gates: set[Prop] = set()
    users: dict[Prop, list[Decl]] = defaultdict(list)
    for d in decls:
        count[d.prop] += 1
        if d.gate:
            gates.add(d.gate.prop)
        for p in reads(d.expr):
            users[p].append(d)

    def inlinable(d: Decl) -> bool:
        p = d.prop
        if d.keep or p.exported or p in gates or count[p] != 1 or not users[p] or p.kind == ANY:
            return False   # (a '*' property may be read with a fallback: it has to exist, or not)
        if p.kind != NUMBER and d.expr.kind == NUMBER:
            return False  # an <integer> property rounds; its text wouldn't
        if any(u.stage is not d.stage or u.gate != d.gate for u in users[p]):
            return False
        uses = sum(_occurrences(u.expr, p.leaf) for u in users[p])
        return uses == 1 or _trivial(d.expr)

    subst: dict[Expr, Expr] = {}
    depth: dict[Prop, int] = {}
    out = []
    for d in decls:
        inner = [q for q in reads(d.expr) if q.leaf in subst]
        expr = substitute(d.expr, {q.leaf: subst[q.leaf] for q in inner}) if inner else d.expr
        level = 1 + max((depth[q] for q in inner), default=0)
        if inlinable(d) and level <= max_depth:
            subst[d.prop.leaf] = expr
            depth[d.prop] = level
        else:
            out.append(Decl(d.prop, expr, d.stage, d.gate, d.section, d.keep))
    return out


# ---- 4. registration ---------------------------------------------------------------------------------------------

def _register(decls: list[Decl], program: Program) -> list[Registration]:
    stages: dict[Prop, set[int]] = defaultdict(set)
    later_use: set[Prop] = set()
    for d in decls:
        stages[d.prop].add(d.stage.index)
    first = {p: min(s) for p, s in stages.items()}
    used = set()
    for d in decls:
        for p in reads(d.expr):
            used.add(p)
            if p in first and d.stage.index > first[p]:
                later_use.add(p)
        if d.gate:
            g = d.gate.prop
            used.add(g)
            if g in first and d.stage.index - 1 > first[g]:
                later_use.add(g)  # the query reads the parent, which is below the declaring stage
    out = []
    for p in program.props.values():
        if p not in stages and not (p.is_input and p in used):
            continue
        inherits = p.is_input or p.exported or len(stages[p]) > 1 or p in later_use
        out.append(Registration(p, inherits))
    return out


def _rules(decls: list[Decl]) -> list[Rule]:
    rules: dict[tuple, Rule] = {}
    for d in decls:
        key = (d.section, d.stage, d.gate)
        if key not in rules:
            rules[key] = Rule(d.section, d.stage, d.gate, [])
        rules[key].decls.append((d.prop, d.expr))
    # an overriding gate's rules go after the last other rule of their stage, so the cascade lets them win
    out = [r for r in rules.values() if not (r.gate and r.gate.overrides)]
    for r in rules.values():
        if r.gate and r.gate.overrides:
            last = max((k for k, o in enumerate(out) if o.stage is r.stage), default=len(out) - 1)
            out.insert(last + 1, r)
    return out
