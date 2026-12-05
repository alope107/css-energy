"""The time budget (#LT): whether this pass advances the simulation by one step.

Style passes don't come at a steady rate, so time is banked: the wall time since the last pass, plus what's banked,
capped at 0.05 s so a stalled tab doesn't fast-forward. A pass that has half a step banked runs one step and spends
it; the rest carries over (at most 0.1 s), and reaches the next pass through the registers TP and DB.
"""
from __future__ import annotations

from cssgraph import FLAG, Program, clamp, min_, mod
from cssgraph.css import value


def time_budget(p: Program, step: float) -> None:
    """--live: this pass runs a step; --NTP, --NDB: the registers' next values."""
    # the solver writes its numbers to 9 decimals (rigid3d.f), the step too: so do these, so a pass spends the step
    # it simulates
    half, step = round(step / 2, 9), round(step, 9)
    now, last, banked = p.input('now'), p.input('TP'), p.input('DB')
    elapsed = p.let('raw', mod(now - last + 100, 100))   # --now wraps at 100 s
    available = p.let('avail', min_(banked + elapsed, 0.05))
    live = p.let('live', available > half, kind=FLAG)
    spent = p.let('consE', live * step)
    p.let('NTP', now, keep=True)
    p.let('NDB', clamp(0, available - spent, 0.1))


def time_budget_css(step: float) -> str:
    """The declarations, as #LT's rule takes them."""
    p = Program()
    with p.stage('LT', '#LT'):
        time_budget(p, step)
    return ''.join(f'--{d.prop.name}:{value(d.expr, d.prop.syntax)};' for d in p.decls)
