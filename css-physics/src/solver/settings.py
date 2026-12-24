"""The physics settings of both generators: css-physics's gen3d.py and css-fps's gen.py import them from here, so the two
pages run the same physics. What one of them sets otherwise it says where it does (css-fps's SLEEP_DX).

A setting that is a distance, a turn or a count per step is written for 90 steps a second, the rate it was tuned at, and
scaled to the page's step (at_step), so it means the same speed or time at any RATE. The environment overrides the
knobs (docs/ARCHITECTURE.md §4). `python3 src/solver/settings.py` prints them as JSON (tools/lib/invariants.js).
"""
from __future__ import annotations

import json
import os


# (each read spelled out: make finds the variables a check depends on by `os.environ.get('…'`, shared/js/runid.js)
RATE = float(os.environ.get('RATE', 60))      # steps a second (90 until 2026-12-22; docs/HISTORY.md "RATE 60")
STEP = 1 / RATE


def at_step(value: float) -> float:
    """A value per step of 1/90 s, for the page's step."""
    return round(value * 90 * STEP, 9)


GRAV = 1600.0
MU = 0.5
E = 0.35
BOUNCE_THR = 220.0
LIN_DAMP = 0.05
ANG_DAMP = float(os.environ.get('ANG_DAMP', 0.35))
SLOP = 0.3
MAXCORR = at_step(float(os.environ.get('MAXCORR', 1.0)))     # overlap pushed out per step at most (90 px/s)
MARGIN = 3.0
# a body faster than FAST px/s wakes what it will be near LOOK steps from now (solver/broadphase.py)
LOOK = float(os.environ.get('LOOK', 1.25))
FAST = float(os.environ.get('FAST', 60))
LOOK = float(os.environ.get('LOOK', 1.25))     # steps ahead a pair is near by its speed, to wake a sleeper before the hit
SHOCK = 0.1
ROLL = float(os.environ.get('ROLL', 0.06))        # rolling resistance arm, as a fraction of the radius
ROLLB = float(os.environ.get('ROLLB', 0))
PATCHC = float(os.environ.get('PATCHC', 1.0))     # box/plane support patch weighting (solver/narrowphase.py)
STANDS = os.environ.get('STANDS', '1') == '1'   # contacts count on support still to come (solver/solve.py standing())
DENS = 0.00001
# A body's smallest moment of inertia is at least 1/THIN of its largest. A needle's own axis has 1/670 of its others', so a
# touch spun it past half a turn a step, and its spin, kept in the world's axes from step to step, came out about another of
# its axes with hundreds of times the energy (docs/HISTORY.md "Odd shapes"). No body thicker than 1/5 of its length notices.
THIN = float(os.environ.get('THIN', 25))

# sleeping: a body still for SLEEP_K steps (0.5 s) stops being simulated until something wakes it. A step is still when
# the body moved less than SLEEP_DX px and turned less than SLEEP_DA rad over it, or just undid the last step's motion
# (10.8 px/s and 1.15 rad/s; how they were picked: experiments/sleep/README.md)
SLEEP_K = round(int(os.environ.get('SLEEP_K', 45)) / (90 * STEP))
SLEEP_DX = at_step(float(os.environ.get('SLEEP_DX', 0.12)))
SLEEP_DA = at_step(float(os.environ.get('SLEEP_DA', 0.0128)))

# a step is due when this share of one is banked (solver/clock.py). Half, but at 60 half is a 120 Hz screen's frame, and
# which frames stepped was random: 3/4 (css-fps/experiments/pacing.js)
DUE = 0.5 if round(RATE) == 90 else 0.75

if __name__ == '__main__':
    print(json.dumps({k: v for k, v in globals().items() if k.isupper()}))
