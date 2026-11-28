#!/usr/bin/env python3
"""mksite.py — site/: the time (UTC) by CSS from a static host, from signed expiry: no script, no server logic, and
nothing stored until the seconds.

  python3 exp/clock/sri/mksite.py [DAYS] [FIRST]   # DAYS days from FIRST (YYYY-MM-DD, default: 7 days ago)
  node ../paint/serve.js exp/clock/sri/site 8766   # http://localhost:8766/

The comparison: Chrome checks every response that carries `Signature` / `Signature-Input` headers (RFC 9421,
signature-based SRI, ed25519; services/network sri_message_signatures.cc) whether or not the page asked for
integrity, and blocks it (ERR_BLOCKED_BY_RESPONSE) if a signature's `expires` is before Now() or doesn't verify.
So a probe signed with `expires=T` loads until T and is blocked after, at once, with no state: each threshold
costs a signature (made here, sign.js) and no store write. The signature goes in the probe's URL, and one
`_headers` rule copies it into the headers (`/t/:exp/*` -> `Signature: sig1=::splat:`), so one image file serves
every threshold.

A probe is <object type="image/png" data="/t/<T>/<sig>"><i></i></object>: 1 px wide (the image) while T is ahead,
its fallback `<i>` (K px) once T has passed, 0 px while it loads. So a row of n probes is alive + K blocked px
wide (K > n), and its answer is complete when alive + blocked = n.

  /           day     one probe per day start in the window (D + 1): the day, or outside the window
  /d/<k>      hour    the day's hour starts 01..23, then
              minute  that hour's minute starts 01..59 (the page holds all 24 sets; CSS shows one)
  /c/<Y>/<Mon>/<DD>/<hh>/<mm>/   second   the dictionary clock's last level (../dict/mksite.py): 99 dictionaries
              whose Expires are that minute's seconds. Seconds can't be signed ahead: a year of them is 31 million
              signatures. A year of minutes is 525,600 (~50 MB of URLs), so the window is what this costs.
Each page passes what it knows down as its object's size (width 900 + packed date, height 298 + hour*60 +
minute), as the dictionary clock's levels do.
"""
import datetime, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'dict'))
import mksite as dictclock                       # the seconds level, its routes and the fallback dictionary

OUT = os.environ.get('CLOCK_OUT') or os.path.join(HERE, 'site')
P = dictclock.BASE                                # path prefix (CLOCK_BASE), '' locally
MON = dictclock.MON
W0, OH = dictclock.W0, dictclock.OH
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 30
FIRST = (datetime.date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2
         else datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days=7))
EPOCH = datetime.datetime(FIRST.year, FIRST.month, FIRST.day, tzinfo=datetime.timezone.utc)


def ts(dt):
    return int(dt.timestamp())


COMMON = """
html { overflow: hidden; }
body { margin: 0; font: 15px/1.4 system-ui, sans-serif; color: #1f2328; background: #fff; }
.w { position: relative; }
.row { display: inline-flex; height: 1px; opacity: 0; }
.row > object { display: block; height: 1px; }
.row > object > i { display: block; height: 1px; }
.rd { position: absolute; left: 0; top: 0; container-type: size; }
.in { position: absolute; left: 0; top: 0; }
.st { height: 22px; }
.sv { position: absolute; left: 0; top: -22px; white-space: nowrap; color: #59636e; }
@counter-style p2 { system: extends decimal; pad: 2 "0"; }
"""


def reader(name, k, n, height, anchor):
    """CSS for a row of n probes read by .r<name>/.g<name>: --b<name> blocked, --s<name> 1 when complete.
    The reader is `height` px tall and counts only when 100cqh is that: container units on a pass before the
    reader's first layout resolve against the next container out (dict clock, ENGINE_NOTES 103)."""
    return f"""
/* --- row {name}: {n} probes, alive 1 px, blocked {k} px --- */
.{anchor} {{ anchor-name: --{anchor}; }}
.{anchor} > object > i {{ width: {k}px; }}
.r{name} {{ width: anchor-size(--{anchor} width, 0px); height: {height}px; }}
.g{name} {{ --ok{name}: calc(1 - min(1, abs(round(100cqh / 1px) - {height})));
  --a{name}: mod(round(100cqw / 1px), {k}); --b{name}: round(down, round(100cqw / 1px) / {k});
  --s{name}: calc(var(--ok{name}) * (1 - min(1, abs(var(--a{name}) + var(--b{name}) - {n})))); }}"""


