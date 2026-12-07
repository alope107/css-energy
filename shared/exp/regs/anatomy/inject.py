#!/usr/bin/env python3
"""Inject K extra counter registers into a css-physics PLAIN build, laid out like its own (in-situ register tax).
python3 inject.py in.html out.html K [chg=1]
Adds registered --ZZ<r> (read on #LS by one animation each, appended to #LS's list), writeback --NZ<r> declared on the
last level (counter: +((r % 7) + 1) per pass, or held if chg=0), K/2 subjects in the last level's .regs .sc with
view-timeline block+inline, and a timeline-scope wrapper (48 names per wrapper, like gen3d) around .rz."""
import re, sys
src, dst, K = sys.argv[1], sys.argv[2], int(sys.argv[3]); chg = int(sys.argv[4]) if len(sys.argv) > 4 else 1
s = open(src).read()
last = max(int(x) for x in re.findall(r'<div class="lv" id="L(\d+)">', s))
css = []
for r in range(K):
    css.append(f'@property --ZZ{r}{{syntax:"<number>";inherits:true;initial-value:0}}')
    css.append(f'@property --NZ{r}{{syntax:"<number>";inherits:true;initial-value:0}}')
    css.append(f'@keyframes zq{r}{{from{{--ZZ{r}:0}}to{{--ZZ{r}:1024}}}}')
names = [f'--tz{r}' for r in range(K)]
groups = [names[i:i + 48] for i in range(0, K, 48)]
for g, ns in enumerate(groups):
    css.append(f'#tsz{g}{{timeline-scope:{",".join(ns)}}}')
st = lambda r: ((r % 7) + 1) if chg else 0
css.append(f'#L{last}{{' + ';'.join(f'--NZ{r}:mod(round(var(--ZZ{r}) + {st(r)}), 1000)' for r in range(K)) + '}')
H = 1000000
for i in range(K // 2):
    a, b = 2 * i, 2 * i + 1
    f = lambda r: f'calc(({H} - clamp(0, var(--NZ{r}) / 1024, 1) * {H + 1}) * 1px)'
    css.append(f'#zr{i}{{view-timeline:--tz{a} block,--tz{b} inline;top:{f(a)};left:{f(b)}}}')
# append to #LS's lists
m = re.search(r'#LS\{(.*?)\}', s, re.S); body = m.group(1)
body = re.sub(r'animation-name:([^;]*)', lambda mm: 'animation-name:' + mm.group(1) + ',' + ','.join(f'zq{r}' for r in range(K)), body, 1)
body = re.sub(r'animation-timeline:([^;]*)', lambda mm: 'animation-timeline:' + mm.group(1) + ',' + ','.join(names), body, 1)
s = s[:m.start()] + '#LS{' + body + '}' + s[m.end():]
s = s.replace('</style>', '\n'.join(css) + '\n</style>', 1)
tag = '<div class="lv rz">'; assert s.count(tag) == 1
i = s.index(tag); depth = 0
for mm in re.finditer(r'<div\b|</div>', s[i:]):
    depth += 1 if mm.group(0) != '</div>' else -1
    if depth == 0: j = i + mm.end(); break
s = s[:i] + ''.join(f'<div class="lv" id="tsz{g}">' for g in range(len(groups))) + s[i:j] + '</div>' * len(groups) + s[j:]
lt = f'<div class="lv" id="L{last}"><div class="regs"><div class="sc">'; assert s.count(lt) == 1, lt
s = s.replace(lt, lt + ''.join(f'<i id="zr{i}"></i>' for i in range(K // 2)))
open(dst, 'w').write(s); print(dst, 'K', K, 'last level', last)
