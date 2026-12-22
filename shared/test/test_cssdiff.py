"""python3 shared/test/test_cssdiff.py — unit tests of shared/py/cssdiff.py (no browser, no build). Prints the failures
and `PASS n/n` or `FAIL k of n: tests` (verdict.py); exits 1 on a failure."""
import io, os, sys, tempfile, contextlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'py'))
import csslabel as L
import cssdiff as D
from verdict import Verdict

V = Verdict(quiet=True)


def t(name, f):
    try:
        f()
        V.ok(name, True)
    except AssertionError as e:
        V.ok(name, False, str(e))
    except Exception as e:  # a crash fails the test, not the run
        V.ok(name, False, f'{type(e).__name__}: {e}')


def eq(a, b):
    assert a == b, f'{a!r} != {b!r}'


def has(text, part):
    assert part in text, f'{part!r} not in {text!r}'


def sheet(*parts):
    return '\n'.join([L.header('x/gen.py')] + list(parts))


def diff(a, b, **kw):
    return D.Diff(D.Parsed([('s.css', a)], 'A'), D.Parsed([('s.css', b)], 'B'), **kw)


BASE = sheet(L.section('One', 'note'), 'a{b:1;c:2}', L.group('Two'), '@container x style(--k: 1){#L1{--q:1}}',
             L.section('Keys'), '@keyframes k{from{--x:0}to{--x:1}}',
             '.s{content:"}{;";background:url(data:image/png;base64,AA==)}')


def parse():
    P = D.Parsed([('s.css', BASE)])
    titles = [(s.title, s.groups, s.nrules) for s in P.sections]
    eq(titles, [('(before the first section)', [], 0), ('One', ['Two'], 2), ('Keys', [], 2)])
    r = {x.where(): x for x in P.rules}
    eq(r['@container x style(--k: 1) #L1'].grp, 'Two')
    eq(r['@keyframes k'].decls, [('from › --x', '0'), ('to › --x', '1')])
    eq(r['.s'].decls, [('content', '"}{;"'), ('background', 'url(data:image/png;base64,AA==)')])
    eq(sum(s.size for s in P.sections), len(BASE.encode()))
t('parse: sections, groups, at-rule context, keyframes, strings and data: URLs', parse)
t('parse: repeated property names and normalised whitespace',
  lambda: eq(D.Parsed([('s', sheet(L.section('S'), 'a{ w : calc( 1 + 2 ) ; w:if(style(--a: 1): 2; else: 3)}'))]).rules[0].decls,
             [('w', 'calc(1 + 2)'), ('w #2', 'if(style(--a: 1): 2; else: 3)')]))
t('identical sheets: no changes', lambda: eq(diff(BASE, BASE).changes, []))

N16 = lambda v: sheet(L.section('Bodies'), *[f'#b{i}{{--p{i}di:{v.format(i=i)};--k:1}}' for i in range(16)])


def family():
    d = diff(N16('1 * hypot(var(--x{i}),2)'), N16('calc(1 * hypot(var(--x{i}),2))'))
    eq(len(d.changes), 16)
    eq(len(d.families), 1)
    title = D.family_title(d.families[0])
    has(title, '16× changed in 16 rules')
    has(title, '--p{0..15}di:{+calc(+}1 * hypot(var(--x{0..15}),2){+)+}')
t('a change made in 16 rules is one family, its index abstracted', family)


def renames():
    a = sheet(L.section('Reg'), *[f'@property --q{c}{v}{{syntax:\'<number>\';inherits:false;initial-value:0}}' for c in range(4) for v in 'xy'],
              L.section('Win'), *[f'#w{c}{{--q{c}x:1;--q{c}y:calc(var(--q{c}x) * 2)}}' for c in range(4)])
    b = a.replace('--q', '--wq')
    d = diff(a, b)
    eq(len(d.families), 1)
    eq(d.renamed, 8)
    title = D.family_title(d.families[0])
    has(title, '`w` inserted after `--`')
    has(title, '--q{0..3}{x,y} → --wq{0..3}{x,y} (8 names)')
t('renames: rules and declarations whose only edit is a rename are one family', renames)


