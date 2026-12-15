"""Read-back: view-timeline registers turned back into properties by scroll-driven animations, spread over nested
reader elements.

A register is a view timeline: its subject's offset in a scroller is the value, written by a declaration from the
step's result, and an animation on that timeline maps the offset back onto a property's range for the next step. Where
the animations sit matters. Each frame Chrome walks, for every animation whose timeline moved, every other animation on
the same element (`CancelIncompatibleAnimationsOnCompositor`, ~50 ns a pair, in the paint phase, outside style and
layout): 422 read-backs on one element cost css-physics ~3.7 ms a frame at 32 bodies. Spread over K nested readers,
an ancestor chain whose last element is the one that reads the values, that term is N²/K, and each extra reader level
costs ~13–47 µs a pass (it inherits every value above it). `PER_READER` read-backs a reader balances the two
(`shared/exp/regs/anatomy/REPORT.md`).

    rbs = [Readback(f'q{k}', f'--t{k}', prop=name, start=f'var(--i{name})') for k, name in …]
    groups = spread(rbs, reader_count(len(rbs)))         # outermost first; the last is the reading element
    for sel, group in zip(['#LR1', '#LR2', '#LS'], groups):
        css.append(f'{sel}{{{declarations(group)}}}')

A start value (the value under the animation, before its timeline is active) must be declared on the element that
runs the animation: declared on the reading element it would override the value it inherits. A read-back of a
non-inherited property only reaches the element that runs it, so `spread` keeps those on the last reader.

`offset()` is the write side: the subject's offset for a value, linear and unclamped (an offset past the scroller's
ends puts the timeline before or after its range, and the animation's fill mode `both` holds the end value, which is
what a clamp gave, at one operator less per register).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

PER_READER = 70


@dataclass(frozen=True)
class Readback:
    """One animation on a register's timeline: `animation` (its @keyframes name) on `timeline`; `prop`, the property it
    animates; `start`, the value declared under it on the same element (None: none); `inherited`: whether `prop`
    inherits (False keeps it on the reading element)."""
    animation: str
    timeline: str
    prop: str | None = None
    start: str | None = None
    inherited: bool = True


def reader_count(n: int, per: int = PER_READER) -> int:
    """How many readers n read-backs should be spread over: about `per` each, at least one."""
    return max(1, round(n / per))


def spread(readbacks: Sequence[Readback], readers: int) -> list[list[Readback]]:
    """The read-backs dealt over `readers` nested elements, outermost first, in order and in runs of near-equal length;
    the non-inherited ones join the last (the reading element). Every group but the last may be empty only when there
    are fewer inherited read-backs than readers."""
    if readers < 1:
        raise ValueError('at least one reader')
    inherited = [r for r in readbacks if r.inherited]
    local = [r for r in readbacks if not r.inherited]
    groups, at = [], 0
    for k in range(readers):
        size = (len(inherited) - at) // (readers - k)
        groups.append(list(inherited[at:at + size]))
        at += size
    groups[-1] += local
    return groups


def declarations(group: Iterable[Readback], timing: str = 'linear', fill: str = 'both') -> str:
    """A reader's declarations: its animations (name, duration, iteration count, timing, fill mode, timeline, in that
    order, which the freezing tools match), then the start values. Empty for an empty group."""
    group = list(group)
    if not group:
        return ''
    out = (f'animation-name:{",".join(r.animation for r in group)};animation-duration:auto;animation-iteration-count:1;'
           f'animation-timing-function:{timing};animation-fill-mode:{fill};'
           f'animation-timeline:{",".join(r.timeline for r in group)};')
    return out + ''.join(f'--{r.prop}:{r.start};' for r in group if r.start is not None and r.prop is not None)


def keyframes(name: str, prop: str, lo: str, hi: str) -> str:
    """The animation of a register whose timeline's progress 0 is the value lo and progress 1 the value hi."""
    return f'@keyframes {name}{{from{{--{prop}:{lo}}}to{{--{prop}:{hi}}}}}'


def offset(value: str, lo: float, hi: float, size: int, num=repr) -> str:
    """The subject's offset (block or inline) in a `size` px scroller for `value` (CSS text, a number) in [lo, hi]: size
    px for lo (progress 0: the subject just past the scroller's end), -1 px for hi (progress 1: its 1 px box just past
    the start). Linear and unclamped; `num` prints the constants."""
    k = (size + 1) / (hi - lo)
    return f'calc(({num(size + lo * k)} - {value} * {num(k)}) * 1px)'
