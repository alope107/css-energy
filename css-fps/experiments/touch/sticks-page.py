#!/usr/bin/env python3
"""python3 experiments/touch/sticks-page.py [out/sticks.html]: the touch controls alone, src/sticks.py's HTML and CSS as
build.py puts them in the game, on an empty page: for sticks.js (many screen scales) and sticks-android.js (Android's own
input path; the emulator draws the game at a frame or two a second).
What they read: .skA, .skB --skp, --skq (the thumb from the stick's middle, px) and --thA, --thB (0: no thumb); .vs --vx,
--vy (the last tap on the view, px from its middle); .cnt --thP (the presses' bits: fire 1, swap 2, the view 4)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../src'))
import sticks

VW, VH = 960, 540
TILES = {'q0': (307, 417, 8, 56), 'q1': (425, 535, 8, 56), 'q2': (543, 653, 8, 56), 'qr': (661, 741, 8, 56)}
readings = sticks.STICKS['A'] + sticks.STICKS['B'] + sticks.VIEW + [sticks.PRESS]
html = f"""<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>sticks</title>
<meta name="viewport" content="width=device-width,initial-scale=1,minimum-scale=1">
<style>
/* === The touch controls alone (experiments/touch/sticks-page.py) === */
html,body{{margin:0;height:100%;overflow:hidden;background:#2b3540;touch-action:none}}
body{{timeline-scope:{','.join(sticks.SCOPE)}}}
.tl{{position:absolute;width:0;height:0}}
#app{{position:fixed;inset:0;border:0;padding:0;background:none;touch-action:none}}
{''.join(f"@property --{n}{{syntax:'<number>';inherits:false;initial-value:0}}" for n, *_ in readings)}
@property --vx{{syntax:'<number>';inherits:true;initial-value:0}}@property --vy{{syntax:'<number>';inherits:true;initial-value:0}}
{sticks.props()}
  {sticks.css(VW, VH, TILES)}
.cnt{{{sticks.animation([sticks.PRESS])}}}
</style>
{sticks.latches()}<div id="app">{sticks.view_html()}</div>{sticks.html()}
<b class="cnt"></b>
</html>
"""
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../out/sticks.html')
open(out, 'w').write(html)
print(f'{os.path.relpath(out)}: {len(html) / 1024:.0f} KB')
