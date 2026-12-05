"""A small model for running ported stages through cssgraph's Python backend: bodies, the floor, inputs."""
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
from rigid3d import Gen, register_body_flags, schedule  # noqa: E402
from solver.bridge import Bridge  # noqa: E402
from cssgraph import evaluate  # noqa: E402
from cssgraph.evaluate import compute, through_var  # noqa: E402

FLOOR = {'F': ((0, -1, 0), (0, 0, 0))}   # y points down: a body above the floor has y < 0
IDENTITY = [('1', '0', '0'), ('0', '1', '0'), ('0', '0', '1')]


def model(bodies, patch_plane='soft', patch_box='corners'):
    """bodies: {'box': half extents} or {'r': radius}; positions are the inputs --p<i>x…, boxes unrotated."""
    M = SimpleNamespace(g=Gen(), PLANES=FLOOR, WALLS={}, WX=0, WZ=0, MARGIN=3.0, BODIES=[], B={}, N=len(bodies),
                        PATCHW=patch_plane, PATCHB=patch_box, PATCHC=1.0)
    register_body_flags(M.g, len(bodies))   # (the gates' flags are <integer>s, as gen3d.py registers them)
    for name in ('mix', 'anyrd'):
        M.g.reg(name, syntax='<integer>')
    for i, b in enumerate(bodies):
        box = 'box' in b
        M.BODIES.append(dict(k='box', h=b['box'], R=sum(h * h for h in b['box']) ** 0.5) if box
                        else dict(k='sph', r=b['r'], R=b['r']))
        M.B[i] = dict(p=tuple(f'var(--p{i}{c})' for c in 'xyz'))
        if box:
            M.B[i]['col'] = IDENTITY
    M.sched = schedule(M)
    return M


def evaluate_model(M, inputs):
    """Every value the ported stages declared, per level: {'L0': {name: value}, …}; unset inputs are 0."""
    p = Bridge.of(M).program
    p.export(*(prop.leaf for prop in p.props.values() if not prop.is_input))
    defaults = {prop.name: 0 for prop in p.props.values() if prop.is_input}
    return evaluate(p.lower(), {**defaults, **inputs})


def value_of(expr, values, level):
    """An expression's value on a level's element (for values the stages hand on undeclared)."""
    return compute(expr, lambda prop: through_var(values[f'L{level}'][prop.name]))


def at(i, x, y, z):
    return {f'p{i}x': x, f'p{i}y': y, f'p{i}z': z}


def simulated(*bodies):
    return {f'ac{i}': 1 for i in bodies}
