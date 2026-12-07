"""csscpu_sim.py [K] — level C1: the CSS CPU's design (machine/csssim.py: cache, prefetch, stalls, PRINT chunks) runs
each suite program from the RAM image the CSS compiler leaves (the padded editor source, as the page); output compared
with Node's, steps with cc_ref's. The REPL sessions (tests/repl) run as the REPL's page runs them, twice: replayed whole, and
typed (session(): each line's run starts at its entry, with an empty cache, on the RAM the last run wrote back once halted,
csssim flush_pass), which must print Node's REPL's output and leave the replay's console and marks.
Prints only the failures (`FAIL name: …`; V=1 also each program's steps and passes), then `PASS n/n` or `FAIL k of n`."""
import sys, os, json, glob
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('compiler', 'machine', 'readback')]
import cc_ref as R, ccpage5 as C, cssref as ref, csssim as sim
lib = json.load(open(os.path.join(ROOT, 'compiler', 'lib.json')))
K = int(sys.argv[1]) if __name__ == '__main__' and len(sys.argv) > 1 else 32
L = R.LAYOUT
def one(f):
    """-> (verdict: pass / fail, name, what was wrong, lines to print)"""
    name = os.path.basename(f)[:-3]; want = open(f[:-3] + '.out').read(); repl = os.path.basename(os.path.dirname(f)) == 'repl'
    try: im = R.image(C.padded_source(open(f).read().rstrip('\n'), 24, 64), lib, ram=True, repl=repl)
    except ValueError as e: return ('fail', name, [f'COMPILE-ERR {e}'], [])
    s = sim.Sim(ref.from_image(im))
    try:
        while not s.st['halt'] and s.passes < 200000: s.run_pass(K)
    except (Exception, SystemExit) as e: return 'fail', name, [f'CRASH {e}'], []
    got = ''.join(map(chr, s.st['out']))
    bad = [] if got == want else [f'WRONG {got[:60]!r} want {want[:60]!r}']
    if s.st['steps'] != im['steps']: bad.append(f"steps {s.st['steps']} want {im['steps']}")
    mk = [s.st['mem'].get(L['out_base'] + R.OUTMAX + k, 0) for k in range(R.NMARK)]
    if mk != im['marks']: bad.append(f"marks {mk} want {im['marks']}")
    if repl:
        CON = range(L['out_base'], L['out_base'] + R.OUTMAX + R.NMARK)
        got2, mem = session(open(f).read())
        if got2 != want: bad.append(f'typed: WRONG {got2[:60]!r} want {want[:60]!r}')
        elif [mem.get(a, 0) for a in CON] != [s.st['mem'].get(a, 0) for a in CON]: bad.append("typed: the console or marks differ from the replay's")
    out = [f"{name:22} steps {s.st['steps']} passes {s.passes}"] if os.environ.get('V') else []
    return 'fail' if bad else 'pass', name, bad, out
def session(src):
    """src typed into the REPL's page a line at a time (tests/suite_ref.py session, on the CSS CPU's model) -> (output, memory)"""
    lines, mem, done, out = src.rstrip('\n').split('\n'), None, 0, []
    for n in range(1, len(lines) + 1):
        c = R.Compiler(L['data_base'], L['code_base'], lib, repl=True, rdone=done)
        words, data = c.compile(C.padded_source('\n'.join(lines[:n]), 24, 64))
        if c.err: continue                         # (an entry still open)
        ov = R.image_mem(c, words, data, lib.get('init', L['init']))
        m = dict(enumerate(lib['rom'])) if mem is None else dict(mem)
        m.update(ov if mem is None else {a: v for a, v in ov.items() if a not in R.GINIT})     # (the overlays: code, strings, .fin's)
        st = ref.state(m, lib['entries'], L['repl_cols'], L['repl_rows'])
        st['pc'] = 2 * c.rst or L['code_base']; st['optr'] = max(0, m.get(L['out_base'] + R.OUTMAX + R.MARKEND, 0) - 1) if mem else 0
        s = sim.Sim(st)
        while not s.st['halt'] and s.passes < 200000: s.run_pass(K)
        while s.flush_pass(): pass
        mem, done = s.st['mem'], n; out += s.st['out']
    return ''.join(map(chr, out)), mem
if __name__ == '__main__':
    from par import pmap
    sys.path.insert(0, os.path.join(ROOT, '..', 'shared', 'py')); from verdict import Verdict
    fs = sorted(glob.glob(os.path.join(ROOT, 'tests', 'suite', '*.js'))) + sorted(glob.glob(os.path.join(ROOT, 'tests', 'repl', '*.js')))
    V = Verdict(quiet=True)
    for v, name, bad, out in pmap(one, fs):
        V.ok(name, v == 'pass', '; '.join(bad))
        for ln in out: print(ln)
    V.done()                            # (exit 1: make test runs C1 bare, so a WRONG or CRASH must fail it)
