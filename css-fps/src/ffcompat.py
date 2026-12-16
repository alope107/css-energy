#!/usr/bin/env python3
"""Firefox fallbacks for the page's if(): Firefox (162, 2026-12) has no if() (bugzilla 1981485).

  import ffcompat
  css = ffcompat.add(css)          # after every rule with an if() declaration, its fallback
  python3 src/ffcompat.py page.html  # what it would add, by kind (a check: exit 1 if an if() has none)

Each fallback sits right after its rule, in a block that only a browser without if() applies:

  @supports not (top:if(else:0)){ <the same selector>{<the declaration without if()>} }

Chrome parses the block and drops it (a false @supports: its rules never reach the rule set), so its engine is the one
it always ran; Firefox drops a property declaration with an if() at parse time and keeps a custom property's as tokens,
so the later fallback wins either way. Nested in the rule's own @container/@media blocks, so it applies where the rule
does. The kinds (each if() is all one kind, or the build fails):

- numeric: every branch a number, a var() or math of them (or one unit each, like 0 and 50%), every condition
  style(--f: number) or a range (--f > number), with and/or/not: arithmetic. style(--f: v) is 1 - sign(abs(f - v))
  (exact, as Chrome's style() compares computed values), the branches first-match: c1 v1 + (1 - c1) (c2 v2 + ...).
- PARENT flags (the element's parent has the flag: set on an ancestor, inherited): the else value, then each branch
  as @container style(...) rules, last branch first (the first match wins the cascade). A style query asks the parent.
- OWN flags (computed on the element itself, which a container query can't ask): the property moves to the children
  (`sel>*`, !important), for the values in OWN_MOVES (display: none, content-visibility: hidden): right only for a
  wrapper that paints nothing itself.
- ALWAYS flags (#L0's owner names --A<i>, awake or near an awake body: --nb<i> is #L0's own): the first branch, always
  (as css-physics's Firefox fallback names every body on #L0: correct, all bodies' gates evaluated). #LW's names test
  --ac<i> alone, which #LT computes, above every level: the parent kind.
- the platform slots' names (levels with many blocks, gen.py slot_names): parent flags, the slots computed on #LM.
  (Tried: a paused animation per slot, its frame picked by the slot: Gecko updates it after the pass, a pass late,
  and bodies fell through platforms. Writing #L0's slot rules again gated by style(): works, but Chrome parses what's
  in a false @supports, and rooms grew 1.6 MB: its load 1.19x in Chrome.)

Another page passes its own kinds: add(css, kinds=Kinds(parent=..., rewrite=..., range_host=...)) (the level editor,
editor/gen.py). Two more ways there:

- rewrite(sel) -> [(variant selector, {flag: f(op, value) -> condition})] or None: a flag computed on the element itself
  (an own flag) that the parent holds in another form, one variant per element kind: e.g. `.ph` reads --on, which its
  slot class .s<k> computes from the latch --Db<k>on, which the parent carries: `.ph:where(.s4)` gated on
  `style(--Db4on: 1)`. (:where() keeps the rule's specificity, so the cascade is Chrome's.) The rewritten conditions
  are asked of the parent: the parent kind.
- range_host(sel) -> selector: Firefox (162) has no range style queries (`@container style(--v < 0)` never matches),
  so a parent-kind range condition becomes a registered 0/1 helper (--ffr<n>, inherits, registered in the block)
  computed on that selector (an ancestor of sel's elements that has the value), asked as style(--ffr<n>: 1).
"""
import re, sys

SUPPORTS = '@supports not (top:if(else:0))'     # (short: Chrome tokenizes every block's prelude; any if() parses)
# the flags each kind takes (names without --), whole names
PARENT = r'sl[a-h]\d+|bhpq\d+[tulrbf]|bhk\d+|cu\d+[tulrbf]|lp[tuxz]\d+|gs[AB]|rw\d+|np|wpr|ac\d+'
OWN = r'wof|nof|bk'
ALWAYS = r'ac\d+|nb\d+'     # (ac alone: parent, computed on #LT, above every level; with nb, which #L0 computes itself: always)
# (property, flags) -> the value without if(), by hand. The window's oval (gen.py: clip-path only while it crops,
# --crop on .win itself): the same ellipse with radii 1e5 px larger when not cropping, which clips nothing (and .win's
# overflow already flattens it, so a clip-path changes no 3D)
def _crop(arms, other):
    (c, v), = arms
    m = re.fullmatch(r'ellipse\((calc\((?:[^()]|\([^()]*\))*\)) (calc\((?:[^()]|\([^()]*\))*\)) (at .*)\)', v)
    if c != 'style(--crop: 1)' or other != 'none' or not m:
        raise Unhandled('crop: not the window oval')
    big = '(1 - var(--crop)) * 100000px'
    return f'ellipse(calc({m.group(1)} + {big}) calc({m.group(2)} + {big}) {m.group(3)})'


