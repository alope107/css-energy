"""mkfont2.py P visible.woff2 scan.woff2: the editor's two fonts.

AsciiProbe, the one it shows: DejaVu Sans Mono's printable ASCII, 10px wide at 16px, and an invisible sentinel (U+2058).

AsciiScan, the one it is read with, in layout passes that never paint: nothing has an outline, every advance is 0 at rest, and
axis SCAN = g + 1 makes a row that starts with the sentinel show columns 6g .. 6g + 5 as two widths:
  A  the sentinel's            = v(6g) + 96 v(6g + 1) + 96^2 v(6g + 2)          units of 1/4 px
  B  all of the row's text's   = the same of columns 6g + 3 .. 6g + 5
v = the character - 31 (1 .. 95; 0 past the row's end). 96^3 units are under 10^6: a registered integer keeps 6 digits
crossing var() (ENGINE_NOTES 2).
  EXP      the sentinel -> 21 glyphs, one a bit of A's three characters, and an end marker
  A<g>     bit glyph b -> its width, if the character at its column (looked ahead) has bit b
  B<g>_<i> the character at column 6g + 3 + i, matched from the row's first glyph -> its width; the last column first. A
           lookup each: HarfBuzz drops a match's other replacements once one has grown it past 64 glyphs
A width is a run of glyphs, none over 8192 units (2048px): macOS (CoreText, which Chrome uses there for a variable font) reads
an advance as signed 16-bit, so 32768 units came out negative and every cell with one read as blank (2026-12-22, seen only on a
Mac); and HarfBuzz's positions are 16.16 fixed point (at zoom 3 still in range).
The other characters up to U+2BFF (accents, Greek, Cyrillic, typographic quotes, arrows, ...) are a glyph of width 0 that reads as a
space: one in a fallback font would end the shaping run and add its own width to B. (A letter of another script, a Greek one,
ends the run anyway: the rest of its row reads as spaces.)"""
import sys
from fontTools.ttLib import TTFont, newTable
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.transformPen import TransformPen
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.ttLib.tables import otTables as ot

P = int(sys.argv[1]); SENT = 0x2058
codes = range(32, 127); base = {c: f'c{c}' for c in codes}

