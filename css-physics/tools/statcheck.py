#!/usr/bin/env python3
"""Static regression checks on a PLAIN single-engine page (no browser; exit 1 on failure; shared/py/verdict.py's format).

  python3 tools/statcheck.py out/p16.html [more pages]

1. Scene start states: every scene's #INI rule declares the start sleep counter (--isc<i>) of EVERY body, and a body
   starts asleep (isc > SLEEP_K) only if it rests on the floor in that scene. The scene rules cascade over the first
   scene's, so a counter one rule leaves undeclared keeps another scene's value: bodies then start asleep in mid-air
   (this bug has come back more than once).
2. Gates: a container query of the boolean form style(--x) (true when --x differs from 0) must only test a 0/1
   flag. --GIr holds the held body's index + 1; style(--GIr) as body 0's grab gate made every drag pull body 0 too.
3. Explicit inherits: Safari 26 to 27.2 keep what an `inherit` of a registered non-inherited property gave first
   (docs/ARCHITECTURE.md §7), so each one has an inherited copy in a WebKit block, `--x:var(--Q…)` on the same selector.
"""
import json, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'shared', 'py'))
sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from solver.orient import FIELDS, decode  # noqa: E402
from verdict import Verdict  # noqa: E402


# (.rt: the clock's registers. Its parent's inherited clock changes in every pass, so WebKit never takes them from its cache)
NO_COPY = {('.rt', 'NTP'), ('.rt', 'NDB'), ('.rt *', 'NTP'), ('.rt *', 'NDB')}


def explicit_inherits(s):
    """the (selector, property) of every explicit inherit of a registered non-inherited property without its WebKit copy"""
    css = re.sub(r'/\*.*?\*/', '', '\n'.join(re.findall(r'<style[^>]*>(.*?)</style>', s, re.S)), flags=re.S)
    own = {n for n, i in re.findall(r"@property --([\w-]+)\s*\{[^}]*inherits:\s*(true|false)", css) if i == 'false'}
    webkit = [m.end() for m in re.finditer(r'@supports \(-webkit-backdrop-filter: none\) and \(not \(width: inherit\(--x\)\)\)\{', css)]
    copies, inherits = set(), set()
    for start in webkit:
        depth, end = 1, start
        while depth:
            depth += {'{': 1, '}': -1}.get(css[end], 0)
            end += 1
        copies |= {(sel.strip(), n) for sels, body in re.findall(r'([^{}]+)\{([^{}]*)\}', css[start:end - 1])
                   for sel in sels.split(',') for n in re.findall(r'--([\w-]+):var\(--[\w-]+\)', body)}
    for sels, body in re.findall(r'([^{};]+)\{([^{}]*--[\w-]+:\s*inherit[^{}]*)\}', css):
        inherits |= {(sel.strip(), n) for sel in sels.split(',') for n in re.findall(r'--([\w-]+):\s*inherit\b', body) if n in own}
    return sorted(inherits - copies - NO_COPY), len(inherits), len(webkit)


def check(path):
    s = open(path).read()
    errs = []
    info = json.loads(re.search(r'<!--BODYINFO (.*?)-->', s).group(1))
    n = len(info)
    sleep_k = json.loads(re.search(r'<!--ENGINE (.*?)-->', s).group(1))['SLEEP_K']
    # ---- 1. scene start states
    rules = re.findall(r'(#INI|#app:has\(#(?:sc|lb)-[a-z]+:(?:checked|active)\) #INI)\{([^}]*)\}', s)
    if not rules:
        errs.append('no #INI rules found')
    for sel, body in rules:
        d = dict(kv.split(':', 1) for kv in body.split(';') if ':' in kv)
        for i, b in enumerate(info):
            isc = d.get(f'--isc{i}')
            if isc is None:
                errs.append(f'{sel}: --isc{i} not declared (inherits another scene\'s start state)')
                continue
            if float(isc) <= sleep_k:
                continue
            y = float(d[f'--iy{i}'])
            if b['k'] == 'sph':
                ext = b['r']
            else:
                w, x, yq, z = decode([float(d[f'--i{fl}{i}']) for fl in FIELDS])
                r1 = (2 * (x * yq + w * z), 1 - 2 * (x * x + z * z), 2 * (yq * z - w * x))
                ext = sum(abs(a) * h for a, h in zip(r1, b['h']))
            if abs(y + ext) > 0.5:
                errs.append(f'{sel}: body {i} starts asleep {-(y + ext):.1f} px above the floor')
    # ---- 2. boolean gates only on 0/1 flags
    valued = {}
    for name, val in re.findall(r'@container (?:[\w-]+ )?style\(--([\w]+): ([^)]+)\)', s):
        valued.setdefault(name, set()).add(val.strip())
    for name in set(re.findall(r'@container (?:[\w-]+ )?style\(--([\w]+)\)', s)):
        bad = {v for v in valued.get(name, ()) if v not in ('0', '1')}
        if bad or name == 'GIr':
            errs.append(f'boolean gate style(--{name}) on a multi-valued flag (also tested as {sorted(bad)[:4]})')
    # ---- 3. explicit inherits have their WebKit copies
    bare, n_inherits, n_blocks = explicit_inherits(s)
    if not n_inherits or not n_blocks:
        errs.append(f'{n_inherits} explicit inherits and {n_blocks} WebKit blocks found: did the page\'s CSS change shape?')
    errs += [f'{sel}{{--{n}:inherit}} has no inherited copy for Safari 26 to 27.2 (gen3d.py "WebKit: explicit inherit")' for sel, n in bare]
    return errs


v = Verdict()
for pth in sys.argv[1:]:
    e = check(pth)
    v.ok(pth, not e, '; '.join(e[:8]) + (f' (+{len(e) - 8} more)' if len(e) > 8 else '') if e else 'scene start states, boolean gates, WebKit\'s copies of explicit inherits')
v.done()