def props(*names):
    return '\n'.join(f'@property --{n} {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}' for n in names)


def probe(url):
    return f'<object type="image/png" data="{url}"><i></i></object>'


def build():
    os.makedirs(f'{OUT}/d', exist_ok=True)
    days = [EPOCH + datetime.timedelta(days=k) for k in range(DAYS + 1)]
    # every threshold: day starts, then per day its hour starts and its minute starts
    exps = [ts(d) for d in days]
    for d in days[:-1]:
        exps += [ts(d + datetime.timedelta(hours=h)) for h in range(1, 24)]
        exps += [ts(d + datetime.timedelta(hours=h, minutes=m)) for h in range(24) for m in range(1, 60)]
    out = json.loads(subprocess.run(['node', os.path.join(HERE, 'sign.js'), f'{OUT}/p.png'],
                                    input=json.dumps({'expires': exps}), capture_output=True, text=True, check=True).stdout)
    sig = dict(zip(exps, out['sigs']))
    url = lambda t: f'{P}/t/{t}/{sig[t]}'

    # --- the top page: the day ---
    n = DAYS + 1
    css = ['/* css clock, signed expiry: the day (generated by sri/mksite.py) */', props('ok1', 'a1', 'b1', 's1'), COMMON,
           reader('1', 512, n, 1, 'days'),
           '/* --- the day page: one object per day, shown once the answer is complete --- */',
           f'.clip {{ position: absolute; left: 0; top: 0; width: {W0}px; height: {OH + 200}px; overflow: clip; }}',
           f'.nx {{ display: none; position: absolute; left: 0; top: 0; border: 0; width: {W0}px; height: {OH + 200}px; }}']
    css += [f'@container style(--s1: 1) and style(--b1: {b}) {{ .n{b} {{ display: block; }} }}' for b in range(1, n)]
    css += ['.sv::before { content: "day: probing"; }',
            '@container style(--s1: 1) { .sv::before { content: ""; } }',
            '@container style(--s1: 1) and style(--b1: 0) { .sv::before { content: "before the window this page was built for"; } }',
            f'@container style(--s1: 1) and style(--b1: {n}) {{ .sv::before {{ content: "after the window this page was built for"; }} }}']
    objs = ''.join(f'<object class="nx n{b}" type="text/html" data="{P}/d/{b - 1}"></object>' for b in range(1, n))
    intro = ('<h1 style="font-size: 22px; margin: 0 0 6px">The time (UTC), by CSS, from a static host</h1>'
             '<p style="margin: 0 0 12px; max-width: 72ch">No script, no click, no server logic. Every probe is an '
             'image signed (RFC 9421, ed25519) with an expiry time; Chrome blocks the ones whose time has passed. '
             f'Built for {DAYS} days from {FIRST}. <code>sri/mksite.py</code> says how.</p>')
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/><title>The time, by CSS, from signed expiry</title>
<style>
{chr(10).join(css)}
</style></head><body>
{intro}<img src="{P}/b" alt="" style="position: absolute; width: 1px; height: 1px; opacity: 0"/><div class="st"></div>
<div class="w"><span class="row days">{''.join(probe(url(ts(d))) for d in days)}</span>
<div class="rd r1"><div class="in g1"><div class="sv"></div><div class="clip">{objs}</div></div></div></div>
</body></html>
"""
    open(f'{OUT}/index.html', 'w').write(page)

    # --- a day page: the hour, then the minute ---
    for k, d in enumerate(days[:-1]):
        a = (d.year - 2000) * 416 + d.month * 32 + d.day
        css = [f'/* css clock, signed expiry: {d.date()} (generated by sri/mksite.py) */',
               props('ok2', 'a2', 'b2', 's2', 'ok3', 'a3', 'b3', 's3'), COMMON,
               reader('2', 32, 23, 1, 'hrs'), reader('3', 64, 59, 2, 'mins'),
               '/* --- the minute row: one set of 59 per hour, the hour\'s shown once the hour is known --- */',
               '.mins > object { display: none; }']
        css += [f'@container style(--s2: 1) and style(--b2: {h}) {{ .mins > .h{h} {{ display: block; }} }}' for h in range(24)]
        css += ['/* --- the seconds page: one object per minute of the day --- */',
                f'.clip {{ position: absolute; left: 0; top: 0; width: {W0}px; height: {OH}px; overflow: clip; }}',
                f'.nx {{ display: none; position: absolute; left: 0; top: 0; border: 0; width: {W0 + a}px;'
                f' height: calc({OH}px + (var(--b2) * 60 + var(--b3)) * 1px); }}']
        css += [f'@container style(--s3: 1) and style(--b2: {h}) and style(--b3: {m}) {{ .n{h}_{m} {{ display: block; }} }}'
                for h in range(24) for m in range(60)]
        css += [f'.sv::before {{ content: "{d.date()}, hour: probing"; }}',
                f'@container style(--s2: 1) {{ .sv::before {{ content: "{d.date()} " counter(h, p2) ":"; counter-reset: h var(--b2); }}'
                ' .sv::after { content: "minute: probing"; } }',
                '@container style(--s3: 1) { .sv::after { content: counter(m, p2); counter-reset: m var(--b3); } }']
        hrs = ''.join(probe(url(ts(d + datetime.timedelta(hours=h)))) for h in range(1, 24))
        mins = ''.join(probe(url(ts(d + datetime.timedelta(hours=h, minutes=m)))).replace('<object ', f'<object class="h{h}" ', 1)
                       for h in range(24) for m in range(1, 60))
        objs = ''.join(f'<object class="nx n{h}_{m}" type="text/html" data="{P}/c/{d.year}/{MON[d.month - 1]}/{d.day:02}/{h:02}/{m:02}/"></object>'
                       for h in range(24) for m in range(60))
        open(f'{OUT}/d/{k}.html', 'w').write(f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/><title>clock: {d.date()}</title>
<style>
{chr(10).join(css)}
</style></head><body><div class="st"></div>
<div class="w"><span class="row hrs">{hrs}</span>
<div class="rd r2"><div class="in g2"><span class="row mins">{mins}</span>
<div class="rd r3"><div class="in g3"><div class="sv"></div><div class="clip">{objs}</div></div></div></div></div></div>
</body></html>
""")

    # --- the seconds level and the fallback dictionary, from the dictionary clock ---
    os.makedirs(f'{OUT}/lv', exist_ok=True)
    lv = dictclock.LEVELS[5]
    open(f'{OUT}/lv/5.html', 'w').write(dictclock.html(5, lv))
    import shutil
    for f in ('d.png', 'b.png', 'ra.png', 'rb.png', 'rq.png'):
        shutil.copy(os.path.join(dictclock.OUT, f), f'{OUT}/{f}')
    b = P + lv['base']
    probe_h = ['  Content-Encoding: dcz', '  Cache-Control: no-store', '  Vary: accept-encoding, available-dictionary']
    redirects = [f'{P}/t/:exp/* {P}/p.png 200', f'{P}/b {P}/b.png 200', f'{b}/ {P}/lv/5 200', f'{b}/d/:c {P}/d.png 200',
                 f'{b}/r/:c/a {P}/ra.png 200', f'{b}/r/:c/b {P}/rb.png 200', f'{b}/s {P}/d.png 200', f'{b}/q/:k {P}/rq.png 200']
    headers = [f'{P}/t/:exp/*', f'  Unencoded-Digest: {out["digest"]}', f'  Signature-Input: sig1={out["params"]}',
               '  Signature: sig1=::splat:', '  Cache-Control: no-store',
               f'{P}/b', f'  Use-As-Dictionary: match="{P}/*"', '  Cache-Control: public, max-age=31536000', '  Vary: *',
               f'{b}/d/:c', f'  Use-As-Dictionary: match="{b}/r/:c/*"', '  Cache-Control: public', f'  Expires: {lv["exp"]}', '  Vary: *',
               f'{b}/s', f'  Use-As-Dictionary: match="{b}/q/*"', '  Cache-Control: public, max-age=600', '  Vary: *',
               f'{b}/r/:c/a', *probe_h, f'{b}/r/:c/b', *probe_h, f'{b}/q/:k', *probe_h,
               f'{P}/', '  Cache-Control: no-cache', f'{P}/d/*', '  Cache-Control: no-cache']
    open(f'{OUT}/_redirects', 'w').write('\n'.join(redirects) + '\n')
    open(f'{OUT}/_headers', 'w').write('\n'.join(headers) + '\n')
    return len(exps)


if __name__ == '__main__':
    n = build()
    print(f'site/: {DAYS} days from {FIRST}, {n} signed thresholds')
