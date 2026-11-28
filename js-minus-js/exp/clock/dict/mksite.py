#!/usr/bin/env python3
"""mksite.py — site/: the current time (UTC) by CSS from a static host, no script, no server logic.

  python3 exp/clock/dict/mksite.py && node ../paint/serve.js exp/clock/dict/site 8766   # http://localhost:8766/

Every answer depends on its path alone (Cloudflare `_headers` with placeholders and 200 `_redirects`; paint's
serve.js applies them the same way). The comparison with the clock is Chrome's:

  a dictionary   d.png served with `Expires: <T>` (no max-age). Chrome stores it only if T is still ahead and
                 matches it only until T (services/network/shared_dictionary: expiration = Expires - Date, matched
                 while response_time + expiration > Now()). T is a path segment: NSPR's date parser skips `,`, so
                 `28,Nov,2026,16:55:24` (GMT by default) needs no escaping; a `-` before digits would be a zone.
  a probe        r.png, dcz-compressed against d.png, matched to one dictionary: 4 x 1 px while it is stored, else
                 the load fails (0 px). All dictionaries are the same bytes, so one probe file serves every T.

A level narrows one field: its document registers one dictionary per candidate (T = the candidate's start), then
probes them all; the probes still alive are the candidates still ahead, so the field is (candidates - alive) from
the first. The match pattern holds no date (in URLPattern a `:` starts a group), only path segments the level's
prefix spells.

Six levels, each a document at a path that spells what the levels above found, so that its relative URLs spell
its thresholds:
  /                      year   d/2031          -> Expires: 1,Jan,2031,00:00:00
  /c/2026/               month  d/Nov           -> 1,Nov,2026,00:00:00
  /c/2026/Nov/           day    d/28            -> 28,Nov,2026,00:00:00   (31,Nov is normalised to Dec 1: ahead)
  /c/2026/Nov/28/        hour   d/16            -> 28,Nov,2026,16:00:00
  /c/2026/Nov/28/16/     minute d/55            -> 28,Nov,2026,16:55:00
  /c/2026/Nov/28/16/55/  second d/24            -> 28,Nov,2026,16:55:24
A level shows the next one as an <object> (an object loads when first shown, ENGINE_NOTES 53/98), one per
candidate, picked by a style query on the field. What is known so far travels down as the object's size, which the
child reads as 100vw / 100vh (the modem's trick, ARCHITECTURE 3.8): width 900 + A px, A = (year - 2000, month,
day) packed, height 298 + B px, B = (hour, minute); a clip box shows 900 x 298 of it. The last level shows the
time and counts on with an animation.

Timing is by delays, not detection: the probes show once every dictionary image has loaded (+150 ms for the store),
and the next level 1.2 s after the field last changed (each candidate's gate is its own animation name) (a failed probe and a pending one are both 0 px wide).

/p/... are probe.js's routes (the facts: which spellings parse, expiry while the page is open).
"""
import hashlib, os, struct, zlib
import zstandard

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'site')
MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
Y0, NY = 2026, 16                       # the years the page can tell: 2026 .. 2041
W0, OH = 900, 298                       # an object's size with nothing passed; the clip box shows this much
PROBE_DELAY, NEXT_DELAY = 150, 1200     # ms


def chunk(t, d):
    return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xFFFFFFFF)


def png(w, h, text=b''):
    raw = b''.join(b'\x00' + b'\x00\x00\x00' * w for _ in range(h))
    out = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
    if text:
        out += chunk(b'tEXt', b'k\x00' + text)
    return out + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b'')


