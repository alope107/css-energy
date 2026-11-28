#!/usr/bin/env python3
"""mksite.py — site/: the current time (UTC) by CSS from a static host, no script, no server logic.

  python3 exp/clock/dict/mksite.py && node ../paint/serve.js exp/clock/dict/site 8766   # http://localhost:8766/

Every answer depends on its path alone (Cloudflare `_headers` with placeholders and 200 `_redirects`; paint's
serve.js applies them the same way). The comparison with the clock is Chrome's:

  a dictionary   d.png served with `Expires: <T>` (no max-age). Chrome stores it only if T is still ahead and
                 matches it only until T (services/network/shared_dictionary: expiration = Expires - Date, matched
                 while response_time + expiration > Now()). T is a path segment: NSPR's date parser skips `,`, so
                 `28,Nov,2026,16:55:24` (GMT by default) needs no escaping; a `-` before digits would be a zone.
  a probe        an image dcz-compressed against one dictionary's bytes: it decodes only if Chrome advertises
                 that dictionary for its URL, else the load fails (0 px). All thresholds are the same bytes, so one
                 probe file serves every T.

A level narrows one field: its document registers one dictionary per candidate (T = the candidate's start), then
probes them; the candidates still alive are those still ahead, so the field is the count of the others. The match
pattern holds no date (in URLPattern a `:` starts a group), only path segments the level's prefix spells.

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

No step waits a fixed time; each waits for what it needs:
  1. Registration. The threshold images are 1 px wide each once loaded; when all have, the level loads its
     sentinel `s` (a lazy <img>: an eager one loads with the page, hidden or not), a dictionary that is always
     fresh (max-age), and polls it every 100 ms (q/0, q/1, ...: a document fetches a URL once). A new dictionary
     is usable only once Chrome has written it: at once in an in-memory store (incognito), 0.5-2.5 s on disk here
     (the disk cache entry, then SQLite, then OnDictionaryWritten; regdelay.js). The sentinel, requested after
     the others finished loading, is written after them (FIFO in practice; not guaranteed by the code).
  2. The probes, in pairs. r/<c>/a is compressed against the thresholds' bytes (d.png) and decodes, 128 px,
     while that threshold is alive; r/<c>/b against the fallback dictionary /b (b.png, match "/*", registered by
     the top page) and decodes, 1 px, once it is gone: Chrome uses the matching dictionary with the longest
     pattern (RFC 9842 2.2.3) and skips expired ones. So one of each pair decodes, the row is 128 alive + dead
     px wide, and the level has its answer when alive + dead >= candidates (both decode for a threshold that
     passes between its two probes; at the second level, 1 s on, n - 1 is accepted for the opposite order). A
     pair that both failed for a network error leaves the level waiting (not retried yet).
  3. The next level shows as soon as the answer is complete.

/p/... are probe.js's routes (the facts: which spellings parse, expiry while the page is open).
"""
import hashlib, os, struct, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'site')
# a path prefix for every absolute URL and route (CLOCK_BASE=/clock: the sri clock under js-minus-js's deploy)
BASE = os.environ.get('CLOCK_BASE', '').rstrip('/')
MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
Y0, NY = 2026, 16                       # the years the page can tell: 2026 .. 2041
W0, OH = 900, 298                       # an object's size with nothing passed; the clip box shows this much
POLL, NPOLL = 100, 80                   # the sentinel's polls: every 100 ms for 8 s
AW = 128                                # an alive probe's width (a dead one is 1 px; candidates < 128)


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
# idx = the candidates already past (dead); the field = first + idx (the year: 2025 + idx; the others count from
# their first candidate, 1: month 1..12, day 1..31, hour 0..23, minute 0..59, second 0..99). The second runs past 59
# (NSPR normalises 17:02:75, but reads at most two digits) so that a minute that ends between the minute's probes
# and the second's still reads right: minute * 60 + second is the time either way.


def nexts(lv):
    """the idx values that name a next level: hour and minute can be 0, the others start at 1"""
    return range(0 if lv['name'] in ('hour', 'minute') else 1, len(lv['cands']) + 1)


