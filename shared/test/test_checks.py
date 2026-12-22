"""python3 shared/test/test_checks.py — unit tests of shared/make (checks as make targets; no browser). Prints the
failures and `PASS n/n` or `FAIL k of n: tests` (verdict.py); exits 1 on a failure.

A scratch Makefile includes checks.mk with one check, b/t.log, that prints in.txt and appends to runs.log each time it
really runs, so a test can tell a run from a skip. Its harness t.js requires lib.js (deps.js: a prerequisite, and read
for variable names); other.js is no part of it. The tests run at once, each in its own directory (mostly waiting for
make), and report in order."""
import os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
SHARED = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(SHARED, 'py'))
from verdict import Verdict

MAKEFILE = f'''include {SHARED}/make/checks.mk
T := b/t.$(call id,b/t,-,t.js).log
$(T): in.txt $$(call deps,t.js) $(RERUN_IF)
	@$(LOGGED) $@ -p '^([0-9]+)/\\1 pass$$' -f FAIL -- node t.js
t: $(T)
	$(call report,$<,1)
'''
T_JS = 'const fs = require("fs"); require("./lib.js"); fs.appendFileSync("runs.log", "r\\n"); if (process.env.T_EXIT) process.exit(1);\nconsole.log(fs.readFileSync("in.txt", "utf8").trim());\n'

TESTS = []
def t(name, f): TESTS.append((name, f))

def run_test(f):
    """-> what went wrong, or None"""
    with tempfile.TemporaryDirectory() as d:
        open(os.path.join(d, 'Makefile'), 'w').write(MAKEFILE); open(os.path.join(d, 't.js'), 'w').write(T_JS)
        open(os.path.join(d, 'lib.js'), 'w').write('// lib\n'); open(os.path.join(d, 'other.js'), 'w').write('// other\n')
        try:
            f(Dir(d))
        except AssertionError as e:
            return str(e) or 'an assertion failed'

def eq(a, b):
    assert a == b, f'{a!r} != {b!r}'

class Dir:
    def __init__(self, d): self.d = d
    def write(self, rel, s):
        open(os.path.join(self.d, rel), 'w').write(s)            # newer than any log written before (ns mtimes)
    def make(self, *args, env=None):
        """-> (exit status, output, ran?)"""
        log = os.path.join(self.d, 'runs.log')
        before = open(log).read().count('\n') if os.path.exists(log) else 0
        e = {k: v for k, v in os.environ.items() if k not in ('RERUN', 'T_EXIT', 'T_VAR', 'T_LIB')}
        r = subprocess.run(['make', '-s', 't', *args], cwd=self.d, env={**e, **(env or {})}, capture_output=True, text=True)
        after = open(log).read().count('\n') if os.path.exists(log) else 0
        return r.returncode, r.stdout + r.stderr, after > before

def skip(d):
    d.write('in.txt', '3/3 pass')
    eq(d.make()[::2], (0, True))
    rc, out, ran = d.make(); eq((rc, ran), (0, False)); assert 'up to date: b/t.' in out and '3/3 pass' in out, out
t('a pass is skipped while its prerequisites are older, and says so', skip)

def changed(d):
    d.write('in.txt', '3/3 pass'); d.make()
    d.write('in.txt', '4/4 pass'); rc, out, ran = d.make(); eq((rc, ran), (0, True)); assert 'up to date' not in out, out
    eq(d.make()[2], False)
t('a newer prerequisite re-runs it', changed)

def env(d):
    open(os.path.join(d.d, 't.js'), 'a').write('process.env.T_VAR;\n')    # a variable the script reads by name
    d.write('in.txt', '3/3 pass'); d.make()
    eq(d.make(env={'T_VAR': '1'})[2], True); eq(d.make(env={'T_VAR': '1'})[2], False)
    eq(d.make(env={'OTHER': '1', 'T_VAR': '1'})[2], False)              # one it doesn't read: no re-run
    eq(d.make('T_VAR=1')[2], False); eq(d.make('T_VAR=2')[2], True)    # set on make's command line
    eq(d.make()[2], False); eq(d.make('T_VAR=2')[2], False)             # switching back finds each pass
t('a variable the script reads re-runs it; others don\'t; each value keeps its pass', env)

def quotes(d):                            # (double-quoted names went unseen: RATE=60 smoke.sh passed on RATE 90's page)
    d.write('gen.py', 'import os\nos.environ.get("T_VAR", 90); os.environ["T_LIB"]\n')
    d.write('Makefile', MAKEFILE.replace('b/t,-,t.js', 'b/t,-,t.js gen.py')); d.write('in.txt', '3/3 pass'); d.make()
    eq(d.make(env={'T_VAR': '60'})[2], True); eq(d.make(env={'T_LIB': '1'})[2], True); eq(d.make()[2], False)
