"""A small model for running ported stages through cssgraph's Python backend: bodies, the floor, inputs."""
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
from rigid3d import Gen, register_body_flags, schedule  # noqa: E402
from solver import orient  # noqa: E402
from solver.bridge import Bridge  # noqa: E402
from cssgraph import ANY, evaluate  # noqa: E402
from cssgraph.evaluate import compute, through_var  # noqa: E402

FIELDS = ('x', 'y', 'z', 'oa', 'ob', 'oc', 'vx', 'vy', 'vz', 'wx', 'wy', 'wz')   # gen3d.py's
FLOOR = {'F': ((0, -1, 0), (0, 0, 0))}   # y points down: a body above the floor has y < 0
IDENTITY = [('1', '0', '0'), ('0', '1', '0'), ('0', '0', '1')]


def model(bodies):
    """bodies: {'box': half extents} or {'r': radius}; positions are the inputs --p<i>x… (velocities --v<i>x…,
    angular velocities --o<i>x…), boxes unrotated."""
    M = SimpleNamespace(g=Gen(), PLANES=FLOOR, WALLS={}, WX=0, WZ=0, MARGIN=3.0, BODIES=[], B={}, N=len(bodies),
                        # gen3d.py's constants
                        PATCHC=1.0, STEP=1 / 90, MU=0.5, E=0.35, BOUNCE_THR=220.0, SLOP=0.3, MAXCORR=1.0, SHOCK=0.1, ROLL=0.06, ROLLB=0, STANDS=True)
    M.__dict__.update(cur={i: {fl: f'var(--{fl.upper()}{i})' for fl in FIELDS} for i in range(len(bodies))}, L0=0, L1=1,
                      SLEEP_DX=0.12, SLEEP_DA=0.0128)
    for i in range(len(bodies)):    # (the current quaternion, as the generators add it)
        M.cur[i].update(zip(('qw', 'qx', 'qy', 'qz'), orient.register_quat(Bridge.of(M), i)))
    register_body_flags(M.g, len(bodies))   # (the gates' flags are <integer>s, as gen3d.py registers them)
    for name in ('mix', 'anyrd', 'GIr', 'pick'):
        M.g.reg(name, syntax='<integer>')
    M.g.reg('gy')
    for i, b in enumerate(bodies):
        box = 'box' in b
        mass = dict(im=0.01, ii=(0.0002, 0.0002, 0.0002))   # (the solve reads these; their values don't matter)
        M.BODIES.append(dict(k='box', h=b['box'], R=sum(h * h for h in b['box']) ** 0.5, **mass) if box
                        else dict(k='sph', r=b['r'], R=b['r'], **mass))
        M.B[i] = {key: tuple(f'var(--{key}{i}{c})' for c in 'xyz') for key in ('p', 'v', 'o')}
        if box:
            M.B[i]['col'] = IDENTITY
    M.sched = schedule(M)
    return M


def evaluate_model(M, inputs):
    """Every value the ported stages declared, per level: {'L0': {name: value}, …}; inputs not given are 0, and
    given ones nothing reads are left out."""
    p = Bridge.of(M).program
    p.export(*(prop.leaf for prop in p.props.values() if not prop.is_input))
    names = {prop.name for prop in p.props.values() if prop.is_input}
    given = {name: v for name, v in inputs.items() if name in names}   # (a flag nothing reads isn't an input)
    return evaluate(p.lower(), {**{name: 0 for name in names}, **given})


def value_of(expr, values, level):
    """An expression's value on a level's element (for values the stages hand on undeclared)."""
    def read(prop):
        v = values[f'L{level}'].get(prop.name)   # (a '*' property nothing declares isn't in the sheet: unset)
        return v if prop.kind == ANY or v is None else through_var(v)
    return compute(expr, read)


def at(i, x, y, z):
    return {f'p{i}x': x, f'p{i}y': y, f'p{i}z': z}


def simulated(*bodies):
    return {f'ac{i}': 1 for i in bodies}