def css(i, lv):
    n = len(lv['cands'])
    nreg = n + (1 if i == 0 else 0)       # the top page registers the fallback dictionary too
    last = i == len(LEVELS) - 1
    out = [f"""/* css clock, level {i}: the {lv['name']} (generated by mksite.py) */
/* === Registers === */
@property --nreg {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@property --rdy  {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@property --al   {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@property --idx  {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@property --set  {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@property --A    {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@property --B    {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@property --f    {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@property --el   {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@property --t    {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@property --go   {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@property --ok1  {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@property --ok2  {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@property --ok3  {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}

/* === The document === */
html {{ overflow: hidden; }}
body {{ margin: 0; font: 15px/1.4 system-ui, sans-serif; color: #1f2328; background: #fff; }}
.st {{ height: 22px; }}
.w {{ position: relative; }}
.row {{ display: inline-flex; height: 1px; opacity: 0; }}
.row > * {{ display: block; height: 1px; }}
/* a reader: absolutely positioned (anchors resolve only for a box whose containing block holds them), as wide as
   its row, a container whose child takes 100cqw */
.rd {{ position: absolute; left: 0; top: 0; container-type: size; }}
.in {{ position: absolute; left: 0; top: 0; }}
/* Each reader has its own height (1, 2, 3 px) and its values count only when 100cqh is that height. On a style pass
   that reaches a reader's subtree before the reader's first layout, container units skip it and resolve against
   the next container out (here: the outer reader): the probe row was shown on such a pass and fetched at once,
   before its dictionaries existed, and a document fetches a URL once. */
.r1 {{ height: 1px; }} .r2 {{ height: 2px; }} .r3 {{ height: 3px; }}
.g1 {{ --ok1: calc(1 - min(1, abs(round(100cqh / 1px) - 1))); }}
.g2 {{ --ok2: calc(1 - min(1, abs(round(100cqh / 1px) - 2))); }}
.g3 {{ --ok3: calc(1 - min(1, abs(round(100cqh / 1px) - 3))); }}

/* === 1. Registration: the threshold dictionaries, 1 px each once loaded === */
.reg {{ anchor-name: --reg; }}
.reg > img {{ width: auto; }}
.r1 {{ width: anchor-size(--reg width, 0px); }}
.g1 {{ --nreg: calc(var(--ok1) * round(100cqw / 1px)); }}

/* --- then the sentinel (a lazy image: an eager one loads at once, display: none or not), and its polls: a poll
       decodes once the sentinel is written --- */
.sent {{ display: none; }}
.pol {{ anchor-name: --pol; }}
.pol > b {{ display: block; }}
.pol > b > i {{ display: if(style(--go: 1): block; else: none); }}
@keyframes go {{ to {{ --go: 1; }} }}
@container style(--nreg: {nreg}) {{
  .sent {{ display: block; }}"""]
    for k in range(NPOLL):
        out.append(f'  .pol > .w{k} {{ animation: go 1ms {k * POLL}ms forwards; }}')
    out.append('}')
    out.append('/* --- each URL relative to the document (so the CSS is inline: a sheet\'s URLs resolve against the sheet) --- */')
    for k in range(NPOLL):
        out.append(f'.q{k} {{ content: url(q/{k}); }}')
    out.append(f""".r2 {{ width: anchor-size(--pol width, 0px); }}
.g2 {{ --rdy: calc(var(--ok2) * min(1, round(100cqw / 1px))); }}

/* === 2. The probes, in pairs: r/<c>/a is {AW} px while the threshold is alive, r/<c>/b 1 px once it is gone === */
.prs {{ display: none; anchor-name: --prs; }}
@container style(--rdy: 1) {{ .prs {{ display: inline-flex; }} }}""")
    for k, c in enumerate(lv['cands']):
        out.append(f'.a{k} {{ content: url(r/{c}/a); }} .b{k} {{ content: url(r/{c}/b); }}')
    out.append(f""".r3 {{ width: anchor-size(--prs width, 0px); }}
.g3 {{ --al: round(down, round(100cqw / 1px) / {AW}); --idx: mod(round(100cqw / 1px), {AW});
  --set: calc(var(--ok3) * min(1, max(0, var(--al) + var(--idx) - {n} + 1 + var(--late)))); }}
/* --- complete when alive + dead >= candidates: a threshold that passes between its two probes has both decode
       (n + 1; the dead count, the later reading, is right). The second's thresholds are a second apart, so there
       the opposite order (both fail) happens too: 1 s after the probes it accepts n - 1 (at most 1 s off) --- */

@property --late {{ syntax: "<integer>"; inherits: false; initial-value: 0; }}
@keyframes late {{ to {{ --late: {1 if last else 0}; }} }}
@container style(--rdy: 1) {{ .g3 {{ animation: late 1ms 1000ms forwards; }} }}

/* === What the levels above found: this document's viewport is {W0} + A by {OH} + B px === */
.g3 {{ --A: round(100vw / 1px - {W0}); --B: round(100vh / 1px - {OH}); --f: calc({lv['first']} + var(--idx)); }}""")
    if not last:
        pass_ab = {0: ('calc(var(--f) - 2000)', '0'),
                   1: ('calc(var(--A) * 13 + var(--f))', 'var(--B)'),
                   2: ('calc(var(--A) * 32 + var(--f))', 'var(--B)'),
                   3: ('var(--A)', 'var(--f)'),
                   4: ('var(--A)', 'calc(var(--B) * 60 + var(--f))')}[i]
        out.append(f"""
/* === 3. The next level: one object per candidate, shown once the answer is complete === */
.clip {{ position: absolute; left: 0; top: 0; width: {W0}px; height: {OH}px; overflow: clip; }}
.nx {{ display: none; position: absolute; left: 0; top: 0; border: 0; --pa: {pass_ab[0]}; --pb: {pass_ab[1]};
  width: calc({W0}px + var(--pa) * 1px); height: calc({OH}px + var(--pb) * 1px); }}""")
        for k in nexts(lv):
            out.append(f'@container style(--set: 1) and style(--idx: {k}) {{ .n{k} {{ display: block; }} }}')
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
    out.append('\n/* === Status === */\n@counter-style p2 { system: extends decimal; pad: 2 "0"; }')
    out.append('.sv { position: absolute; left: 0; top: -22px; white-space: nowrap; color: #59636e; }')
    out.append(f'.sv::before {{ content: "{lv["name"]}: registering"; }}')
    out.append('@container style(--rdy: 1) { .sv::before { content: "' + lv['name'] + ': probing"; } }')
    if not last:
        out.append(f'@container style(--set: 1) {{ .sv::before {{ content: "{lv["name"]}: "; }} .sv::after {{ {st[i]} }} }}')
    else:
        out.append(f"""@keyframes tick {{ from {{ --el: 0; }} to {{ --el: 864000; }} }}
@container style(--set: 1) {{ .sv {{ display: none; }} .clock {{ animation: tick 864000s linear forwards; }} }}
.clock {{ position: absolute; left: 0; top: -22px; white-space: nowrap;
  --t: calc(var(--B) * 60 + var(--f) + var(--el)); font: 600 40px/1.2 ui-monospace, monospace; }}
.clock::after {{ counter-reset: y calc(2000 + round(down, var(--A) / 416)) m mod(round(down, var(--A) / 32), 13)
    d calc(mod(var(--A), 32) + round(down, var(--t) / 86400)) h mod(round(down, var(--t) / 3600), 24)
    i mod(round(down, var(--t) / 60), 60) s mod(var(--t), 60);
  content: if(style(--set: 1): counter(y) "-" counter(m, p2) "-" counter(d, p2) " " counter(h, p2) ":" counter(i, p2) ":" counter(s, p2) " UTC"; else: ""); }}""")
    return '\n'.join(out) + '\n'