SPECIAL = {('clip-path', ('crop',)): _crop}
OWN_MOVES = {('display', 'none'), ('content-visibility', 'hidden')}
MATH = {'calc', 'min', 'max', 'clamp', 'sign', 'abs', 'round', 'mod', 'rem', 'pow', 'sqrt', 'hypot', 'sin', 'cos',
        'tan', 'asin', 'acos', 'atan', 'atan2', 'log', 'exp', 'var'}


class Unhandled(Exception):
    pass


class Kinds:
    """which flags take which fallback (the game's by default); rewrite, range_host: see the docstring"""
    def __init__(self, parent=PARENT, own=OWN, always=ALWAYS, rewrite=None, range_host=None):
        self.parent, self.own, self.always, self.rewrite, self.range_host = parent, own, always, rewrite, range_host
        self.helpers = {}           # range condition -> helper name
        self.hosts = set()          # (host selector, helper) declared


GAME = Kinds()
# properties whose values are never numbers: a var() in their if() branches is a colour, an image, a keyword
# (background: if(style(--f: 1): var(--lite); else: var(--dark)) can't be arithmetic)
NONNUM = re.compile(r'background(-color|-image)?|color|outline(-color)?|box-shadow|border(-\w+)?|display|visibility|'
                    r'pointer-events|content|cursor|font(-family)?|filter|clip-path')


# --- scanning: blocks, declarations, the if() inside a value ---

def _skip_str(s, i):
    q = s[i]; i += 1
    while i < len(s) and s[i] != q:
        i += 2 if s[i] == '\\' else 1
    return i + 1


def _close(s, i, o='(', c=')'):
    """index just past the bracket matching s[i] == o"""
    d = 0
    while i < len(s):
        ch = s[i]
        if ch in '"\'':
            i = _skip_str(s, i); continue
        if s.startswith('/*', i):
            i = s.index('*/', i) + 2; continue
        if ch == o:
            d += 1
        elif ch == c:
            d -= 1
            if d == 0:
                return i + 1
        i += 1
    raise ValueError('unbalanced ' + o)


def _split_top(s, sep):
    """split s at sep outside brackets and strings"""
    out, d, b, i = [], 0, 0, 0
    while i < len(s):
        ch = s[i]
        if ch in '"\'':
            i = _skip_str(s, i); continue
        if ch in '([':
            d += 1
        elif ch in ')]':
            d -= 1
        elif ch == sep and d == 0:
            out.append(s[b:i]); b = i + 1
        i += 1
    out.append(s[b:])
    return out


def _find_if(v):
    """(start, end) of the first if( ... ) in a value, or None"""
    m = re.search(r'(?<![\w-])if\(', v)
    if not m:
        return None
    return m.start(), _close(v, m.end() - 1)


def _parse_if(body):
    """the inside of if(...) -> [(cond, value)], else value"""
    arms = [a.strip() for a in _split_top(body, ';')]
    arms = [a for a in arms if a]
    *br, last = arms
    if not last.startswith('else'):
        raise Unhandled('if() without else')
    other = last.split(':', 1)[1].strip()
    out = []
    for a in br:
        parts = _split_top(a, ':')
        out.append((parts[0].strip(), ':'.join(parts[1:]).strip()))
    return out, other


# --- conditions ---

_TOK = re.compile(r'\s*(style\((?:[^()]|\([^()]*\))*\)|and\b|or\b|not\b|\(|\))')


def _cond_tokens(c):
    toks, i = [], 0
    c = c.strip()
    while i < len(c):
        m = _TOK.match(c, i)
        if not m:
            raise Unhandled(f'condition {c!r}')
        toks.append(m.group(1)); i = m.end()
        while i < len(c) and c[i].isspace():
            i += 1
    return toks


def _query(q):
    """style(--f: v) / style(--f > v) -> (flag, op, value)"""
    inner = q[len('style('):-1].strip()
    m = re.fullmatch(r'--([\w-]+)\s*(:|>=|<=|>|<)\s*(.+)', inner)
    if not m:
        raise Unhandled(f'query {q!r}')
    return m.group(1), m.group(2), m.group(3).strip()


