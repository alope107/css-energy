#!/usr/bin/env python3
"""keyfont.py out.woff: the key font, an experiment (keyfont.js): the game read WASD and 1-3 with it until the text
field it needs proved unusable on macOS, whose press-and-hold accent menu takes held letters (ARCHITECTURE §2). A text
field is typed into, and this font makes the field's width say which keys were pressed, read back by a view timeline
(js-minus-js's readback font, readback/mkfont2.py, does the same for its editor).

Each tracked key k has a bit: w a s d e 1 2 3 (upper case the same). Every glyph carries a state s, 8 bits, and GSUB
runs a left-to-right automaton over the text: a glyph's state is the state of the glyph before it, with the bit of its
own key flipped. So the last glyph's state is, for every key, the parity of how often it was typed, wherever the caret
was (an arrow key moves it, and later keys land mid-text). Then every glyph that has a glyph after it becomes a
zero-width glyph, and the last one is (3 s + 6) px wide at 32 px: the field (field-sizing: content) is that wide.
A key press flips one bit, which #LT sees on its next live pass. All glyphs are blank: the field is invisible.

Every character the page may meet is in the font (ASCII and Latin-1 to Latin Extended-B, all but the tracked keys
as "other"), and the space glyph takes part in the lookups, so Chrome shapes the whole text as one run (its word
cache splits runs at spaces only for fonts whose lookups don't involve the space).
"""
import sys
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString

KEYS = 'wasde123'                 # bit k = KEYS[k]
CH = list(KEYS) + ['o']           # 'o': any other character
NAME = {'1': 'one', '2': 'two', '3': 'three'}
NS = 1 << len(KEYS)
UPEM, PX = 1024, 32               # 32 units = 1 px at font-size 32px
UNIT, BASE = 3, 6                 # the last glyph's width: UNIT * s + BASE px


def gn(c, s):
    return f'{NAME.get(c, c)}.{s}'


def build(out):
    order = ['.notdef', 'z'] + [gn(c, s) for c in CH for s in range(NS)]
    empty = TTGlyphPen(None).glyph()
    fb = FontBuilder(UPEM, isTTF=True)
    fb.setupGlyphOrder(order)
    cmap = {}
    for cp in list(range(0x20, 0x7F)) + list(range(0xA0, 0x250)):
        ch = chr(cp).lower()
        cmap[cp] = gn(ch, 0) if ch in KEYS else gn('o', 0)
    fb.setupCharacterMap(cmap)
    fb.setupGlyf({n: empty for n in order})
    adv = {'.notdef': 0, 'z': 0}
    for c in CH:
        for s in range(NS):
            adv[gn(c, s)] = (UNIT * s + BASE) * PX
    fb.setupHorizontalMetrics({n: (adv[n], 0) for n in order})
    fb.setupHorizontalHeader(ascent=800, descent=-224)
    fb.setupNameTable({'familyName': 'RiftKeys', 'styleName': 'Regular'})
    fb.setupOS2(sTypoAscender=800, sTypoDescender=-224, sTypoLineGap=0, usWinAscent=800, usWinDescent=224)
    fb.setupPost()

    cls = lambda gs: '[' + ' '.join(gs) + ']'
    fea = []
    for k, key in enumerate(KEYS):
        bit = 1 << k
        fea.append(f'lookup SET{k} {{')
        for c in CH:
            for s in range(bit):
                fea.append(f'  sub {gn(c, s)} by {gn(c, s | bit)};')
        fea.append(f'}} SET{k};')
    fea.append('lookup TOZ {')
    for n in order[2:]:
        fea.append(f'  sub {n} by z;')
    fea.append('} TOZ;')
    for k, key in enumerate(KEYS):
        bit = 1 << k
        fea.append(f'@B{k} = {cls([gn(c, s) for c in CH for s in range(NS) if s & bit])};')   # bit k set (already final)
        fea.append(f'@K{k} = {cls([gn(key, s) for s in range(bit)])};')                       # key k, not yet seen
        fea.append(f'@O{k} = {cls([gn(c, s) for c in CH if c != key for s in range(bit)])};')  # any other glyph
    fea.append(f'@ALL = {cls(order[2:])};')
    fea.append('feature calt {')
    for k in range(len(KEYS)):
        # glyph i's bit k = glyph i-1's bit k XOR (glyph i is key k); glyph i-1 is already done (it is behind)
        fea.append(f'  lookup P{k} {{ ignore sub @B{k} @K{k}\'; sub @B{k} @O{k}\' lookup SET{k}; sub @K{k}\' lookup SET{k}; }} P{k};')
    fea.append("  lookup LAST { sub @ALL' lookup TOZ @ALL; } LAST;")
    fea.append('} calt;')
    addOpenTypeFeaturesFromString(fb.font, 'languagesystem DFLT dflt;\nlanguagesystem latn dflt;\n' + '\n'.join(fea))
    fb.font.flavor = 'woff' if out.endswith('.woff') else None
    fb.save(out)


if __name__ == '__main__':
    build(sys.argv[1])