def html(i, lv):
    n = len(lv['cands'])
    last = i == len(LEVELS) - 1
    reg = ''.join(f'<img src="d/{c}" alt=""/>' for c in lv['cands']) + (f'<img src="{BASE}/b" alt=""/>' if i == 0 else '')
    polls = ''.join(f'<b class="w{k}"><i class="q{k}"></i></b>' for k in range(NPOLL))
    pairs = ''.join(f'<i class="a{k}"></i><i class="b{k}"></i>' for k in range(n))
    if not last:
        objs = ''.join(f'<object class="nx n{k}" type="text/html" data="{lv["nxt"](lv["first"] + k)}"></object>'
                       for k in nexts(lv))
        body = f'<div class="sv"></div><div class="clip">{objs}</div>'
    else:
        body = '<div class="sv"></div><div class="clock"></div>'
    title = 'The time, by CSS, from a static host' if i == 0 else f'clock: {lv["name"]}'
    intro = ('<h1 style="font-size: 22px; margin: 0 0 6px">The time (UTC), by CSS, from a static host</h1>'
             '<p style="margin: 0 0 12px; max-width: 72ch">No script, no click and no server logic: each field is '
             'found by which compression dictionaries Chrome still keeps, each served with a fixed '
             '<code>Expires</code>. <code>mksite.py</code> says how.</p>') if i == 0 else ''
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/><title>{title}</title>
<style>
{css(i, lv)}</style></head><body>
{intro}<div class="st"></div>
<div class="w"><span class="row reg">{reg}</span>
<div class="rd r1"><div class="in g1"><img class="sent" loading="lazy" src="s" alt=""/><span class="row pol">{polls}</span>
<div class="rd r2"><div class="in g2"><span class="row prs">{pairs}</span>
<div class="rd r3"><div class="in g3">{body}</div></div></div></div></div></div></div>
</body></html>
"""


def build():
    import zstandard                                    # only here: sri/mksite.py imports this file without it
    os.makedirs(f'{OUT}/lv', exist_ok=True)
    d = png(1, 1, b'css clock dictionary 1')            # fixed bytes: visitors' stores hold them
    fb = png(1, 1, b'css clock fallback dictionary 1')
    def dcz(dic, data):
        zd = zstandard.ZstdCompressionDict(dic, dict_type=zstandard.DICT_TYPE_RAWCONTENT)
        return (b'\x5e\x2a\x4d\x18\x20\x00\x00\x00' + hashlib.sha256(dic).digest()
                + zstandard.ZstdCompressor(dict_data=zd).compress(data))
    for name, data in (('d.png', d), ('b.png', fb), ('ra.png', dcz(d, png(AW, 1))), ('rb.png', dcz(fb, png(1, 1))),
                       ('rq.png', dcz(d, png(1, 1))), ('r.png', dcz(d, png(4, 1)))):
        open(f'{OUT}/{name}', 'wb').write(data)
    probe = ['  Content-Encoding: dcz', '  Cache-Control: no-store', '  Vary: accept-encoding, available-dictionary']
    redirects = ['/b /b.png 200']
    headers = ['/b', '  Use-As-Dictionary: match="/*"', '  Cache-Control: public, max-age=31536000', '  Vary: *']
    for i, lv in enumerate(LEVELS):
        page = html(i, lv)
        if i == 0:
            open(f'{OUT}/index.html', 'w').write(page)
        else:
            open(f'{OUT}/lv/{i}.html', 'w').write(page)
            redirects.append(f'{lv["base"]}/ /lv/{i} 200')
        b = lv['base']
        redirects += [f'{b}/d/:c /d.png 200', f'{b}/r/:c/a /ra.png 200', f'{b}/r/:c/b /rb.png 200',
                      f'{b}/s /d.png 200', f'{b}/q/:k /rq.png 200']
        headers += [f'{b}/d/:c', f'  Use-As-Dictionary: match="{b}/r/:c/*"', '  Cache-Control: public',
                    f'  Expires: {lv["exp"]}', '  Vary: *',
                    f'{b}/s', f'  Use-As-Dictionary: match="{b}/q/*"', '  Cache-Control: public, max-age=600', '  Vary: *',
                    f'{b}/r/:c/a', *probe, f'{b}/r/:c/b', *probe, f'{b}/q/:k', *probe]
    # probe.js's and regdelay.js's routes
    redirects += ['/p/d/:k/:t /d.png 200', '/p/dm/:k /d.png 200', '/p/de/:k /d.png 200', '/p/r/:k/:n /r.png 200']
    headers += ['/p/d/:k/:t', '  Use-As-Dictionary: match="/p/r/:k/*"', '  Cache-Control: public', '  Expires: :t', '  Vary: *',
                '/p/dm/:k', '  Use-As-Dictionary: match="/p/r/:k/*"', '  Cache-Control: public, max-age=3600', '  Vary: *',
                '/p/de/:k', '  Use-As-Dictionary: match="/p/r/:k/*"', '  Expires: Thu, 31 Dec 2026 23:59:59 GMT', '  Vary: *',
                '/p/r/:k/:n', *probe,
                '/', '  Cache-Control: no-cache', '/lv/*', '  Cache-Control: no-cache']
    open(f'{OUT}/_redirects', 'w').write('\n'.join(redirects) + '\n')
    open(f'{OUT}/_headers', 'w').write('\n'.join(headers) + '\n')


if __name__ == '__main__':
    build()
    print('site/: index.html + lv/1..5, _headers, _redirects')
