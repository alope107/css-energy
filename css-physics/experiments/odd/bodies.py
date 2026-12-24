#!/usr/bin/env python3
"""Odd-shaped bodies for css-physics: needles, sheets, crumbs. Writes the BODIES_JSON file for them.

  python3 experiments/odd/bodies.py out/odd.json
  BODIES_JSON=out/odd.json COUNTS=16 PLAIN=1 SCENE_LIST=lineup,rain,balance,drop2,drop3,drop8 SCENE=lineup python3 src/build3d.py out/odd.html
(css-fps's are its level levels/odd.css)
"""
import json, os, random, sys

# name: half extents (x, y, z), colour; the boxes first, then the balls
BOXES = [('needle', (110, 3, 3), '#ed6a5a'), ('plank', (80, 4, 14), '#e9c46a'), ('sheet', (48, 1, 36), '#8ecae6'),
         ('tabletop', (65, 2.5, 45), '#d6d3cc'), ('pole', (5, 60, 5), '#9b8cff'), ('toothpick', (36, 1.5, 1.5), '#f4a261'),
         ('domino1', (3, 24, 12), '#2a9d8f'), ('domino2', (3, 24, 12), '#43aa8b'), ('domino3', (3, 24, 12), '#90be6d'),
         ('tile', (14, 1, 14), '#ffafcc'), ('crumb1', (4, 4, 4), '#f94144'), ('crumb2', (3, 3, 3), '#f9c74f'),
         ('chip', (7, 2.5, 4), '#4cc9f0'), ('block', (40, 40, 40), '#f2b134')]
BALLS = [('marble', 5, '#ff8fb1'), ('ball', 26, '#5aa9e6')]
NAMES = [b[0] for b in BOXES + BALLS]
HALF = {n: h[1] if isinstance(h, tuple) else h for n, h, _ in BOXES + BALLS}


def place(**at):
    """a scene from name=(x, height of its underside, z[, rot])"""
    assert set(at) == set(NAMES), set(NAMES) ^ set(at)
    out = []
    for n in NAMES:
        x, y, z, *rot = at[n]
        out.append({'p': [x, -y - HALF[n], z], 'rot': rot[0] if rot else [0, 0, 0]})
    return out


rng = random.Random(5)
COLS = [(x, z) for z in (-110, -35, 40, 115) for x in (-170, -57, 57, 170)]
rng.shuffle(COLS)
SCENES = {
    # each on the floor by itself, the tall ones on end
    'lineup': place(needle=(-130, 0, 140), plank=(150, 0, 140), sheet=(-215, 0, -110), tabletop=(-60, 0, -110),
                    pole=(60, 0, -110), toothpick=(-215, 0, 60), domino1=(-80, 0, 30), domino2=(-50, 0, 30),
                    domino3=(-20, 0, 30), tile=(40, 0, 60), crumb1=(80, 0, 60), crumb2=(105, 0, 60),
                    chip=(135, 0, 60), block=(200, 0, -100), marble=(170, 0, 60), ball=(230, 0, 40)),
    'rain': [{'p': [x, -130 - 12 * (k % 8), z], 'rot': [rng.uniform(-0.5, 0.5), rng.uniform(0, 3), rng.uniform(-0.5, 0.5)],
              'w': [rng.uniform(-3, 3) for _ in range(3)]} for k, (x, z) in enumerate(COLS)],
    # big on small, wide on thin
    'balance': place(domino1=(-190, 0, -60), domino2=(-110, 0, -60), tabletop=(-150, 48, -60), ball=(-150, 53, -60),
                     block=(60, 0, -60), needle=(60, 80, -60), sheet=(60, 86, -60), crumb1=(60, 88, -60),
                     tile=(-60, 0, 80), chip=(-60, 2, 80), plank=(-60, 7, 80), domino3=(-60, 15, 80), crumb2=(-60, 63, 80),
                     pole=(180, 0, 60), toothpick=(180, 120, 60), marble=(230, 0, 120)),
}
# the random drops that went worst in stress.js (`stress.js out/odd.html dump 2-8`), if they were written
_D = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'drops.json')
if os.path.exists(_D):
    SCENES.update(json.load(open(_D)))
json.dump({'bodies': [{'k': 'box', 'h': h, 'col': c} for _, h, c in BOXES] + [{'k': 'sph', 'r': r, 'col': c} for _, r, c in BALLS],
           'scenes': SCENES}, open(sys.argv[1], 'w'), indent=1)
