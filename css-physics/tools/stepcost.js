// node tools/stepcost.js a.html b.html [c.html…] [--samples 600] [--every 4] [--from 0]: what a step of b costs against a's, on a busy
// machine too. Every page is stepped (lib/stepper.js: one forced style + layout) from the same states, a's own run (simulated: lib/sim.js),
// and one step at a time in turn, so what else runs on the machine hits them alike: the ratio is the median over the states of b's step
// over a's from the same state. What counts is the main thread's own time in style and layout (CDP's Performance domain on thread
// ticks), so not the time it waited for a core. a is loaded twice: a against itself is the noise floor. The bodies are kept awake
// (--sleep: not).
// A measurement, no verdict. PLAIN pages of one body set.
const {launch, open, waitPhys} = require('./lib/physics'), {stepper} = require('./lib/stepper'), {sim} = require('./lib/sim'), fs = require('fs');
const argv = process.argv.slice(2), opt = (k, d) => { const i = argv.indexOf(k); return i >= 0 ? +argv.splice(i, 2)[1] : d; }, flag = k => { const i = argv.indexOf(k); return i >= 0 && !!argv.splice(i, 1); };
const N = opt('--samples', 600), EVERY = opt('--every', 4), FROM = opt('--from', 0), SLEEP = flag('--sleep'), pages = [argv[0], ...argv];
const pick = (a, q) => a[Math.min(a.length - 1, Math.floor(q * a.length))];
(async () => {
  const src = pages.map(f => fs.readFileSync(f, 'utf8')), S = sim(src[0]), states = [];
  const wake = st => { if (!SLEEP) for (const k in st) if (/^SC\d+$/.test(k)) st[k] = 0; return st; };
  let cur = S.base();
  // (the run starts over after 8 s: N / 120 times the same scene, not hours of a pile asleep)
  for (let s = 0; states.length < Math.min(N, Math.ceil(480 / EVERY)); s++) { if (s >= FROM && s % EVERY === 0) states.push({...cur}); cur = S.step(wake(cur)); }
  const b = await launch(), P = [];
  for (const [k, f] of pages.entries()) { const p = await open(b, f, {viewport: {width: 1000, height: 760}}); await waitPhys(p, 200);
    const cdp = await p.context().newCDPSession(p); await cdp.send('Performance.enable', {timeDomain: 'threadTicks'});
    const spent = async () => { const {metrics} = await cdp.send('Performance.getMetrics'), m = Object.fromEntries(metrics.map(x => [x.name, x.value])); return 1000 * (m.RecalcStyleDuration + m.LayoutDuration); };
    P.push({...await stepper(p, src[k]), spent}); }
  for (const q of P) await q.run(states[0], 5, []);     // (warm)
  const got = pages.map(() => []);
  for (let n = 0; n < N; n++) for (let j = 0; j < P.length; j++) { const k = (n + j) % P.length; const t = await P[k].spent(); await P[k].run(states[n % states.length], 1, []); got[k][n] = await P[k].spent() - t; }
  await b.close();
  const ms = got.map(g => pick([...g].sort((x, y) => x - y), 0.5));
  got.forEach((g, k) => {
    if (!k) return;
    const r = g.map((x, n) => x / got[0][n]).sort((x, y) => x - y), se = 1.25 * (pick(r, 0.84) - pick(r, 0.16)) / 2 / Math.sqrt(r.length);
    console.log(`${k === 1 ? 'a/a' : 'b/a'} ${pick(r, 0.5).toFixed(3)} ±${se.toFixed(3)}  (quartiles ${pick(r, 0.25).toFixed(2)}–${pick(r, 0.75).toFixed(2)}; medians ${ms[k].toFixed(2)} and ${ms[0].toFixed(2)} ms)  ${k === 1 ? pages[0] : pages[k]}`);
  });
})().catch(e => { console.error(e.stack); process.exit(2); });
