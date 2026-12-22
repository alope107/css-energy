"""{ Cascade } levels: the level CSS (levels/*.css; the format is levels/README.md) read into what gen.py and bake.py use.

load(path) -> Level with
  name               the file's name without .css
  WX, WZ, CEIL       the room: walls at x = +-WX, z = +-WZ, floor y = 0, ceiling y = -CEIL (y points down, as in CSS)
  PLATS              the blocks: dict(x, z, hx, hz, top, bot) (centre, half extents, heights of the top and bottom),
                     portal=True on a block whose sides take portals
  BODIES             dict(k='sph', r) or dict(k='box', h=(hx, hy, hz)), col, dens (relative; css-physics's form)
  START              the start state: bodies (rigid3d.S tuples, y down), portals ((surface 0-6, x, y, z), two; 0: not placed),
                     yo (the facing: yaw in radians, 0 = looking along -z)
parse(text) -> [(kind, {property: value})]: the level's lv-room, lv-block, lv-body and lv-portal rules in order (any
  other rule, such as the editor's #INI, is skipped)
drawn(PLATS, WX, WZ, CEIL) -> the platform faces drawn (and baked): (k, face), face t (top), u (bottom), l r b f
  (sides at -x, +x, -z, +z). Not drawn: a face that can't be seen because it lies on a room surface (a bottom on the
  floor, a top at the ceiling, a side against a wall) or against another block that covers it whole (a doorway's
  lintel's ends, a wall's end against the wall it meets).
"""
import math, os, re, sys
from types import SimpleNamespace

SURFACES = {'none': 0, 'floor': 1, 'ceiling': 2, 'wall-x': 3, 'wall+x': 4, 'wall-z': 5, 'wall+z': 6}
SIDES = {'l': (0, -1), 'r': (0, 1), 'b': (2, -1), 'f': (2, 1)}     # side: (axis, outward sign)
# each rule's properties: name -> how many numbers (0: a word, a colour or a string)
PROPS = {'room': {'name': 0, 'width': 1, 'depth': 1, 'height': 1, 'yaw': 1},
         'block': {'name': 0, 'min': 3, 'max': 3, 'portal': 1},
         'body': {'name': 0, 'kind': 0, 'radius': 1, 'size': 3, 'color': 0, 'density': 1, 'at': 3, 'rotate': 3,
                  'material': 0},
         'portal': {'name': 0, 'surface': 0, 'at': 3}}
_NUM = re.compile(r'-?(\d+\.?\d*|\.\d+)(e-?\d+)?')


def parse(text, err=lambda m: sys.exit(m)):
    """the level's rules in order: [(kind, {property: value})]; numbers are ints unless written with a point"""
    text = re.sub(r'/\*.*?\*/', '', text, flags=re.S)
    out = []
    for sel, decls in re.findall(r'([^{}]+)\{([^{}]*)\}', text):
        m = re.fullmatch(r'lv-(room|block|body|portal)([.#][\w-]+)*', sel.strip())
        if not m:
            continue                    # (not the level's: the editor's #INI, for the playtest page's level CSS box)
        kind, props = m.group(1), {}
        for d in re.findall(r'(?:[^;"]|"[^"]*")+', decls):
            if not d.strip():
                continue
            name, _, val = d.partition(':')
            name, val = name.strip(), val.strip()
            if not name.startswith('--') or name[2:] not in PROPS[kind]:
                err(f'lv-{kind}: unknown property {name!r} (levels/README.md)')
            n = PROPS[kind][name[2:]]
            if n:
                nums = val.split()
                if len(nums) != n or not all(_NUM.fullmatch(v) for v in nums):
                    err(f'lv-{kind}: {name} takes {n} number{"s" if n > 1 else ""}, not {val!r}')
                nums = [float(v) if re.search(r'[.e]', v) else int(v) for v in nums]
                val = nums[0] if n == 1 else nums
            elif val[:1] == '"':
                val = val.strip('"')
            props[name[2:]] = val
        out.append((kind, props))
    return out


