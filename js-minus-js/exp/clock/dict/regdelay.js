// regdelay.js — how soon after a dictionary's <img> loads does a probe see it? (in-memory and on-disk profiles)
//   N=24 DELAYS=0,150,500,2000 node exp/clock/dict/regdelay.js
// For each delay, N fresh dictionaries (future Expires, or max-age) load as images; once all have loaded, wait the
// delay and probe them all. Prints how many decoded. On disk it uses paint's launcher (a fresh persistent profile).
const path = require('path'), { spawn } = require('child_process');
const B = require('../../../../shared/js/browser.js').profile('physics');
const PORT = 8790 + Math.floor(Math.random() * 100), N = +(process.env.N || 24);
const T = (() => { const d = new Date(Date.now() + 3600e3), M = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ');
  return `${d.getUTCDate()},${M[d.getUTCMonth()]},${d.getUTCFullYear()},${d.toISOString().slice(11, 19)}`; })();

async function trial(p, tag, delay, kind) {
  return p.evaluate(async ([tag, delay, N, T, kind]) => {
    const urls = [...Array(N)].map((_, i) => kind === 'max-age' ? `/p/dm/${tag}${i}` : `/p/d/${tag}${i}/${T}`);
    await Promise.all(urls.map(u => new Promise(res => { const i = new Image(); i.onload = i.onerror = res; i.src = u; })));
    const t0 = performance.now();
    await new Promise(r => setTimeout(r, delay));
    const w = await Promise.all(urls.map((_, i) => new Promise(res => {
      const im = new Image(); im.onload = () => res(1); im.onerror = () => res(0); im.src = `/p/r/${tag}${i}/1`;
    })));
    return w.reduce((a, b) => a + b, 0);
  }, [tag, delay, N, T, kind]);
}

(async () => {
  const srv = spawn('node', [path.join(__dirname, '../../../../paint/serve.js'), path.join(__dirname, 'site'), String(PORT)], { stdio: 'ignore' });
  await new Promise(r => setTimeout(r, 500));
  const b = await B.launch();
  const prof = await require('../../../../paint/tools/lib.js').profileDir();   // paint's on-disk profile
  const disk = await prof.ctx();
  for (const [name, ctx] of [['in-memory', await b.newContext()], ['on-disk', disk]]) {
    if (!ctx) { console.log(name, 'skipped'); continue; }
    const p = await ctx.newPage();
    await p.goto(`http://localhost:${PORT}/`);
    for (const kind of ['Expires', 'max-age']) {
      const out = [];
      for (const delay of (process.env.DELAYS || '0,0,5,20,50,150,500,2000').split(',').map(Number))
        out.push(`${delay} ms: ${await trial(p, `${name[3]}${kind[0]}${delay}x${out.length}`, delay, kind)}/${N}`);
      console.log(name.padEnd(10), kind.padEnd(8), out.join('  '));
    }
  }
  await b.close(); await disk.close(); prof.remove(); srv.kill();
})();
