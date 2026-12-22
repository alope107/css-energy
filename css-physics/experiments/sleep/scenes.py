"""Writes scenes.json (BODIES_JSON for gen3d.py at COUNTS=8): the 8 hand-made bodies, stress scenes for the
orientation encodings' weak spots (solver/orient.py, HISTORY.md), and seeded random drops.

  yaw180    4 boxes stacked, each yawed ~180 deg: qw ~ 0, where the quaternion encoding rederives qw badly
  flip      4 boxes stacked upside down (~180 deg about x): qw ~ 0 again, another axis
  yaw90     4 boxes stacked, yawed ~90 deg: Euler's gimbal lock (y is up: pitch b = +-90 deg)
  r0 … r11  every body dropped from a random height with a random orientation and spin
"""
import json, math, random, sys

H = [(25, 25, 25), (25, 25, 25), (36, 18, 18), (62, 9, 32)]
R = [28, 22, 18, 24]
bodies = [dict(k='box', h=h, col=c) for h, c in zip(H, ('#f2b134', '#ed6a5a', '#9b8cff', '#d6d3cc'))]
bodies[3]['dens'] = 0.6
bodies += [dict(k='sph', r=r, col=c) for r, c in zip(R, ('#5aa9e6', '#ff8fb1', '#7bd389', '#ff9f43'))]
SPH = [{'p': [-200, -28, 100]}, {'p': [0, -22, -120]}, {'p': [220, -18, -120]}, {'p': [240, -24, 40]}]


def stack(rot):
    """the 4 boxes stacked at x = -60 with rotations rot(k); boxes are 50, 50, 36, 18 tall (box 2 lies on its long
    side), so the heights hold for any yaw; for flips the box's own y extent is the same"""
    ys, y = [], 0
    for k, h in enumerate(H):
        ys.append(-(y + h[1])); y += 2 * h[1] + 0.5
    return [{'p': [-60 + 3 * (k % 2), ys[k], 2 * (k // 2)], 'rot': list(rot(k))} for k in range(4)] + SPH


scenes = {
    'yaw180': stack(lambda k: (0, math.pi - 0.004 * (k + 1) * (-1) ** k, 0)),
    'flip': stack(lambda k: (math.pi - 0.003 * (k + 1) * (-1) ** k, 0.2 * k, 0)),
    'yaw90': stack(lambda k: (0, math.pi / 2 - 0.003 * (k + 1) * (-1) ** k, 0)),
}
for s in range(12):
    rng = random.Random(100 + s)
    cols = [(x, z) for x in (-220, -110, 0, 110, 220) for z in (-110, 0, 110)]
    rng.shuffle(cols)
    sc = []
    for i in range(8):
        x, z = cols[i]
        sc.append({'p': [x + rng.uniform(-5, 5), -80 - 200 * rng.random(), z + rng.uniform(-5, 5)],
                   'rot': [rng.uniform(-math.pi, math.pi) for _ in range(3)],
                   'v': [rng.uniform(-150, 150), 0, rng.uniform(-150, 150)],
                   'w': [rng.uniform(-6, 6) for _ in range(3)]})
    scenes[f'r{s}'] = sc
json.dump({'bodies': bodies, 'scenes': scenes}, open(sys.argv[1] if len(sys.argv) > 1 else 'scenes.json', 'w'), indent=1)