def load(path):
    err = lambda m: sys.exit(f'{path}: {m}')
    rules = parse(open(path).read(), err)
    rooms = [p for k, p in rules if k == 'room']
    if len(rooms) != 1:
        err('one lv-room rule')
    room = rooms[0]
    for a in ('width', 'depth', 'height'):
        if a not in room:
            err(f'lv-room: --{a} is required')
    WX, WZ, CEIL = room['width'] / 2, room['depth'] / 2, room['height']
    WX, WZ, CEIL = (int(v) if float(v).is_integer() else v for v in (WX, WZ, CEIL))
    plats = []
    for j, b in enumerate(p for k, p in rules if k == 'block'):
        if 'min' not in b or 'max' not in b:
            err(f'block {j}: --min and --max are required')
        (x0, y0, z0), (x1, y1, z1) = b['min'], b['max']
        if not (x0 < x1 and y0 < y1 and z0 < z1):
            err(f'block {j}: min must be below max on every axis')
        if x0 < -WX or x1 > WX or z0 < -WZ or z1 > WZ or y0 < 0 or y1 > CEIL:
            err(f'block {j}: outside the room')
        h = lambda a, b_: (a + b_) / 2
        num = lambda v: int(v) if float(v).is_integer() else v
        plats.append(dict(x=num(h(x0, x1)), z=num(h(z0, z1)), hx=num((x1 - x0) / 2), hz=num((z1 - z0) / 2),
                          top=num(y1), bot=num(y0)))
        if b.get('portal'):             # (its sides take portals, as the room's walls do)
            plats[-1]['portal'] = True
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'css-physics', 'src'))
    from rigid3d import S
    bodies, starts = [], []
    for j, b in enumerate(p for k, p in rules if k == 'body'):
        for a in ('kind', 'color', 'at'):
            if a not in b:
                err(f'body {j}: --{a} is required')
        o = dict(col=b['color'])
        if b['kind'] == 'sphere' and 'radius' in b:
            o = dict(k='sph', r=b['radius'], **o)
        elif b['kind'] == 'box' and 'size' in b:
            o = dict(k='box', h=tuple(v / 2 if not float(v / 2).is_integer() else int(v / 2) for v in b['size']), **o)
        else:
            err(f'body {j}: --kind is sphere (with --radius) or box (with --size)')
        if 'density' in b:
            o['dens'] = b['density']
        if 'material' in b:             # (a ball's look: gen.py BALL_MATERIALS, or none)
            if b['kind'] != 'sphere' or b['material'] not in ('leather', 'felt', 'marble', 'oak', 'none'):
                err(f'body {j}: --material (a sphere\'s) is leather, felt, marble, oak or none')
            o['mat'] = b['material']
        bodies.append(o)
        x, y, z = b['at']
        starts.append(S(x, -y if y else 0, z, tuple(b.get('rotate', (0, 0, 0)))))
    if not bodies or bodies[0]['k'] != 'sph':
        err('body 0 is the player: a sphere')
    if len(bodies) < 2:     # (the tractor and the solver's neighbour flags have nothing to list for the player alone)
        err('at least one body besides the player')
    portals = []
    for p in (p for k, p in rules if k == 'portal'):
        if p.get('surface') not in SURFACES or 'at' not in p:
            err(f'lv-portal: --surface is one of {", ".join(SURFACES)}, and --at is required')
        x, y, z = p['at']
        portals.append((SURFACES[p['surface']], x, -y if y else 0, z))
    if not portals:                     # (no lv-portal rules: no portals until they're shot)
        portals = [(0, 0, 0, 0)] * 2
    if len(portals) != 2:
        err('two lv-portal rules (A, B), or none')
    name = os.path.splitext(os.path.basename(path))[0]
    return SimpleNamespace(name=name, WX=WX, WZ=WZ, CEIL=CEIL, PLATS=plats, BODIES=bodies,
                           START=dict(bodies=starts, portals=tuple(portals), yo=math.radians(room.get('yaw', 0))))


def _box(pt):
    return ((pt['x'] - pt['hx'], pt['x'] + pt['hx']), (-pt['top'], -pt['bot']), (pt['z'] - pt['hz'], pt['z'] + pt['hz']))


def drawn(PLATS, WX, WZ, CEIL, eps=0.5):
    """the platform faces that can be seen: [(k, face)] in the order gen.py draws them (t, u, l, r, b, f)"""
    boxes = [_box(pt) for pt in PLATS]

    def covered(k, ax, c, sg):
        """block k's face on the plane axis ax = c, facing sg: another block lies against it there and covers it"""
        rng = boxes[k]
        for j, b in enumerate(boxes):
            if j == k:
                continue
            # (b starts at the plane and goes outward from it)
            if abs((b[ax][0] if sg > 0 else b[ax][1]) - c) > eps:
                continue
            if all(b[a][0] <= rng[a][0] + eps and b[a][1] >= rng[a][1] - eps for a in range(3) if a != ax):
                return True
        return False
    out = []
    for k, pt in enumerate(PLATS):
        if pt['top'] < CEIL - eps and not covered(k, 1, -pt['top'], -1):
            out.append((k, 't'))
        if pt['bot'] > eps and not covered(k, 1, -pt['bot'], 1):
            out.append((k, 'u'))
        for sd, (ax, sg) in SIDES.items():
            c = (pt['x'] if ax == 0 else pt['z']) + sg * (pt['hx'] if ax == 0 else pt['hz'])
            if abs(c) < (WX if ax == 0 else WZ) - 1 and not covered(k, ax, c, sg):
                out.append((k, sd))
    return out
