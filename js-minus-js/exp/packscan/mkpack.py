"""mkpack.py P out.woff2 [U]: the scan font: no outlines, every advance 0 at rest. Axis SCAN = g + 1 reads columns 6g .. 6g + 5 at once:
  A = the sentinel's width = sum(code(6g + i) * 128^i), i = 0..2;  B = the row's text's width = the same for 6g + 3 + i.
code = char - 31 (1..95), 0 past the end; a unit is U px at 16px. The sentinel (U+2058) becomes 21 glyphs, one per bit, each with
one rule: 'the character at column c has bit b' -> an advance of 2^(b + 7i) units. The text's glyphs are replaced directly."""
import sys
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import newTable
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.ttLib.tables import otTables as ot
P = int(sys.argv[1]); out = sys.argv[2]; U = float(sys.argv[3]) if len(sys.argv) > 3 else .25
UPEM = 64; PX = 4; BIG = 8192 * PX        # 4 font units a px at 16px; no glyph wider than 8192px (HarfBuzz's 16.16 positions)
unit = round(U * PX); assert unit >= 1 and unit == U * PX
codes = range(32, 127); K = 3
base = {c: f'c{c}' for c in codes}; S = [f's{b}' for b in range(7 * K)] + ['send']; PW = [f'p{b}' for b in range(7 * K)]
def seq(n):                                # glyphs whose advances sum to n units
    r = []
    for b in range(7 * K):
        if n >> b & 1: a = (1 << b) * unit; r += [PW[b]] if a <= BIG else ['big'] * (a // BIG)
    return r
adv = {'.notdef': 0, 'sent': 0, 'big': BIG, **{g: 0 for g in base.values()}, **{g: 0 for g in S}, **{g: min(BIG, (1 << b) * unit) for b, g in enumerate(PW)}}
order = list(adv); fb = FontBuilder(UPEM, isTTF=True); fb.setupGlyphOrder(order)
fb.setupCharacterMap({**{c: base[c] for c in codes}, 0xA0: base[32], 0x2058: 'sent'})
pen = TTGlyphPen(None); pen.moveTo((0, 0)); pen.lineTo((0, 1)); pen.lineTo((1, 0)); pen.closePath()    # (OTS refuses an empty glyf table)
fb.setupGlyf({**{g: TTGlyphPen(None).glyph() for g in order}, '.notdef': pen.glyph()}); fb.setupHorizontalMetrics({g: (adv[g], 0) for g in order})
fb.setupHorizontalHeader(ascent=round(760 / 16), descent=-round(240 / 16)); fb.setupNameTable({'familyName': 'AsciiScan', 'styleName': 'Regular'})
fb.setupOS2(sTypoAscender=48, sTypoDescender=-15, sTypoLineGap=0, usWinAscent=48, usWinDescent=15, xAvgCharWidth=40); fb.setupPost(isFixedPitch=0)
NG = -(-P // (2 * K)); fb.setupFvar(axes=[('SCAN', 0, 0, NG, 'Scan')], instances=[]); f = fb.font
gv = newTable('gvar'); gv.version = 1; gv.reserved = 0; gv.variations = {n: [] for n in order}; f['gvar'] = gv
fea = ['lookup EXP { sub sent by ' + ' '.join(S) + '; } EXP;']
for b in range(7 * K): fea.append(f'lookup B{b} {{ sub {S[b]} by {" ".join(seq(1 << b))}; }} B{b};')
for i in range(K): fea.append(f'lookup W{i} {{ ' + ' '.join(f'sub {base[c]} by {" ".join(seq((c - 31) << 7 * i))};' for c in codes) + f' }} W{i};')
first = 1 + 7 * K + K
for g in range(NG): fea += [f'lookup {n}{g} {{ sub c32 by c33; }} {n}{g};' for n in ('A', 'T2x', 'T1x', 'T0x')]   # placeholders, replaced below
fea.append('feature rclt { } rclt;')
for g in range(NG):
    fea += [f'conditionset g{g} {{ SCAN {g + .5} {g + 1.5}; }} g{g};', f'variation rclt g{g} {{ lookup EXP; lookup A{g}; lookup T2x{g}; lookup T1x{g}; lookup T0x{g}; }} rclt;']
addOpenTypeFeaturesFromString(f, '\n'.join(fea)); LL = f['GSUB'].table.LookupList.Lookup
memo = {}
def cov(names):
    k = tuple(sorted(names, key=f.getGlyphID))
    if k not in memo: memo[k] = ot.Coverage(); memo[k].glyphs = list(k)
    return memo[k]
TXT = cov(base.values())
def rule(back, inp, ahead, recs):
    st = ot.ChainContextSubst(); st.Format = 3
    st.BacktrackCoverage, st.InputCoverage, st.LookAheadCoverage = back, inp, ahead
    st.BacktrackGlyphCount, st.InputGlyphCount, st.LookAheadGlyphCount = len(back), len(inp), len(ahead); st.SubstLookupRecord = []
    for pos, li in recs:
        r = ot.SubstLookupRecord(); r.SequenceIndex = pos; r.LookupListIndex = li; st.SubstLookupRecord.append(r)
    st.SubstCount = len(recs); return st
for g in range(NG):
    c0 = 2 * K * g; Ls = LL[first + 4 * g: first + 4 * g + 4]
    for L in Ls: L.LookupType = 6; L.LookupFlag = 0
    # the sentinel's bits come first in the list's order: they see the text's own glyphs
    Ls[0].SubTable = [rule([], [cov([S[b]])], [cov([S[x]]) for x in range(b + 1, 7 * K + 1)] + [TXT] * (c0 + b // 7)
                           + [cov([base[c] for c in codes if (c - 31) >> b % 7 & 1])], [(0, 1 + b)]) for b in range(7 * K)]
    # the text: a match from the row's first glyph (after the end marker), the last column first. A lookup each: HarfBuzz
    # drops a match's other records once a replacement has grown it past 64 glyphs
    for i in range(K):
        c = c0 + K + i; Ls[3 - i].SubTable = [rule([cov(['send'])], [TXT] * (c + 1), [], [(c, 1 + 7 * K + i)])] if c < P else [rule([], [cov(['.notdef'])], [], [])]
    for L in Ls: L.SubTableCount = len(L.SubTable)
f.cfg['fontTools.ttLib.tables.otBase:USE_HARFBUZZ_REPACKER'] = True
f.save(out.replace('.woff2', '.ttf')); f.flavor = 'woff2'; f.save(out); print(out, len(order), 'glyphs', len(open(out, 'rb').read()), 'bytes', NG, 'groups')
