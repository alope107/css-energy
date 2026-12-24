#!/usr/bin/env python3
"""webkits.py — WebKit builds for Linux that stand for the Safari versions people run (harness only).

    python3 shared/webkits.py                    the versions, which are installed, and what each was built from
    python3 shared/webkits.py get 26.4 27.0      fetch them (about 100 MB each) into ~/webkits/<version>/; `get all`
    python3 shared/webkits.py check [version…]   does each behave as the Safari it stands for? (features, known bugs; PASS/FAIL)
    python3 shared/webkits.py base DIR|lib…      which commit of WebKit was this build made from? (to choose the next one)
    BROWSER=webkit WEBKIT=26.4 bash tools/smoke.sh 16      then any tool that takes BROWSER=webkit

Why not `npx playwright install`: it deletes the devcontainer image's browsers, and Playwright's WebKit is WebKit's trunk of the
day, newer than any Safari. But every build it ever published is still on its server, several a week, and Apple cuts a Safari
from trunk too: `safari-7624-branch` left main at 305413@main and became Safari 26.4, 26.5 and 26.6, with fixes picked onto it.
So the build made nearest that commit is that Safari's engine, less the later picks and Apple's own parts (Core Animation, Core
Text, CoreGraphics; here it's the WPE port, drawing with Skia and OpenGL). The feature lists of MDN's browser-compat-data agree:
each has what that Safari added and nothing the next one did (`check`).

Each build comes with the playwright-core of its own week, because its remote protocol changes with the engine
(shared/js/webkit.js loads the right one). What arrives is checked against the hashes below, unpacked with its modes and links,
nothing outside its own directory. WEBKITS=dir: somewhere else than ~/webkits.
"""
import argparse, base64, hashlib, http.client, json, os, re, shutil, stat, subprocess, sys, tarfile, tempfile, urllib.request, zipfile

HOME = os.environ.get('WEBKITS') or os.path.expanduser('~/webkits')
HERE = os.path.dirname(os.path.abspath(__file__))
BUILDS = 'https://cdn.playwright.dev/builds/webkit/{}/webkit-ubuntu-24.04.zip'
CORES = 'https://registry.npmjs.org/playwright-core/-/playwright-core-{}.tgz'