# --- levels: (name, document route, candidates as URL segments, Expires template, next level's object paths) ---
# The route's placeholders are what the document's own path spells; the candidate goes in :c.
LEVELS = [
    dict(name='year', base='', cands=[str(Y0 + i) for i in range(NY)], exp='1,Jan,:c,00:00:00',
         first=Y0 - 1, nxt=lambda f: f'c/{f}/'),
    dict(name='month', base='/c/:y', cands=MON, exp='1,:c,:y,00:00:00', first=0, nxt=lambda f: f'{MON[f - 1]}/'),
    dict(name='day', base='/c/:y/:mo', cands=[f'{d:02}' for d in range(1, 32)], exp=':c,:mo,:y,00:00:00',
         first=0, nxt=lambda f: f'{f:02}/'),
    dict(name='hour', base='/c/:y/:mo/:dd', cands=[f'{h:02}' for h in range(1, 24)], exp=':dd,:mo,:y,:c:00:00',
         first=0, nxt=lambda f: f'{f:02}/'),
    dict(name='minute', base='/c/:y/:mo/:dd/:hh', cands=[f'{m:02}' for m in range(1, 60)],
         exp=':dd,:mo,:y,:hh::c:00', first=0, nxt=lambda f: f'{f:02}/'),
    dict(name='second', base='/c/:y/:mo/:dd/:hh/:mi', cands=[f'{s:02}' for s in range(1, 100)],
         exp=':dd,:mo,:y,:hh::mi::c', first=0, nxt=None),
]
# idx = candidates - alive = the candidates already past; the field = first + idx (the year: 2025 + idx; the others
# count from their first candidate, 1: month 1..12, day 1..31, hour 0..23, minute 0..59, second 0..99). The second
# runs past 59 (NSPR normalises 17:02:75, but reads at most two digits) so that a minute that ends between the
# minute's probes and the second's still reads right: minute * 60 + second is the time either way.


def nexts(lv):
    """the idx values that name a next level: hour and minute can be 0, the others start at 1"""
    return range(0 if lv['name'] in ('hour', 'minute') else 1, len(lv['cands']) + 1)


