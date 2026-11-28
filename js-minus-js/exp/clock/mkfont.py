#!/usr/bin/env python3
"""mkfont.py — dn.woff2: a font whose rendered width is the number it shows.

  python3 exp/clock/mkfont.py

Every glyph advances 0. Under the feature `dnum`, a digit with k digits after it (k = 0..3) advances digit × 10^k
units, so a run of up to four digits is as wide as its value; `A` advances 1 and `P` 13 (an AM/PM field: 0 when the
locale has none, 1 for AM, 13 for PM). At 1,000 px a unit is a pixel (1,000 units per em). Every other code point is
one zero-width glyph (format 13 cmap): separators, the narrow no-break space ICU puts before AM/PM, other scripts.
Same technique as font-disk's net/probe/apis/mkfields.py (ENGINE_NOTES 68 there).
"""
import os
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib.tables._c_m_a_p import cmap_format_13
from fontTools.ttLib.tables._g_l_y_f import Glyph

HERE = os.path.dirname(os.path.abspath(__file__))
DIG = [f'd{d}' for d in range(10)]


def outline():
    pen = TTGlyphPen(None); pen.moveTo((0, 0)); pen.lineTo((0, 1)); pen.lineTo((1, 1)); pen.closePath()
    return pen.glyph()   # OTS refuses a font whose glyphs are all empty


def build():
    names = DIG + ['gA', 'gP', 'z']
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder(['.notdef'] + names)
    fb.setupCharacterMap({**{0x30 + d: f'd{d}' for d in range(10)}, 0x41: 'gA', 0x50: 'gP'})
    fb.setupGlyf({'.notdef': outline(), **{n: Glyph() for n in names}})
    fb.setupHorizontalMetrics({n: (0, 0) for n in ['.notdef'] + names})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({'familyName': 'dn', 'styleName': 'Regular'})
    fb.setupOS2(); fb.setupPost()
    fb.font['head'].created = fb.font['head'].modified = 3_850_000_000; fb.font.recalcTimestamp = False
    t = cmap_format_13(13); t.platformID, t.platEncID, t.language = 3, 10, 0   # HarfBuzz prefers (3,10) to (3,1):
    t.cmap = {c: 'z' for r in ((0x20, 0xD800), (0xE000, 0x110000)) for c in range(*r)}  # so it maps the digits too
    t.cmap.update({0x30 + d: f'd{d}' for d in range(10)}); t.cmap.update({0x41: 'gA', 0x50: 'gP'})
    fb.font['cmap'].tables.append(t)
    fea = ['languagesystem DFLT dflt;', 'languagesystem latn dflt;', f'@D = [{" ".join(DIG)}];']
    for p in range(4):
        fea.append(f'lookup X{p} {{ ' + ' '.join(f'pos d{d} {d * 10 ** p};' for d in range(10)) + f' }} X{p};')
    rules = [f"  pos @D' lookup X{k} {'@D ' * k};" for k in (3, 2, 1)] + ["  pos @D' lookup X0;",
                                                                         '  pos gA 1;', '  pos gP 13;']
    fea.append('feature dnum {\n' + '\n'.join(rules) + '\n} dnum;')
    addOpenTypeFeaturesFromString(fb.font, '\n'.join(fea))
    fb.font.flavor = 'woff2'
    fb.font.save(os.path.join(HERE, 'dn.woff2'))


if __name__ == '__main__':
    build()
    print('dn.woff2')
