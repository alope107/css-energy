#!/usr/bin/env python3
"""telltale.py [page.html]: two pages for a flash on a screen we can't trace (docs/ARCHITECTURE.md §4 "The flash"), beside
the page (out/cascade.html). Harness only.
telltale.html: loud colours where nothing should ever show, so the flash says what was missing:
  magenta, flat          a tile that wasn't rastered yet: Chrome draws it in its element's background colour
  magenta, shaded        a face rastered without its picture: the lightmap and the skirting board are there, on top
  red                    no face there at all: the view's own background
  green                  the same in a portal's window
  pure white             the display compositor couldn't read a texture (nothing large on the page is pure white)
  cyan                   you: the rover, white, grey and black on the page, is large and flat when a portal shows it close by
  Hairlines of red or green where faces meet are normal (their antialiased edges). At the High and Med presets: Low and Min
  draw the dark steel sides without a picture, so magenta there says nothing.
quiet.html: each face's background colour is what the lit face looks like on average. In ui.css it's 1.5 to 1.9 times as
  bright as that on the walls and on what takes portals, 2.4 times on the floor. At rest nothing changes: the picture covers
  it. If a flash is a face without its picture or its tile, it's hard to see here, and these ten colours belong in ui.css.
  (Means of textures/*.jpg under the lab's lightmaps, 2026-12-23: another level's differ a little.)
"""
import pathlib, sys

page = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent / 'out/cascade.html'
LIT = {'.k1': '1f2732', '.k2': '292d32', '.k3': '565c64', '.k4': '4f555d', '.k5': '4e535b', '.k6': '474d55',
       '.pq.tp': '292f38', '.pq.sd': '2c3039', '.pq.tp.po': '83858b', '.pq.sd.po': '6f767d'}
CSS = {'telltale': ['.wl,.pq:not(.bt){background-color:#f0f!important}', '.view{background:#f00!important}', '.pt>.win{background:#0f0!important}', '.rov i{background:#0ff!important}'],
       'quiet': [f'{face}{{background-color:#{c}}}' for face, c in LIT.items()]}
html = page.read_text()
at = html.rindex('</style>')      # (after the page's own rules)
for name, rules in CSS.items():
    out = page.with_name(name + '.html')
    out.write_text(html[:at] + f'\n/* === {name} (experiments/telltale.py) === */\n' + '\n'.join(rules) + '\n' + html[at:])
    print(out)