# name: the Safaris it stands for, their WebKit branch and where it left main; Playwright's build, the commits its base lies
# between (`base` below: the preference keys and CSS properties compiled in), the playwright-core that drives it, the hashes.
# (Safari versions and WebKit versions: browser-compat-data 8.1.14; the branches: WebKit's tags WebKit-7622.1.22.10.11 …)
VERSIONS = {
    '26.0': dict(safari=['26.0', '26', '26.1'], branch='7622 from 297297@main, 2025-07-11', build=2193, base='297157-297243@main',
                 core='1.55.0-alpha-2025-07-22', zip='cef41cecd05c2326693efe89a759b3ac5c370f26b9af6198669b2a41ddc50d91',
                 tgz='5I+Z3IgBDhfuZDj+26i/aqilAP7ke/UqyrY8Qq2vhlCcgvzy2++EOJy7PAOsAnAAVqU2Kzi8e+8shtgEQKJimA=='),
    '26.2': dict(safari=['26.2', '26.3'], branch='7623 from 301765@main, 2025-10-18', build=2223, base='301799-301805@main',
                 core='1.57.0-alpha-2025-10-31', zip='0f1098f0665829fb4b4d7361ef5534b618e5d59d552abfc418a2e65b0edb599b',
                 tgz='D88qSKvJNnVBX8KClEwUzAWG6rhs696dzzXjDmlckcG+QXbOhc1lXZULh/OPJc3XBI3F1/GgUrdtrJ2xNlvkww=='),
    '26.4': dict(safari=['26.4', '26.5', '26.6'], branch='7624 from 305413@main, 2026-01-10', build=2248, base='305256-305741@main',
                 core='1.58.2', zip='c8ea5ee749558b9aeb50c00dd833dfb80e3719a150f5363749aa9699c896de2c',
                 tgz='yZkEtftgwS8CsfYo7nm0KE8jsvm6i/PTgVtB8DL726wNf6H2IMsDuxCpJj59KDaxCtSnrWan2AeDqM7JBaultg=='),
    '27.0': dict(safari=['27.0', '27', '27.1', '27.2'], branch='7625 from 316606@main, 2026-07-06', build=2327, base='316524-316676@main',
                 core='1.62.0-alpha-2026-07-10', zip='b84bde536ce569ed504045d331cd5730946e714abea3572bce089267e96d7cfa',
                 tgz='MWlS6k+uqbBwHZ1Pj1osqEDqevfG1oLipI+RpdimsgNuT3INmAJvMgOQMS91jDQmCEI8AcSbm40/BsyimcWmMw=='),
    '27.3': dict(safari=['27.3'], branch='7626 from 321067@main, 2026-09-14', build=2365, base='321073-321154@main',
                 core='1.64.0-alpha-2026-09-24', zip='4a6be174256444f235be329162eb9e12e746435a3922911415101fa5c56e74e0',
                 tgz='Wc3YggMSAM8y92peIVIBrEXLUC3ycidsS6+k1C3phEEkwHLk7g57W5LRWoHNVR5pAtHnqvyooKXoMAWkqQSCrQ=='),
    'trunk': dict(safari=[], branch='main on 2026-12-20', build=2416, base='331006-331180@main',
                  core='1.67.0-alpha-2026-12-23', zip='b0695c8551d26e7c6f94d0513ca75620fa4e54fb447ff2bf052d63adbc24f539',
                  tgz='F+EH885uDzA1ZmYejlY61f8DxbgXppS08cqQsHYDKF/JLt7nev4jPm1wRYVeC+yj9kynbzkit3YGIcHbGbbVGA=='),
}


def find(want):
    """The version a Safari number names ('26.6' is the build for 26.4: one branch)."""
    for name, v in VERSIONS.items():
        if want == name or want in v['safari']:
            return name
    sys.exit(f'webkits.py: no build for {want!r}; there are {", ".join(VERSIONS)}')


def manifest(name):
    try:
        with open(os.path.join(HOME, name, 'webkit.json')) as f:
            return json.load(f)
    except OSError:
        return None


def fetch(url, digest, algo, to):
    """url into the file `to`, its hash checked."""
    h = hashlib.new(algo)
    try:
        with urllib.request.urlopen(url, timeout=60) as r, open(to, 'wb') as f:
            while b := r.read(1 << 20):
                h.update(b)
                f.write(b)
    except (OSError, http.client.HTTPException) as e:      # (a refusal, a proxy's too, a timeout, a line that drops)
        sys.exit(f'webkits.py: could not fetch {url}: {getattr(e, "reason", None) or e} '
                 f'(the network has to allow {" and ".join(u.split("/")[2] for u in (BUILDS, CORES))})')
    got = h.hexdigest() if algo == 'sha256' else base64.b64encode(h.digest()).decode()
    if got != digest:
        sys.exit(f'webkits.py: {url} is not the file this was written for ({algo} {got})')


def inside(root, *parts):
    p = os.path.normpath(os.path.join(root, *parts))
    if p != root and not p.startswith(root + os.sep):
        raise ValueError(f'{parts[-1]}: outside {root}')
    return p


def unzip(src, root):
    """A zip with its modes and symbolic links (zipfile alone keeps neither), refusing any path that leaves root."""
    links = []
    with zipfile.ZipFile(src) as z:
        for i in z.infolist():
            p, mode = inside(root, i.filename), i.external_attr >> 16
            if stat.S_ISLNK(mode):
                links.append((p, z.read(i).decode()))
            elif i.is_dir():
                os.makedirs(p, exist_ok=True)
            else:
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with z.open(i) as f, open(p, 'wb') as g:
                    shutil.copyfileobj(f, g, 1 << 20)
                os.chmod(p, (mode & 0o777) | 0o600)
    for p, target in links:       # (last: nothing is written through one)
        if os.path.isabs(target):
            raise ValueError(f'{p} -> {target}')
        inside(root, os.path.dirname(p), target)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        os.symlink(target, p)