def css(i, lv):
    n = len(lv['cands'])
    out = [f'''/* css clock, level {i}: the {lv['name']} (generated by mksite.py) */
/* === Registers === */
@property --nreg {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@property --idx  {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@property --A    {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@property --B    {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@property --f    {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@property --el   {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@property --t    {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}

/* === The document === */
html {{ overflow: hidden; }}
body {{ margin: 0; font: 15px/1.4 system-ui, sans-serif; color: #1f2328; background: #fff; }}
.st {{ height: 22px; color: #59636e; white-space: nowrap; }}
.w {{ position: relative; }}
/* a gate: --go turns 1 after an animation's delay on a box that always shows (a display: none box runs no
   animation, and a keyframe can't animate display from none), and a child's display reads it */
@property --go {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@keyframes go {{ to {{ --go: 1; }} }}

/* === Registration: one dictionary per candidate, 1 x 1 px each once loaded === */
.reg {{ display: inline-flex; height: 1px; anchor-name: --reg; opacity: 0; }}
.reg img {{ display: block; width: auto; height: 1px; }}
.rr {{ position: absolute; left: 0; top: 0; width: anchor-size(--reg width, 0px); height: 0; container-type: size; }}
.g {{ position: absolute; left: 0; top: 0; --nreg: round(100cqw / 1px); }}

/* === Probes: shown once all {n} dictionaries loaded; 4 px each that decodes === */
.pr {{ display: if(style(--go: 1): inline-flex; else: none); height: 1px; anchor-name: --pr; opacity: 0; }}
@container style(--nreg: {n}) {{ .pw {{ animation: go 1ms {PROBE_DELAY}ms forwards; }} }}
.pr i {{ display: block; height: 1px; }}''']
    out.append('/* --- each probe is the candidate\'s r/ URL, relative to the document (so the CSS is inline: a sheet\'s\n'
               '       URLs resolve against the sheet); the document fetches each once --- */')
    for k, c in enumerate(lv['cands']):
        out.append(f'.p{k} {{ content: url(r/{c}); }}')
    out.append(f'''.rp {{ position: absolute; left: 0; top: 0; width: anchor-size(--pr width, 0px); height: 0; container-type: size; }}
.o0 {{ position: absolute; left: 0; top: 0; --idx: calc({n} - round(100cqw / 4px)); }}

/* === What the levels above found: this document's viewport is 900 + A by 320 + B px === */
.o0 {{ --A: round(100vw / 1px - {W0}); --B: round(100vh / 1px - {OH}); --f: calc({lv['first']} + var(--idx)); }}''')
    if i < len(LEVELS) - 1:
        # the packed value passed down, after this level's field
        pass_ab = {0: ('calc(var(--f) - 2000)', '0'),
                   1: ('calc(var(--A) * 13 + var(--f))', 'var(--B)'),
                   2: ('calc(var(--A) * 32 + var(--f))', 'var(--B)'),
                   3: ('var(--A)', 'var(--f)'),
                   4: ('var(--A)', 'calc(var(--B) * 60 + var(--f))')}[i]
        out.append(f'''
/* === The next level: one object per candidate, the field's shown {NEXT_DELAY} ms after the probes === */
.clip {{ position: absolute; left: 0; top: 0; width: {W0}px; height: {OH}px; overflow: clip; }}
.nx {{ display: none; position: absolute; left: 0; top: 0; border: 0; --pa: {pass_ab[0]}; --pb: {pass_ab[1]};
  width: calc({W0}px + var(--pa) * 1px); height: calc({OH}px + var(--pb) * 1px); }}''')
        for k in nexts(lv):
            out.append(f'@keyframes g{k} {{ to {{ --go: 1; }} }}')
            out.append(f'@container style(--idx: {k}) {{ .clip {{ animation: g{k} 1ms {PROBE_DELAY + NEXT_DELAY}ms forwards; }} .n{k} {{ display: if(style(--go: 1): block; else: none); }} }}')
    # status lines per level: what the path above found (A, B), then this field
    st = {
        0: 'counter-reset: f var(--f); content: counter(f);',
        1: 'counter-reset: y calc(2000 + var(--A)) f var(--f); content: counter(y) "-" counter(f, p2);',
        2: 'counter-reset: y calc(2000 + round(down, var(--A) / 13)) m mod(var(--A), 13) f var(--f);'
           ' content: counter(y) "-" counter(m, p2) "-" counter(f, p2);',
        3: 'counter-reset: y calc(2000 + round(down, var(--A) / 416)) m mod(round(down, var(--A) / 32), 13)'
           ' d mod(var(--A), 32) f var(--f); content: counter(y) "-" counter(m, p2) "-" counter(d, p2) " " counter(f, p2) "h";',
        4: 'counter-reset: y calc(2000 + round(down, var(--A) / 416)) m mod(round(down, var(--A) / 32), 13)'
           ' d mod(var(--A), 32) h var(--B) f var(--f); content: counter(y) "-" counter(m, p2) "-" counter(d, p2)'
           ' " " counter(h, p2) ":" counter(f, p2);',
    }
    out.append('\n/* === Status: what is known so far === */\n@counter-style p2 { system: extends decimal; pad: 2 "0"; }')
    if i < len(LEVELS) - 1:
        out.append(f'.sv {{ position: absolute; left: 0; top: -22px; white-space: nowrap; color: #59636e; }}\n'
                   f'.sv::after {{ {st[i]} }}')
        out.append(f'.sv::before {{ content: "{lv["name"]}: "; }}')
    else:
        out.append(f'''@keyframes tick {{ from {{ --el: 0; }} to {{ --el: 864000; }} }}
/* --- the count starts with the probes (the same gate) --- */
@container style(--nreg: {n}) {{ .o0 {{ animation: tick 864000s linear {PROBE_DELAY}ms forwards; }} }}
.clock {{ position: absolute; left: 0; top: -22px; white-space: nowrap;
  --t: calc(var(--B) * 60 + var(--f) + var(--el)); font: 600 40px/1.2 ui-monospace, monospace; }}
.clock::after {{ counter-reset: y calc(2000 + round(down, var(--A) / 416)) m mod(round(down, var(--A) / 32), 13)
    d calc(mod(var(--A), 32) + round(down, var(--t) / 86400)) h mod(round(down, var(--t) / 3600), 24)
    i mod(round(down, var(--t) / 60), 60) s mod(var(--t), 60);
  content: counter(y) "-" counter(m, p2) "-" counter(d, p2) " " counter(h, p2) ":" counter(i, p2) ":" counter(s, p2) " UTC"; }}
.raw {{ position: absolute; left: 0; top: 34px; white-space: nowrap; font: 12px ui-monospace, monospace; color: #59636e; }}
.raw::after {{ counter-reset: a var(--A) b var(--B) f var(--f) e var(--el);
  content: "A " counter(a) " B " counter(b) " second " counter(f) " + " counter(e) " s since the probes"; }}''')
    return '\n'.join(x for x in out if x is not None) + '\n'


