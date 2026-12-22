"""hbcheck.py font.ttf: shape test rows with HarfBuzz alone and compare the codes read with the text."""
import sys, random, uharfbuzz as hb
f = hb.Font(hb.Face(hb.Blob.from_file_path(sys.argv[1]))); random.seed(1); bad = {}; n = 0
rows = open('tests/suite/fizzbuzz.js').read().split('\n') + [''.join(chr(random.randrange(32, 127)) for _ in range(random.randrange(1, 65))) for _ in range(30)]
for l in rows:
    for g in range(11):
        f.set_variations({'SCAN': g + 1}); b = hb.Buffer(); b.add_str('\u2058' + l); b.guess_segment_properties(); hb.shape(f, b)
        A = sum(p.x_advance for i, p in zip(b.glyph_infos, b.glyph_positions) if i.cluster == 0); B = sum(p.x_advance for p in b.glyph_positions) - A
        for i in range(6):
            j = 6 * g + i; want = ord(l[j]) - 31 if j < len(l) else 0; got = (B if i > 2 else A) >> 7 * (i % 3) & 127; n += 1
            if j < 64 and got != want: bad.setdefault((i, g), []).append((l[:20], j, got, want))
print('wrong', sum(map(len, bad.values())), 'of', n); [print(k, len(v), v[:2]) for k, v in sorted(bad.items())[:14]]
