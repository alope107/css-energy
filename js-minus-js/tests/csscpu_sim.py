"""csscpu_sim.py [K] — level C1: the CSS CPU's design (machine/csssim.py: cache, prefetch, stalls, PRINT chunks) runs
each suite program from the RAM image the CSS compiler leaves (the padded editor source, as the page); output compared
with Node's, steps with cc_ref's.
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
    name = os.path.basename(f)[:-3]; want = open(f[:-3] + '.out').read()
    try: im = R.image(C.padded_source(open(f).read().rstrip('\n'), 24, 64), lib, ram=True)
    except ValueError as e: return ('fail', name, [f'COMPILE-ERR {e}'], [])
    s = sim.Sim(ref.from_image(im))
    try:
        while not s.st['halt'] and s.passes < 200000: s.run_pass(K)
    except (Exception, SystemExit) as e: return 'fail', name, [f'CRASH {e}'], []
    got = ''.join(map(chr, s.st['out']))
    bad = [] if got == want else [f'WRONG {got[:60]!r} want {want[:60]!r}']
    if s.st['steps'] != im['steps']: bad.append(f"steps {s.st['steps']} want {im['steps']}")
    out = [f"{name:22} steps {s.st['steps']} passes {s.passes}"] if os.environ.get('V') else []
    return 'fail' if bad else 'pass', name, bad, out
if __name__ == '__main__':
    from par import pmap
    sys.path.insert(0, os.path.join(ROOT, '..', 'shared', 'py')); from verdict import Verdict
    fs = sorted(glob.glob(os.path.join(ROOT, 'tests', 'suite', '*.js')))
    V = Verdict(quiet=True)
    for v, name, bad, out in pmap(one, fs):
        V.ok(name, v == 'pass', '; '.join(bad))
        for ln in out: print(ln)
    V.done()                            # (exit 1: make test runs C1 bare, so a WRONG or CRASH must fail it)
