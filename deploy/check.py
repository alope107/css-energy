#!/usr/bin/env python3
"""python3 deploy/check.py [plan|inputs]…: does a push deploy what it changed? (make deploy-check; no browser, nothing sent anywhere; ~1 min)

plan    deploy/plan.sh in a scratch repository, with the earlier runs' results made up: which projects each push builds.
inputs  each project's site built by assemble.sh in a directory that holds the files deploy/inputs lists for it and nothing else of the
        repository: a build that reads a file missing there (an import, an open(), a cp) fails, and with it this check. The files are the
        working tree's, uncommitted ones too."""
import json, os, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'shared', 'py'))
from verdict import Verdict

def run(cmd, cwd=ROOT, **env):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env={**os.environ, **env})
    return r.returncode, r.stdout, r.stderr

INPUTS = {}                                         # project (or 'all') -> its pathspecs
for line in open(os.path.join(ROOT, 'deploy', 'inputs')):
    if line.strip() and line[0] != '#': INPUTS[line.split()[0]] = line.split()[1:]
PROJECTS = [p for p in INPUTS if p != 'all']

def files(spec): return [f for f in run(['git', 'ls-files', '-co', '--exclude-standard', '-z', '--', spec])[1].split('\0') if f and os.path.isfile(os.path.join(ROOT, f))]

def build(project):
    """-> what went wrong, or '' """
    with tempfile.TemporaryDirectory() as d:
        for spec in INPUTS['all'] + INPUTS[project]:
            for f in files(spec):
                os.makedirs(os.path.dirname(os.path.join(d, 'repo', f)), exist_ok=True); shutil.copy2(os.path.join(ROOT, f), os.path.join(d, 'repo', f))
        rc, out, err = run([os.path.join(d, 'repo', 'deploy', 'assemble.sh'), project, os.path.join(d, 'site')], cwd=d, PYTHONPATH='')
        return '' if rc == 0 else err.strip().replace(os.path.join(d, 'repo') + '/', '')[-600:] or f'exit {rc}'

# what each push builds: (name, the commits after the first as {file: text}, what gh says of the runs, the ref, the projects wanted). A run is
# (commit number, event, status, conclusion), oldest first; commit 0 holds every file named anywhere in the list, and `-1` is a commit nobody has
ok = lambda n: (n, 'push', 'completed', 'success')
F, P, D = {'shared/py/fingers.py': '1'}, {'paint/a': '1'}, {'css-physics/src/fx3d.py': '1'}
ALL = ' '.join(PROJECTS)
CASES = [
    ('a shared file, both that build from it', [F], [ok(0)], 'main', 'css-physics css-fps'),
    ("css-physics's image helpers, css-fps too", [D], [ok(0)], 'main', 'css-physics css-fps'),
    ('docs only', [{'README.md': '1', 'shared/js/ab.js': '1', 'deploy/README.md': '1'}], [ok(0)], 'main', ''),
    ('how sites are assembled: all', [{'deploy/assemble.sh': '1'}], [ok(0)], 'main', ALL),
    ('the last push was cancelled while it waited', [P, F], [ok(0), (1, 'push', 'completed', 'cancelled')], 'main', 'css-physics paint css-fps'),
    ('the last push failed, this one takes its change back', [P, {'paint/a': '0'}], [ok(0), (1, 'push', 'completed', 'failure')], 'main', 'paint'),
    ('the last push succeeded', [P, F], [ok(0), ok(1)], 'main', 'css-physics css-fps'),
    ('started by hand since: not all it deployed is known', [P, {'README.md': '2'}], [ok(0), (1, 'workflow_dispatch', 'completed', 'success')], 'main', 'paint'),
    ('this run is in the list, not finished', [P], [ok(0), (1, 'push', 'in_progress', None)], 'main', 'paint'),
    ('no run on main yet', [P], [], 'main', ALL),
    ('the last good commit was force-pushed away', [P], [ok(-1)], 'main', ALL),
    ("gh can't say", [P], None, 'main', ALL),
    ('a preview: all since main, whatever ran', [P, F], [ok(1)], 'preview-x', 'css-physics paint css-fps'),
]
GH = '#!/bin/bash\n[ -s "$RUNS" ] || exit 1\nwhile [ "$1" != --jq ]; do shift; done\nexec jq -r "$2" "$RUNS"\n'      # (gh api … --jq <filter>)

def plan(case):
    name, commits, runs, ref, want = case
    with tempfile.TemporaryDirectory() as d:
        git = lambda *a: run(['git', '-c', 'user.name=x', '-c', 'user.email=x@example.com', *a], cwd=d)
        def commit(tree):
            for f, text in tree.items(): os.makedirs(os.path.dirname(os.path.join(d, f)) or d, exist_ok=True); open(os.path.join(d, f), 'w').write(text)
            for f in ('inputs', 'plan.sh'): shutil.copy2(os.path.join(ROOT, 'deploy', f), os.path.join(d, 'deploy', f))
            git('add', '-A'); rc, out, err = git('commit', '-qm', 'x'); assert rc == 0, out + err
            return git('rev-parse', 'HEAD')[1].strip()
        git('init', '-q', '-b', 'main'); os.makedirs(os.path.join(d, 'deploy'))
        shas = [commit({f: '0' for c in CASES for t in c[1] for f in t})]
        if ref != 'main': git('update-ref', 'refs/remotes/origin/main', 'HEAD')
        shas += [commit(t) for t in commits]
        if runs is not None:
            json.dump({'workflow_runs': [dict(head_sha='f' * 40 if n < 0 else shas[n], event=e, status=s, conclusion=c, run_started_at=f'2026-01-01T00:00:{k:02}Z')
                                         for k, (n, e, s, c) in reversed(list(enumerate(runs)))]}, open(os.path.join(d, 'runs.json'), 'w'))
        os.makedirs(os.path.join(d, 'bin')); gh = os.path.join(d, 'bin', 'gh'); open(gh, 'w').write(GH); os.chmod(gh, 0o755)
        rc, out, err = run([os.path.join(d, 'deploy', 'plan.sh')], cwd=d, EVENT='push', REF=f'refs/heads/{ref}', INPUT_PROJECTS='', GITHUB_REPOSITORY='o/r',
                           RUNS=os.path.join(d, 'runs.json'), PATH=os.path.join(d, 'bin') + ':' + os.environ['PATH'])
        return ' '.join(out.split()) if rc == 0 else f'exit {rc}: {err}'

if __name__ == '__main__':
    V, parts = Verdict(), sys.argv[1:] or ['plan', 'inputs']
    with ThreadPoolExecutor(8) as ex:
        if 'plan' in parts:
            for case, got in zip(CASES, ex.map(plan, CASES)): V.ok(f'plan: {case[0]}', got == case[4], got or 'nothing')
            for named, want in (('all', ALL), ('paint css-fps', 'paint css-fps'), ('paint nope', None)):
                rc, out, _ = run([os.path.join(ROOT, 'deploy', 'plan.sh')], EVENT='workflow_dispatch', INPUT_PROJECTS=named, REF='refs/heads/x')
                V.ok(f'plan: by hand, "{named}"', (rc != 0) if want is None else ' '.join(out.split()) == want, ' '.join(out.split()) + (f' (exit {rc})' if rc else ''))
        if 'inputs' in parts:
            empty = [s for specs in INPUTS.values() for s in specs if not files(s)]
            V.ok('inputs: every path listed exists', not empty, ' '.join(empty))
            for p, wrong in zip(PROJECTS, ex.map(build, PROJECTS)): V.ok(f'inputs: {p} builds from what is listed', not wrong, wrong)
    V.done()
