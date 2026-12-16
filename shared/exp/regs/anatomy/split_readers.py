#!/usr/bin/env python3
"""Split a css-physics PLAIN build's #LS reader into K nested readers (in-situ test of the quadratic
post-paint animation update). python3 split_readers.py in.html out.html K
Each outer reader (div.lv#LSx<k>, inserted between .rz and #LS) gets a slice of #LS's animations plus the fallback
declaration of each animated property (they only read INI's --i* values or constants); #LS keeps the rest and its
derived declarations."""
import re, sys
src, dst, K = sys.argv[1], sys.argv[2], int(sys.argv[3])
s = open(src).read()
m = re.search(r'#LS\{(.*?)\}', s, re.S); body = m.group(1)
decls = [d for d in body.split(';')]
def get(name):
    return re.search(r'(?:^|;)\s*' + name + r':([^;]*)', body).group(1).split(',')
an, tl, du = get('animation-name'), get('animation-timeline'), get('animation-duration')
assert len(an) == len(tl)
kf = dict(re.findall(r'@keyframes (z?q\d+)\{from\{(--[\w-]+):', s))
fallback = {}
for d in decls:
    mm = re.match(r'\s*(--[\w-]+):(.*)$', d, re.S)
    if mm: fallback.setdefault(mm.group(1), (d, mm.group(2)))
chunks = [list(range(len(an)))[i::K] for i in range(K)]
outer, inner = chunks[:-1], chunks[-1]
rules = []; moved = set()
for k, ch in enumerate(outer):
    ds = []
    for i in ch:
        p = kf[an[i].strip()]
        if p in fallback:
            fb = fallback[p][1]
            refs = set(re.findall(r'var\((--[\w-]+)', fb))
            assert not (refs & set(fallback)), (p, fb)
            ds.append(f'{p}:{fb.strip()}'); moved.add(p)
    rules.append(f'#LSx{k}{{animation-name:{",".join(an[i] for i in ch)};animation-duration:auto;animation-iteration-count:1;'
                 f'animation-timing-function:linear;animation-fill-mode:both;animation-timeline:{",".join(tl[i] for i in ch)};{";".join(ds)}}}')
nb = []
for d in decls:
    mm = re.match(r'\s*(--[\w-]+):', d)
    if mm and mm.group(1) in moved and fallback[mm.group(1)][0] is d: continue
    nb.append(d)
nb = ';'.join(nb)
nb = re.sub(r'animation-name:[^;]*', 'animation-name:' + ','.join(an[i] for i in inner), nb)
nb = re.sub(r'animation-timeline:[^;]*', 'animation-timeline:' + ','.join(tl[i] for i in inner), nb)
nb = re.sub(r'animation-duration:[^;]*', 'animation-duration:auto', nb)
s = s[:m.start()] + '#LS{' + nb + '}\n' + '\n'.join(rules) + s[m.end():]
tag = '<div class="lv" id="LS">'
assert s.count(tag) == 1
s = s.replace(tag, ''.join(f'<div class="lv" id="LSx{k}">' for k in range(len(outer))) + tag)
# close the wrappers right after #LS closes: find #LS's matching </div>
i = s.index(tag) + len(tag); depth = 1
for mm in re.finditer(r'<div\b|</div>', s[i:]):
    depth += 1 if mm.group(0) != '</div>' else -1
    if depth == 0:
        j = i + mm.end(); break
s = s[:j] + '</div>' * len(outer) + s[j:]
open(dst, 'w').write(s)
print(dst, 'readers', K, 'inner', len(inner), 'moved fallbacks', len(moved))
