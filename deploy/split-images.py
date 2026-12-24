#!/usr/bin/env python3
"""split-images.py <site> <page.html>…: a page's pictures out of its HTML, in the deployed site only (assemble.sh).

A css-fps page is one file with its textures as data: URIs, so the browser can't draw anything before the last texture is in: they are
three quarters of the bytes, in front of the first frame. Here each picture of MIN characters or more becomes img/<hash of its bytes>.<ext>, which
downloads after the page: preloaded, so all of them are there by the time something first shows them (a portal's lid, on the first portal),
and cached (assemble.sh's _headers), so a new build downloads only what changed. The page draws in its background colours until then.
Fails unless putting the pictures back gives the page as it was, byte for byte."""
import base64, hashlib, os, re, sys

MIN = 2000      # a smaller one costs less inline than a request of its own
DATA = r'data:image/(png|jpeg|webp|avif);base64,([A-Za-z0-9+/=]+)'
site, pages = sys.argv[1], sys.argv[2:]
os.makedirs(os.path.join(site, 'img'), exist_ok=True)
for page in pages:
    path = os.path.join(site, page)
    src = open(path, encoding='utf-8', newline='').read()
    pics = {}                                                        # file name -> its data: URI
    def out(m):
        if len(m[0]) < MIN: return m[0]
        b = base64.b64decode(m[2], validate=True)
        name = f"img/{hashlib.sha256(b).hexdigest()[:12]}.{'jpg' if m[1] == 'jpeg' else m[1]}"
        assert pics.setdefault(name, m[0]) == m[0], f'{page}: two pictures called {name}'
        with open(os.path.join(site, name), 'wb') as f: f.write(b)
        return name
    # (only where a URL ends with the picture: url(…) and an SVG's href="…"; not one inside another data: URI)
    new = re.sub(rf'(?<=url\(){DATA}(?=\))|(?<=url\("){DATA}(?="\))|(?<= href="){DATA}(?=")', lambda m: out(re.fullmatch(DATA, m[0])), src)
    assert re.sub(r'img/[0-9a-f]{12}\.\w+', lambda m: pics.get(m[0], m[0]), new) == src, f'{page}: not the same page with its pictures put back'
    # the preloads at the end of the head, after the CSS: asked for at its start they shared the line with it, where the server doesn't put
    # them behind it (first frame on 1.6 Mbit/s: 1.8 s, 1.3 s from here)
    assert new.count('</head>') == 1, f'{page}: no one </head> to put the preloads before'
    new = new.replace('</head>', ''.join(f'<link rel="preload" as="image" href="{n}">\n' for n in pics) + '</head>')
    with open(path, 'w', encoding='utf-8', newline='') as f: f.write(new)
    print(f'{page}: {len(pics)} pictures out of the page, {len(src):,} -> {len(new):,} characters', file=sys.stderr)
