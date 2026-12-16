#!/usr/bin/env python3
"""summarize.py results/bench-*.txt — per method and N: the extra style+layout per frame over `none` (median of the
per-round differences, µs) and that per reader. The first page of each file is `none`; the second, `none` again, is
the A-vs-A floor (its row shows the noise)."""
import json, re, sys, statistics as st
from collections import defaultdict

rows = defaultdict(dict)   # (R) -> {(method, N): (delta_us, per_read_us, ms)}
for f in sys.argv[1:]:
    js = [l for l in open(f) if l.startswith('{')]
    if not js: continue
    d = json.loads(js[-1])
    base = d['vals'][0]
    for k, name in enumerate(d['pages']):
        m, N, R = re.match(r'([\w.]+)-(\d+)-(\d+)\.html', name).groups(); N, R = int(N), int(R)
        if k == 1: m = 'none(AA)'
        if k == 0: continue
        diffs = [(v - b) * 1000 for v, b in zip(d['vals'][k], base)]
        rows[R][(m, N)] = (st.median(diffs), st.median(diffs) / R, st.median(d['vals'][k]), st.median(base))
for R in sorted(rows):
    Ns = sorted({n for (_, n) in rows[R]})
    ms = list(dict.fromkeys(m for (m, _) in rows[R]))
    print(f'\nR = {R} readers: extra µs per frame over none (per read in brackets); none = baseline ms/frame')
    print('method    ' + ''.join(f'{f"N={n}":>20}' for n in Ns))
    print('none ms   ' + ''.join(f'{rows[R][("none(AA)", n)][3]:>20.3f}' if ("none(AA)", n) in rows[R] else ' ' * 20 for n in Ns))
    for m in ms:
        cells = []
        for n in Ns:
            x = rows[R].get((m, n))
            cells.append(f'{x[0]:>9.0f} ({x[1]:>7.1f})' if x else ' ' * 20)
        print(f'{m:<10}' + ''.join(f'{c:>20}' for c in cells))
