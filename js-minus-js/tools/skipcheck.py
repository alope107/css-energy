"""skipcheck.py — skipping dead blocks changes nothing: every parser and lexer variant built as usual (a guarded block whose
guard is the constant 0 isn't run) against the same variant built with DSLSKIP=0 (every block run), compared by meaning.

Skipping can change a program only through Python: a value bound in a skipped block and read after it is undefined (the
build stops, which every build would show) or keeps an older binding (which only this shows). Both builds' declarations
are parsed back into cssgraph expressions (hash-consed, the temps substituted), so temp order and names don't count, only
what each output and state property computes. Run it after changing cc_dsl.py. ~1 min (JOBS workers, default every CPU).

    python3 tools/skipcheck.py
"""
import os, sys, ast, re, json, subprocess, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # js-minus-js/
sys.path[:0] = [os.path.join(ROOT, 'compiler'), os.path.join(ROOT, '..', 'shared', 'py')]


def dump(path):
    """every variant's declarations, one line each: key, then [(name, calc text)] (None: a variant that only reports an
    error), each temp read as var(--T_name)"""
    import multiprocessing as mp
    import ccpage5 as C, cc_dsl as D, cc_ref as R
    lib = json.load(open(os.path.join(ROOT, 'compiler', 'lib.json')))
    C._vargs = (R.LAYOUT['data_base'], R.LAYOUT['code_base'], lib)
    keys = [('p',) + k for k in D.variant_keys()] + [('l', i) for i in range(len(C.CLASSES))]
    with mp.get_context('fork').Pool(int(os.environ.get('JOBS') or os.cpu_count() or 1)) as pool:
        rows = pool.map(_one, keys, chunksize=4)
    with open(path, 'w') as f:
        for k, r in zip(keys, rows): f.write(f'{k!r}\t{r!r}\n')


def _one(key):
    import ccpage5 as C, cc_dsl as D, cc_ref as R
    from cssgraph.seq import css as css2
    if key[0] == 'l': pg = D.LexProg(R.LAYOUT['data_base'], cset=C.CLASSES[key[1]])
    else:
        pg = D.Prog(*C._vargs, *key[1:])
        if C.isK(pg.x.cur['err']) and C.kv(pg.x.cur['err']) != 0: return None
    ref = lambda kind, n: f'var(--{kind}_{n})'
    X = pg.x
    return ([('T_' + n, css2(x, ref)) for n, x in X.temps] + [('new_' + n, css2(v, ref)) for n, v in X.cur.items()]
            + [('out', ' '.join(pg.out))])


def meaning(row, leaf, parse):
    """{output or state name: expression}, and the set of temps' expressions"""
    env, out = {}, {}
    for n, text in row:
        if n == 'out': out[n] = text; continue
        name = re.sub(r'[\[\]]', '_', n)
        v = parse(re.sub(r'var\(--(\w)_([^)]+)\)', lambda m: 'var(--' + m.group(1) + '_' + re.sub(r'[\[\]]', '_', m.group(2)) + ')', text),
                  lambda p, fb: env[p] if p in env else leaf(p))
        if n.startswith('T_'): env[name] = v
        else: out[n] = v
    outs = set(out.get('out', '').split())
    for n in outs: out[n] = env['T_' + n]     # (outputs are temps by name)
    return out, set(v for n, v in env.items() if n[2:] not in outs)


def main():
    from verdict import Verdict
    from cssgraph import expr as X
    from cssgraph.parse import parse
    from cssgraph.program import Prop
    leaves = {}
    def leaf(n):
        if n not in leaves: leaves[n] = Prop(n, X.INTEGER).leaf
        return leaves[n]
    d = tempfile.mkdtemp(prefix='skipcheck-')
    paths = {}
    for skip in ('1', '0'):
        paths[skip] = os.path.join(d, f'skip{skip}.txt')
        subprocess.run([sys.executable, __file__, '--dump', paths[skip]], check=True, env={**os.environ, 'DSLSKIP': skip, 'DSLCACHE': '0'})
    a, b = (open(paths[s]).read().splitlines() for s in ('1', '0'))
    v = Verdict(quiet=True); same_text = 0
    for x, y in zip(a, b):
        kx, rx = x.split('\t'); ky, ry = y.split('\t')
        assert kx == ky
        if rx == ry: same_text += 1; v.ok(kx, True); continue
        rx, ry = ast.literal_eval(rx), ast.literal_eval(ry)
        if (rx is None) != (ry is None): v.ok(kx, False, 'error-only in one build'); continue
        (ox, tx), (oy, ty) = meaning(rx, leaf, parse), meaning(ry, leaf, parse)     # (both alive: hash-consed, so `is` compares)
        dif = sorted(n for n in set(ox) | set(oy) if ox.get(n) is not oy.get(n) and n != 'out')
        v.ok(kx, not dif and tx == ty and ox.get('out') == oy.get('out'),
             f'differ: {dif[:6]}' if dif else f'temps {len(tx ^ ty)} differ' if tx != ty else 'outputs differ')
    print(f'{same_text} of {len(a)} variants identical in text, the rest in meaning (temp order)')
    v.done()


if __name__ == '__main__':
    if sys.argv[1:2] == ['--dump']: dump(sys.argv[2])
    else: main()
