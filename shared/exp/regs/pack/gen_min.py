#!/usr/bin/env python3
"""gen_min.py — minimal page: K static view-timeline animations on one element (or spread over S elements).
  python3 gen_min.py K [S=1] [kind=view|time|viewnoprop] > page.html
Nothing changes; used to see the per-frame paint-phase cost of many animations on one element (prof.js)."""
import sys
K, S = int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 1
kind = sys.argv[3] if len(sys.argv) > 3 else 'view'
loop = len(sys.argv) > 4 and sys.argv[4] == 'loop'   # subjects placed by the animated values (inside #A…): a static feedback loop
css = []
for k in range(K):
    if kind != 'viewnoprop':
        css.append(f'@property --f{k}{{syntax:"<number>";inherits:true;initial-value:0}}')
    css.append(f'@keyframes a{k}{{from{{--f{k}:100}}to{{--f{k}:0}}}}')
css.append('body{margin:0;timeline-scope:' + ','.join(f'--t{k}' for k in range(K)) + '}')
for c in range(S):
    ks = range(c, K, S)
    tl = ';animation-timeline:' + ','.join(f'--t{k}' for k in ks) if kind != 'time' else ''
    dur = 'auto' if kind != 'time' else '1000s'
    css.append(f'#A{c}{{animation:{",".join(f"a{k} {dur} linear both" for k in ks)}{tl}}}')
css.append('.sc{position:relative;width:1000px;height:1000px;overflow:hidden}.sc i{position:absolute;width:1px;height:1px}')
for k in range(K):
    css.append(f'#r{k}{{view-timeline:--t{k} block;top:' + (f'calc(1px * var(--f{k}))' if loop else f'{k}px') + '}')
sc = '<div class=sc>' + ''.join(f'<i id=r{k}></i>' for k in range(K)) + '</div>'
print('<!DOCTYPE html><html><head><style>' + '\n'.join(css) + '</style></head><body>' + ''.join(f'<div id=A{c}>' for c in range(S))
      + (sc if loop else '') + '</div>' * S + ('' if loop else sc) + '</body></html>')
