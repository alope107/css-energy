"""python3 shared/test/test_offload.py — unit tests of shared/py/offload.py (no browser, no network: a scratch repo with a
local origin). Prints the failures and `PASS n/n` or `FAIL k of n: tests` (verdict.py); exits 1 on a failure."""
import datetime as dt, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'py'))
import offload as O
from verdict import Verdict

V = Verdict(quiet=True)
SHA = 'a' * 40

with tempfile.TemporaryDirectory() as d:
    f = os.path.join(d, 'cpu')
    open(f, 'w').write('some avg10=64.11 avg60=60.12 avg300=47.44 total=9\nfull avg10=0.00 avg60=0.00 avg300=0.00 total=0\n')
    V.ok('pressure reads some avg60', O.pressure(f) == 60.12, str(O.pressure(f)))
    V.ok('no pressure file', O.pressure(f + 'x') is None)

    up, w = os.path.join(d, 'up.git'), os.path.join(d, 'w')
    def g(*a): subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *a], cwd=w if os.path.isdir(w) else d, check=True, capture_output=True)
    g('init', '-q', '--bare', up); g('init', '-q', '-b', 'main', w)
    def put(s): open(os.path.join(w, 'a'), 'w').write(s)
    put('1'); g('add', 'a'); g('commit', '-qm', 'one'); g('remote', 'add', 'origin', up); g('push', '-q', 'origin', 'main')
    sha, why = O.commit(cwd=w)
    V.ok('a pushed commit goes', len(sha or '') == 40 and why is None, str(why))
    put('2'); sha, why = O.commit(cwd=w)
    V.ok('uncommitted changes stop it', sha is None and 'uncommitted' in why, str(why))
    V.ok('--ref ignores them', O.commit('origin/main', cwd=w)[0] is not None)
    g('commit', '-qam', 'two'); sha, why = O.commit(cwd=w)
    V.ok('an unpushed commit stops it, with the push', sha is None and '1 commits public' in why and ':refs/heads/ci/main' in why, str(why))
    g('push', '-q', 'origin', 'HEAD:refs/heads/ci/main'); sha, why = O.commit(cwd=w)
    V.ok('on a ci/ branch it goes', sha is not None, str(why))

s = O.script(list(O.CHECKS), SHA, '1.2.3.4')
V.ok('the script is valid bash', subprocess.run(['bash', '-n'], input=s, text=True, capture_output=True).returncode == 0)
V.ok('no placeholder is left', '@' not in s.replace('$@', ''), s)
V.ok('every check is in it', all(c in s for c in O.CHECKS.values()))
b = O.task(['css-fps-smoke'], SHA, '1.2.3.4', dt.datetime(2026, 12, 22, 6, 0, tzinfo=dt.timezone.utc))
V.ok('one run, a minute on', b['run_once_at'] == '2026-12-22T06:01:00Z' and 'cron_expression' not in b)
V.ok('no connectors, no repo attached', b['clear_mcp_connections'] is True and b['job_config']['ccr']['session_context']['sources'] == [])
V.ok('the prompt carries the script', O.script(['css-fps-smoke'], SHA, '1.2.3.4') in b['job_config']['ccr']['events'][0]['data']['message']['content'])
V.done()
