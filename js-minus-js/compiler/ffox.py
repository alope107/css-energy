"""ffox.py — the page's CSS without if(): Firefox (162) has neither if() (bugzilla 1981485) nor @function (2003750).

  FF = ffox.ON                     # FF=1 in the environment: build the Firefox page
  css = ffox.lower(css, own={...}) # every rule with an if() rewritten; raises Unhandled where it can't

A stylesheet of its own, not fallbacks beside Chrome's rules (css-fps's src/ffcompat.py): the sheets are ~20 MB and Chrome
would tokenize both. Each if() becomes one of:

- arithmetic, where every branch is a number: style(--f: v) is max(0, 1 - abs(f - v)) (f and v integers), the arms of a switch on one
  property summed, others first-match.
- @container style() rules, where a branch is a keyword or a name (display, anchor-name, --ln): a style query asks the
  parent, so the properties tested must be the parent's. `own` maps a property the rule's own element computes to None if
  it only narrows a test the other properties already decide (mux_name's -h digits), or to a function (value) -> the
  condition the parent can answer.

Firefox computes calc() in 32-bit floats: integers are exact to 2^24, and a product or sum past that isn't. The sums made here
only add 0s to one arm's value, but every arm is evaluated: a branch that divides by zero when it isn't taken makes
the sum NaN (gen_css.py guards those)."""
import os, re, sys

ON = os.environ.get('FF') == '1'
class Unhandled(Exception): pass

_OPEN = re.compile(r'(?<![\w-])if\(')
_STYLE1 = re.compile(r'style\(\s*--([\w-]+)\s*:\s*(-?\d+)\s*\)')
_NUMFN = r'calc|min|max|clamp|sign|abs|round|mod|rem|pow|sqrt|hypot|sin|cos|tan|asin|acos|atan|atan2|log|exp|sibling-index'

def close(s, i):
    """index just past the bracket matching the one at s[i]"""
    d, n = 0, len(s)
    while i < n:
        c = s[i]
        if c in '"\'':
            i = s.index(c, i + 1)
        elif c == '/' and s.startswith('/*', i): i = s.index('*/', i) + 1
        elif c in '({[': d += 1
        elif c in ')}]':
            d -= 1
            if d == 0: return i + 1
        i += 1
    raise Unhandled('unbalanced')

def split(s, sep):
    """s split at the separators outside brackets and strings"""
    out, d, b, i = [], 0, 0, 0
    while i < len(s):
        c = s[i]
        if c in '"\'': i = s.index(c, i + 1)
        elif c in '({[': d += 1
        elif c in ')}]': d -= 1
        elif c == sep and d == 0: out.append(s[b:i]); b = i + 1
        i += 1
    return out + [s[b:]]

def arms(body):
    """the inside of an if() -> [(condition, value)], the else value"""
    parts = [p.strip() for p in split(body, ';') if p.strip()]
    out = []
    for p in parts:
        k, v = [x.strip() for x in (lambda q: (q[0], ':'.join(q[1:])))(split(p, ':'))]
        if k == 'else': return out, v
        out.append((k, v))
    return out, None

# ---- conditions
def tokens(c):
    out, i = [], 0
    while i < len(c):
        if c[i].isspace(): i += 1; continue
        m = re.compile(r'and\b|or\b|not\b|\(|\)').match(c, i)
        if m: out.append(m[0]); i = m.end(); continue
        if c.startswith('style(', i): j = close(c, i + 5); out.append(c[i:j]); i = j; continue
        raise Unhandled(f'condition {c[:80]!r}')
    return out

def query(q):
    m = re.fullmatch(r'style\(\s*--([\w-]+)\s*(:|>=|<=|>|<)\s*(.+?)\s*\)', q, re.S)
    if not m: raise Unhandled(f'query {q[:80]!r}')
    return m[1], m[2], m[3]

def eq(x, v): return f'max(0, 1 - abs({x} - {v}))' if v != '0' else f'max(0, 1 - abs({x}))'      # (integers)

