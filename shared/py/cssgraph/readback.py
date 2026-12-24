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
    css.append(f'.above{{{start_values(rbs)}}}')         # an ancestor of #LR1 that restyles rarely

A start value (the value under the animation, before its timeline is active) goes on an ancestor of every reader
(`start_values`), or on the element that runs the animation (`declarations(group, starts=True)`: the only place for a
property that isn't inherited), never on a later reader: there it would override the value it inherits. Prefer the
ancestor: an element whose animations set properties its other declarations read has its whole cascade applied twice by
Chrome, first with the start values, then with the animated ones, each time a register moves. A read-back of a
non-inherited property only reaches the element that runs it, so `spread` keeps those on the last reader.

`offset()` is the write side: the subject's offset for a value, linear and unclamped (an offset past the scroller's
ends puts the timeline before or after its range, and the animation's fill mode `both` holds the end value, which is
what a clamp gave, at one operator less per register).

Registers can also share one scroller, two to a subject (`pack`): a subject's `top` is one register's offset (its block
axis) and its `left` another's (its inline axis), in one square scroller as large as the largest range. A scroller per
register costs ~5.5 µs a pass (style and layout), a subject ~4.4 µs (it is re-resolved whenever restyled: its offsets
have `var()`s); 392 registers in one scroller instead of 392 cost js-minus-js's microbenchmark 2.7 ms a frame less.
`direct_offset` / `direct_keyframes` are the exact, unscaled mapping (value + off px) such registers use when a value
needs every one of its bits: the keyframes span the shared scroller, so each register keeps its own offset and range.

    subs = pack([('--a', direct_offset('var(--a2)', 0)), ('--b', direct_offset('var(--b2)', 512))])
    html = f'<div class="sc" style="{scroller(1 << 21)}">' + ''.join(f'<i style="{s}"></i>' for s in subs) + '</div>'
    css += [direct_keyframes('ka', 'a', 0, 1 << 21), direct_keyframes('kb', 'b', 512, 1 << 21)]

The scroller is `overflow: hidden` and the subjects 1 px boxes, absolutely positioned (`SUBJECT`, `SCROLLER`); a hidden
scroller (`display: none` on it or an ancestor) has no timelines, so its animations read their start values.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

PER_READER = 70
SCROLLER = 'position: relative; overflow: hidden;'     # the rules a shared scroller and its subjects need
SUBJECT = 'position: absolute; left: 0; top: 0; width: 1px; height: 1px;'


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


def start_values(readbacks: Iterable[Readback]) -> str:
    """The start values' declarations, for an ancestor of the readers (the inherited read-backs') or the element that
    runs the animations."""
    return ''.join(f'--{r.prop}:{r.start};' for r in readbacks if r.start is not None and r.prop is not None)


def declarations(group: Iterable[Readback], timing: str = 'linear', fill: str = 'both', starts: bool = True) -> str:
    """A reader's declarations: its animations (name, duration, iteration count, timing, fill mode, timeline, in that
    order, which the freezing tools match), then the start values (starts=False: declared elsewhere). Empty for an
    empty group."""
    group = list(group)
    if not group:
        return ''
    out = (f'animation-name:{",".join(r.animation for r in group)};animation-duration:auto;animation-iteration-count:1;'
           f'animation-timing-function:{timing};animation-fill-mode:{fill};'
           f'animation-timeline:{",".join(r.timeline for r in group)};')
    return out + (start_values(group) if starts else '')


def keyframes(name: str, prop: str, lo: str, hi: str) -> str:
    """The animation of a register whose timeline's progress 0 is the value lo and progress 1 the value hi."""
    return f'@keyframes {name}{{from{{--{prop}:{lo}}}to{{--{prop}:{hi}}}}}'


def offset(value: str, lo: float, hi: float, size: int, num=repr) -> str:
    """The subject's offset (block or inline) in a `size` px scroller for `value` (CSS text, a number) in [lo, hi]: size
    px for lo (progress 0: the subject just past the scroller's end), -1 px for hi (progress 1: its 1 px box just past
    the start). Linear and unclamped; `num` prints the constants."""
    k = (size + 1) / (hi - lo)
    return f'calc(({num(size + lo * k)} - {value} * {num(k)}) * 1px)'


def direct_offset(value: str, off: int) -> str:
    """The subject's offset for `value` (CSS text, an integer in [-off, size - off)): value + off px, unscaled, so every
    integer is a whole pixel and reads back exactly (`direct_keyframes`)."""
    return f'calc(({value} + {off}) * 1px)'


def direct_keyframes(name: str, prop: str, off: int, size: int) -> str:
    """The animation of a register written by `direct_offset(…, off)` in a `size` px scroller: progress 0 (offset size
    px) is size - off, progress 1 (offset -1 px) is -1 - off."""
    return keyframes(name, prop, str(size - off), str(-1 - off))


def pack(registers: Sequence[tuple[str, str]]) -> list[str]:
    """Each subject's declarations for registers given as (timeline, offset) pairs, two to a subject in order: the first
    of a pair on the block axis (`top`), the second on the inline axis (`left`); an odd one out has the block axis
    alone."""
    out = []
    for k in range(0, len(registers), 2):
        (a, top), *rest = registers[k:k + 2]
        if rest:
            (b, left), = rest
            out.append(f'view-timeline: {a} block, {b} inline; top: {top}; left: {left};')
        else:
            out.append(f'view-timeline: {a} block; top: {top};')
    return out


def scroller(size: int) -> str:
    """A shared scroller's size: square, `size` px each way (at least the largest register's range; offsets past 2^25 px
    overflow Blink's LayoutUnit)."""
    if not 0 < size <= 1 << 25:
        raise ValueError(f'scroller size {size}: LayoutUnit holds at most 2^25 px')
    return f'width: {size}px; height: {size}px;'
