"""flicker.py out/flicker/<dir> ...: flags frames unlike both neighbours (flicker.js's frames): per pixel (grey, 160
wide, the HUD's bottom 15% and the top strip left out), min(|f - prev|, |f - next|) - |prev - next|, and a frame whose
share of pixels over 40 exceeds 0.5% is printed (also two-frame glitches: f, f+1 against f-1 and f+2). Needs Pillow
and numpy. Harness only."""
import sys, os, glob
import numpy as np
from PIL import Image


def load(fn):
    im = Image.open(fn).convert('L')
    w, h = im.size
    im = im.resize((160, round(h * 160 / w)))
    a = np.asarray(im, dtype=np.float32)
    return a[int(a.shape[0] * 0.06):int(a.shape[0] * 0.85)]


for d in sys.argv[1:]:
    fs = sorted(glob.glob(os.path.join(d, '*.jpg')))
    g = [load(f) for f in fs]
    hits = []
    for i in range(1, len(g) - 1):
        a, b, c = np.abs(g[i] - g[i - 1]), np.abs(g[i] - g[i + 1]), np.abs(g[i - 1] - g[i + 1])
        s = float(((np.minimum(a, b) - c) > 40).mean())
        if s > 0.005:
            hits.append((os.path.basename(fs[i]), 'one', round(s * 100, 1)))
        if i + 2 < len(g):
            c2 = np.abs(g[i - 1] - g[i + 2])
            m = np.minimum.reduce([np.abs(g[i] - g[i - 1]), np.abs(g[i] - g[i + 2]), np.abs(g[i + 1] - g[i - 1]), np.abs(g[i + 1] - g[i + 2])])
            s2 = float(((m - c2) > 40).mean())
            if s2 > 0.005:
                hits.append((os.path.basename(fs[i]), 'two', round(s2 * 100, 1)))
    print(f'{d}: {len(g)} frames, {len(hits)} flagged', *(f'\n  {h[0]} {h[1]} {h[2]}%' for h in hits))