def font(name, upem, glyphs, adv, cmap, ascent, descent, axes=()):
    fb = FontBuilder(upem, isTTF=True); order = list(glyphs)
    fb.setupGlyphOrder(order); fb.setupCharacterMap(cmap); fb.setupGlyf(glyphs)
    gl = fb.font['glyf']
    for n in order: gl[n].recalcBounds(gl)
    fb.setupHorizontalMetrics({n: (adv[n], getattr(gl[n], 'xMin', 0)) for n in order})
    fb.setupHorizontalHeader(ascent=ascent, descent=-descent); fb.setupNameTable({'familyName': name, 'styleName': 'Regular'})
    fb.setupOS2(sTypoAscender=ascent, sTypoDescender=-descent, sTypoLineGap=0, usWinAscent=ascent, usWinDescent=descent, xAvgCharWidth=upem * 5 // 8)
    fb.setupPost(isFixedPitch=0); fb.font.recalcTimestamp = False; fb.updateHead(created=3800000000, modified=3800000000)     # (the same bytes every build)
    if axes:
        fb.setupFvar(axes=axes, instances=[])
        gv = newTable('gvar'); gv.version = 1; gv.reserved = 0; gv.variations = {n: [] for n in order}; fb.font['gvar'] = gv
    return fb.font

def save(f, out):
    # GSUB through HarfBuzz's repacker, or fail: by default fontTools uses it when uharfbuzz imports and silently packs
    # the tables itself when not, which gives other bytes (CI, without uharfbuzz, rebuilt dist/ with another font)
    f.cfg['fontTools.ttLib.tables.otBase:USE_HARFBUZZ_REPACKER'] = True
    f.save(out.replace('.woff2', '.ttf')); f.flavor = 'woff2'; f.save(out)
    print(out, len(f.getGlyphOrder()), 'glyphs', len(open(out, 'rb').read()), 'bytes')

def visible(out):
    UPEM, ADV = 1024, 640
    src = TTFont('/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf'); sgs = src.getGlyphSet(); scmap = src.getBestCmap()
    glyphs, adv = {'.notdef': TTGlyphPen(None).glyph(), 'sent': TTGlyphPen(None).glyph()}, {'.notdef': ADV, 'sent': 0}
    for c in codes:
        g = sgs[scmap[c]]; pen = TTGlyphPen(sgs)
        g.draw(TransformPen(pen, (0.5, 0, 0, 0.5, (ADV - g.width * 0.5) / 2, 0)))
        glyphs[base[c]] = pen.glyph(); adv[base[c]] = ADV
    save(font('AsciiProbe', UPEM, glyphs, adv, {**{c: base[c] for c in codes}, 0xA0: base[32], SENT: 'sent'}, 760, 240), out)

def scan(out):
    UPEM, K, BIG = 64, 3, 8192            # a font unit is 1/4 px at 16px; K characters a width; the widest glyph
    bits = [(b, i) for i in range(K) for b in range(7)]
    S = [f's{i}_{b}' for b, i in bits]; NG = -(-P // (2 * K))
    pw = {n: f'w{n}' for n in sorted({min(BIG, 1 << k) for k in range(21)})}      # the widths' glyphs, by advance
    def width(n):
        r = ['w%d' % BIG] * (n // BIG); n %= BIG
        return r + [pw[1 << k] for k in range(15) if n >> k & 1]
    adv = {'.notdef': 0, 'sent': 0, 'send': 0, 'other': 0, **{g: 0 for g in base.values()}, **{g: 0 for g in S}, **{g: n for n, g in pw.items()}}
    pen = TTGlyphPen(None); pen.moveTo((0, 0)); pen.lineTo((0, 1)); pen.lineTo((1, 0)); pen.closePath()     # (OTS refuses an empty glyf table)
    glyphs = {g: TTGlyphPen(None).glyph() for g in adv}; glyphs['.notdef'] = pen.glyph()
    cmap = {c: 'other' for c in range(0xA1, 0x2C00) if not (0x200B <= c < 0x2010 or 0x2028 <= c < 0x202F or 0x2060 <= c < 0x2070)}
    f = font('AsciiScan', UPEM, glyphs, adv, {**cmap, **{c: base[c] for c in codes}, 0xA0: base[32], SENT: 'sent'}, 48, 15, [('SCAN', 0, 0, NG, 'Scan')])
    fea = [f'lookup EXP {{ sub sent by {" ".join(S)} send; }} EXP;']
    for s, (b, i) in zip(S, bits): fea.append(f'lookup W{s} {{ sub {s} by {" ".join(width((1 << b) * 96 ** i))}; }} W{s};')
    for i in range(K): fea.append(f'lookup C{i} {{ ' + ' '.join(f'sub {base[c]} by {" ".join(width((c - 31) * 96 ** i))};' for c in codes) + f' }} C{i};')
    WS, C, G0 = 1, 1 + len(S), 1 + len(S) + K          # these lookups' indices, and the first group's
    names = ['A'] + [f'B{i}_' for i in reversed(range(K))]      # a group's lookups, in the order they apply
    for g in range(NG): fea += [f'lookup {n}{g} {{ sub c32 by c33; }} {n}{g};' for n in names]     # (placeholders, replaced below)
    fea.append('feature rclt { } rclt;')
    for g in range(NG):
        fea += [f'conditionset g{g} {{ SCAN {g + .5} {g + 1.5}; }} g{g};', f'variation rclt g{g} {{ lookup EXP; ' + ' '.join(f'lookup {n}{g};' for n in names) + ' } rclt;']
    addOpenTypeFeaturesFromString(f, '\n'.join(fea)); LL = f['GSUB'].table.LookupList.Lookup; memo = {}
    assert len(LL) == G0 + NG * len(names) and LL[C].SubTable[0].mapping['c34'] == ('w1', 'w2')
    def cov(*names):
        k = tuple(sorted(names, key=f.getGlyphID))
        if k not in memo: memo[k] = ot.Coverage(); memo[k].glyphs = list(k)
        return memo[k]
    TXT = cov('other', *base.values())
    def rule(back, inp, ahead, at, lookup):
        st = ot.ChainContextSubst(); st.Format = 3
        st.BacktrackCoverage, st.InputCoverage, st.LookAheadCoverage = back, inp, ahead
        st.BacktrackGlyphCount, st.InputGlyphCount, st.LookAheadGlyphCount = len(back), len(inp), len(ahead)
        r = ot.SubstLookupRecord(); r.SequenceIndex = at; r.LookupListIndex = lookup
        st.SubstLookupRecord = [r]; st.SubstCount = 1; return st
    for g in range(NG):
        c0 = 2 * K * g; Ls = LL[G0 + g * len(names):][:len(names)]
        Ls[0].SubTable = [rule([], [cov(s)], [cov(x) for x in S[n + 1:] + ['send']] + [TXT] * (c0 + i) + [cov(*(base[c] for c in codes if (c - 31) >> b & 1))], 0, WS + n)
                          for n, (s, (b, i)) in enumerate(zip(S, bits))]
        for L, i in zip(Ls[1:], reversed(range(K))):      # (a column past P never matches: HarfBuzz's longest match is 64 glyphs)
            c = c0 + K + i; L.SubTable = [rule([cov('send')], [TXT] * (c + 1), [], c, C + i) if c < P else rule([], [cov('.notdef')], [], 0, C)]
        for L in Ls: L.LookupType = 6; L.LookupFlag = 0; L.SubTableCount = len(L.SubTable)
    save(f, out)

visible(sys.argv[2]); scan(sys.argv[3])