t('a variable named in double quotes counts too', quotes)

def rerun(d):
    d.write('in.txt', '3/3 pass'); d.make()
    eq(d.make('RERUN=1')[2], True); eq(d.make(env={'RERUN': '1'})[2], True); eq(d.make()[2], False)
t('RERUN=1 runs it anyway', rerun)

def fails(d):
    d.write('in.txt', '2/3 pass')
    rc, out, ran = d.make(); assert rc != 0 and ran and 'FAILED' in out, out           # exit 0, but no "n/n pass"
    eq(d.make()[2], True)                                                              # a failure is never kept
    logs = os.listdir(os.path.join(d.d, 'b')); assert not [f for f in logs if f.endswith('.log')] and [f for f in logs if f.endswith('.log.failed')], logs
    d.write('in.txt', '3/3 FAIL 3/3 pass'); eq(d.make()[0] != 0, True)                 # -f
    d.write('in.txt', '3/3 pass'); eq(d.make(env={'T_EXIT': '1'})[0] != 0, True)        # exit status
    eq(d.make()[::2], (0, True)); eq(d.make()[2], False)
t('failures (exit status, -p, -f) are re-run until they pass', fails)

def edited(d):                            # t.js changes in.txt while it runs, as an editor would
    open(os.path.join(d.d, 't.js'), 'a').write('if (fs.existsSync("edit")) { fs.unlinkSync("edit"); fs.writeFileSync("in.txt", "4/4 pass"); }\n')
    d.write('in.txt', '3/3 pass'); d.write('edit', '')
    eq(d.make()[::2], (0, True)); eq(d.make()[2], True); eq(d.make()[2], False)
t('a prerequisite changed while the check ran re-runs it', edited)

def at_once(d):
    log, sh = os.path.join(d.d, 'b', 'x.log'), os.path.join(SHARED, 'make', 'logged.sh')
    run = lambda s: subprocess.Popen([sh, log, '--', 'bash', '-c', s], cwd=d.d, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    def both(last):                       # A ends once B has started, B once A's run is over (files, not sleeps: a loaded machine)
        wait = 'until [ -e %s ]; do sleep .02; done; '
        a, b = run(wait % 'b_on' + 'echo A'), run('touch b_on; ' + wait % 'a_over' + last)
        ra = a.wait(30); d.write('a_over', ''); rb = b.wait(30)
        os.remove(os.path.join(d.d, 'b_on')); os.remove(os.path.join(d.d, 'a_over')); return ra, rb
    eq(both('echo B'), (0, 0)); eq(open(log).read(), 'B\n')
    eq(both('exit 3'), (0, 3)); eq(os.path.exists(log), False)              # (the later one fails: no pass is left)
    eq(os.listdir(os.path.dirname(log)), ['x.log.failed'])
t('two runs of one check at once keep their own output and verdict', at_once)

def deps(d):
    d.write('in.txt', '3/3 pass'); d.make()
    d.write('other.js', '// changed\n'); eq(d.make()[2], False)                       # not required: no re-run
    d.write('lib.js', '// changed\n'); eq(d.make()[2], True); eq(d.make()[2], False)  # required by t.js: re-run
    d.write('lib.js', 'process.env.T_LIB;\n'); d.make()                               # a variable a required file reads
    eq(d.make(env={'T_LIB': '1'})[2], True); eq(d.make(env={'T_LIB': '1'})[2], False)
t('$(call deps,…): a file the harness requires re-runs it, another doesn\'t; so do the variables it reads', deps)

def stopped(d):                           # verdict.js on SIGTERM: says so, counts nothing after it, and exits by itself
    d.write('v.js', f'const V = require("{SHARED}/js/verdict.js")(); V.ok("a", true); setInterval(() => V.ok("late", false), 50);')
    p = subprocess.Popen(['node', 'v.js'], cwd=d.d, stdout=subprocess.PIPE, text=True)
    first = p.stdout.readline(); p.terminate(); rest = p.communicate(timeout=30)[0]
    eq((first, rest.splitlines()[-1], p.returncode), ('PASS a\n', rest.splitlines()[-1], 143)); assert 'stopped by SIGTERM' in rest.splitlines()[-1], rest
t('a check stopped by SIGTERM says so and exits', stopped)

V = Verdict(quiet=True)
with ThreadPoolExecutor(len(TESTS)) as pool:
    for (name, _), why in zip(TESTS, pool.map(run_test, [f for _, f in TESTS])): V.ok(name, why is None, why or '')
V.done()
