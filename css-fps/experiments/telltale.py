#!/usr/bin/env python3
"""telltale.py [page.html [out.html]]: the page with loud colours where nothing should ever show, so that a flash on a
screen we can't trace says what was missing (docs/ARCHITECTURE.md §4 "The flash"). out/cascade.html -> out/telltale.html.
  magenta, flat          a tile that wasn't rastered yet: Chrome draws it in its element's background colour (the page's own
                         are light grey on two of the platforms, greys on the walls, near-black on the ceiling and the steel)
  magenta, shaded        a face rastered without its picture: the lightmap and the skirting board are there, on top
  red                    no face there at all: the view's own background
  green                  the same in a portal's window
  pure white             the display compositor couldn't read a texture (nothing large on the page is pure white)
Everything else is the page's. (At the High and Med presets: Low and Min draw the dark steel sides without a picture, so
magenta there says nothing.) Harness only.
"""
import pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent.parent
src = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / 'out/cascade.html'
out = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / 'out/telltale.html'
CSS = """
/* === Telltale colours (experiments/telltale.py) === */
.wl,.pq:not(.bt){background-color:#f0f!important}
.view{background:#f00!important}
.pt>.win{background:#0f0!important}
"""
page = src.read_text()
at = page.rindex('</style>')      # (the page's own stylesheet is the last one)
out.write_text(page[:at] + CSS + page[at:])
print(f'{out}: {src.name} with telltale colours')
