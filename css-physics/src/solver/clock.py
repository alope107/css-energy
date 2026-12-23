"""The time budget (#LT): whether this pass advances the simulation by one step.

Style passes don't come at a steady rate, so time is banked: the wall time since the last pass, plus what's banked,
capped at 0.05 s so a stalled tab doesn't fast-forward. A pass that has half a step banked runs one step and spends
it; the rest carries over (at most 0.1 s), and reaches the next pass through the registers TP and DB.
"""
from __future__ import annotations

from cssgraph import FLAG, NUMBER, Program, clamp, min_, mod


def time_budget(p: Program, step: float, read=None, let=None, due: float = 0.5):
    """--live: this pass runs a step; --NTP, --NDB: the registers' next values (read by the register cells, so kept).
    due: a step runs once this much of one is banked. A frame time equal to due * step is a coin flip every frame
    (0.5 at 60 steps a second on a 120 Hz screen: steps came at random, the picture jittered).
    read(name): an input (default p.input); let(name, value, kind): a declaration (default p.let). Returns live."""
    read = read or p.input
    let = let or (lambda name, value, kind=NUMBER: p.let(name, value, kind=kind, keep=name.startswith('N')))
    # the solver writes its numbers to 9 decimals (rigid3d.f), the step too: so do these, so a pass spends the step
    # it simulates
    least, step = round(step * due, 9), round(step, 9)
    now, last, banked = read('now'), read('TP'), read('DB')
    # (--now wraps at 100 s. last comes back from its register up to 1.6e-6 s off: a hair above now, in the second pass of the
    # frame that wrote it, it must not wrap round to 100 s)
    elapsed = let('raw', mod(now - last + 100.00001, 100) - 0.00001)
    available = let('avail', min_(banked + elapsed, 0.05))
    live = let('live', available > least, FLAG)
    spent = let('consE', live * step)
    let('NTP', now)
    let('NDB', clamp(0, available - spent, 0.1))
    return live
