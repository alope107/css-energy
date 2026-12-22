// openab.js BASE_REF [rounds=6]: what a portal's opening costs, this tree's page against BASE_REF's (harness only).
// Builds both labs, then runs tools/opencost.js on them in turn, main's twice (the noise), the order rotating every
// round; prints the median of the per-round ratios to BASE_REF's page, with the quartiles, for every cost field.
//   MODES=move,first (opencost.js's MODE); all its environment settings apply (Q=min, VW, GPU=1…)
// `cpu`: main-thread ms per opening after the shot's frame (main x frames); `all`: cpu + the shot's frame + draws + raster.
const {execSync} = require('child_process'), fs = require('fs');
const sh = (c, env) => execSync(c, {encoding: 'utf8', stdio: ['ignore', 'pipe', 'inherit'], env: {...process.env, ...env}, maxBuffer: 1 << 28});
const [ref, R = 6] = process.argv.slice(2), MS = +(process.env.MS || 650), dir = fs.mkdtempSync(require('os').tmpdir() + '/openab-');
sh('make page'); fs.copyFileSync('out/cascade.html', 'out/_ab_new.html');
sh(`git -C .. archive ${ref} | tar -x -C ${dir} && (cd ${dir}/css-fps && PLAIN=1 python3 src/build.py out/cascade.html) && cp ${dir}/css-fps/out/cascade.html out/_ab_base.html && cp out/_ab_base.html out/_ab_base2.html`);
fs.rmSync(dir, {recursive: true});
const V = ['base', 'base2', 'new'], q = (v, p) => { v = [...v].sort((a, b) => a - b); const i = (v.length - 1) * p, k = Math.floor(i); return v[k] + (i - k) * (v[Math.min(k + 1, v.length - 1)] - v[k]); };
for (const MODE of (process.env.MODES || 'move,first').split(',')) {
  const rows = [];
  for (let r = 0; r < +R; r++) { const o = {};
    for (let k = 0; k < 3; k++) { const v = V[(k + r) % 3], j = JSON.parse(sh(`node tools/opencost.js out/_ab_${v}.html`, {MODE, N: process.env.N || '4'}).trim().split('\n').pop());
      const n = j.fps * MS / 1000; j.cpu = j.main * n; j.all = j.cpu + j.first + j.draw * n + j.raster; o[v] = j; }
    rows.push(o); }
  for (const f of ['first', 'main', 'style', 'draw', 'raster', 'fps', 'cpu', 'all']) { const m = v => q(rows.map(o => o[v][f]), .5).toFixed(1), ra = v => { const x = rows.map(o => o[v][f] / o.base[f]); return `${q(x, .5).toFixed(2)} (${q(x, .25).toFixed(2)}-${q(x, .75).toFixed(2)})`; };
    console.log(`${MODE} ${f.padEnd(6)} base ${m('base')} new ${m('new')}  A/A ${ra('base2')}  new/base ${ra('new')}`); }
}
for (const v of V) fs.rmSync(`out/_ab_${v}.html`);
