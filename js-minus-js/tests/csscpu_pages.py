"""csscpu_pages.py dir [maxsteps] — CSS CPU pages for level C2: for each suite program of at most maxsteps steps
(default 1500), the image of its padded editor source and the page machine/gen_css.py builds from it, with Node's
output as the expected console. Writes dir/<name>.html and .json.
The net_* programs are left out: they need the page served by its gateway (make l5-net)."""
import sys, os, json, glob, subprocess
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('compiler', 'machine', 'readback', 'tests')]
import cc_ref as R, ccpage5 as C
from par import pmap, jobs
lib = json.load(open(os.path.join(ROOT, 'compiler', 'lib.json')))
out = sys.argv[1]; maxsteps = int(sys.argv[2]) if len(sys.argv) > 2 else 1500
os.makedirs(out, exist_ok=True)
def one(f):
    name = os.path.basename(f)[:-3]
    if name.startswith('net_'): return None
    im = R.image(C.padded_source(open(f).read().rstrip('\n'), 24, 64), lib, ram=True)
    if im['steps'] > maxsteps: return None
    im['expected'] = open(f[:-3] + '.out').read()
    json.dump(im, open(os.path.join(out, name + '.json'), 'w'))
    return name
def pages(names):     # (one gen_css.py for many: a page of its own each took 1.2 s of CPU, nearly all of it the CSS they share)
    subprocess.run([sys.executable, os.path.join(ROOT, 'machine', 'gen_css.py'), *(os.path.join(out, n + x) for n in names for x in ('.json', '.html'))], check=True, capture_output=True)
names = [n for n in pmap(one, sorted(glob.glob(os.path.join(ROOT, 'tests', 'suite', '*.js')))) if n]
n = min(jobs(), len(names)); list(pmap(pages, [names[i::n] for i in range(n)]))
open(os.path.join(out, 'list.txt'), 'w').write('\n'.join(names) + '\n')
print(len(names), 'pages')
