"""fontcheck.py: the scan font (mkfont2.py) against HarfBuzz alone, no browser (~1 s): every column of random rows of every
printable character, of lengths 0 .. 70, at every SCAN, decoded from the sentinel's width. Then every advance against what macOS
reads: signed 16-bit (mkfont2.py), which no browser here does."""
import os, random, subprocess, sys, tempfile, uharfbuzz as hb
from fontTools.ttLib import TTFont
HERE = os.path.dirname(os.path.abspath(__file__)); P = 64; random.seed(1)
with tempfile.TemporaryDirectory() as d:
    subprocess.run([sys.executable, os.path.join(HERE, 'mkfont2.py'), str(P), d + '/v.woff2', d + '/s.woff2'], check=True, capture_output=True)
    f = hb.Font(hb.Face(hb.Blob.from_file_path(d + '/s.ttf')))
    wide = {g: a for n in 'vs' for g, (a, _) in TTFont(f'{d}/{n}.ttf')['hmtx'].metrics.items() if a >= 1 << 15}
rows = [''.join(chr(random.randrange(32, 127)) for _ in range(n)) for n in range(71)] + [chr(c) * P for c in (32, 34, 39, 92, 96, 126)] + ['a\u00e9"\u201c\\b', '\u2192\u00f1x\u0301 \u2713\u200b;']
bad = []; n = 0
for l in rows:
    l, typed = ''.join(c for c in l if c not in '\u200b\u2060'), l     # (what HarfBuzz ignores reads as nothing)
    for g in range(-(-P // 3)):
        f.set_variations({'SCAN': g + 1}); b = hb.Buffer(); b.add_str('\u2058' + typed); b.guess_segment_properties(); hb.shape(f, b)
        A = sum(p.x_advance for i, p in zip(b.glyph_infos, b.glyph_positions) if i.cluster == 0)
        if sum(p.x_advance for p in b.glyph_positions) != A: bad.append((l[:20], 'the text has a width'))
        for i in range(3):
            j = 3 * g + i
            want = 0 if j >= min(P, len(l)) else ord(l[j]) - 31 if l[j] < '\x7f' else 96     # (past column P: never read)
            got = A // 97 ** i % 97; n += 1
            if got != want: bad.append((l[:20], j, got, want))
print(f'PASS scan font: {n} codes' if not bad else f'FAIL scan font: {len(bad)} of {n} codes wrong, first {bad[:5]}'); print(f'FAIL advances: over 32767 units, negative on macOS: {wide}' if wide else 'PASS advances: all fit signed 16 bits'); sys.exit(bool(bad or wide))
