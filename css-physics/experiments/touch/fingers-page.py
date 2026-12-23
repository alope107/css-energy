#!/usr/bin/env python3
"""python3 experiments/touch/fingers-page.py [out/fingers.html]: the touch input alone, src/touch3d.py's HTML and CSS as
build3d.py puts them in the page, in an empty arena: for fingers-android.js (Android's own input path; the emulator draws the
engine at about a frame a second). A dot shows where the page reads each finger: .ptr's --sx, --sy (view units from the
arena's middle) and --att (1: down), and --sx_1, …"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../src'))
import touch3d
from touch3d import SLOTS, of

VW, VH = 900, 560       # (the view: gen3d.py)


def dot(s):
    return (f'<b class="dot" style="left:calc(({VW / 2} + var(--{of("sx", s)})) * var(--u));top:calc(({VH / 2} + var(--{of("sy", s)})) * var(--u));'
            f'opacity:var(--{of("att", s)})"></b>')


html = f"""<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>fingers</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
/* === The touch input alone (experiments/touch/fingers-page.py) === */
@property --u{{syntax:'<length>';inherits:true;initial-value:0px}}
{''.join(f"@property --{of(n, s)}{{syntax:'<number>';inherits:true;initial-value:0}}" for s in SLOTS for n in ('sx', 'sy', 'att'))}
*{{box-sizing:border-box}}html,body{{margin:0;background:#1b1f26}}
.stage{{container-type:inline-size;margin:90px 12.4px}}
.arena{{--u:calc(100cqw / {VW});position:relative;width:100%;aspect-ratio:{VW}/{VH};overflow:hidden;border:1px solid #888}}
.dot{{position:absolute;width:88px;height:88px;margin:-44px;border-radius:50%;border:2px solid orange;pointer-events:none}}
{touch3d.css(VW, VH)}
</style>
<div class="stage"><div class="arena"><div class="ptr">{''.join(dot(s) for s in SLOTS)}</div>{touch3d.html()}</div></div>
</html>
"""
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../out/fingers.html')
open(out, 'w').write(html)
print(f'{os.path.relpath(out)}: {len(html) / 1024:.0f} KB')
