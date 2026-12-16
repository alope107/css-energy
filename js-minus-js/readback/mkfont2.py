# AsciiProbe font. At rest: monospace ASCII, 10px advance at 16px (upem 1024, adv 640).
# Axes SCAN = j+1 and SPLT = H activate (via GSUB FeatureVariations) a lookup set that:
#   CAP_j   : marks the glyph at column j (exactly j ASCII glyphs before it) as a left carrier (c, v=c)
#   CAPR_j+H: marks the glyph at column j+H as a right carrier (c, v=c) (SPLT 0: none)
#   RPROP   : carries a right carrier's v rightward through every following glyph, into a trailing sentinel U+2058 -> sent.v
#   LPROP   : carries a left carrier's v leftward (reverse chaining) into a leading sentinel
# so a row's leading sentinel reads column j and its trailing one column j+H, 0 where the row has no such column. (Each
# carrier kind carries one way only: a left carrier carried right would reach the trailing sentinel in a row too short
# for column j+H.) sent.v has a static advance of (v-31) px. A GPOS pair kern cancels a leading sentinel's width on the
# next glyph, so visible text never moves.
import sys
from fontTools.ttLib import TTFont, newTable
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.transformPen import TransformPen
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString

P = int(sys.argv[1]); out = sys.argv[2]
UPEM, ADV, PX = 1024, 640, 64           # 64 units = 1px at 16px
src = TTFont('/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf')
sgs = src.getGlyphSet(); scmap = src.getBestCmap()
codes = list(range(32, 127))
base = {c: f'c{c}' for c in codes}
car = {(c, v): f'c{c}.v{v}' for c in codes for v in codes}
carr = {(c, v): f'c{c}.r{v}' for c in codes for v in codes}
SPLIT = 32                                # SPLT's range: H = 0 .. 32
sent = {v: f'sent.v{v}' for v in codes}
order = ['.notdef', 'sent'] + list(base.values()) + list(sent.values()) + list(car.values()) + list(carr.values())
glyphs, adv = {}, {}
glyphs['.notdef'] = TTGlyphPen(None).glyph(); adv['.notdef'] = ADV
glyphs['sent'] = TTGlyphPen(None).glyph(); adv['sent'] = 0
for c in codes:
    g = sgs[scmap[c]]; dx = (ADV - g.width * 0.5) / 2
    pen = TTGlyphPen(sgs); g.draw(TransformPen(pen, (0.5, 0, 0, 0.5, dx, 0)))
    glyphs[base[c]] = pen.glyph(); adv[base[c]] = ADV
for v in codes:
    glyphs[sent[v]] = TTGlyphPen(None).glyph(); adv[sent[v]] = (v - 31) * PX
for (c, v), n in list(car.items()) + list(carr.items()):
    if c == 32: glyphs[n] = TTGlyphPen(None).glyph()
    else:
        pen = TTGlyphPen(glyphs); pen.addComponent(base[c], (1, 0, 0, 1, 0, 0)); glyphs[n] = pen.glyph()
    adv[n] = ADV
fb = FontBuilder(UPEM, isTTF=True)
fb.setupGlyphOrder(order)
cm = {c: base[c] for c in codes}; cm[0xA0] = base[32]; cm[0x2058] = 'sent'
fb.setupCharacterMap(cm)
fb.setupGlyf(glyphs)
gl = fb.font['glyf']
for n in order: gl[n].recalcBounds(gl)
fb.setupHorizontalMetrics({n: (adv[n], getattr(gl[n], 'xMin', 0)) for n in order})
fb.setupHorizontalHeader(ascent=760, descent=-240)
fb.setupNameTable({'familyName': 'AsciiProbe', 'styleName': 'Regular'})
fb.setupOS2(sTypoAscender=760, sTypoDescender=-240, sTypoLineGap=0, usWinAscent=760, usWinDescent=240, xAvgCharWidth=ADV)
fb.setupPost(isFixedPitch=0)
fb.setupFvar(axes=[('SCAN', 0, 0, P, 'Scan'), ('SPLT', 0, 0, SPLIT, 'Split')], instances=[])
f = fb.font
gv = newTable('gvar'); gv.version = 1; gv.reserved = 0; gv.variations = {n: [] for n in order}; f['gvar'] = gv

B = '[' + ' '.join(base.values()) + ']'
fea = [f'@BASE = {B};', f'@BS = [{" ".join(base.values())} sent];']
for v in codes:
    fea.append(f'@CV{v} = [{" ".join(car[(c, v)] for c in codes)}];')