def cond01(c):
    """a condition as a 0/1 expression"""
    toks = tokens(c); i = 0
    def atom():
        nonlocal i
        t = toks[i]; i += 1
        if t == 'not': return f'(1 - {atom()})'
        if t == '(':
            e = expr(); i += 1
            return e
        f, op, v = query(t); x = f'var(--{f})'
        v = v if re.fullmatch(r'-?\d+', v) else f'({v})'
        return {':': eq(x, v), '>': f'clamp(0, {x} - {v}, 1)', '<': f'clamp(0, {v} - {x}, 1)',
                '>=': f'clamp(0, {x} - {v} + 1, 1)', '<=': f'clamp(0, {v} - {x} + 1, 1)'}[op]
    def expr():
        nonlocal i
        e = atom()
        while i < len(toks) and toks[i] in ('and', 'or'):
            op = toks[i]; i += 1; r = atom()
            e = f'{e} * {r}' if op == 'and' else f'min(1, {e} + {r})'
        return e
    return expr()

# ---- numeric if()s
_REST = re.compile(r'[-+*/().,\s\d]*')
def numeric(v):
    r = re.sub(r'var\(--[\w-]+\)', '0', v)
    r = re.sub(r'\bround\((down|up|nearest|to-zero),', '(', r)
    return _REST.fullmatch(re.sub(rf'\b(?:{_NUMFN})\(', '(', r)) is not None

def _paren(v): return v if re.fullmatch(r'-?[\d.]+|var\(--[\w-]+\)|[\w-]+\(.*\)', v) and (v[-1] != ')' or '(' not in v or close(v, v.index('(')) == len(v)) else f'({v})'
def _zero(v): return re.fullmatch(r'0(\.0*)?', v) is not None

def arith(ar, other):
    sw = [_STYLE1.fullmatch(c) for c, _ in ar]
    if all(sw) and len({m[1] for m in sw}) == 1 and len({m[2] for m in sw}) == len(sw):
        x = f'var(--{sw[0][1]})'; terms = []; ks = [eq(x, m[2]) for m in sw]
        for k, (_, v) in zip(ks, ar):
            if not _zero(v): terms.append(k if v == '1' else f'{k} * {_paren(v)}')
        if other is not None and not _zero(other):
            vals = [int(m[2]) for m in sw]; lo, hi = min(vals), max(vals)     # (none of a run of values: outside it)
            none = (f'(1 - {ks[0]})' if len(ks) == 1 else f'min(1, max(0, {lo} - {x}) + max(0, {x} - {hi}))' if hi - lo + 1 == len(vals) else f'(1 - {" - ".join(ks)})')
            terms.append(none if other == '1' else f'{none} * {_paren(other)}')
        return f'calc({" + ".join(terms)})' if terms else '0'
    e = _paren(other if other is not None else '0')
    for c, v in reversed(ar):
        k = cond01(c); k1 = k if re.fullmatch(r'[\w-]+\(.*\)', k) and close(k, k.index('(')) == len(k) else f'({k})'
        a = [] if _zero(v) else [k if v == '1' else f'{k} * {_paren(v)}']
        b = [] if _zero(e) else [f'(1 - {k1})' if e == '1' else f'(1 - {k1}) * {e}']
        e = f'({" + ".join(a + b)})' if a + b else '0'
    return f'calc{e}' if e[0] == '(' else e

def numbers(v):
    """v with its numeric if()s as arithmetic, innermost first; the keyword ones stay"""
    out, i = [], 0
    while True:
        m = _OPEN.search(v, i)
        if not m: return ''.join(out) + v[i:]
        j = close(v, m.end() - 1); ar, other = arms(v[m.end():j - 1])
        ar = [(c, numbers(x)) for c, x in ar]; other = numbers(other) if other is not None else None
        if all(numeric(x) for _, x in ar) and other is not None and numeric(other): r = arith(ar, other)
        else: r = 'if(' + ' '.join(f'{c}: {x};' for c, x in ar) + (f' else: {other})' if other is not None else ')')
        out.append(v[i:m.start()] + r); i = j