def html(i, lv):
    n = len(lv['cands'])
    reg = ''.join(f'<img src="d/{c}" alt=""/>' for c in lv['cands'])
    probes = ''.join(f'<i class="p{k}"></i>' for k in range(n))
    if i < len(LEVELS) - 1:
        objs = ''.join(f'<object class="nx n{k}" type="text/html" data="{lv["nxt"](lv["first"] + k)}"></object>'
                       for k in nexts(lv))
        body = f'<div class="sv"></div><div class="clip">{objs}</div>'
    else:
        body = '<div class="clock"></div><div class="raw"></div>'
    title = 'The time, by CSS, from a static host' if i == 0 else f'clock: {lv["name"]}'
    intro = ('<h1 style="font-size: 22px; margin: 0 0 6px">The time (UTC), by CSS, from a static host</h1>'
             '<p style="margin: 0 0 12px; max-width: 72ch">No script and no server logic: each field is found by '
             'which compression dictionaries Chrome still keeps, each served with a fixed <code>Expires</code>. '
             '<code>mksite.py</code> says how.</p>') if i == 0 else ''
    return f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/><title>{title}</title>
<style>
{css(i, lv)}</style></head><body>
{intro}<div class="st"></div>
<div class="w"><span class="reg">{reg}</span><div class="rr"><div class="g"><span class="pw"><span class="pr">{probes}</span></span>
<div class="rp"><div class="o0">{body}</div></div></div></div></div>
</body></html>
'''


def build():
    os.makedirs(f'{OUT}/lv', exist_ok=True)
    d = png(1, 1, b'css clock dictionary 1')            # fixed bytes: visitors' stores hold them
    zd = zstandard.ZstdCompressionDict(d, dict_type=zstandard.DICT_TYPE_RAWCONTENT)
    open(f'{OUT}/d.png', 'wb').write(d)
    open(f'{OUT}/r.png', 'wb').write(b'\x5e\x2a\x4d\x18\x20\x00\x00\x00' + hashlib.sha256(d).digest()
                                     + zstandard.ZstdCompressor(dict_data=zd).compress(png(4, 1)))
    redirects, headers = [], []
    for i, lv in enumerate(LEVELS):
        page = html(i, lv)
        if i == 0:
            open(f'{OUT}/index.html', 'w').write(page)
        else:
            open(f'{OUT}/lv/{i}.html', 'w').write(page)
            redirects.append(f'{lv["base"]}/ /lv/{i} 200')
        b = lv['base']
        redirects += [f'{b}/d/:c /d.png 200', f'{b}/r/:c /r.png 200']
        headers += [f'{b}/d/:c', f'  Use-As-Dictionary: match="{b}/r/:c"', '  Cache-Control: public',
                    f'  Expires: {lv["exp"]}', '  Vary: *',
                    f'{b}/r/:c', '  Content-Encoding: dcz', '  Cache-Control: no-store',
                    '  Vary: accept-encoding, available-dictionary']
    # probe.js's routes
    redirects += ['/p/d/:k/:t /d.png 200', '/p/dm/:k /d.png 200', '/p/de/:k /d.png 200', '/p/r/:k/:n /r.png 200']
    headers += ['/p/d/:k/:t', '  Use-As-Dictionary: match="/p/r/:k/*"', '  Cache-Control: public', '  Expires: :t', '  Vary: *',
                '/p/dm/:k', '  Use-As-Dictionary: match="/p/r/:k/*"', '  Cache-Control: public, max-age=3600', '  Vary: *',
                '/p/de/:k', '  Use-As-Dictionary: match="/p/r/:k/*"', '  Expires: Thu, 31 Dec 2026 23:59:59 GMT', '  Vary: *',
                '/p/r/:k/:n', '  Content-Encoding: dcz', '  Cache-Control: no-store',
                '  Vary: accept-encoding, available-dictionary',
                '/', '  Cache-Control: no-cache', '/lv/*', '  Cache-Control: no-cache']
    open(f'{OUT}/_redirects', 'w').write('\n'.join(redirects) + '\n')
    open(f'{OUT}/_headers', 'w').write('\n'.join(headers) + '\n')


if __name__ == '__main__':
    build()
    print('site/: index.html + lv/1..5, _headers, _redirects')
