"""checkall.py name=command... — run each command in turn (bash, from the current directory), whatever the ones before
it did, its output showing as it comes; then one verdict line per command and the summary (shared/README.md#passfail):
`PASS name: 41 s` or `FAIL name: exit 1, 41 s`, then `PASS n/n` or `FAIL k of n: names`; exit 1 if any failed.
For the repo root's `make check`, `make check-quick` and `make test-shared`. A command whose make found checks up to
date (shared/make/report.sh's `up to date:` lines) says how many, so a summary tells a real run from a skip."""
import os, subprocess, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'py'))
from verdict import Verdict

jobs = [a.split('=', 1) for a in sys.argv[1:]]
if not jobs or any(len(j) != 2 for j in jobs):
    sys.exit('usage: checkall.py name=command...')
results = []
for name, cmd in jobs:
    print(f'== {name}: {cmd}', flush=True)
    t0, skipped = time.time(), 0
    p = subprocess.Popen(['bash', '-c', cmd], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    for line in p.stdout:
        sys.stdout.buffer.write(line); sys.stdout.flush()
        skipped += line.startswith(b'up to date: ')
    rc = p.wait()
    results.append((name, rc, time.time() - t0, skipped))
print('== summary', flush=True)
v = Verdict()
for name, rc, secs, skipped in results:
    v.ok(name, rc == 0, (f'exit {rc}, ' if rc else '') + f'{secs:.0f} s' + (f', {skipped} up to date (not re-run)' if skipped else ''))
v.done()