def cond_flags(c):
    return [_query(t)[0] for t in _cond_tokens(c) if t.startswith('style(')]


def _num(v):
    return re.fullmatch(r'[-+]?(\d+\.?\d*|\.\d+)(e[-+]?\d+)?', v, re.I) is not None


def cond_arith(c):
    """a condition as a 0/1 expression"""
    toks = _cond_tokens(c)
    pos = 0

    def atom():
        nonlocal pos
        t = toks[pos]; pos += 1
        if t == 'not':
            return f'(1 - {atom()})'
        if t == '(':
            e = expr()
            assert toks[pos] == ')'; pos += 1
            return e
        f_, op, v = _query(t)
        if not _num(v):
            raise Unhandled(f'non-numeric query {t!r}')
        x = f'var(--{f_})'
        return {':': f'(1 - sign(abs({x} - {v})))',
                '>': f'sign(max(0, {x} - {v}))', '<': f'sign(max(0, {v} - {x}))',
                '>=': f'(1 - sign(max(0, {v} - {x})))', '<=': f'(1 - sign(max(0, {x} - {v})))'}[op]

    def expr():
        nonlocal pos
        e = atom()
        while pos < len(toks) and toks[pos] in ('and', 'or'):
            op = toks[pos]; pos += 1
            r = atom()
            e = f'({e} * {r})' if op == 'and' else f'min(1, {e} + {r})'
        return e

    e = expr()
    if pos != len(toks):
        raise Unhandled(f'condition {c!r}')
    return e


# --- values ---

def _numeric_value(v):
    """a branch value usable in arithmetic: (expression, unit) or None"""
    v = v.strip()
    if _num(v):
        return v, ''
    m = re.fullmatch(r'([-+]?(?:\d+\.?\d*|\.\d+))(%|px|deg|rad|s|ms)', v)
    if m:
        return v, m.group(2)
    # math of numbers and var()s: no other identifiers, no units
    names = re.findall(r'[A-Za-z_][\w-]*(?=\()', v)
    rest = re.sub(r'var\(--[\w-]+\)', '0', v)
    rest = re.sub(r'\b(' + '|'.join(MATH) + r')\(', '(', rest)
    if all(n in MATH for n in names) and re.fullmatch(r'[-+*/().,\s\deE]*', rest) and not re.search(r'\d[a-df-zA-DF-Z%]', rest):
        return v, ''
    return None


def _minus(a, b):
    """a - b, folded when both are numbers with one unit"""
    ma, mb = (re.fullmatch(r'([-+]?(?:\d+\.?\d*|\.\d+))([a-z%]*)', x) for x in (a, b))
    if ma and mb and ma.group(2) == mb.group(2):
        return f'{float(ma.group(1)) - float(mb.group(1)):.10g}{ma.group(2)}'
    return f'({a} - {b})'


def if_arith(arms, other):
    vals = [_numeric_value(v) for _, v in arms] + [_numeric_value(other)]
    if any(x is None for x in vals):
        return None
    units = {u for _, u in vals if u}
    if len(units) > 1:
        return None
    unit = units.pop() if units else ''
    # (a value that isn't a plain number or dimension goes in parentheses: k * (a + b))
    fix = lambda e, u: e + unit if unit and not u and _num(e) and float(e) == 0 else e if u or _num(e) else f'({e})'
    # (a switch: every condition style(--f: n), one --f, distinct n: the branches exclude each other, so a sum,
    # each condition written once: else + sum of k * (v - else); else 0 drops it. Half the nested form's size)
    qs = [_query(c.strip()) if re.fullmatch(r'style\(--[\w-]+:\s*[-+]?(\d+\.?\d*|\.\d+)\)', c.strip()) else None for c, _ in arms]
    if all(qs) and len({f for f, _, _ in qs}) == 1 and len({float(v) for _, _, v in qs}) == len(qs) and all(op == ':' for _, op, _ in qs):
        el = fix(*vals[-1])
        zero = _num(el) and float(el) == 0 or (unit and re.fullmatch(r'0+(\.0*)?' + re.escape(unit), el))
        terms = []
        for (c, _), (ve, vu) in zip(arms, vals[:-1]):
            d = fix(ve, vu) if zero else _minus(fix(ve, vu), el)
            if _num(d) and float(d) == 0:
                continue
            k = cond_arith(c)
            terms.append(k if _num(d) and float(d) == 1 else f'{k} * {d}')
        if not terms:
            return el
        return f"calc({' + '.join(([] if zero else [el]) + terms)})"
    e = fix(*vals[-1])
    for (c, _), (ve, vu) in zip(reversed(arms), reversed(vals[:-1])):
        k = cond_arith(c)
        e = f'({k} * {fix(ve, vu)} + (1 - {k}) * {e})'
    return f'calc{e}' if e.startswith('(') else e