# ---- keyword if()s: [(conditions, value)] in the order they are tried
def cases(v):
    m = _OPEN.search(v)
    if not m: return [((), v)]
    j = close(v, m.end() - 1); ar, other = arms(v[m.end():j - 1]); out = []
    for c, x in ar + [(None, other if other is not None else '')]:
        for cs, y in cases(v[:m.start()] + x + v[j:]): out.append((((c,) if c else ()) + cs, y))
    return out

def _parent(c, own):
    """the condition asked of the parent; None: it decides nothing by itself"""
    m = _STYLE1.fullmatch(c)
    names = [query(t)[0] for t in tokens(c) if t.startswith('style(')]
    if not any(n in own for n in names): return c
    if not m: raise Unhandled(f'own flags in {c[:80]!r}')
    f = own[m[1]]
    return None if f is None else f(int(m[2]))

def keyword(sel, prop, v, own):
    """rules for sel { prop: v }, v holding keyword if()s: the last case first (the first that matches must win the cascade)"""
    out, seen = [], set()
    for cs, x in reversed(cases(v)):
        ps = []
        for c in cs:
            p = _parent(c, own)
            if p is not None and p not in ps: ps.append(p)
        x = x.strip()
        # (an else of an inner table: reached only by a value no arm has. Its outer test asks nothing the parent knows, so
        # it is the property's default)
        if cs and not ps:
            if x in ('none', '--nolab'): continue
            raise Unhandled(f'{sel} {prop}: no condition left for {x[:60]!r}')
        key = (tuple(ps), x)
        if key in seen: continue
        seen.add(key)
        rule = f'{sel} {{ {prop}: {x}; }}'
        out.append(f'@container {" and ".join(p if p.startswith("style(") and close(p, 5) == len(p) else f"({p})" for p in ps)} {{ {rule} }}' if ps else rule)
    return out

def lower(css, own=None):
    """css with no if() left. own: {property: None or value -> parent's condition}"""
    own = own or {}; out, i, n = [], 0, len(css)
    while i < n:
        if css[i].isspace() or css[i] == '}': out.append(css[i]); i += 1; continue
        if css.startswith('/*', i): j = css.index('*/', i) + 2; out.append(css[i:j]); i = j; continue
        j = i
        while j < n and css[j] not in '{;':
            j = close(css, j) if css[j] in '([' else css.index(css[j], j + 1) + 1 if css[j] in '"\'' else j + 1
        if j >= n or css[j] == ';': out.append(css[i:j + 1]); i = j + 1; continue
        k = close(css, j); head, body = css[i:j].strip(), css[j + 1:k - 1]
        if _OPEN.search(body): body = re.sub(r'/\*.*?\*/', '', body, flags=re.S)
        if not _OPEN.search(body): out.append(css[i:k])
        elif re.match(r'@(container|media|supports)\b', head): out.append(f'{head} {{ {lower(body, own)} }}')
        elif head[0] == '@': raise Unhandled(f'if() in {head[:60]}')
        else:
            keep, extra = [], []
            for d in split(body, ';'):
                if not _OPEN.search(d): keep.append(d.strip()); continue
                p, v = d.split(':', 1); p = p.strip(); v = numbers(v.strip())
                if _OPEN.search(v): extra += keyword(head, p, v, own)
                else: keep.append(f'{p}: {v}')
            keep = [x for x in keep if x]
            out.append('\n'.join(([f'{head} {{ {"; ".join(keep)}; }}'] if keep else []) + extra))
        i = k
    return ''.join(out)

if __name__ == '__main__':      # ffox.py sheet.css: what is left that Firefox doesn't have
    r = lower(open(sys.argv[1]).read()); print(len(r), 'bytes;', len(_OPEN.findall(r)), 'if()s left')