def missing(build):
    """Shared libraries the build needs and this machine doesn't have, {library: [who needs it]}."""
    out = {}
    for port in ('minibrowser-wpe', 'minibrowser-gtk'):
        d = os.path.join(build, port)
        env = {**os.environ, 'LD_LIBRARY_PATH': f'{d}/lib:{d}/sys/lib'}
        for sub in ('bin', 'lib'):
            for f in sorted(os.listdir(os.path.join(d, sub))):
                r = subprocess.run(['ldd', os.path.join(d, sub, f)], env=env, capture_output=True, text=True)
                for lib in re.findall(r'^\s*(\S+) => not found', r.stdout, re.M):
                    out.setdefault(lib, set()).add(port)
    return out


def get(names):
    os.makedirs(HOME, exist_ok=True)
    for name in names:
        v = VERSIONS[name]
        have = manifest(name)
        if have and have['build'] == v['build'] and have['core'] == v['core']:
            print(f'{name}: already in {HOME}/{name}')
            continue
        # everything goes into a new directory beside it, renamed when complete: a killed download leaves no half build
        tmp = tempfile.mkdtemp(prefix=f'.{name}-', dir=HOME)
        try:
            print(f'{name}: Playwright\'s WebKit r{v["build"]} and playwright-core {v["core"]} …', flush=True)
            fetch(BUILDS.format(v['build']), v['zip'], 'sha256', f'{tmp}/b.zip')
            fetch(CORES.format(v['core']), v['tgz'], 'sha512', f'{tmp}/c.tgz')
            for d in ('build', 'unpacked'):
                os.mkdir(f'{tmp}/{d}')
            unzip(f'{tmp}/b.zip', f'{tmp}/build')
            with tarfile.open(f'{tmp}/c.tgz') as t:
                t.extractall(f'{tmp}/unpacked', filter='data')
            os.rename(f'{tmp}/unpacked/package', f'{tmp}/playwright-core')
            os.rmdir(f'{tmp}/unpacked')
            os.unlink(f'{tmp}/b.zip')
            os.unlink(f'{tmp}/c.tgz')
            with open(f'{tmp}/webkit.json', 'w') as f:
                json.dump({'name': name, **v}, f, indent=1)
            old = os.path.join(HOME, name)
            if os.path.exists(old):
                if not have:
                    sys.exit(f'webkits.py: {old} exists and is not one of these builds; move it away')
                shutil.rmtree(old)
            os.chmod(tmp, 0o755)
            os.rename(tmp, old)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        lost = missing(f'{HOME}/{name}/build')
        for lib, who in sorted(lost.items()):
            print(f'  missing {lib} ({", ".join(sorted(who))}): apt-get download its package, dpkg-deb -x it, and copy the library into '
                  f'{HOME}/{name}/build/<port>/sys/lib/ (no root needed)')
        print(f'  in {HOME}/{name}' + ('' if lost else '; every shared library is there'))


def listing():
    print(f'{"version":8} {"stands for Safari":18} {"WebKit branch":36} {"build":6} {"built from":20} installed')
    for name, v in VERSIONS.items():
        m = manifest(name)
        print(f'{name:8} {", ".join(s for s in v["safari"] if "." in s) or "–":18} {v["branch"]:36} r{v["build"]:<5} {v["base"]:20} '
              + ('–' if not m else f'{HOME}/{name}' + ('' if m['build'] == v['build'] else f' (r{m["build"]}: get it again)')))
    print('BROWSER=webkit WEBKIT=<version> picks one in the tools that take BROWSER=webkit; `get <version>` fetches it.')


