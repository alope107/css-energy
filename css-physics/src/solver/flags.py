"""The elements above the solver's levels: #LS has the state read back from the registers and decides which bodies
are awake; #LT, inside it, banks the time and says whether this pass steps, and which bodies it simulates.

    (#LR1 > … >) #LS > #LT > #LM > #LW > (css-physics: #LK > #LG >) #L0 > #L1 …

The readers above #LS (cssgraph.readback) run the registers' read-back animations (css-fps: all but #LS's own share) and
hold no program declarations; #LS is the program's first stage, and none of its declarations is gated, so its parent
doesn't matter to the lowering.

#LM and #LW are wrappers (Firefox's re-match clock, the arena's size), stages with no declarations: a gate reads the
parent element, so the lowering has to know #L0's parent is #LW, not #LT, to keep a flag from #LT inherited down to it.
css-physics has two more: #LK, which it hides in the passes that step nothing, and #LG, plain, for the bodies' flags
(step_flags' at). The registers' animations and the generators' other #LS and #LT declarations stay hand-written beside
these rules.
"""
from __future__ import annotations

from contextlib import nullcontext

from cssgraph import FLAG, NUMBER, Expr, Vec3, min_, norm, sign, sum_

from .bridge import Bridge
from .clock import time_budget
from .settings import FAST

ABOVE = (('LS', '#LS'), ('LT', '#LT'), ('LM', '#LM'), ('LW', '#LW'))


def stages(br: Bridge) -> None:
    """The elements above #L0, as the program's first stages (before any level)."""
    for name, selector in ABOVE:
        with br.program.stage(name, selector):
            pass


def let(br: Bridge, name: str, value, kind: str = NUMBER) -> Expr:
    """Declare a value hand-written CSS reads as well: inherited where the generator registered it so (exported),
    else only kept (a value read on its own element, like the clock's)."""
    leaf = br.program.let(name, value, kind=kind, keep=True)
    if br.g.props.get(name, ('', True))[1]:
        br.program.export(leaf)
    return leaf


def resting(br: Bridge, i: int, sleep_k: int, off=None) -> None:
    """nr (not ready to sleep) and mf (moving), from body i's stillness count."""
    still = br.prop(f'SC{i}')
    nr, mf = sleep_k - 0.5 - still > 0, 1.5 - still > 0
    if off and i in off:
        nr, mf = ((1 - off[i]) * e for e in (nr, mf))
    let(br, f'nr{i}', nr, FLAG)
    let(br, f'mf{i}', mf, FLAG)


def read_back(br: Bridge, n: int, fields, sleep_k: int, wakes, off=None, rest=True) -> dict:
    """#LS: each body's flags (the registers' keyframes animate its state on #LS, over the start state the generator
    declares under them; its orientation is rebuilt from them where it's read, solver/orient.py): aw
    (awake: not still for sleep_k passes, or woken by one of wakes(i)), nr (not ready to sleep), mf (moving: the
    stillness count just restarted); and any (some body awake). SC<i> comes back from its register a hair off, so it is
    compared with a margin of 0.5. off: {i: a 0/1 expression}, 1 for a body taken out of the scene (css-fps's playtest
    page): it is never awake, moving or restless, so it never steps and never wakes a neighbour (wherever it's parked).
    rest=False: nr and mf are step_flags' to declare (its at)."""
    with br.program.stage('LS'):
        awake = []
        for i in range(n):
            aw = min_(1, (sleep_k + 0.5 - br.prop(f'SC{i}') > 0) + sum_(wakes(i)))
            awake.append(let(br, f'aw{i}', (1 - off[i]) * aw if off and i in off else aw, FLAG))
            if rest:
                resting(br, i, sleep_k, off)
        let(br, 'any', sign(sum_(awake)), FLAG)
    return {'awake': awake}


def step_flags(br: Bridge, n: int, step: float, due: float = 0.5, at: str | None = None, rest=None) -> Expr:
    """#LT: the time budget (live: this pass runs a step), then per body ac (simulate), as (asleep, check for waking),
    rd (ready to sleep), and what the digests need: mix (something awake and something asleep), anyrd (some body
    ready), and per body fa (fast, while mix is 1). Returns live.

    at: another stage for the bodies' flags. #LT runs the clock's animation, and Chrome applies every declaration of an
    element with a running animation twice; and they are all 0 unless the pass steps with something awake (st, on #LT; the
    generator hands it down to `at`): there they are declared under that gate, once, and not at all in the other passes.
    rest: (sleep_k, off), to declare read_back's nr and mf there too."""
    p = br.program
    awake = [br.prop(f'aw{i}') for i in range(n)]
    anyone = br.prop('any')
    with p.stage('LT'):
        live = time_budget(p, step, read=br.prop, let=lambda name, value, kind=NUMBER: let(br, name, value, kind), due=due)
        gate = p.when(p.let('st', live * anyone, kind=FLAG, keep=True, inherits=False)) if at else nullcontext()
    # (under the gate live and any are 1)
    now, someone = (1, 1) if at else (live, anyone)
    with p.stage(at or 'LT'), gate:
        ready = []
        for i in range(n if rest else 0):
            resting(br, i, *rest)
        for i, aw in enumerate(awake):
            ac = let(br, f'ac{i}', aw * now, FLAG)
            let(br, f'as{i}', (1 - aw) * now * someone, FLAG)
            ready.append(let(br, f'rd{i}', ac * (1 - br.prop(f'nr{i}')), FLAG))
        mix = let(br, 'mix', now * someone * sign(sum_(1 - aw for aw in awake)), FLAG)
        let(br, 'anyrd', sign(sum_(ready)), FLAG)
        for i in range(n):
            speed = norm(Vec3(*(br.prop(f'V{a}{i}') for a in 'XYZ')))
            let(br, f'fa{i}', mix * br.prop(f'mf{i}') * (speed - FAST > 0), FLAG)
    return live
