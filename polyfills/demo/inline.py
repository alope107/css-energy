"""Inlines the gallery's polyfill stylesheets so it is one self-contained file.

Usage (in polyfills/): python3 demo/inline.py demo/index.html out/gallery.html
Each <link rel="stylesheet" href="../src/NAME.css"> becomes <style data-pf="NAME">…</style> (the gallery's
"native paths" button rewrites those).
"""
import os, re, sys

src, dst = sys.argv[1], sys.argv[2]
base = os.path.dirname(os.path.abspath(src))


def inline(m):
    path = os.path.normpath(os.path.join(base, m.group(1)))
    name = os.path.splitext(os.path.basename(path))[0]
    css = open(path).read().replace('</style', '<\\/style')
    return f'<style data-pf="{name}">\n{css}\n</style>'


html = re.sub(r'<link rel="stylesheet" href="(\.\./src/[^"]+\.css)">', inline, open(src).read())
os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
open(dst, 'w').write(html)
print(f'wrote {dst} ({len(html):,} bytes)')
