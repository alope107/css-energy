"""mkfont2.py P visible.woff2 scan.woff2 [ff]: the editor's two fonts (ff: the scan font for Firefox).

AsciiProbe, the one it shows: DejaVu Sans Mono's printable ASCII, 10px wide at 16px, and an invisible sentinel (U+2058).

AsciiScan, the one it is read with, in layout passes that never paint: nothing has an outline, every advance is 0 at rest, and
axis SCAN = g + 1 makes a row that starts with the sentinel show columns 3g .. 3g + 2 as the sentinel's width:
  v(3g) + 97 v(3g + 1) + 97^2 v(3g + 2)          units: a font unit (9/32 px at the size the scan sets, ../compiler/ccpage5.py SCANPX; Firefox: 1/4)
v = the character - 31 (1 .. 95; 96, TOFU, one that isn't ASCII; 0 past the row's end). (Three more columns in the width of the row's text took half the passes,
but a character from a fallback font, CJK or an emoji, added its own width to it: every column read so was wrong.) 97^3 units are under 10^6: a registered integer keeps 6 digits
crossing var() (ENGINE_NOTES 2).
  EXP      the sentinel -> 21 glyphs, one a bit of the three characters, and an end marker
  A<g>     bit glyph b -> its width, if the character at its column (looked ahead) has bit b
A width is a run of glyphs, none over 8192 units (2304px): macOS (CoreText, which Chrome uses there for a variable font) reads
an advance as signed 16-bit, so 32768 units came out negative and every cell with one read as blank (2026-12-22, seen only on a
Mac); and HarfBuzz's positions are 16.16 fixed point (in range up to a zoom of 14).
The Latin letters and the symbols that aren't ASCII (accents, typographic quotes, arrows, ...) are a glyph of width 0 that reads as TOFU.
CJK, an emoji and a letter of another script (a Greek one) end the shaping run, whatever the font has for them: the rest of
the row reads as spaces. They come from another font, so at SCAN = the last group + 1, where nothing here has a width, a row
that is wider than 0 is one of those (ui_rb.py's message).

For Firefox (ff) the rows have no sentinel (ui_rb.py: they are text and <br>s): the first character of a shaping run takes its place, and
the row's whole width is FLAG + the value, read from where its <br> is. A row whose run ends early (CJK and then a Latin letter)
is two runs, two FLAGs wide: the cells turn that into tildes, a syntax error, not a wrong program. The base is 96 there, and a character that
isn't ASCII still reads as a space."""
import sys
from fontTools import unicodedata
from fontTools.ttLib import TTFont, newTable
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.transformPen import TransformPen
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.ttLib.tables import otTables as ot

P = int(sys.argv[1]); FF = sys.argv[4:] == ['ff']; SENT = 0x2058; FLAG = 1 << 20      # (units)
PB, TOFU = 96 if FF else 97, 127     # (ccpage5.py PB, TOFU)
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

def other_script(c): return 0x370 <= c < 0x1E00 or 0x1F00 <= c < 0x2000       # (letters that end a shaping run)

def blank(out):
    """Firefox: a font of one glyph, 0 wide, for every character: behind AsciiScan it keeps a fallback font's widths out of the rows"""
    from fontTools.ttLib.tables._c_m_a_p import CmapSubtable
    pen = TTGlyphPen(None); pen.moveTo((0, 0)); pen.lineTo((0, 1)); pen.lineTo((1, 0)); pen.closePath()
    f = font('AsciiBlank', 64, {'.notdef': pen.glyph(), 'blank': TTGlyphPen(None).glyph()}, {'.notdef': 0, 'blank': 0}, {0xA0: 'blank'}, 48, 15)
    t = CmapSubtable.newSubtable(13); t.platformID, t.platEncID, t.language, t.format, t.reserved = 3, 10, 0, 13, 0
    t.cmap = {c: 'blank' for c in range(0xA0, 0x110000) if not 0xD800 <= c < 0xE000}; f['cmap'].tables.append(t); save(f, out)