for v in codes:
    fea.append(f'@CR{v} = [{" ".join(carr[(c, v)] for c in codes)}];')
fea.append(f'@TXT = [{" ".join(base.values())} {" ".join(car.values())} {" ".join(carr.values())}];')
fea.append(f'@CAR = [{" ".join(car.values())}];')
fea.append('lookup SETCAP { ' + ' '.join(f'sub {base[c]} by {car[(c, c)]};' for c in codes) + ' } SETCAP;')
for j in range(P):
    fea.append(f'lookup CAP{j} {{ sub c32 by c32.v32; }} CAP{j};')   # placeholder, replaced below
fea.append('lookup SETCAPR { ' + ' '.join(f'sub {base[c]} by {carr[(c, c)]};' for c in codes) + ' } SETCAPR;')
for j in range(P):
    fea.append(f'lookup CAPR{j} {{ sub c32 by c32.r32; }} CAPR{j};')   # placeholder, replaced below
for v in codes:   # base -> right carrier(., v); sentinel -> sent.v
    fea.append(f'lookup TOR{v} {{ ' + ' '.join(f'sub {base[c]} by {carr[(c, v)]};' for c in codes) + f' sub sent by {sent[v]}; }} TOR{v};')
fea.append('lookup RPROP {')
for v in codes: fea.append(f"  sub @CR{v} @BS' lookup TOR{v};")
fea.append('} RPROP;')
fea.append('lookup LPROP {')
for v in codes:
    fea.append(f"  rsub @BS' @CV{v} by [{' '.join(car[(c, v)] for c in codes)} {sent[v]}];")
fea.append('} LPROP;')
fea.append('feature rclt { } rclt;')
for j in range(P):
    for h in range(SPLIT + 1):
        fea.append(f'conditionset scan{j}_{h} {{ SCAN {j + 0.5} {j + 1.5}; SPLT {h - 0.5} {h + 0.5}; }} scan{j}_{h};')
        right = f' lookup CAPR{j + h};' if h and j + h < P else ''
        fea.append(f'variation rclt scan{j}_{h} {{ lookup CAP{j};{right} lookup RPROP; lookup LPROP; }} rclt;')
# Leading sentinel: cancel its width on the next glyph (shift ink back, shorten advance).
fea.append('feature kern {')
for v in codes:
    w = (v - 31) * PX
    fea.append(f'  pos {sent[v]} <0 0 0 0> @CAR <{-w} 0 {-w} 0>;')
fea.append('} kern;')
open('probe.fea', 'w').write('\n'.join(fea))
addOpenTypeFeaturesFromString(f, '\n'.join(fea))
from fontTools.ttLib.tables import otTables as ot
LL = f['GSUB'].table.LookupList.Lookup
assert LL[0].SubTable[0].mapping['c72'] == 'c72.v72'
def cov(names):
    c = ot.Coverage(); c.glyphs = sorted(names, key=f.getGlyphID); return c
TXT = cov(list(base.values()) + list(car.values()) + list(carr.values())); BASE = cov(list(base.values()))
def rule(nback, lookups):
    st = ot.ChainContextSubst(); st.Format = 3
    st.BacktrackGlyphCount = nback; st.BacktrackCoverage = [TXT] * nback
    st.InputGlyphCount = 1; st.InputCoverage = [BASE]
    st.LookAheadGlyphCount = 0; st.LookAheadCoverage = []
    recs = []
    for li in lookups:
        r = ot.SubstLookupRecord(); r.SequenceIndex = 0; r.LookupListIndex = li; recs.append(r)
    st.SubstCount = len(recs); st.SubstLookupRecord = recs
    return st
RCAP = P + 1                                   # SETCAPR's index (after SETCAP and the CAP_j)
assert LL[RCAP].SubTable[0].mapping['c72'] == 'c72.r72'
for j in range(P):
    for li, setter in ((j + 1, 0), (RCAP + 1 + j, RCAP)):     # CAP_j, CAPR_j
        L = LL[li]; L.LookupType = 6; L.LookupFlag = 0
        L.SubTable = [rule(j + 1, []), rule(j, [setter])]     # column > j: stop; column == j: capture
        L.SubTableCount = 2
f.save(out.replace('.woff2', '.ttf')); f.flavor = 'woff2'; f.save(out)
print(out, len(order), 'glyphs', len(open(out, 'rb').read()), 'bytes')
