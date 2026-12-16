# Scope probe: 24 rows x 64 copies of each line (content: var(--l), SCAN = column + 1) plus N unrelated elements.
#   python3 exp/stylesrc/scope_probe.py prog.js row|root N > page.xhtml; node exp/stylesrc/scope_probe.js page.xhtml
# row: line k's sheet sets --l on row k only; root: every line's sheet sets --l<k> on :root.
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'readback'))
from ui_rb import font_b64
src = open(sys.argv[1]).read().rstrip('\n').split('\n')
rows = (src + [''] * 24)[:24]
mode = sys.argv[2]          # root | row
filler = int(sys.argv[3])   # extra unrelated elements, as the real page's ~10k
font = '@font-face { font-family: "AsciiProbe"; src: url(data:font/woff2;base64,%s); }' % font_b64(64)
def esc(s): return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
css = [font, '.cell { display:inline-block; font:16px AsciiProbe; white-space:pre; }',
       '.cell::before { content: var(--l); } .cell::after { content: "\\2058"; }', '.row { display:block; height:4px; overflow:hidden; }',
       '@property --l { syntax: "*"; inherits: true; }']
for j in range(64): css.append(f'.cell:nth-child({j+1}) {{ font-variation-settings: "SCAN" {j+1}; }}')
for k in range(24): css.append(f'#r{k} {{ --l: var(--l{k}); }}' if mode == 'root' else '')
srcstyles = []
for k, line in enumerate(rows):
    sel = ':root{--l%d:' % k if mode == 'root' else '#r%d{--l:' % k
    srcstyles.append(f'<style class="src">{sel}\'{esc(line)}</style>')
body = ''.join(f'<div class="row" id="r{k}">' + '<b class="cell"></b>' * 64 + '</div>' for k in range(24))
fill = '<div class="fill">' + '<i>x</i>' * filler + '</div>'
print(f'<html xmlns="http://www.w3.org/1999/xhtml"><head><style>{chr(10).join(css)}</style>{"".join(srcstyles)}</head><body>{body}{fill}</body></html>')