def scan(out):
    # A font unit is 9/32 px at SCANPX (Firefox: 1/4 at 16px); K characters a width; the widest glyph. 2048 divides 2^28: Skia measures glyphs over
    # 256 device px at 64px, where FreeType's 16.16 scale, 64 x 64 x 65536 / UPEM, must be whole, then multiplies
    UPEM, K, BIG = 64 if FF else 2048, 3, 8192
    bits = [(b, i) for i in range(K) for b in range(7)]
    S = [f's{i}_{b}' for b, i in bits]; NG = -(-P // K)
    pw = {n: f'w{n}' for n in sorted({min(BIG, 1 << k) for k in range(21)})}      # the widths' glyphs, by advance
    def width(n):
        r = ['w%d' % BIG] * (n // BIG); n %= BIG
        return r + [pw[1 << k] for k in range(15) if n >> k & 1]
    adv = {'.notdef': 0 if FF else 64, 'sent': 0, 'send': 0, 'other': 0, **{g: 0 for g in base.values()}, **{g: 0 for g in S}, **{g: n for n, g in pw.items()}}
    pen = TTGlyphPen(None); pen.moveTo((0, 0)); pen.lineTo((0, 1)); pen.lineTo((1, 0)); pen.closePath()     # (OTS refuses an empty glyf table)
    glyphs = {g: TTGlyphPen(None).glyph() for g in adv}; glyphs['.notdef'] = pen.glyph()
    if FF:     # (an emoji ends no run)
        cmap = {c: 'other' for c in range(0xA1, 0x2C00) if not (0x200B <= c < 0x2010 or 0x2028 <= c < 0x202F or 0x2060 <= c < 0x2070)}
        cmap = {c: g for c, g in cmap.items() if not other_script(c)} | {c: 'other' for c in [0x200D, 0xFE0F, *range(0x1F000, 0x1FB00)]}
    # (what HarfBuzz ignores, a zero-width space, stays out: a rule's context may match it or skip it, so with a glyph it read as
    # neither; without one it is skipped, and reads as nothing)
    IGNORED = {0xAD, 0x34F, *range(0x200B, 0x2010), *range(0x2028, 0x202F), *range(0x2060, 0x2070), 0xFEFF, 0xFFA0}
    # what doesn't end the sentinel's shaping run: Latin letters, and the characters every script shares. The spaces among them are spaces
    if not FF:
        cmap = {c: 'other' for c in [*range(0xA1, 0x3040), *range(0xFE10, 0xFE70), *range(0xFF00, 0xFFF0)]
                if unicodedata.script(chr(c)) in ('Latn', 'Zyyy', 'Zinh') and c not in IGNORED}
        cmap |= {c: base[32] for c in cmap if unicodedata.category(chr(c)) == 'Zs'}
    f = font('AsciiScan', UPEM, glyphs, adv, {**cmap, **{c: base[c] for c in codes}, 0xA0: base[32], SENT: 'sent'}, *((48, 15) if FF else (43, 14)), [('SCAN', 0, 0, NG + (not FF), 'Scan')])     # (a row 12 + 4 px high, as AsciiProbe's)
    TX = ['other', *base.values()]
    if FF: fea = ['lookup EXP { ' + ' '.join(f'sub {c} by {" ".join(width(FLAG) + S)} send {c};' for c in TX) + ' } EXP;']
    else: fea = [f'lookup EXP {{ sub sent by {" ".join(S)} send; }} EXP;']
    for s, (b, i) in zip(S, bits): fea.append(f'lookup W{s} {{ sub {s} by {" ".join(width((1 << b) * PB ** i))}; }} W{s};')
    if FF: fea.append(f'lookup RUN {{ @T = [{" ".join(TX)}]; ignore sub @T @T\'; sub @T\' lookup EXP; }} RUN;')
    WS, G0 = 1, 1 + len(S) + FF     # these lookups' first index, and the groups'
    for g in range(NG): fea.append(f'lookup A{g} {{ sub c32 by c33; }} A{g};')     # (placeholders, replaced below)
    fea.append('feature rclt { } rclt;')
    for g in range(NG):
        fea += [f'conditionset g{g} {{ SCAN {g + .5} {g + 1.5}; }} g{g};', f'variation rclt g{g} {{ lookup {"RUN" if FF else "EXP"}; lookup A{g}; }} rclt;']
    # Firefox shapes a run word by word unless a lookup of the font's features has the space glyph, and it doesn't look at the features' variations:
    # a row was read up to its first space. The lookup changes nothing
    if FF: fea.append(f'feature calt {{ sub {base[32]} by {base[32]}; }} calt;')
    addOpenTypeFeaturesFromString(f, '\n'.join(fea)); LL = f['GSUB'].table.LookupList.Lookup; memo = {}
    assert len(LL) == G0 + NG + FF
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
        L = LL[G0 + g]
        L.SubTable = [rule([], [cov(s)], [cov(x) for x in S[n + 1:] + ['send']] + [TXT] * (K * g + i) + [cov(*(base[c] for c in codes if (c - 31) >> b & 1), *(('other',) if not FF and (TOFU - 31) >> b & 1 else ()))], 0, WS + n)
                          for n, (s, (b, i)) in enumerate(zip(S, bits)) if K * g + i < P]     # (the last group's columns past P aren't read)
        L.LookupType = 6; L.LookupFlag = 0; L.SubTableCount = len(L.SubTable)
    save(f, out)

visible(sys.argv[2]); scan(sys.argv[3])
if FF: blank(sys.argv[3].replace('scan', 'blank'))
