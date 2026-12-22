"""checkall.py [name=command... --] name=command... — run the commands (bash, from the current directory), whatever the
others did; then one verdict line per command and the summary (shared/README.md#passfail): `PASS name: 41 s` or
`FAIL name: exit 1, 41 s`, then `PASS n/n` or `FAIL k of n: names`; exit 1 if any failed.
Those before `--` run at once (for checks whose verdict can't depend on load), each one's output printed when it ends;
the rest one after another, their output showing as it comes (browser checks: real time, so alone).
For the repo root's `make check`, `make check-quick` and `make test-shared`. A command whose make found checks up to
date (shared/make/report.sh's `up to date:` lines) says how many, so a summary tells a real run from a skip."""
import os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'py'))
from verdict import Verdict

args = sys.argv[1:]
cut = args.index('--') if '--' in args else 0
jobs = [a.split('=', 1) for a in args if a != '--']
if not jobs or any(len(j) != 2 for j in jobs) or args.count('--') > 1:
    sys.exit('usage: checkall.py [name=command... --] name=command...')


def run(cmd, show=None):
    """-> (exit status, seconds, checks up to date, output)"""
    t0, skipped, out = time.time(), 0, []
    p = subprocess.Popen(['bash', '-c', cmd], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    for line in p.stdout:
        if show: show(line)
        else: out.append(line)
        skipped += line.startswith(b'up to date: ')
    return p.wait(), time.time() - t0, skipped, b''.join(out)


def show(b):
    sys.stdout.buffer.write(b); sys.stdout.flush()


results = {}
if cut:
    with ThreadPoolExecutor(cut) as pool:
        for f in as_completed(fs := {pool.submit(run, cmd): i for i, (_, cmd) in enumerate(jobs[:cut])}):
            i = fs[f]; results[i] = f.result()
            print(f'== {jobs[i][0]}: {jobs[i][1]}', flush=True); show(results[i][3])
for i, (name, cmd) in enumerate(jobs[cut:], cut):
    print(f'== {name}: {cmd}', flush=True)
    results[i] = run(cmd, show)
print('== summary', flush=True)
v = Verdict()
for i, (name, _) in enumerate(jobs):
    rc, secs, skipped, _ = results[i]
    v.ok(name, rc == 0, (f'exit {rc}, ' if rc else '') + f'{secs:.0f} s' + (f', {skipped} up to date (not re-run)' if skipped else ''))
v.done()
