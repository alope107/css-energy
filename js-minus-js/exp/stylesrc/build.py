# The program's text straight into CSS: an editor whose lines are stylesheets (exp/stylesrc/README.md).
#   python3 exp/stylesrc/build.py [program.js] [out.xhtml]     (default: samples/fizzbuzz.js -> build/stylesrc.xhtml)
# Each editor line is <div class="ln"><style>#rNN{--l:'CODE</style></div>: the line's own stylesheet sets --l on row NN
# to a string holding the line (an unclosed string at the end of a sheet is a whole one). The 10-character start is
# pushed off the left edge (text-indent, overflow: clip). Row NN draws --l 64 times, copy j in the readback font with
# SCAN = j + 1, which puts column j's code into a sentinel's width; an anchored box takes that width and 95 container
# queries print the character. Every column of every line is read in the same layout, live as you type.
import os, sys, html
HERE = os.path.dirname(os.path.abspath(__file__)); JMJ = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(JMJ, 'readback')); sys.path.insert(0, os.path.join(JMJ, '..', 'shared', 'py'))
from ui_rb import font_b64

L, P, PRE = 24, 64, 10           # lines, columns, the hidden start's length ('#r00{--l:\'')
src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(JMJ, 'samples', 'fizzbuzz.js')
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(JMJ, 'build', 'stylesrc.xhtml')
lines = (open(src).read().rstrip('\n').split('\n') + [''] * L)[:L]

def cssstr(s): return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'

css = [f'@font-face {{ font-family: "AsciiProbe"; src: url(data:font/woff2;base64,{font_b64(P)}); }}', '''
body { font: 15px/1.4 system-ui, sans-serif; margin: 16px; color: #222; }
h1 { font-size: 18px; margin: 0 0 6px; } p { margin: 4px 0 10px; max-width: 1100px; }
.cols { display: flex; gap: 24px; align-items: flex-start; flex-wrap: wrap; }
.cols h2 { font-size: 13px; font-weight: 600; margin: 0 0 4px; color: #555; }
/* the editor: one stylesheet per line, its start pushed off the left edge */
#ed { position: relative; font: 16px/22px monospace; width: 66ch; padding: 4px 0 4px 3.5ch; border: 1px solid #bbb;
      border-radius: 4px; counter-reset: ln; outline: none; background: #fdfdfd; }
#ed:focus-within { border-color: #4a7; }
.ln { white-space: pre; text-indent: -10ch; overflow: clip; height: 22px; counter-increment: ln; }
.ln::before { content: counter(ln, decimal-leading-zero); position: absolute; left: 0.5ch; color: #aaa; text-indent: 0; }
#ed style { display: inline; white-space: pre; }
/* lines the computer can't read as the user sees them */
.ln:not(:has(> style)) { background: #fdd; }          /* a line with no stylesheet */
.ln:has(> :not(style)) { background: #fed; }          /* Backspace before the hidden start: Chrome turns the joined line's <style> into spans */
/* what the computer reads: per row, 64 copies of --l in the probe font, decoded */
#rb { font: 16px/22px monospace; padding: 4px 0; border: 1px solid #bbb; border-radius: 4px; background: #f6f8fa; width: 70ch; }
.row { display: flex; height: 22px; white-space: nowrap; }
.row .st { width: 5ch; flex: none; color: #c00; font-size: 12px; }
@property --ls { syntax: "<string>"; inherits: true; initial-value: "\\0unread"; }    /* --l if it is a string */
.row { --ls: var(--l); }
.row .st::before { content: if(style(--ls: "\\0unread"): "unread"; else: ""); }
.k { position: relative; display: inline-block; width: 1ch; height: 22px; flex: none; anchor-scope: --s; }
.cell { position: absolute; left: 0; top: 0; visibility: hidden; white-space: pre; font: 16px AsciiProbe; }
.cell::before { content: var(--l); }
.cell::after { content: "\\2058"; anchor-name: --s; }
.d { position: absolute; left: 0; top: 0; height: 22px; position-anchor: --s; width: anchor-size(width);
     container: rd / inline-size; visibility: hidden; }
.d u { visibility: visible; text-decoration: none; position: absolute; left: 0; top: 0; }
.stats { font-size: 13px; color: #555; margin-top: 6px; }
''']
for j in range(P): css.append(f'.k:nth-child({j + 2}) .cell {{ font-variation-settings: "SCAN" {j + 1}; }}')
for v in range(32, 127):
    w = v - 31; ch = chr(v) if v != 32 else '\u00b7'
    css.append(f'@container rd ({w - 0.5}px < width < {w + 0.5}px) {{ u::before {{ content: {cssstr(ch)}; }} }}')
css.append('@container rd (0.5px < width < 1.5px) { u::before { color: #ccc; } }')     # spaces shown faint
# Enter clones the line's <style> (attributes and all) without its hidden start: the second line with a row's mark is one
for k in range(L): css.append(f'.ln:has(> [data-r="{k:02d}"]) ~ .ln:has(> [data-r="{k:02d}"]) {{ background: #fdd; }}')

ed = ''.join(f'<div class="ln"><style data-r="{k:02d}">#r{k:02d}{{--l:\'{html.escape(t, quote=False)}</style></div>' for k, t in enumerate(lines))
cells = '<i class="k"><b class="cell"></b><i class="d"><u></u></i></i>' * P
rb = ''.join(f'<div class="row" id="r{k:02d}"><span class="st"></span>{cells}</div>' for k in range(L))
page = f'''<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"><head><meta charset="utf-8"/><title>js-minus-js: the program as CSS</title>
<style>{html.escape(chr(10).join(css), quote=False)}</style></head><body>
<h1>The program's text straight into CSS</h1>
<p>Each line of the editor is its own <code>&lt;style&gt;</code>: a hidden start, <code>#r07{{--l:'</code>, makes the line a string in
<code>--l</code>. On the right, CSS draws every line 64 times in the readback font, each copy picking out one column, and decodes
the widths back into characters: the whole program read in one layout, as you type (no script anywhere). Strings in
<code>"</code> are fine; a <code>'</code> ends the line's string, and <code>\\n</code> reads as <code>n</code> (CSS takes the backslash).
Enter makes a line whose stylesheet lost the hidden start (red: not read). Backspace in the first column deletes the
hidden <code>'</code> ("unread"; Ctrl+Z restores it). Home goes before the hidden start: typing there breaks the line, Backspace there
joins the lines, and Chrome turns the second line's stylesheet into spans (orange: the joined part isn't read).</p>
<div class="cols">
<div><h2>Editor (24 stylesheets)</h2><div id="ed" contenteditable="true" spellcheck="false">{ed}</div></div>
<div><h2>What CSS reads: each character decoded from a width</h2><div id="rb">{rb}</div></div>
</div></body></html>
'''
os.makedirs(os.path.dirname(out), exist_ok=True)
open(out, 'w').write(page)
print(out, f'{len(page) // 1024} KiB')