def _kind(flags, cfg=GAME):
    def k(f):
        for kind, pat in (('parent', cfg.parent), ('own', cfg.own), ('always', cfg.always)):
            if re.fullmatch(pat, f):
                return kind
        return None
    ks = {k(f) for f in flags}
    if len(ks) > 1 and all(re.fullmatch(cfg.always, f) for f in flags):
        return 'always'
    return ks.pop() if len(ks) == 1 else None


# --- one declaration -> fallback rules (text, the selector given) ---

_QRY = re.compile(r'style\((?:[^()]|\([^()]*\))*\)')


def _suffix(sel, suf):
    """each of sel's selectors with suf on its last compound (before a pseudo-element or :hover)"""
    out = []
    for x in _split_top(sel, ','):
        x = x.strip()
        m = re.search(r'(::?[\w-]+)+$', x)
        out.append(x[:m.start()] + suf + m.group(0) if m else x + suf)
    return ','.join(out)


def _ranges(sel, cond, cfg):
    """cond with each range query (style(--f < v)) a helper's style(--ffr<n>: 1), the helper declared on
    cfg.range_host(sel); the helpers' declarations as rules"""
    decls = []

    def one(m):
        q = m.group(0)
        f_, op, v = _query(q)
        if op == ':':
            return q
        if cfg.range_host is None:
            raise Unhandled(f'range query {q} in a container query (Firefox 162 has none)')
        h = cfg.helpers.setdefault(q.replace(' ', ''), f'ffr{len(cfg.helpers)}')
        host = cfg.range_host(sel)
        if (host, h) not in cfg.hosts:
            cfg.hosts.add((host, h))
            decls.append(f'{host}{{--{h}:{cond_arith(q)}}}')
        return f'style(--{h}: 1)'
    return _QRY.sub(one, cond), decls


def helpers_css(cfg):
    """the range helpers' registrations (a block of their own, Firefox's)"""
    return ''.join(f"@property --{h}{{syntax:'<integer>';inherits:true;initial-value:0}}" for h in cfg.helpers.values())


def fallback(sel, prop, val, cfg=GAME):
    """fallback CSS for `sel{prop: val}`, val holding if()s; raises Unhandled"""
    # numeric if()s anywhere in the value: replace each by arithmetic
    v, keyed = val, None
    while True:
        se = _find_if(v)
        if not se:
            break
        s, e = se
        arms, other = _parse_if(v[s + 3:e - 1])
        ar = None if not prop.startswith('--') and NONNUM.fullmatch(prop) and 'var(' in v[s:e] else if_arith(arms, other)
        if ar is None:
            keyed = (s, e, arms, other)
            break
        v = v[:s] + ar + v[e:]
    if keyed is None:
        return f'{sel}{{{prop}:{v}}}'
    s, e, arms, other = keyed
    if _find_if(v[e:]):
        raise Unhandled('two keyword if()s in one value')
    put = lambda x: v[:s] + x + v[e:]
    variants = cfg.rewrite(sel) if cfg.rewrite else None
    if variants:                       # own flags the parent holds in another form: one variant each, the parent kind
        out = []
        for vsel, conds in variants:
            def sub(m):
                f_, op, x = _query(m.group(0))
                return f'({conds[f_](op, x)})' if f_ in conds else m.group(0)
            varms = [(_QRY.sub(sub, c), x) for c, x in arms]
            rest = [f for c, _ in varms for f in cond_flags(c) if f not in conds]
            if rest and _kind(rest, cfg) != 'parent':
                raise Unhandled(f'rewritten, but flags {rest} are not the parent kind')
            out.append(_parent(vsel, prop, put, varms, other, cfg))
        return ''.join(out)
    flags = [f for c, _ in arms for f in cond_flags(c)]
    kind = _kind(flags, cfg)
    sp = SPECIAL.get((prop, tuple(flags)))
    if sp:
        return f'{sel}{{{prop}:{put(sp(arms, other))}}}'
    if kind == 'always':
        return f'{sel}{{{prop}:{put(arms[0][1])}}}'
    if kind == 'parent':
        return _parent(sel, prop, put, arms, other, cfg)
    if kind == 'own':
        kids = ','.join(x.strip() + '>*' for x in _split_top(sel, ','))
        out = []
        for c, x in reversed(arms):
            if (prop, put(x).strip()) not in OWN_MOVES:
                raise Unhandled(f'own flag, {prop}: {put(x)} not movable to the children')
            out.append(f'@container {c}{{{kids}{{{prop}:{put(x).strip()} !important}}}}')
        return ''.join(out)
    raise Unhandled(f'keyword if() on flags {flags}')


