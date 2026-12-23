// node tools/simcheck.js page.html [steps]: does lib/sim.js (the page's CSS run in JavaScript) compute what Chrome does?
// The page's start state is stepped in Chrome (lib/stepper.js); every state on the way is also stepped once by the
// simulation, and the two next states compared, register by register. Then both run free from the start, and it says when
// they part by more than a hundredth (a pile is chaotic: a difference in the last digit grows). Load-independent.
const {launch, open, waitPhys} = require('./lib/physics'), {stepper} = require('./lib/stepper'), {sim} = require('./lib/sim');
const fs = require('fs'), V = require('../../shared/js/verdict.js')();
const [page, steps = '300'] = process.argv.slice(2);
// what a register's own rounding allows: its offset is a float around 500,000 px (1/32 px), the value 6 digits
const ALLOW = {X: 2e-3, Y: 2e-3, Z: 2e-3, OA: 1e-5, OB: 1e-5, OC: 1e-5, VX: 0.02, VY: 0.02, VZ: 0.02, WX: 2e-3, WY: 2e-3, WZ: 2e-3, SC: 1e-3};
(async () => {
  const src = fs.readFileSync(page, 'utf8'), b = await launch(), p = await open(b, page, {viewport: {width: 1000, height: 760}});
  await waitPhys(p, 200);
  const S = await stepper(p, src), M = sim(src), keys = S.names.filter(n => n !== 'TP' && n !== 'DB');
  const start = {...M.base()}, live = (await S.run(start, +steps, keys)), rows = live.rows;
  const of = r => Object.fromEntries(keys.map((k, j) => [k, r[j]])), worst = {};
  for (let s = 0; s < +steps; s++) {
    const n = M.step({...start, ...of(rows[s])});
    keys.forEach((k, j) => { const f = k.replace(/\d+$/, ''), d = Math.abs(n[k] - rows[s + 1][j]); if (!(d <= (worst[f] || {d: -1}).d)) worst[f] = {d, k, s, sim: n[k], chrome: rows[s + 1][j]}; });
  }
  for (const [f, w] of Object.entries(worst)) {
    const allow = ALLOW[f] ?? 1e-2;
    V.ok(`one step, ${f}`, w.d <= allow, `at most ${w.d.toExponential(1)} apart (allowed ${allow}), --${w.k} in step ${w.s}: ${w.sim} against Chrome's ${w.chrome}`);
  }
  const free = M.run(start, +steps, keys);
  let parted = rows.findIndex((r, s) => r.some((v, j) => Math.abs(v - free.rows[s][j]) > 0.01 && /^[XYZ]\d/.test(keys[j])));
  console.log(`run free: ${parted < 0 ? `within 0.01 px for all ${steps} steps` : `within 0.01 px for ${parted} steps of ${steps}`}; ${live.ms.toFixed(1)} ms a step in Chrome, ${free.ms.toFixed(2)} here`);
  await b.close();
  V.done();
})().catch(V.crash);
