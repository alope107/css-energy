#!/usr/bin/env python3
"""The dev containers' configs (.devcontainer/README.md), as far as they can be checked without docker: the GPU one is the
default plus the differences listed here, and its host-side scripts say what they should, with a folder in place of /dev and
a stand-in for docker."""
import json, os, shutil, subprocess, sys, tempfile
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
DC, GPU = os.path.join(ROOT, '.devcontainer'), os.path.join(ROOT, '.devcontainer', 'gpu')
fails, n = [], 0


def case(name, ok, note=''):
    global n
    n += 1
    print(f"{'PASS' if ok else 'FAIL'} {name}{': ' + note if note else ''}")
    if not ok: fails.append(name)


def load(*p): return json.load(open(os.path.join(*p)))
def write(path, text, mode=0o755):
    with open(path, 'w') as f: f.write(text)
    os.chmod(path, mode)


base, gpu = load(DC, 'devcontainer.json'), load(GPU, 'devcontainer.json')
want = json.loads(json.dumps(base))
want['name'] = gpu['name']
want['build'] = {'dockerfile': '../Dockerfile', 'context': '..'}
want['features']['./devices'] = {}
want['initializeCommand'] = 'bash .devcontainer/gpu/host.sh'
want['runArgs'] += ['--device=/dev/dri', '--device=/dev/kvm']
want['appPort'] = ['8771:8771']
want['mounts'] = gpu['mounts']
case('config', gpu == want and gpu['name'] != base['name'],
     'the default one plus the devices' if gpu == want else 'differs in ' + ', '.join(k for k in {**gpu, **want} if gpu.get(k) != want.get(k)))
targets = [dict(f.split('=', 1) for f in m.split(','))['target'] for m in gpu['mounts']]
case('claude-volume', targets[0] == '/home/pwuser/.claude' and '${devcontainerId}' not in gpu['mounts'][0], "the default container's by name")
case('lock', load(DC, 'devcontainer-lock.json') == load(GPU, 'devcontainer-lock.json'), 'the same Feature versions')
folders = [t.rsplit('/', 1)[1] for t in targets[1:]]
lists = {f: open(os.path.join(GPU, f)).read() for f in ('copy-home.sh', 'devices/install.sh')}
case('folders', all(' '.join(folders) in s for s in lists.values()), f"{' '.join(folders)}: the same in the mounts, {' and '.join(lists)}")

with tempfile.TemporaryDirectory() as T:
    os.makedirs(f'{T}/gpu/devices')
    shutil.copy(f'{GPU}/host.sh', f'{T}/gpu')
    dev = f'{T}/dev'
    def host():
        r = subprocess.run(['bash', f'{T}/gpu/host.sh'], env={**os.environ, 'DEV': dev}, capture_output=True, text=True)
        return r.returncode, r.stdout
    os.makedirs(f'{dev}/dri/by-path')
    code, out = host()
    case('no-devices', code == 1 and f'no {dev}/kvm' in out and 'delete that --device line' in out, 'host.sh stops and says which')
    for f in ('dri/card1', 'dri/renderD128', 'kvm'): write(f'{dev}/{f}', '', 0o660)
    code, out = host()
    gids = open(f'{T}/gpu/devices/gids').read().split('\n')
    case('groups', code == 0 and gids[0].split()[0] == str(os.stat(f'{dev}/kvm').st_gid) and gids[1:] == [''], f'one line for one group: {gids[0]}')

    # install.sh with commands that only say what they were asked: 992 is new here, 44 the image's own video
    os.makedirs(f'{T}/bin')
    say = 'echo "$(basename "$0") $*" >> "$SAID"\n'
    for c in ('apt-get', 'groupadd', 'usermod', 'install', 'rm'): write(f'{T}/bin/{c}', '#!/bin/bash\n' + say)
    write(f'{T}/bin/getent', '#!/bin/bash\nif [ "$2" = 44 ]; then echo video:x:44:; elif grep -q "groupadd -g $2 " "$SAID"; then echo "$(sed -n "s/groupadd -g $2 //p" "$SAID"):x:$2:"; else exit 2; fi\n')
    shutil.copy(f'{GPU}/devices/install.sh', f'{T}/gpu/devices')
    write(f'{T}/gpu/devices/gids', '0 root\n44 video\n992 render\n')
    r = subprocess.run(['bash', f'{T}/gpu/devices/install.sh'], capture_output=True, text=True,
                       env={**os.environ, 'PATH': f"{T}/bin:{os.environ['PATH']}", 'SAID': f'{T}/said', '_REMOTE_USER': 'pwuser', '_REMOTE_USER_HOME': '/home/pwuser'})
    said = open(f'{T}/said').read()
    case('install', r.returncode == 0 and [l for l in said.split('\n') if l.startswith(('groupadd', 'usermod'))] ==
         ['usermod -aG video pwuser', 'groupadd -g 992 render', 'usermod -aG render pwuser'], "the user joins the devices' groups, not root's" if r.returncode == 0 else r.stderr[-300:])

    # copy-home.sh: docker's volumes and the old container's home are folders
    write(f'{T}/bin/docker', r'''#!/bin/bash
case $1 in
ps) echo old1;;
inspect) echo sha256:x;;
cp) d=${2#old1:/home/pwuser/}; tar c -C "$FAKE/home" "$d";;
run) for a; do case $a in css-energy-*:/v/*) v=${a%%:*};; esac; last=$a; done
  d=${v#css-energy-}; mkdir -p "$FAKE/vol/$d"
  if [ "$last" = /v ]; then tar x -p -C "$FAKE/vol"; else ls -A "$FAKE/vol/$d"; fi;;
esac
''')
    for d, f in (('src', 'a'), ('android', 'b')): os.makedirs(f'{T}/home/{d}/sub'); write(f'{T}/home/{d}/sub/{f}', d, 0o644)
    os.makedirs(f'{T}/vol/android'); write(f'{T}/vol/android/mine', 'x', 0o644)
    r = subprocess.run(['bash', f'{GPU}/copy-home.sh', 'src', 'android'], capture_output=True, text=True,
                       env={**os.environ, 'PATH': f"{T}/bin:{os.environ['PATH']}", 'FAKE': T})
    case('copy-home', r.returncode == 0 and os.path.exists(f'{T}/vol/src/sub/a') and os.listdir(f'{T}/vol/android') == ['mine'],
         'fills an empty volume, leaves a full one alone' if r.returncode == 0 else r.stderr[-300:])

print(f'FAIL {len(fails)} of {n}: ' + ', '.join(fails) if fails else f'PASS {n}/{n}')
sys.exit(1 if fails else 0)
