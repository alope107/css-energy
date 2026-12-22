#!/usr/bin/env python3
"""cssdiff.py: what changed in a build's generated CSS, section by section (shared/README.md#cssdiff).

  python3 shared/py/cssdiff.py A.html B.html [--html report.html] [--top 12] [--all]
  python3 shared/py/cssdiff.py --project css-fps --refs main css-fps-spin-fix [--html report.html]
  python3 shared/py/cssdiff.py --project css-physics --refs main...physics-hypot-fix   # A = the merge base

Each side is a page with its linked stylesheets (as csslabel.py's outline reads them), or a .css file. Rules are
matched by sheet, enclosing at-rules and selector (a repeated selector by content, then in order); a rule on one side
only whose body matches a rule on the other side with a similar name is a rename. Each change (a rule added, removed
or renamed, a declaration added, removed or changed) gets a signature: what was edited, its digits abstracted. Changes
with the same signature are one family ("--p{0..7}_{8..15}di in 64 rules: {+calc(+}1 * hypot(…){+)+}"), so a
one-line generator change reads as one entry, not 400. A change that only renames identifiers is filed under the
rename's shape (`--q0x` → `--wq0x`: `w` inserted after `--`), whatever it touches.

Prints a summary paragraph, the sections table (rules, declarations, bytes raw and gzip, brotli when the module is
installed; sections matched by title, then by content) and the largest families; --html writes the full report
(collapsible sections and families, old and new side by side). --refs builds each ref in a temporary worktree
(git worktree add --detach, removed afterwards) with the project's build command (PROJECTS below; --build and --out
override), cached by tree hash under --cache (default $CSSDIFF_CACHE, else $TMPDIR/cssdiff).
Exit 0 whether or not anything differs (a report, not a check); --exit-code exits 1 when the CSS differs.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from difflib import SequenceMatcher

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import csslabel  # noqa: E402

try:
    import brotli  # optional: pip install brotli
except ImportError:
    brotli = None

# ---------------------------------------------------------------------------------------------- reading a build

PROJECTS = {   # what each project's build writes, built as its Makefile does (without make: no node_modules needed)
    'css-fps': ('css-fps', 'PLAIN=1 python3 src/build.py out/cascade.html', 'out/cascade.html'),
    # one count, readable names (minified names renumber on any change), CSS inline
    'css-physics': ('css-physics', 'COUNTS=16 PLAIN=1 python3 src/build3d.py out/cssdiff.html', 'out/cssdiff.html'),
    'js-minus-js': ('js-minus-js', 'mkdir -p build && python3 compiler/mkimage.py tests/fizz.js build/ccimg.json'
                    ' && UI=1 python3 machine/gen_css.py build/ccimg.json build/js_in_css.xhtml', 'build/js_in_css.xhtml'),
}


def sheets(path):
    """[(name, css)]: a page's <style> elements and linked stylesheets, in the page's order (as csslabel's outline)."""
    text = open(path, encoding='utf-8', errors='replace').read()
    if path.endswith('.css'):
        return [(os.path.basename(path), text)]
    out = []
    linked = csslabel.linked(path, text)
    if not linked or '<style' in text:
        blocks = csslabel._styles(text)
        for k, css in enumerate(blocks):
            out.append((f'<style>{"#" + str(k + 1) if len(blocks) > 1 else ""}', css.replace('<![CDATA[', '').replace(']]>', '')))
    base = os.path.dirname(path)
    for p in linked:
        out.append((os.path.relpath(p, base), open(p, encoding='utf-8', errors='replace').read()))
    return out


# ---------------------------------------------------------------------------------------------- parsing

_SPECIAL = re.compile(r'/\*|["\'(){};]')
_STRING = {'"': re.compile(r'"(?:[^"\\\n]|\\.)*"?', re.S), "'": re.compile(r"'(?:[^'\\\n]|\\.)*'?", re.S)}
_LABEL = re.compile(r'/\* (===|---) (.*?) \1')
_COMMENT = re.compile(r'/\*.*?\*/', re.S)
GROUPING = ('@media', '@container', '@supports', '@layer', '@scope', '@starting-style', '@document', '@-moz-document')


def norm(s):
    """Comments out, whitespace collapsed, no spaces inside parentheses or around commas."""
    if '/*' in s:
        s = _COMMENT.sub(' ', s)
    s = ' '.join(s.split())
    return s.replace('( ', '(').replace(' )', ')').replace(' ,', ',').replace(', ', ',')


class Section:
    __slots__ = ('sheet', 'title', 'occ', 'groups', 'size', 'text', 'nrules', 'ndecls', 'gsize')

    def __init__(self, sheet, title, occ):
        self.sheet, self.title, self.occ = sheet, title, occ
        self.groups, self.size, self.text, self.nrules, self.ndecls = [], 0, [], 0, 0
        self.gsize = Counter()

    @property
    def name(self):
        return self.title + (f' ({self.occ + 1})' if self.occ else '')


class Rule:
    __slots__ = ('sheet', 'sec', 'grp', 'ctx', 'sel', 'decls', 'body', 'size')

    def __init__(self, sheet, sec, grp, ctx, sel, decls, size):
        self.sheet, self.sec, self.grp, self.ctx, self.sel, self.decls, self.size = sheet, sec, grp, ctx, sel, decls, size
        self.body = ';'.join(f'{n}:{v}' for n, v in decls)

    @property
    def key(self):
        return (self.sheet, self.ctx, self.sel)

    def where(self):
        return ' '.join(self.ctx + (self.sel,))


class Parsed:
    """A build's CSS: its sections (each with its groups) and its rules, in order."""

    def __init__(self, path_or_sheets, label=None):
        self.label = label or (path_or_sheets if isinstance(path_or_sheets, str) else 'css')
        items = sheets(path_or_sheets) if isinstance(path_or_sheets, str) else path_or_sheets
        self.sections, self.rules, self.raw = [], [], []
        for name, css in items:
            _Parser(self, name, css).run()
            self.raw.append(css)

    def size(self):
        return sum(len(c.encode()) for c in self.raw)


class _Parser:
    def __init__(self, out, sheet, css):
        self.out, self.sheet, self.css = out, sheet, css
        self.occ = Counter(s.title for s in out.sections if s.sheet == sheet)
        self.sec = self._new_section('(before the first section)', 0)
        self.grp, self.mark, self.gmark = '', 0, 0

    def _new_section(self, title, pos):
        s = Section(self.sheet, title, self.occ[title])
        self.occ[title] += 1
        self.out.sections.append(s)
        return s

    def _close(self, pos):
        piece = self.css[self.mark:pos]
        self.sec.size += len(piece.encode())
        self.sec.text.append(piece)
        self.sec.gsize[self.grp] += len(self.css[self.gmark:pos].encode())
        self.mark = self.gmark = pos

    def run(self):
        end = self.block_list(0, ())
        self._close(len(self.css))
        return end

    def label(self, start, end):
        m = _LABEL.match(self.css, start, end)
        if not m:
            return
        if m.group(1) == '===':
            self._close(start)
            self.sec, self.grp = self._new_section(m.group(2), start), ''
        else:
            self.sec.gsize[self.grp] += len(self.css[self.gmark:start].encode())
            self.gmark, self.grp = start, m.group(2)
            self.sec.groups.append(self.grp)

    def seek(self, i, labels=False):
        """The next '{', ';' or '}' outside parentheses, strings and comments: (position, char), or (len, '')."""
        css, depth, fresh = self.css, 0, labels
        while True:
            m = _SPECIAL.search(css, i)
            if not m:
                return len(css), ''
            j, c = m.start(), m.group()
            if fresh and css[i:j].strip():
                fresh = False
            if c == '/*':
                k = css.find('*/', j + 2)
                k = len(css) if k < 0 else k + 2
                if fresh and css.startswith(('/* ===', '/* ---'), j):
                    self.label(j, k)
                i = k
            elif c in '"\'':
                i = _STRING[c].match(css, j).end()
                fresh = False
            elif c == '(':
                depth, i, fresh = depth + 1, j + 1, False
            elif c == ')':
                depth, i = max(0, depth - 1), j + 1
            elif depth:
                i = j + 1
            else:
                return j, c

    def block_list(self, i, ctx):
        """Statements until the closing '}' (or the end): rules recorded, group rules recursed into."""
        while True:
            j, c = self.seek(i, labels=True)
            if c in ('', '}'):
                return j + 1
            if c == ';':     # an at-statement (@import, @layer a, b;) or junk: nothing to match
                i = j + 1
                continue
            prelude = norm(self.css[i:j])
            if prelude.startswith(GROUPING):
                i = self.block_list(j + 1, ctx + (prelude,))
                continue
            decls, k = self.body(j + 1)
            self.out.rules.append(Rule(self.sheet, len(self.out.sections) - 1, self.grp, ctx, prelude, decls, k - i))
            self.sec.nrules += 1
            self.sec.ndecls += len(decls)
            i = k

    def body(self, i):
        """[(name, value)] up to the closing '}' and the position after it; a nested block's declarations are named
        'prelude › name' (keyframes, nesting)."""
        decls, seen = [], Counter()

        def add(name, value):
            seen[name] += 1
            decls.append((name + (f' #{seen[name]}' if seen[name] > 1 else ''), value))
        while True:
            j, c = self.seek(i)
            if c == '{':
                pre = norm(self.css[i:j])
                inner, k = self.body(j + 1)
                for n, v in inner or [('', '')]:
                    add(f'{pre} › {n}', v)
                i = k
                continue
            text = self.css[i:j]
            if text.strip():
                n, sep, v = text.partition(':')
                add(norm(n), norm(v) if sep else '')
            if c in ('}', ''):
                return decls, j + 1
            i = j + 1


# ---------------------------------------------------------------------------------------------- tokens and signatures

_TOK = re.compile(r'\s*(--[\w-]+|[#.@]?-?[A-Za-z_][\w-]*|\d*\.?\d+(?:e[+-]?\d+)?%?|"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'|\S)')
_IDENT = re.compile(r'--[\w-]+|[#.@]?-?[A-Za-z_][\w-]*')
_NUMBER = re.compile(r'(?:\d+(?:\.\d+)?|\.\d+)(?:e[+-]?\d+)?')
_RUN = re.compile(r'\d+')
SLOT = '\x00'


def tokens(s):
    """[(raw with its leading space, token)]"""
    return [(m.group(0), m.group(1)) for m in _TOK.finditer(s)]


def _digits(tok):
    """A number token's number, or an identifier's digit runs (--p3_8e2x: 3, 8, 2)."""
    return _NUMBER if tok[:1].isdigit() or (tok[:1] == '.' and tok[1:2].isdigit()) else _RUN


def abstract(tok):
    return _digits(tok).sub(SLOT, tok)


def digit_runs(tok):
    return _digits(tok).findall(tok)


def is_ident(t):
    return bool(_IDENT.fullmatch(t))


def rename_shape(a, b):
    """'--q0x' → '--wq0x': the shared prefix's last two characters, what was taken out and what was put in, digits
    abstracted: ('--', '', 'w')."""
    if abstract(a) == abstract(b):    # only digits differ
        return ('#', abstract(a), '')
    p = len(os.path.commonprefix([a, b]))
    s = len(os.path.commonprefix([a[p:][::-1], b[p:][::-1]]))
    return (a[max(0, p - 2):p], abstract(a[p:len(a) - s]), abstract(b[p:len(b) - s]))


def abs_text(s):
    return '\x01'.join(abstract(t) for _, t in tokens(s))


def shape_text(shape):
    ctx, old, new = (x.replace(SLOT, 'n') for x in shape)
    if ctx == '#':
        return f'renumbered {old}'
    where = f' after `{ctx}`' if ctx else ' at the start'
    if not old:
        return f'`{new}` inserted{where}'
    if not new:
        return f'`{old}` removed{where}'
    return f'`{old}` → `{new}`{where}'


class Change:
    """One edit: kind is 'rule+', 'rule-', 'rule~' (renamed, same body), 'decl+', 'decl-', 'decl~' or 'order'."""
    __slots__ = ('kind', 'ra', 'rb', 'old', 'new', 'sig', 'renames', 'ops', 'ta', 'tb', 'sec', 'fam')

    def __init__(self, kind, ra, rb, old, new):
        self.kind, self.ra, self.rb, self.old, self.new = kind, ra, rb, old, new
        self.renames = []
        self.ta, self.tb = tokens(old), tokens(new)
        ca, cb = [t for _, t in self.ta], [t for _, t in self.tb]
        self.ops = [op for op in SequenceMatcher(None, ca, cb, autojunk=False).get_opcodes() if op[0] != 'equal']
        self.sig = self._signature(ca, cb)

    def _signature(self, ca, cb):
        if self.kind in ('rule~', 'decl~') and self.ops:
            pure = all(tag == 'replace' and i2 - i1 == j2 - j1 for tag, i1, i2, j1, j2 in self.ops)
            pairs = [(ca[i], cb[j]) for tag, i1, i2, j1, j2 in self.ops for i, j in zip(range(i1, i2), range(j1, j2))] if pure else []
            if pairs and all(is_ident(a) and is_ident(b) for a, b in pairs):
                self.renames = pairs
                return ('renames', tuple(sorted({rename_shape(a, b) for a, b in pairs})))
        r = self.rb or self.ra
        if self.kind in ('rule+', 'rule-'):
            at = r.sel.split()[0] if r.sel.startswith('@') else ''
            # rules added or removed together: by selector shape (a registration, keyframes: by kind) and which
            # properties they declare (a registration: its whole body)
            sel = at if at in ('@property', '@keyframes', '@font-face') else abs_text(r.sel)
            body = abs_text(r.body) if at == '@property' else tuple(sorted({abs_text(n) for n, _ in r.decls}))
            return (self.kind, r.sheet, tuple(abs_text(c) for c in r.ctx), sel, body)
        ops = tuple((tag, tuple(abstract(t) for t in ca[i1:i2]), tuple(abstract(t) for t in cb[j1:j2]))
                    for tag, i1, i2, j1, j2 in self.ops)
        name = abs_text((self.new if self.kind == 'decl+' else self.old).split(':', 1)[0])
        if self.kind in ('decl+', 'decl-'):
            return (self.kind, abs_text(self.new if self.kind == 'decl+' else self.old))
        return (self.kind, name, ops)


# ---------------------------------------------------------------------------------------------- matching

def _pair_lists(la, lb):
    """Pair two lists of rules with one key: equal bodies first (in order), then the rest in order."""
    if len(la) == len(lb):
        return list(zip(la, lb)), [], []
    sm = SequenceMatcher(None, [r.body for r in la], [r.body for r in lb], autojunk=False)
    pairs, ua, ub = [], [], []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            pairs += zip(la[i1:i2], lb[j1:j2])
        else:
            n = min(i2 - i1, j2 - j1)
            pairs += zip(la[i1:i1 + n], lb[j1:j1 + n])
            ua += la[i1 + n:i2]
            ub += lb[j1 + n:j2]
    return pairs, ua, ub


def _similar(a, b):
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def _name_part(sel):
    return sel.split(None, 1)[1] if sel.startswith('@') and ' ' in sel else sel


def _pair_decls(da, db):
    """Removed and added declarations of one rule paired as renamed where the names are similar: [(a, b)], rest."""
    ra = [d for d in da if d[0] not in dict(db)]
    rb = [d for d in db if d[0] not in dict(da)]
    pairs = []
    if ra and rb and len(ra) * len(rb) <= 40000:
        used = set()
        for a in ra:
            best, bs = None, 0.6
            for k, b in enumerate(rb):
                if k in used:
                    continue
                s = _similar(a[0], b[0]) * 0.6 + (1.0 if a[1] == b[1] else _similar(a[1][:300], b[1][:300])) * 0.4
                if s > bs:
                    best, bs = k, s
            if best is not None:
                used.add(best)
                pairs.append((a, rb[best]))
        ra = [a for a in ra if a not in {p[0] for p in pairs}]
        rb = [b for k, b in enumerate(rb) if k not in used]
    return pairs, ra, rb


CANON = r'--zn\d+'   # cssgraph's shared names (lower(): numbered in declaration order, so one more renumbers the rest)


def _local_keys(decls, pat):
    """{name: key} for the shared names a rule declares: the value with the local names it reads replaced by their
    own keys (other names stay as they are), so a name renumbered but computed the same way keeps its key."""
    defs = {}
    for n, v in decls:
        if pat.fullmatch(n):
            defs.setdefault(n, v)
    memo = {}
    for start in defs:
        stack, seen = [start], set()
        while stack:
            name = stack[-1]
            deps = [m.group() for m in pat.finditer(defs[name]) if m.group() in defs and m.group() not in memo
                    and m.group() != name and m.group() not in seen]
            if deps:
                seen.add(name)
                stack += deps
                continue
            stack.pop()
            if name not in memo:
                memo[name] = pat.sub(lambda m: '{' + memo[m.group()] + '}' if m.group() in memo else m.group(), defs[name])
    return {n: hashlib.sha1(k.encode()).hexdigest()[:12] for n, k in memo.items()}


def canonicalize(pairs, pattern=CANON):
    """cssgraph's lowering numbers its shared names (--zn0 …) in declaration order across the stylesheet and reuses
    them rule by rule, so one more name renumbers every later one. In each pair of matched rules, rename the names A's
    rule declares to B's where B's rule computes the same thing (same value once the local names it reads are
    resolved); a name a rule reads but doesn't declare (inherited) is renamed where every rule that declares it renamed
    it the same way. Returns the number of declarations renamed."""
    if not pattern:
        return 0
    pat = re.compile(pattern + r'(?![\w-])')
    plans, votes = [], defaultdict(set)
    for ra, rb in pairs:
        if ra.body == rb.body or not pat.search(ra.body):
            continue
        ka, kb = _local_keys(ra.decls, pat), _local_keys(rb.decls, pat)
        byb = defaultdict(list)
        for n, k in kb.items():
            byb[k].append(n)
        ren = {}
        for n, k in ka.items():
            if byb.get(k):
                ren[n] = byb[k].pop(0)
        # The rest (computed differently, or reading one that is) keep their numbers, marked _A where B's rule uses
        # the name for something else: compared as the same name, they paired unrelated values. (Pairing them in
        # declaration order did too.)
        for n in ka:
            if n not in ren and n in kb:
                ren[n] = n + '_A'
        for n in ka:
            votes[n].add(ren.get(n, n))
        plans.append((ra, set(ka), ren))
    inherited = {n: next(iter(v)) for n, v in votes.items() if len(v) == 1}
    moved = 0
    for ra, local, ren in plans:
        sub = lambda m: ren.get(m.group(), m.group()) if m.group() in local else inherited.get(m.group(), m.group())
        decls = [(pat.sub(sub, n), pat.sub(sub, v)) for n, v in ra.decls]
        if decls != ra.decls:
            ra.decls = decls
            ra.body = ';'.join(f'{n}:{v}' for n, v in decls)
            moved += sum(a != b and not b.endswith('_A') for a, b in ren.items())
    return moved


class Diff:
    def __init__(self, A: Parsed, B: Parsed, canon=CANON):
        self.A, self.B = A, B
        self.changes = []
        self.pairs = []          # (ra, rb) matched rules
        self.canon_pattern = canon
        self._match_rules()
        self._match_sections()
        self._families()

    def _match_rules(self):
        ka, kb = defaultdict(list), defaultdict(list)
        for r in self.A.rules:
            ka[r.key].append(r)
        for r in self.B.rules:
            kb[r.key].append(r)
        gone, new = [], []
        for k, la in ka.items():
            p, ua, ub = _pair_lists(la, kb.get(k, []))
            self.pairs += p
            gone += ua
            new += ub
        new += [r for k, lb in kb.items() if k not in ka for r in lb]
        # renamed rules: same sheet, enclosing at-rules and body, a similar selector
        bucket = defaultdict(list)
        for r in gone:
            bucket[(r.sheet, r.ctx, r.body)].append(r)
        renamed, still_new = [], []
        for r in new:
            cand = bucket.get((r.sheet, r.ctx, r.body))
            best = None
            if cand:
                scored = [(_similar(_name_part(a.sel), _name_part(r.sel)), i) for i, a in enumerate(cand[:200])]
                s, i = max(scored)
                if s >= 0.7:
                    best = cand.pop(i)
            if best:
                renamed.append((best, r))
            else:
                still_new.append(r)
        gone, new = [r for lst in bucket.values() for r in lst], still_new
        self.canon = canonicalize(self.pairs, self.canon_pattern)
        ch = self.changes
        for a, b in renamed:
            ch.append(Change('rule~', a, b, a.sel, b.sel))
            self.pairs.append((a, b))
        for a, b in self.pairs:
            if a.body == b.body:
                continue
            if sorted(a.decls) == sorted(b.decls):
                ch.append(Change('order', a, b, ', '.join(n for n, _ in a.decls)[:200], ', '.join(n for n, _ in b.decls)[:200]))
                continue
            da, db = dict(a.decls), dict(b.decls)
            for n, v in a.decls:
                if n in db and db[n] != v:
                    ch.append(Change('decl~', a, b, f'{n}:{v}', f'{n}:{db[n]}'))
            dp, ra, rb = _pair_decls(a.decls, b.decls)
            for (na, va), (nb, vb) in dp:
                ch.append(Change('decl~', a, b, f'{na}:{va}', f'{nb}:{vb}'))
            for n, v in ra:
                ch.append(Change('decl-', a, b, f'{n}:{v}', ''))
            for n, v in rb:
                ch.append(Change('decl+', a, b, '', f'{n}:{v}'))
        for r in gone:
            ch.append(Change('rule-', r, None, f'{r.sel}{{{r.body}}}', ''))
        for r in new:
            ch.append(Change('rule+', None, r, '', f'{r.sel}{{{r.body}}}'))
        self.renamed = len(renamed)

    def _match_sections(self):
        """B's section for each of A's (None if A's has no match): by sheet and title (and occurrence), then by the
        rules they hold (renamed sections)."""
        sa, sb = self.A.sections, self.B.sections
        byname = {(s.sheet, s.title, s.occ): k for k, s in enumerate(sb)}
        self.a2b = {}
        for k, s in enumerate(sa):
            if (s.sheet, s.title, s.occ) in byname:
                self.a2b[k] = byname[(s.sheet, s.title, s.occ)]
        taken = set(self.a2b.values())
        votes = Counter((a.sec, b.sec) for a, b in self.pairs if a.sec not in self.a2b and b.sec not in taken)
        for (ka, kb), n in votes.most_common():
            if ka in self.a2b or kb in taken:
                continue
            if n >= 0.5 * max(sa[ka].nrules, sb[kb].nrules, 1):
                self.a2b[ka] = kb
                taken.add(kb)
        self.b2a = {v: k for k, v in self.a2b.items()}
        for c in self.changes:   # the section a change is filed under: B's, or A's for a rule only A has
            c.sec = ('b', c.rb.sec) if c.rb else (('b', self.a2b[c.ra.sec]) if c.ra.sec in self.a2b else ('a', c.ra.sec))

    def _families(self):
        """Changes with one signature are a family; changes that only rename identifiers are one family per
        connected set of rename shapes (a renumbering joins only with renumberings); then families of one kind whose
        signatures differ only in a letter or two (--q0x, --q0y) merge."""
        parent = {}

        def find(x):
            while parent.setdefault(x, x) != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        keys = {}
        for c in self.changes:
            if c.sig[0] == 'renames':
                shapes = [sh for sh in c.sig[1] if sh[0] != '#'] or list(c.sig[1])
                for sh in shapes[1:]:
                    parent[find(sh)] = find(shapes[0])
                keys[id(c)] = shapes[0]
        fam = defaultdict(list)
        for c in self.changes:
            fam[('renames', find(keys[id(c)])) if id(c) in keys else c.sig].append(c)
        # letter-only differences: bucket by the signature with letters masked, then join those within 2 letters
        buckets = defaultdict(list)
        for sig, f in fam.items():
            r = repr(sig)
            buckets[(f[0].kind, sig[0] == 'renames', re.sub('[A-Za-z]', 'a', r))].append((r, f))
        merged = []
        for (kind, ren, _), lst in buckets.items():
            if ren or kind in ('rule+', 'rule-', 'rule~'):
                merged += [f for _, f in lst]
                continue
            clusters = []
            for r, f in lst:
                for cl in clusters:
                    if sum(x != y for x, y in zip(cl[0], r)) <= 2:
                        cl[1].extend(f)
                        break
                else:
                    clusters.append((r, list(f)))
            merged += [f for _, f in clusters]
        self.families = sorted(merged, key=lambda f: (-len(f), -abs(_bytes(f))))
        for k, f in enumerate(self.families):
            for c in f:
                c.fam = k

    # ------------------------------------------------------------------ tables

    def section_rows(self):
        """One row per section of either side: dict(name, status, a, b, changes...)."""
        rows = []
        sa, sb = self.A.sections, self.B.sections
        per = defaultdict(list)
        for c in self.changes:
            per[c.sec].append(c)
        order = [('b', k) for k in range(len(sb))]
        # A's unmatched sections, after the B section that follows them
        for k, s in enumerate(sa):
            if k not in self.a2b:
                nxt = next((('b', self.a2b[j]) for j in range(k + 1, len(sa)) if j in self.a2b), None)
                order.insert(order.index(nxt) if nxt in order else len(order), ('a', k))
        for side, k in order:
            a = sa[self.b2a[k]] if side == 'b' and k in self.b2a else (sa[k] if side == 'a' else None)
            b = sb[k] if side == 'b' else None
            if (a is None or a.title.startswith('(before')) and (b is None or b.title.startswith('(before')) \
                    and not (a and a.nrules) and not (b and b.nrules):
                continue
            ch = per[(side, k)]
            status = ('removed' if b is None else 'added' if a is None else
                      'renamed' if a.title != b.title else 'changed' if ch or a.size != b.size else 'same')
            rows.append(dict(key=(side, k), a=a, b=b, status=status, changes=ch,
                             name=b.name if b else a.name, old=a.name if a and b and a.title != b.title else None,
                             sheet=(b or a).sheet))
        return rows


def _nsec(P):
    return sum(not s.title.startswith('(before') for s in P.sections)


def _bytes(changes):
    return sum(len(c.new) - len(c.old) for c in changes)


BROTLI_Q = 9   # (11, what a precompressed deploy uses, takes ~1.5 s per MB; 9 is ~13% larger and 50x faster)


def compress(data: bytes):
    out = {'gz': len(gzip.compress(data, 9))}
    if brotli:
        out[f'br{BROTLI_Q}'] = len(brotli.compress(data, quality=BROTLI_Q))
    return out


# ---------------------------------------------------------------------------------------------- rendering

def fmt_set(vals):
    vals = sorted(set(vals), key=lambda v: (float(v) if _NUMBER.fullmatch(v) else 0, v))
    if len(vals) == 1:
        return vals[0]
    if all(v.isdigit() for v in vals):
        nums = [int(v) for v in vals]
        if len(nums) > 2 and nums == list(range(nums[0], nums[-1] + 1)):
            return f'{{{nums[0]}..{nums[-1]}}}'
    return '{' + ','.join(vals[:4]) + (f',… {len(vals)}' if len(vals) > 4 else '') + '}'


def compress_names(names, limit=4):
    """['--q0x', '--q1x', '--q0y', …] → '--q{0,1}{x,y}': digit runs as their sets of values, then names that differ
    in one character merged into a set; at most limit patterns, then the count."""
    pats = {}
    for n in dict.fromkeys(names):
        pats.setdefault(abstract(n), []).append(digit_runs(n))
    items = []
    for p, runs in pats.items():
        cells, k = [], 0
        for ch in p:
            if ch == SLOT:
                cells.append(('#', tuple(dict.fromkeys(r[k] for r in runs))))
                k += 1
            else:
                cells.append(('', (ch,)))
        items.append(cells)
    merged = True
    while merged and 1 < len(items) <= 60:
        merged = False
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                a, b = items[i], items[j]
                if len(a) != len(b):
                    continue
                diff = [k for k in range(len(a)) if a[k] != b[k]]
                if all(a[k][0] == b[k][0] for k in diff) and (len(diff) == 1 or all(a[k][0] == '#' for k in diff)):
                    items[i] = [(x[0], tuple(dict.fromkeys(x[1] + y[1]))) if x != y else x for x, y in zip(a, b)]
                    del items[j]
                    merged = True
                    break
            if merged:
                break
    out = []
    for cells in items[:limit]:
        out.append(''.join(fmt_set(v) if kind == '#' else (v[0] if len(v) == 1 else '{' + ','.join(v) + '}')
                           for kind, v in cells))
    return ', '.join(out) + (f', … ({len(set(names))} names)' if len(items) > limit else '')


def template(changes, side):
    """The family's tokens on one side, each token that varies between members shown as the set of its values
    (compress_names), if every member has as many tokens; else None."""
    toks = [c.ta if side == 'a' else c.tb for c in changes]
    if len({len(ts) for ts in toks}) != 1:
        return None
    out = []
    for k, (raw, t) in enumerate(toks[0]):
        vals = list(dict.fromkeys(ts[k][1] for ts in toks))
        out.append(raw if len(vals) == 1 else raw[:len(raw) - len(t)] + compress_names(vals, 3))
    return out


def word_diff(c, ctx=6, maxlen=400, tmpl=None):
    """[(kind, text)] for the old and the new side: kind '' (same), '-' or '+', '…' (elided)."""
    ra = tmpl[0] if tmpl else [r for r, _ in c.ta]
    rb = tmpl[1] if tmpl else [r for r, _ in c.tb]
    ops = SequenceMatcher(None, [t for _, t in c.ta], [t for _, t in c.tb], autojunk=False).get_opcodes()
    left, right = [], []
    for k, (tag, i1, i2, j1, j2) in enumerate(ops):
        if tag == 'equal':
            seg = ra[i1:i2]
            if len(seg) > 2 * ctx + 1:
                head = seg[:ctx] if k else []
                tail = seg[-ctx:] if k < len(ops) - 1 else []
                for side in (left, right):
                    if head:
                        side.append(('', ''.join(head)))
                    side.append(('…', '…'))
                    if tail:
                        side.append(('', ''.join(tail)))
            else:
                left.append(('', ''.join(seg)))
                right.append(('', ''.join(rb[j1:j2])))
        else:
            if i2 > i1:
                left.append(('-', ''.join(ra[i1:i2])))
            if j2 > j1:
                right.append(('+', ''.join(rb[j1:j2])))
    return _clip(left, maxlen), _clip(right, maxlen)


def _clip(parts, maxlen):
    out, n = [], 0
    for k, t in parts:
        if n + len(t) > maxlen:
            out.append((k, t[:max(0, maxlen - n)] + '…'))
            break
        out.append((k, t))
        n += len(t)
    return out


def inline(c, color=False, tmpl=None):
    """git word-diff style: same text, [-old-] and {+new+}."""
    left, right = word_diff(c, tmpl=tmpl)
    if not c.old or not c.new:
        side = right or left
        return ''.join(t for _, t in side).strip()
    red, green, off = ('\x1b[31m', '\x1b[32m', '\x1b[0m') if color else ('', '', '')
    out, li, ri = [], 0, 0
    # walk both sides together: equal parts appear once
    while li < len(left) or ri < len(right):
        if li < len(left) and left[li][0] == '-':
            out.append(f'{red}[-{left[li][1].strip()}-]{off}')
            li += 1
        elif ri < len(right) and right[ri][0] == '+':
            out.append(f'{green}{{+{right[ri][1].strip()}+}}{off}')
            ri += 1
        else:
            if li < len(left):
                out.append(left[li][1])
            li += 1
            ri += 1
    return ''.join(out).strip()


def family_title(f, color=False):
    c = f[0]
    n = len(f)
    rules = len({id(x.rb or x.ra) for x in f})
    if c.sig[0] == 'renames':
        ex = list(dict.fromkeys(p for x in f for p in x.renames))
        shapes = Counter(rename_shape(a, b) for a, b in ex)
        kinds = Counter({'rule~': 'rule names', 'decl~': 'declarations'}.get(x.kind, x.kind) for x in f)
        what = ', '.join(f'{v} {k}' for k, v in kinds.items())
        how = f' ({shape_text(next(iter(shapes)))})' if len(shapes) == 1 else ''
        return (f'renamed{how}: {compress_names([a for a, _ in ex])} → '
                f'{compress_names([b for _, b in ex])} ({len({a for a, _ in ex})} names) [{what}, {rules} rules]')
    tm = (template(f, 'a'), template(f, 'b')) if n > 1 else None
    tm = tm if tm and None not in tm else None
    if c.kind in ('rule+', 'rule-'):
        names = [x.rb.sel if x.rb else x.ra.sel for x in f]
        verb = 'added' if c.kind == 'rule+' else 'removed'
        body = (c.rb or c.ra).body
        return (f'{n} rule{"s" * (n > 1)} {verb}: {compress_names(names)}' +
                f' {{{body[:100]}{"…" if len(body) > 100 else ""}}}')
    where = f' in {rules} rule{"s" * (rules > 1)}' if rules > 1 else f' in {(c.rb or c.ra).where()[:80]}'
    label = {'decl~': 'changed', 'decl+': 'added', 'decl-': 'removed', 'order': 'declarations reordered'}[c.kind]
    return f'{n}× {label}{where}: {inline(c, color, tm)}'


def _fmt_n(n):
    return f'{n:,}'


def _delta(a, b):
    d = b - a
    return '' if not d else f'{"+" if d > 0 else ""}{d:,}'


def summary(d: Diff, rows, comp):
    """The one-paragraph summary."""
    A, B = d.A, d.B
    changed = [r for r in rows if r['status'] != 'same']
    kinds = Counter(c.kind for c in d.changes)
    rules_changed = len({id(c.rb) for c in d.changes if c.kind in ('decl~', 'decl+', 'decl-', 'order')})
    if not d.changes and A.size() == B.size():
        return f'{B.label}: no CSS changes against {A.label} ({len(A.rules):,} rules, {len(rows)} sections).'
    parts = [f'{A.label} → {B.label}:']
    names = ', '.join(r['name'] + (f' (was {r["old"]})' if r['old'] else '') + ('' if r['status'] in ('changed', 'renamed', 'same') else f' ({r["status"]})')
                      for r in changed[:6])
    parts.append(f'{len(changed)} of {len(rows)} sections differ ({names}{", …" if len(changed) > 6 else ""}).')
    parts.append(f'Rules {len(A.rules):,} → {len(B.rules):,}: {kinds["rule+"]} added, {kinds["rule-"]} removed, '
                 f'{kinds["rule~"]} renamed, {rules_changed} changed '
                 f'(declarations: {kinds["decl~"]} changed, {kinds["decl+"]} added, {kinds["decl-"]} removed).')
    sa, sb = A.size(), B.size()
    pct = f' ({(sb - sa) / sa * 100:+.2f}%)' if sa else ''
    parts.append(f'CSS {sa:,} → {sb:,} B{pct}' + ''.join(f', {k} {_delta(comp["a"][k], comp["b"][k]) or "±0"}' for k in comp['a']) + '.')
    if d.canon:
        parts.append(f'Shared names ({d.canon_pattern}): {d.canon} declarations renumbered, matched by what they compute '
                     f'(A shown with B\'s numbers).')
    ex = []     # per family of renames: {old: new}, renumberings and A's marked shared names left out
    for f in d.families:
        m = {a: b for c in f for a, b in c.renames if not a.endswith('_A') and rename_shape(a, b)[0] != '#'}
        if m:
            ex.append(m)
    if ex:
        top = sorted(ex, key=len, reverse=True)
        parts.append('Renamed identifiers: ' + '; '.join(
            f'{compress_names(list(m))} → {compress_names(list(m.values()))} ({len(m)})' for m in top[:4]) +
            (f'; {len(top) - 4} more patterns' if len(top) > 4 else '') + '.')
    top = d.families[:3]
    parts.append(f'{len(d.families)} famil{"y" if len(d.families) == 1 else "ies"} of changes; largest: ' +
                 '; '.join(family_title(f)[:160] for f in top) + '.')
    return ' '.join(parts)


def terminal(d: Diff, rows, comp, top=12, show_all=False, color=False):
    out = [summary(d, rows, comp), '']
    shown = [r for r in rows if show_all or r['status'] != 'same']
    w = max([len(r['name']) + (len(r['old']) + 4 if r['old'] else 0) for r in shown] + [20])
    w = min(w, 46)
    hdr = f'{"section":<{w}} {"":>3} {"rules A→B":>15} {"+":>4} {"-":>4} {"~":>4} {"decls A→B":>17} {"bytes Δ":>10} {"gz Δ":>8}'
    out.append(hdr)
    out.append('-' * len(hdr))
    for r in shown:
        a, b = r['a'], r['b']
        k = Counter(c.kind for c in r['changes'])
        nm = (f'{r["old"]} → ' if r['old'] else '') + r['name']
        nm = nm if len(nm) <= w else nm[:w - 1] + '…'
        mark = {'same': '', 'changed': '~', 'renamed': 'R', 'added': '+', 'removed': '-'}[r['status']]
        ga = gzip_len(a) if a else 0
        gb = gzip_len(b) if b else 0
        ch = len({id(c.rb) for c in r['changes'] if c.kind in ('decl~', 'decl+', 'decl-', 'order')}) + k['rule~']
        out.append(f'{nm:<{w}} {mark:>3} {f"{a.nrules if a else 0}→{b.nrules if b else 0}":>15} {k["rule+"]:>4} '
                   f'{k["rule-"]:>4} {ch:>4} {f"{a.ndecls if a else 0}→{b.ndecls if b else 0}":>17} '
                   f'{_delta(a.size if a else 0, b.size if b else 0):>10} {_delta(ga, gb):>8}')
    same = len(rows) - len(shown)
    if same:
        out.append(f'({same} sections unchanged)')
    out.append('')
    if d.families:
        out.append(f'families of changes (largest {min(top, len(d.families))} of {len(d.families)}):')
        for f in d.families[:top]:
            r = f[0].rb or f[0].ra
            sec = d.B.sections[f[0].sec[1]] if f[0].sec[0] == 'b' else d.A.sections[f[0].sec[1]]
            out.append(f'  {family_title(f, color)[:600]}')
            out.append(f'      [{sec.name}{" › " + r.grp if r.grp else ""}]')
    return '\n'.join(out)


_GZ = {}


def gzip_len(sec):
    k = id(sec)
    if k not in _GZ:
        _GZ[k] = len(gzip.compress(''.join(sec.text).encode(), 6))
    return _GZ[k]


# ---------------------------------------------------------------------------------------------- HTML

_CSS = '''
body{font:14px/1.45 system-ui,sans-serif;margin:1.5em;color:#1d1f23;background:#fbfbfa}
h1{font-size:1.3em}h2{font-size:1.1em;margin-top:1.6em}
p.sum{max-width:70em}
table{border-collapse:collapse}td,th{padding:2px 8px;text-align:right;vertical-align:top}
th{border-bottom:1px solid #999}td.l,th.l{text-align:left}
tr.same td{color:#888}tr.added td.l{color:#0a6b2e}tr.removed td.l{color:#a3241b}
details{margin:.3em 0}summary{cursor:pointer}
details.sec>summary{font-weight:600}
code,.sbs td{font:12px/1.4 ui-monospace,SFMono-Regular,Menlo,monospace}
.sbs{width:100%;table-layout:fixed;margin:.2em 0 .6em}.sbs td{text-align:left;white-space:pre-wrap;word-break:break-all;
 border:1px solid #e3e3e0;background:#fff;width:50%}
.sbs td.h{background:#f1f1ee;font-weight:600}
del{background:#ffd7d3;text-decoration:none}ins{background:#c9f2d3;text-decoration:none}
.el{color:#999}.muted{color:#777}.fam{margin-left:1em}
'''


def _span(parts):
    out = []
    for k, t in parts:
        e = html.escape(t)
        out.append(f'<del>{e}</del>' if k == '-' else f'<ins>{e}</ins>' if k == '+' else f'<span class=el>{e}</span>' if k == '…' else e)
    return ''.join(out)


def _sbs(changes, limit):
    """Changed rules side by side: the selector, then only what changed."""
    byrule = defaultdict(list)
    order = []
    for c in changes:
        k = (id(c.ra), id(c.rb))
        if k not in byrule:
            order.append(k)
        byrule[k].append(c)
    rows = []
    order.sort(key=lambda k: -len(byrule[k]))     # the rules with the most changes first
    for k in order[:limit]:
        cs = byrule[k]
        ra, rb = cs[0].ra, cs[0].rb
        rows.append(f'<tr><td class=h>{html.escape(ra.where()) if ra else ""}</td>'
                    f'<td class=h>{html.escape(rb.where()) if rb else ""}</td></tr>')
        for c in cs:
            if c.kind in ('rule+', 'rule-'):
                r = c.rb or c.ra
                body = html.escape(r.body[:600] + ('…' if len(r.body) > 600 else ''))
                cell = f'<{"ins" if c.kind == "rule+" else "del"}>{body}</{"ins" if c.kind == "rule+" else "del"}> <span class=muted>({len(r.decls)} declarations)</span>'
                rows.append(f'<tr><td>{"" if c.kind == "rule+" else cell}</td><td>{cell if c.kind == "rule+" else ""}</td></tr>')
            elif c.kind == 'rule~':
                rows.append('<tr><td class=muted>(renamed, same body)</td><td class=muted>(renamed, same body)</td></tr>')
            else:
                left, right = word_diff(c, ctx=10, maxlen=1500)
                rows.append(f'<tr><td>{_span(left)}</td><td>{_span(right)}</td></tr>')
    more = f'<p class=muted>… {len(order) - limit} more rules</p>' if len(order) > limit else ''
    return f'<table class=sbs>{"".join(rows)}</table>{more}'


def report_html(d: Diff, rows, comp, title):
    e = html.escape
    out = [f'<!DOCTYPE html><html><head><meta charset=utf-8><title>{e(title)}</title><style>{_CSS}</style></head><body>',
           f'<h1>{e(title)}</h1>', f'<p class=sum>{e(summary(d, rows, comp))}</p>']
    ca, cb = comp['a'], comp['b']
    out.append('<table><tr><th class=l></th><th>A</th><th>B</th><th>Δ</th></tr>')
    for name, a, b in [('rules', len(d.A.rules), len(d.B.rules)), ('sections', _nsec(d.A), _nsec(d.B)),
                       ('bytes', d.A.size(), d.B.size())] + [(k, ca[k], cb[k]) for k in ca]:
        out.append(f'<tr><td class=l>{name}</td><td>{a:,}</td><td>{b:,}</td><td>{_delta(a, b)}</td></tr>')
    out.append('</table>')
    # families
    out.append(f'<h2>Families of changes ({len(d.families)})</h2>')
    for f in d.families:
        out.append(f'<details class=fam{" open" if len(d.families) <= 5 else ""}><summary><code>{e(family_title(f)[:400])}</code></summary>{_sbs(f, 8)}</details>')
    # sections
    multi = len({r['sheet'] for r in rows}) > 1
    out.append('<h2>Sections</h2><table><tr><th class=l>section</th>' + ('<th class=l>sheet</th>' * multi) + '<th>rules A→B</th><th>+</th><th>−</th>'
               '<th>~</th><th>decls A→B</th><th>bytes A→B</th><th>Δ</th><th>gz Δ</th></tr>')
    for r in rows:
        a, b = r['a'], r['b']
        k = Counter(c.kind for c in r['changes'])
        ch = len({id(c.rb) for c in r['changes'] if c.kind in ('decl~', 'decl+', 'decl-', 'order')}) + k['rule~']
        nm = (f'{r["old"]} → ' if r['old'] else '') + r['name']
        out.append(f'<tr class={r["status"]}><td class=l>{e(nm)}</td>{f"<td class=l>{e(r['sheet'])}</td>" if multi else ""}'
                   f'<td>{a.nrules if a else 0}→{b.nrules if b else 0}</td><td>{k["rule+"] or ""}</td><td>{k["rule-"] or ""}</td>'
                   f'<td>{ch or ""}</td><td>{a.ndecls if a else 0}→{b.ndecls if b else 0}</td>'
                   f'<td>{a.size if a else 0:,}→{b.size if b else 0:,}</td><td>{_delta(a.size if a else 0, b.size if b else 0)}</td>'
                   f'<td>{_delta(gzip_len(a) if a else 0, gzip_len(b) if b else 0)}</td></tr>')
    out.append('</table>')
    for r in rows:
        if not r['changes']:
            continue
        nm = (f'{r["old"]} → ' if r['old'] else '') + r['name']
        out.append(f'<details class=sec open><summary>{e(nm)} <span class=muted>({r["status"]}, {len(r["changes"])} changes, '
                   f'{e(r["sheet"])})</span></summary>')
        bygrp = defaultdict(list)
        for c in r['changes']:
            bygrp[(c.rb or c.ra).grp].append(c)
        for g, cs in bygrp.items():
            fams = Counter(c.fam for c in cs)
            out.append(f'<details class=fam open><summary>{e(g or "(no group)")} <span class=muted>({len(cs)} changes, '
                       f'{len(fams)} famil{"y" if len(fams) == 1 else "ies"})</span></summary>')
            for k, n in fams.most_common():
                f = [c for c in cs if c.fam == k]
                out.append(f'<details class=fam><summary><code>{e(family_title(f)[:300])}</code></summary>{_sbs(f, 20)}</details>')
            out.append('</details>')
        out.append('</details>')
    out.append('</body></html>')
    return '\n'.join(out)


# ---------------------------------------------------------------------------------------------- building refs

def git(*args, cwd=os.path.dirname(os.path.abspath(__file__))):
    return subprocess.run(['git', *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def build_ref(ref, project, cache, build=None, out=None, log=sys.stderr):
    """Build ref's project in a temporary worktree; the page (and its linked sheets) copied to the cache, keyed by
    the commit's tree and the build command. Returns (page path, label)."""
    top = git('rev-parse', '--show-toplevel')
    pdir, cmd, page = PROJECTS.get(project, (project, None, None))
    cmd, page = build or cmd, out or page
    if not cmd or not page:
        raise SystemExit(f'cssdiff: no build command for {project!r} (known: {", ".join(PROJECTS)}; or give --build and --out)')
    sha = git('rev-parse', '--verify', f'{ref}^{{commit}}', cwd=top)
    tree = git('rev-parse', f'{sha}^{{tree}}', cwd=top)
    key = f'{tree[:16]}-{hashlib.sha1((pdir + cmd + page).encode()).hexdigest()[:8]}'
    dest = os.path.join(cache, project, key)
    label = f'{ref} ({sha[:7]})'
    if os.path.exists(os.path.join(dest, '.ok')):
        print(f'cssdiff: {label}: cached build {dest}', file=log)
        return os.path.join(dest, os.path.basename(page)), label
    os.makedirs(cache, exist_ok=True)
    wt = tempfile.mkdtemp(prefix='wt-', dir=cache)
    t0 = time.time()
    try:
        git('worktree', 'add', '--detach', '--quiet', wt, sha, cwd=top)
        p = subprocess.run(cmd, shell=True, cwd=os.path.join(wt, pdir), capture_output=True, text=True)
        if p.returncode:
            raise SystemExit(f'cssdiff: building {label} failed ({cmd}):\n{(p.stderr or p.stdout)[-2000:]}')
        src = os.path.join(wt, pdir, page)
        tmp = dest + '.tmp'
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(tmp)
        shutil.copy(src, tmp)
        text = open(src, encoding='utf-8', errors='replace').read()
        for s in csslabel.linked(src, text):
            rel = os.path.relpath(s, os.path.dirname(src))
            os.makedirs(os.path.dirname(os.path.join(tmp, rel)), exist_ok=True)
            shutil.copy(s, os.path.join(tmp, rel))
        open(os.path.join(tmp, '.ok'), 'w').write(f'{ref} {sha} {cmd}\n')
        shutil.rmtree(dest, ignore_errors=True)
        os.rename(tmp, dest)
    finally:
        subprocess.run(['git', 'worktree', 'remove', '--force', wt], cwd=top, capture_output=True)
        shutil.rmtree(wt, ignore_errors=True)
        subprocess.run(['git', 'worktree', 'prune'], cwd=top, capture_output=True)
    print(f'cssdiff: {label}: built in {time.time() - t0:.1f} s', file=log)
    return os.path.join(dest, os.path.basename(page)), label


# ---------------------------------------------------------------------------------------------- main

def main(argv=None):
    global BROTLI_Q
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0], epilog=__doc__.split('\n\n', 1)[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('pages', nargs='*', help='A and B: built pages (or .css files)')
    ap.add_argument('--refs', nargs='+', metavar='REF', help='two git refs, or A...B (A = their merge base)')
    ap.add_argument('--project', help=f'with --refs: {", ".join(PROJECTS)} (or a directory, with --build and --out)')
    ap.add_argument('--build', help='with --refs: the build command, run in the project directory')
    ap.add_argument('--out', help='with --refs: the page the build writes, relative to the project directory')
    ap.add_argument('--cache', default=os.environ.get('CSSDIFF_CACHE') or os.path.join(tempfile.gettempdir(), 'cssdiff'))
    ap.add_argument('--html', help='write the HTML report here')
    ap.add_argument('--top', type=int, default=12, help='families in the terminal summary (default 12)')
    ap.add_argument('--all', action='store_true', help='list unchanged sections too')
    ap.add_argument('--brotli', type=int, default=BROTLI_Q, help=f'brotli quality for the totals (default {BROTLI_Q})')
    ap.add_argument('--canon', default=CANON, help=f'shared names matched by definition, not by number '
                    f'(default {CANON!r}; \'\' for none)')
    ap.add_argument('--exit-code', action='store_true', help='exit 1 if the CSS differs')
    a = ap.parse_args(argv)
    t0 = time.time()
    BROTLI_Q = a.brotli
    if a.refs:
        if not a.project:
            ap.error('--refs needs --project')
        refs = a.refs
        if len(refs) == 1 and '...' in refs[0]:
            x, y = refs[0].split('...', 1)
            base = git('merge-base', x, y)
            refs = [base, y]
            print(f'cssdiff: A = merge base of {x} and {y}: {base[:7]}', file=sys.stderr)
        if len(refs) != 2:
            ap.error('--refs takes two refs, or A...B')
        (pa, la), (pb, lb) = (build_ref(r, a.project, a.cache, a.build, a.out) for r in refs)
        if refs[0] != a.refs[0]:
            la = f'{a.refs[0].split("...")[0]}...{refs[1]} merge base ({refs[0][:7]})'
    elif len(a.pages) == 2:
        (pa, la), (pb, lb) = ((p, p) for p in a.pages)
    else:
        ap.error('give two pages, or --refs and --project')
    A, B = Parsed(pa, la), Parsed(pb, lb)
    d = Diff(A, B, a.canon)
    rows = d.section_rows()
    comp = {'a': compress('\n'.join(A.raw).encode()), 'b': compress('\n'.join(B.raw).encode())}
    print(terminal(d, rows, comp, a.top, a.all, color=sys.stdout.isatty()))
    if a.html:
        title = f'cssdiff: {la} → {lb}' + (f' ({a.project})' if a.project else '')
        os.makedirs(os.path.dirname(os.path.abspath(a.html)), exist_ok=True)
        open(a.html, 'w', encoding='utf-8').write(report_html(d, rows, comp, title))
        print(f'\nreport: {a.html}')
    print(f'({time.time() - t0:.1f} s)', file=sys.stderr)
    return 1 if a.exit_code and (d.changes or A.raw != B.raw) else 0


if __name__ == '__main__':
    sys.exit(main())