def sections():
    a = sheet(L.section('Old name'), 'a{x:1}', 'b{x:2}', 'c{x:3}', L.section('Gone'), 'g{x:1}', L.section('Kept'), 'k{x:1}')
    b = sheet(L.section('New name'), 'a{x:1}', 'b{x:2}', 'c{x:4}', L.section('Kept'), 'k{x:1}', 'k2{y:1}', L.section('Added'), 'n{x:1}')
    d = diff(a, b)
    rows = {r['name']: r for r in d.section_rows()}
    eq(rows['New name']['status'], 'renamed')
    eq(rows['New name']['old'], 'Old name')
    eq(rows['Gone']['status'], 'removed')
    eq(rows['Added']['status'], 'added')
    eq(rows['Kept']['status'], 'changed')
    eq(sorted(c.kind for c in rows['Kept']['changes']), ['rule+'])
    eq([c.kind for c in rows['Gone']['changes']], ['rule-'])
    eq([(c.kind, c.old, c.new) for c in rows['New name']['changes']], [('decl~', 'x:3', 'x:4')])
t('sections: renamed (matched by content), added, removed; each change filed under its section', sections)


def canon():
    a = sheet(L.section('S'), '#r1{--zn3:var(--a);--zn4:calc(var(--zn3) * 2);--o:var(--zn4)}')
    b = sheet(L.section('S'), '#r1{--zn7:var(--a);--zn8:calc(var(--zn7) * 2);--o:var(--zn8)}')
    eq(diff(a, b).changes, [])
    d = diff(a, b, canon='')
    assert d.changes, 'without --canon the renumbering shows'
    c = sheet(L.section('S'), '#r1{--zn7:var(--b);--zn8:calc(var(--zn7) * 2);--o:var(--zn8)}')
    assert diff(a, c).changes, 'a shared name computed differently still differs'
t('shared names (--zn…) renumbered but computed alike are not a change', canon)


def compress():
    eq(D.compress_names(['--q%d%s' % (c, v) for c in range(4) for v in 'xyztbh']), '--q{0..3}{x,y,z,t,b,h}')
    eq(D.compress_names(['@property --p%d_%ddi' % (i, j) for i in range(8) for j in range(8, 16)]), '@property --p{0..7}_{8..15}di')
    eq(D.compress_names(['#a', '.b', '#c d', 'e', 'f1g']), '#a, .b, #c d, e, … (5 names)')
    eq(D.compress_names(['--x0.5', '--x2']), '--x0.5, --x2')
t('compress_names: digit runs as sets, one-letter differences merged', compress)


def added_removed():
    a = sheet(L.section('S'), *[f'#rd{k}{{animation-name:r{k}}}' for k in range(1, 5)], '#cpu{x:1}')
    b = sheet(L.section('S'), '#cpu{x:1;animation-name:r1,r2,r3,r4}')
    d = diff(a, b)
    kinds = sorted((f[0].kind, len(f)) for f in d.families)
    eq(kinds, [('decl+', 1), ('rule-', 4)])
    has(D.family_title([f for f in d.families if f[0].kind == 'rule-'][0]), '4 rules removed: #rd{1..4}')
t('rules removed together (same selector shape and properties) are one family', added_removed)


def page_cli():
    with tempfile.TemporaryDirectory() as d:
        for side, v in (('a', '1'), ('b', '2')):
            os.makedirs(os.path.join(d, side, 'p'))
            open(os.path.join(d, side, 'p', 'x.css'), 'w').write(sheet(L.section('S'), f'a{{b:{v}}}'))
            open(os.path.join(d, side, 'p.html'), 'w').write(
                f'<style>{sheet(L.section("Inline"), "h{i:1}")}</style><link rel="stylesheet" href="p/x.css">')
        eq([n for n, _ in D.sheets(os.path.join(d, 'a', 'p.html'))], ['<style>', 'p/x.css'])
        out, rep = io.StringIO(), os.path.join(d, 'r.html')
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = D.main([os.path.join(d, 'a', 'p.html'), os.path.join(d, 'b', 'p.html'), '--html', rep, '--exit-code'])
        eq(rc, 1)
        has(out.getvalue(), '1 of 2 sections differ (S)')
        has(out.getvalue(), '1× changed in a: b:[-1-]{+2+}')
        html = open(rep).read()
        has(html, '<del>1</del>')
        has(html, '<ins>2</ins>')
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            eq(D.main([os.path.join(d, 'a', 'p.html'), os.path.join(d, 'a', 'p.html'), '--exit-code']), 0)
t('the command line: a page and its linked sheets, the summary, the HTML report, --exit-code', page_cli)

V.done()
