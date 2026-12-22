"""The two elements above the solver's levels: #LS reads the state back from the registers and decides which bodies
are awake; #LT, inside it, banks the time and says whether this pass steps, and which bodies it simulates.

    (#LR1 > … >) #LS > #LT > #LM > #LW > #L0 > #L1 …

The readers above #LS (cssgraph.readback) run most of the registers' read-back animations and hold no program
declarations; #LS is the program's first stage, and none of its declarations is gated, so its parent doesn't matter to
the lowering.

#LM and #LW are wrappers (Firefox's re-match clock, the arena's size), stages with no declarations: a gate reads the
parent element, so the lowering has to know #L0's parent is #LW, not #LT, to keep a flag from #LT inherited down to it.
The registers' animations and the generators' other #LS and #LT declarations stay hand-written beside these rules.
"""
from __future__ import annotations

from cssgraph import FLAG, NUMBER, Expr, min_, sign, sum_

from .bridge import Bridge
from .clock import time_budget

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


def read_back(br: Bridge, n: int, fields, sleep_k: int, wakes, off=None, moving=None) -> dict:
    """#LS: each body's flags (the registers' keyframes animate its state on #LS, over the start state the generator
    declares under them; its orientation is rebuilt from them where it's read, solver/orient.py): aw
    (awake: not still for sleep_k passes, or woken by one of wakes(i)), nr (not ready to sleep), mf (moving: the
    stillness count just restarted); and any (some body awake). SC<i> comes back from its register a hair off, so it is
    compared with a margin of 0.5. off: {i: a 0/1 expression}, 1 for a body taken out of the scene (css-fps's playtest
    page): it is never awake, moving or restless, so it never steps and never wakes a neighbour (wherever it's parked).
    moving(i): 0/1 terms that make body i count as moving (it wakes its neighbours) whatever its count says (css-fps at
    30 steps a second: the body the tractor has just taken)."""
    with br.program.stage('LS'):
        awake = []
        for i in range(n):
            still = br.prop(f'SC{i}')
            aw, nr, mf = min_(1, (sleep_k + 0.5 - still > 0) + sum_(wakes(i))), sleep_k - 0.5 - still > 0, 1.5 - still > 0
            if moving:
                mf = min_(1, mf + sum_(moving(i)))
            if off and i in off:
                aw, nr, mf = ((1 - off[i]) * e for e in (aw, nr, mf))
            awake.append(let(br, f'aw{i}', aw, FLAG))
            let(br, f'nr{i}', nr, FLAG)
            let(br, f'mf{i}', mf, FLAG)
        let(br, 'any', sign(sum_(awake)), FLAG)
    return {'awake': awake}


def step_flags(br: Bridge, n: int, step: float, due: float = 0.5, cap: float = 0.05, floor: float = 0) -> Expr:
    """#LT: the time budget (live: this pass runs a step), then per body ac (simulate), as (asleep, check for waking),
    rd (ready to sleep), and what the digests need: mix (something awake and something asleep), anyrd (some body
    ready). Returns live."""
    p = br.program
    with p.stage('LT'):
        live = time_budget(p, step, read=br.prop, let=lambda name, value, kind=NUMBER: let(br, name, value, kind), due=due, cap=cap,
                           floor=floor)
        awake = [br.prop(f'aw{i}') for i in range(n)]
        anyone = br.prop('any')
        ready = []
        for i, aw in enumerate(awake):
            ac = let(br, f'ac{i}', aw * live, FLAG)
            let(br, f'as{i}', (1 - aw) * live * anyone, FLAG)
            ready.append(let(br, f'rd{i}', ac * (1 - br.prop(f'nr{i}')), FLAG))
        let(br, 'mix', live * anyone * sign(sum_(1 - aw for aw in awake)), FLAG)
        let(br, 'anyrd', sign(sum_(ready)), FLAG)
    return live
