#!/usr/bin/env python3
"""Tree-counting polyfills: sibling-index(), sibling-count(), their of-type variants, and child-count().

An element's index i (1-based) is fixed by its residues modulo a few coprime numbers (Chinese Remainder Theorem):
one `:nth-child(m n + r)` rule per residue class gives `--_si<m>` = (i mod m), and

    i = mod(sum_j r_j * c_j - 1, M) + 1      M = prod m_j,  c_j = (M / m_j) * inverse(M / m_j mod m_j)

With moduli 5, 7, 8, 9 that is 29 rules for any index up to 2,520 (kizu's two-part index needs ~2*sqrt(N) = 100 rules
for the same range; one rule per index needs 2,520). `:nth-last-child` gives the index from the end, L, and
sibling-count = i + L - 1. child-count is the first child's L, read upwards with :has().

  python3 gen/tree.py            writes src/sibling-index.css and src/child-count.css
  python3 gen/tree.py 7 8 9 11   other moduli (pairwise coprime): range = their product
"""
import math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'shared', 'py'))
import csslabel as L

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, '..', 'src')


def crt(moduli):
    M = math.prod(moduli)
    for a in moduli:
        for b in moduli:
            assert a == b or math.gcd(a, b) == 1, f'{a} and {b} are not coprime'
    return M, [(m, (M // m) * pow(M // m, -1, m) % M) for m in moduli]


def residues(pseudo, prefix, moduli, wrap=lambda s: s):
    """One rule per residue class: --<prefix><m>: i mod m."""
    out = []
    for m in moduli:
        out.append(L.group(f'{pseudo} mod {m}'))
        for r in range(m):
            sel = f':{pseudo}({m}n+{r if r else m})'
            out.append(f':where({wrap(sel)}) {{ --{prefix}{m}: {r} }}')
    return out


def combine(prefix, coeffs, M):
    s = ' + '.join(f'var(--{prefix}{m}) * {c}' for m, c in coeffs)
    return f'mod({s} - 1, {M}) + 1'


def sibling_index(moduli):
    M, co = crt(moduli)
    gen = 'polyfills/gen/tree.py'
    idx, last = combine('_si', co, M), combine('_sl', co, M)
    tidx, tlast = combine('_ti', co, M), combine('_tl', co, M)
    native = '(order: sibling-index())'
    css = [L.header(gen, 'polyfills/README.md#sibling-index'),
           '/* sibling-index() and sibling-count() as custom properties, for any element with up to '
           f'{M:,} siblings.\n'
           '   Use var(--sibling-index) and var(--sibling-count) where you would write sibling-index() and\n'
           '   sibling-count(). Bonus (proposed, not in any browser): --sibling-index-of-type and --sibling-count-of-type,\n'
           '   counting only siblings of the same element type, like :nth-of-type().\n'
           '   Where the browser has the native functions, the native values are used and the fallback rules are skipped. */',
           L.section('Registered properties', 'integers, so they work in calc(), style queries and if()'),
           ]
    for p in ['sibling-index', 'sibling-count', 'sibling-index-of-type', 'sibling-count-of-type']:
        css.append(f"@property --{p} {{ syntax: '<integer>'; inherits: true; initial-value: 0 }}")
    css += [L.section('Native', 'the browser counts'),
            f'/* native */@supports {native} {{\n'
            '  :where(*) { --sibling-index: sibling-index(); --sibling-count: sibling-count(); }\n'
            '}/* /native */',
            L.section('Fallback', f'residues mod {", ".join(map(str, moduli))}; the index by the Chinese Remainder Theorem'),
            f'@supports not {native} /* fallback */ {{']
    body = []
    body += residues('nth-child', '_si', moduli)
    body += residues('nth-last-child', '_sl', moduli)
    body.append(L.group('Index and count'))
    body.append(f':where(*) {{\n  --sibling-index: calc({idx});\n  --sibling-count: calc({idx} + {last} - 1);\n}}')
    css += ['  ' + line.replace('\n', '\n  ') for line in body] + ['}']
    css.append(L.section('Of-type variants', 'no native equivalent: always the fallback'))
    css += residues('nth-of-type', '_ti', moduli)
    css += residues('nth-last-of-type', '_tl', moduli)
    css.append(L.group('Index and count of type'))
    css.append(f':where(*) {{\n  --sibling-index-of-type: calc({tidx});\n  --sibling-count-of-type: calc({tidx} + {tlast} - 1);\n}}')
    text = '\n'.join(css) + '\n'
    L.check(text, gen)
    return text


def child_count(moduli):
    M, co = crt(moduli)
    gen = 'polyfills/gen/tree.py'
    cc = combine('_cc', co, M)
    css = [L.header(gen, 'polyfills/README.md#child-count'),
           '/* child-count() (proposed in csswg-drafts#11068, in no browser) as --child-count: the number of element\n'
           f'   children, up to {M:,}, on every element. 0 on an element with no children. It does not inherit.\n'
           '   Cost: one :has() test per rule below on every element; scope it by editing :where(*) if pages are big. */',
           L.section('Registered properties'),
           "@property --child-count { syntax: '<integer>'; inherits: false; initial-value: 0 }",
           L.section('Residues of the first child\'s index from the end')]
    for m in co:
        m = m[0]
        css.append(L.group(f'mod {m}'))
        for r in range(m):
            css.append(f':where(:has(> :first-child:nth-last-child({m}n+{r if r else m}))) {{ --_cc{m}: {r} }}')
    css += [L.section('Count'), f':where(:has(> *)) {{ --child-count: calc({cc}); }}']
    text = '\n'.join(css) + '\n'
    L.check(text, gen)
    return text


if __name__ == '__main__':
    moduli = [int(a) for a in sys.argv[1:]] or [5, 7, 8, 9]
    for name, text in [('sibling-index.css', sibling_index(moduli)), ('child-count.css', child_count(moduli))]:
        with open(os.path.join(SRC, name), 'w') as f:
            f.write(text)
        print(f'wrote src/{name} ({len(text):,} bytes)')