# Which commit a build was made from. The archives don't say, but the library holds the name of every preference and CSS property
# the source had that day: compared with those files' history (a clone of WebKit's commits and trees since May 2025, 150 MB, no
# files), each narrows it to a few days, usually a few dozen commits. Where Safari's branches left main: the tags WebKit-762x.…
# (`git merge-base main <tag>`), and which Safari has which: browser-compat-data's browsers.safari.releases.
SOURCES = {'preferences': 'Source/WTF/Scripts/Preferences/UnifiedWebPreferences.yaml', 'CSS properties': 'Source/WebCore/css/CSSProperties.json'}


def base(libs, clone):
    def git(*a, inp=None):
        return subprocess.run(['git', '-C', clone, *a], input=inp, stdout=subprocess.PIPE, check=True).stdout
    if not os.path.isdir(clone):
        subprocess.run(['git', 'clone', '--bare', '--filter=blob:none', '--shallow-since=2025-05-01', '--single-branch', '-b', 'main',
                        'https://github.com/WebKit/WebKit.git', clone], check=True)
    hist = {}
    for what, f in SOURCES.items():
        rows = []
        for e in git('log', '--format=%x01%H %cI%n%B', '--', f).decode(errors='replace').split('\x01')[1:]:
            h, d = e.split('\n', 1)[0].split(' ')
            m = re.findall(r'^Canonical link: https://commits\.webkit\.org/(\d+)@main', e, re.M)
            if m:
                rows.append((int(m[-1]), h, d))
        # (every version of the file at once: one by one git would fetch each on its own)
        ids = git('rev-parse', *(f'{h}:{f}' for _, h, _ in rows)).split()
        git('-c', 'fetch.negotiationAlgorithm=noop', 'fetch', 'origin', '--no-tags', '--no-write-fetch-head', '--filter=blob:none', '--stdin',
            inp=b'\n'.join(sorted(set(ids))) + b'\n')
        out, p, names = git('cat-file', '--batch', inp=b'\n'.join(ids) + b'\n'), 0, []
        for _ in rows:
            nl = out.index(b'\n', p)
            n = int(out[p:nl].split()[2])
            body, p = out[nl + 1:nl + 1 + n].decode(), nl + n + 2
            names.append(set(re.findall(r'^([A-Za-z0-9]+):$', body, re.M)) if what == 'preferences' else set(json.loads(body)['properties']))
        hist[what] = (rows, names, set.union(*names) - set.intersection(*names))
    for lib in libs:
        if os.path.isdir(lib):
            d = next(p for p in (f'{lib}/build/minibrowser-wpe/lib', f'{lib}/minibrowser-wpe/lib') if os.path.isdir(p))
            lib = os.path.join(d, sorted((f for f in os.listdir(d) if f.startswith('libWPEWebKit-2.0.so')), key=len)[-1])
        with open(lib, 'rb') as f:
            words = set(w.decode() for w in re.findall(rb'[A-Za-z0-9-]{3,80}', f.read()))
        print(lib)
        for what, (rows, names, vary) in hist.items():
            have = vary & words
            off = [len(have ^ (n & vary)) for n in names]
            fit = [r for r, o in zip(rows, off) if o == min(off)]
            first, last = min(fit), max(fit)
            after = [r[0] for r in rows if r[0] > last[0]]
            print(f'  {what}: from {first[0]}@main ({first[2][:10]}) to before {min(after) if after else "the clone"}@main (last {last[2][:10]}; '
                  f'{min(off)} of {len(vary)} names off)')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('do', nargs='?', default='list', choices=['list', 'get', 'check', 'base'])
    ap.add_argument('what', nargs='*')
    ap.add_argument('--clone', default=os.path.join(tempfile.gettempdir(), 'webkit-history.git'), help='base: the clone of WebKit\'s history')
    a = ap.parse_args()
    if a.do == 'list':
        listing()
    elif a.do == 'get':
        get(list(VERSIONS) if a.what == ['all'] else [find(w) for w in a.what] or sys.exit('webkits.py: get which? (' + ', '.join(VERSIONS) + ', all)'))
    elif a.do == 'check':
        sys.exit(subprocess.run(['node', os.path.join(HERE, 'js', 'webkitcheck.js'), *(find(w) for w in a.what)]).returncode)
    else:
        base(a.what, a.clone)