def _parent(sel, prop, put, arms, other, cfg):
    """the else value, then each branch as a style() container rule, last first (the first match wins)"""
    out, pre = [f'{sel}{{{prop}:{put(other)}}}'], []
    for c, x in reversed(arms):
        c, d = _ranges(sel, c, cfg)
        pre += d
        out.append(f'@container {c}{{{sel}{{{prop}:{put(x)}}}}}')
    return ''.join(pre + out)


# --- the stylesheet ---

def _rules(css, i, end, out, ctx, stats, cfg=GAME):
    """copy css[i:end] to out, a fallback block after each rule with an if() declaration"""
    while i < end:
        ch = css[i]
        if css.startswith('/*', i):
            j = css.index('*/', i) + 2; out.append(css[i:j]); i = j; continue
        if ch in ' \t\r\n}':
            out.append(ch); i += 1; continue
        # a prelude up to { or ; (at-rules without a block)
        j = i
        while j < end and css[j] not in '{;':
            if css[j] in '"\'':
                j = _skip_str(css, j)
            elif css[j] == '(':
                j = _close(css, j)
            elif css.startswith('/*', j):
                j = css.index('*/', j) + 2
            else:
                j += 1
        if j >= end or css[j] == ';':
            out.append(css[i:j + 1]); i = j + 1; continue
        pre = css[i:j]
        k = _close(css, j, '{', '}')
        body = css[j + 1:k - 1]
        p = pre.strip()
        if p.startswith('@') and re.match(r'@(container|media|supports|layer)\b', p):
            out.append(css[i:j + 1])
            _rules(css, j + 1, k - 1, out, ctx + [p], stats, cfg)
            out.append('}')
        elif p.startswith('@'):
            out.append(css[i:k])          # @keyframes, @property, @font-face: as they are
        else:
            out.append(css[i:k])
            fb = []
            if 'if(' in body:
                for d in _split_top(body, ';'):
                    if ':' not in d or not re.search(r'(?<![\w-])if\(', d):
                        continue
                    prop, val = d.split(':', 1)
                    prop = prop.strip()
                    try:
                        fb.append(fallback(p, prop, val.strip(), cfg))
                        stats['ok'] += 1
                    except Unhandled as ex:
                        stats['bad'].append(f'{" ".join(ctx)} {p} {{{prop}: {val.strip()[:120]}}}: {ex}')
            if fb:
                out.append(SUPPORTS + '{' + ''.join(fb) + '}')
        i = k
    return out


def add(css, strict=True, kinds=GAME):
    """css with every if()'s Firefox fallback; strict: raise if one has none. kinds: another page's flags (Kinds)"""
    stats = {'ok': 0, 'bad': []}
    out = ''.join(_rules(css, 0, len(css), [], [], stats, kinds))
    if kinds.helpers:
        out += '\n' + SUPPORTS + '{' + helpers_css(kinds) + '}'
    kinds.helpers, kinds.hosts = {}, set()
    if stats['bad'] and strict:
        raise SystemExit('ffcompat: no Firefox fallback for\n  ' + '\n  '.join(stats['bad']))
    add.stats = stats
    return out


if __name__ == '__main__':
    html = open(sys.argv[1]).read()
    css = ''.join(re.findall(r'<style[^>]*>(.*?)</style>', html, re.S))
    if SUPPORTS in css:
        print('already has fallbacks'); sys.exit(0)
    res = add(css, strict=False)
    st = add.stats
    print(f'{st["ok"]} declarations with a fallback, {len(st["bad"])} without; +{len(res) - len(css)} bytes')
    for b in st['bad']:
        print('  ', b)
    sys.exit(1 if st['bad'] else 0)
