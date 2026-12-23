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
    V.ok('pressure: the higher of avg10 and avg60, of some, not full', O.pressure(f) == 64.11, str(O.pressure(f)))
    V.ok('no pressure file', O.pressure(f + 'x') is None)

    up, w = os.path.join(d, 'up.git'), os.path.join(d, 'w')
    def g(*a): subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *a], cwd=w if os.path.isdir(w) else d, check=True, capture_output=True)
    g('init', '-q', '--bare', up); g('init', '-q', '-b', 'main', w)
    def put(s): open(os.path.join(w, 'a'), 'w').write(s)
    put('1'); g('add', 'a'); g('commit', '-qm', 'one'); g('remote', 'add', 'origin', up); g('push', '-q', 'origin', 'main')
    sha, why = O.commit(cwd=w)
    V.ok('a pushed commit goes', len(sha or '') == 40 and why is None, str(why))
    def out(*a): return subprocess.run(['git', *a], cwd=w, check=True, capture_output=True, text=True).stdout.strip()
    def ci(why): return why.split('git push origin ')[1].split(':')[0]        # the commit it says to push
    os.environ.update({f'GIT_{r}_{k}': v for r in ('AUTHOR', 'COMMITTER') for k, v in (('NAME', 't'), ('EMAIL', 't@t'))})
    # a branch with a commit of its own
    g('switch', '-qc', 'mine'); put('2'); g('commit', '-qam', 'two'); sha, why = O.commit(cwd=w)
    V.ok('an unpushed commit stops it, with the push', sha is None and '1 commits public' in why and ':refs/heads/ci/mine' in why, str(why))
    V.ok('it is the commit itself', ci(why) == out('rev-parse', 'HEAD')[:12], str(why))
    g('push', '-q', 'origin', 'HEAD:refs/heads/ci/mine'); sha, why = O.commit(cwd=w)
    V.ok('on a ci/ branch it goes', sha is not None, str(why))
    # uncommitted changes go as a commit; nothing here moves
    put('3'); open(os.path.join(w, 'loose'), 'w').write('x'); was = out('status', '--porcelain'), out('rev-parse', 'HEAD'); sha, why = O.commit(cwd=w)
    V.ok('uncommitted changes make a commit', sha is None and out('show', ci(why) + ':a') == '3', str(why))
    V.ok('the untracked file is named, not sent', 'loose' in why and 'loose' not in out('ls-tree', '--name-only', ci(why)), str(why))
    V.ok('the work tree, HEAD and the stash stay', (out('status', '--porcelain'), out('rev-parse', 'HEAD')) == was and not out('stash', 'list'))
    V.ok('a fast-forward of the last ci/ push', subprocess.run(['git', 'merge-base', '--is-ancestor', 'origin/ci/mine', ci(why)], cwd=w).returncode == 0)
    g('push', '-q', 'origin', ci(why) + ':refs/heads/ci/mine'); sha, why = O.commit(cwd=w)
    V.ok('pushed, the same changes go', sha is not None and out('show', sha + ':a') == '3', str(why))
    V.ok('--ref ignores them', O.commit('origin/main', cwd=w)[0] == out('rev-parse', 'origin/main'))
    # main has another session's unpushed commit, the branch builds on it
    os.remove(os.path.join(w, 'loose')); g('checkout', '-q', '.'); g('switch', '-q', 'main'); open(os.path.join(w, 'theirs'), 'w').write('secret'); g('add', 'theirs'); g('commit', '-qm', 'not ours')
    sha, why = O.commit(cwd=w)
    V.ok('on main, nothing of ours to push', sha is None and 'Only the user' in why and 'git push' not in why, str(why))
    g('switch', '-qc', 'on-main'); put('4'); g('commit', '-qam', 'four'); sha, why = O.commit(cwd=w); c = ci(why)
    V.ok("another session's commit stays private", 'theirs' not in out('ls-tree', '--name-only', c) and out('show', c + ':a') == '4'
         and out('rev-list', c, '--not', '--remotes=origin') == out('rev-parse', c) and 'without the 1 unpushed' in why, str(why))
    open(os.path.join(w, 'theirs'), 'w').write('changed'); sha, why = O.commit(cwd=w)
    V.ok('changes that need it: no push', sha is None and 'theirs' in why and 'git push' not in why, str(why))

s = O.script(O.CHECKS, SHA, '1.2.3.4')
V.ok('the script is valid bash', subprocess.run(['bash', '-n'], input=s, text=True, capture_output=True).returncode == 0)
V.ok('no placeholder is left', '@' not in s.replace('$@', ''), s)
V.ok('every check is in it', all(c in s for c in O.CHECKS.values()))
b = O.task({'css-fps-smoke': O.CHECKS['css-fps-smoke']}, SHA, '1.2.3.4', dt.datetime(2026, 12, 22, 6, 0, tzinfo=dt.timezone.utc))
V.ok('one run, a minute on', b['run_once_at'] == '2026-12-22T06:01:00Z' and 'cron_expression' not in b)
V.ok('no connectors, no repo attached', b['clear_mcp_connections'] is True and b['job_config']['ccr']['session_context']['sources'] == [])
V.ok('the prompt carries the script', O.script({'css-fps-smoke': O.CHECKS['css-fps-smoke']}, SHA, '1.2.3.4') in b['job_config']['ccr']['events'][0]['data']['message']['content'])
r = O.script({'run1': "echo 'a b' && node x.js {}"}, SHA, '1.2.3.4')
V.ok('a quoted command survives', subprocess.run(['bash', '-c', 'check() { printf %s "$2"; }\n' + r[r.index('check run1'):]], text=True, capture_output=True).stdout == "echo 'a b' && node x.js {}", r[-120:])
V.ok('npm packages: css-physics, and what a command names', 'for p in css-physics; do' in r and 'for p in css-physics paint; do' in O.script({'paint-test': O.CHECKS['paint-test']}, SHA, '1.2.3.4'))
V.ok('every check has its time', set(O.SECONDS) == set(O.CHECKS))
V.ok('the checks on frames are checks', O.FRAMES < set(O.CHECKS))
def ask(*a, **env):
    r = subprocess.run([sys.executable, O.__file__, *a], capture_output=True, text=True, env={**os.environ, **env}); return r.returncode, r.stdout
if O.on_frames():
    V.ok('on frames: here, whatever the load', all(ask(c)[0] == 0 and 'LOCAL' in ask(c)[1] and 'changes nothing' in ask(c)[1] for c in sorted(O.FRAMES)))
V.ok('PUMP=0: by the load', 'changes nothing' not in ask('css-fps-smoke', PUMP='0', PATH=os.environ['PATH'], GIT_DIR='/nonexistent')[1])
V.ok('every alias is a check', all(v in O.CHECKS and k not in O.CHECKS for k, v in O.ALIASES.items()))
V.done()
