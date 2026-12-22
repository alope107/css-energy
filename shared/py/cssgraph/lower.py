"""From a program to a sheet: the declarations that become CSS, grouped into rules.

1. check: every read and every gate refers to something an earlier (or, for reads, the same) stage declares, and no
   stage has a cycle;
2. drop what nothing exported or kept depends on;
3. inline: a value used once, or a bare alias, becomes text in its one consumer, if that consumer is in the same
   stage and under the same gate (only then is the inlined text guaranteed to compute the same thing) and declared
   after it (a value read through prop() before its let() stays a property). Nesting is
   limited, since every inlined token is re-parsed on every pass. Inlining skips the 6-significant-digit rounding a
   property read would apply, so values can differ in the last digits, and the NaN and infinity a property would have
   stored as 0 and the largest number: a / b + 1 with both 0 is 0 inlined, 1 through a property (guard the divisor,
   or keep=True);
4. inheritance: a property inherits only if a later stage reads it, gates on it below its own stage's child, or
   declares it again, or it is an input or exported. A non-inherited property costs less to restyle. let(inherits=)
   overrides this (False: hand-written CSS carries it down with `inherit`);
5. shared names (optional, share=): a non-inherited property that one stage declares and only that stage reads is
   invisible to every other stage, so properties of different stages can share a name: --zn0, --zn1 … (<number>),
   --zi0 … (<integer>), counted per stage. A solver's batches, one stage each, then register a few thousand names
   instead of one per contact value (css-physics: a third of the stylesheet).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Callable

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
    media: str | None = None


@dataclass
class Sheet:
    stages: list[Stage]
    registrations: list[Registration]
    rules: list[Rule]
    inputs: list[Prop]  # all of the program's, registered or not (an input nothing reads isn't)

    def registration(self, name: str) -> Registration:
        return next(r for r in self.registrations if r.prop.name == name)


def lower(program: Program, inline: bool = True, max_depth: int = 2,
          share: Callable[[Stage], bool] | None = None) -> Sheet:
    """share: the stages whose local properties may share names (step 5)."""
    decls = list(program.decls)
    _reads.clear()
    _check(decls)
    decls = _live(decls, program)
    if inline:
        decls = _inline(decls, max_depth)
    stages = sorted(program.stages.values(), key=lambda s: s.index)
    inputs = [p for p in program.props.values() if p.is_input]
    registrations = _register(decls, program)
    if share:
        decls, registrations = _share(decls, registrations, program, share)
    return Sheet(stages, registrations, _rules(decls), inputs)


_reads: dict[int, tuple[Prop, ...]] = {}   # (by node id: ids are never reused)


def reads(e: Expr) -> tuple[Prop, ...]:
    """The properties e reads, each once, in order."""
    r = _reads.get(e.id)
    if r is None:
        r = _reads[e.id] = tuple(dict.fromkeys(n.value for n in e.walk() if n.op in ('prop', 'var')))
    return r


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
    """No property may depend on itself through declarations that apply together. Declarations under two different
    gates are taken to exclude each other (as for two declarations of one property): a box pair's contact point is
    read one way under one reference face's flag and the other way under the other's."""
    for gate in {d.gate for d in ds if d.gate} or {None}:
        _check_acyclic_under(stage, [d for d in ds if d.gate in (gate, None)])


def _check_acyclic_under(stage: Stage, ds: list[Decl]) -> None:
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
    early: set[Prop] = set()   # read before they are declared: their readers are written by the time they come up
    for d in decls:
        count[d.prop] += 1
        if d.gate:
            gates.add(d.gate.prop)
        for p in reads(d.expr):
            users[p].append(d)
            if not count[p]:
                early.add(p)

    def inlinable(d: Decl) -> bool:
        p = d.prop
        if d.keep or p.exported or p in gates or p in early or count[p] != 1 or not users[p] or p.kind == ANY:
            return False   # (a '*' property may be read with a fallback: it has to exist, or not)
        if p.kind != NUMBER and d.expr.kind == NUMBER:
            return False  # an <integer> property rounds; its text wouldn't
        if any(u.stage is not d.stage or u.gate != d.gate or u.media != d.media for u in users[p]):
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
            out.append(Decl(d.prop, expr, d.stage, d.gate, d.section, d.keep, d.media))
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
        inherits = p.inherits if p.inherits is not None else (
            p.is_input or p.exported or len(stages[p]) > 1 or p in later_use)
        out.append(Registration(p, inherits))
    return out


# ---- 5. shared names ---------------------------------------------------------------------------------------------

def _share(decls: list[Decl], registrations: list[Registration], program: Program,
           where: Callable[[Stage], bool]) -> tuple[list[Decl], list[Registration]]:
    stages: dict[Prop, set[Stage]] = defaultdict(set)
    read_in: dict[Prop, set[Stage]] = defaultdict(set)
    gates = {d.gate.prop for d in decls if d.gate}
    for d in decls:
        stages[d.prop].add(d.stage)
        for p in reads(d.expr):
            read_in[p].add(d.stage)
    inherits = {r.prop: r.inherits for r in registrations}
    count: dict[tuple, int] = defaultdict(int)
    pool: dict[tuple, Prop] = {}
    rename: dict[Prop, Prop] = {}
    for p in dict.fromkeys(d.prop for d in decls):
        (stage,) = stages[p] if len(stages[p]) == 1 else (None,)
        if (stage is None or inherits.get(p, True) or p.exported or p.is_input or p.kind == ANY or p in gates
                or p.inherits is not None  # (hand-written CSS names it)
                or not where(stage) or not read_in[p] <= {stage}):
            continue
        key = (p.kind, p.initial)
        k = count[stage, key]
        count[stage, key] += 1
        if (key, k) not in pool:
            name = f"z{'n' if p.kind == NUMBER else 'i'}{k}" + (f'_{p.initial:g}' if p.initial else '')
            if name in program.props:
                raise ProgramError(f'--{name} is a program property: shared names would collide with it')
            pool[key, k] = Prop(name, p.kind, p.initial)
        rename[p] = pool[key, k]
    leaves, memo = {p.leaf: q.leaf for p, q in rename.items()}, {}
    unchanged = lambda e: not any(p in rename for p in reads(e))
    decls = [Decl(rename.get(d.prop, d.prop), substitute(d.expr, leaves, memo, unchanged), d.stage, d.gate, d.section,
                  d.keep, d.media) for d in decls]
    kept = [r for r in registrations if r.prop not in rename]
    return decls, kept + [Registration(q, False) for q in dict.fromkeys(rename.values())]


def _rules(decls: list[Decl]) -> list[Rule]:
    rules: dict[tuple, Rule] = {}
    for d in decls:
        key = (d.section, d.stage, d.gate, d.media)
        if key not in rules:
            rules[key] = Rule(d.section, d.stage, d.gate, [], d.media)
        rules[key].decls.append((d.prop, d.expr))
    # an overriding gate's rules go after the last other rule of their stage, so the cascade lets them win, and a
    # media query's after those
    late = lambda r: 2 if r.media else 1 if r.gate and r.gate.overrides else 0
    out = [r for r in rules.values() if not late(r)]
    for rank in (1, 2):
        for r in rules.values():
            if late(r) == rank:
                last = max((k for k, o in enumerate(out) if o.stage is r.stage), default=len(out) - 1)
                out.insert(last + 1, r)
    return out
