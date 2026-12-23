// stress.js page.html scenes | drops [seeds] | throws [targets] | trace <seed> <body> <from> <to>: how the solver does with odd shapes (bodies.py's page), stepped one
// step at a time (tools/lib/stepper.js), so load changes nothing but its length. A measurement, not a pass/fail check.
// SIM=1: without a browser (tools/lib/sim.js), in seconds.
//   scenes  the page's own scenes, 8 s each       drops  every body dropped at random, 8 s each (seeds: 1-4)
//   throws  zero g, one body thrown square at a thin one's broad face at 100-3000 px/s: does it pass through?
// Spins are held within +-150 rad/s per axis, as the live registers hold them; SPIN=n: also to n rad/s,
// keeping their direction (an experiment). dump <seeds>: the drops' starts as JSON.
// Prints per scene: bodies through a thin one, deepest overlaps by pair, energy, who is still awake at the end.
const {launch, open, waitPhys, bodyInfo} = require('../../tools/lib/physics'), {stepper} = require('../../tools/lib/stepper');
const I = require('../../tools/lib/invariants'), fs = require('fs');
const {sim} = require('../../tools/lib/sim'), SIM = process.env.SIM === '1';
const [page, mode, seeds = '1-4'] = process.argv.slice(2);
const C = I.solverConsts(), WX = 280, WZ = 180, CEIL = 280;
const NAMES = ['needle', 'plank', 'sheet', 'tabletop', 'pole', 'toothpick', 'domino1', 'domino2', 'domino3', 'tile', 'crumb1', 'crumb2', 'chip', 'block', 'marble', 'ball'];
const id = n => NAMES.indexOf(n), dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], sub = (a, b) => a.map((x, k) => x - b[k]);
const len = a => Math.hypot(...a), mid = 1;
const planes = [['floor', [0, -1, 0], [0, 0, 0]], ['ceiling', [0, 1, 0], [0, -CEIL, 0]], ['wall -x', [1, 0, 0], [-WX, 0, 0]],
  ['wall +x', [-1, 0, 0], [WX, 0, 0]], ['wall -z', [0, 0, 1], [0, 0, -WZ]], ['wall +z', [0, 0, -1], [0, 0, WZ]]].map(([name, n, p]) => ({name, n, p}));

// ZYX Euler angles, as rigid3d.py quat() takes them
function euler(q) { const m = I.rotm(q); return [Math.atan2(m[2][1], m[2][2]), Math.asin(Math.max(-1, Math.min(1, -m[2][0]))), Math.atan2(m[1][0], m[0][0])]; }

// the steps at which body a's centre crosses box b's middle plane (its thinnest axis) inside b's broad face
function through(W, S) {
  const out = [];
  W.bodies.forEach((b, j) => {
    if (b.k !== 'box') return;
    const t = b.h.indexOf(Math.min(...b.h)), o = [0, 1, 2].filter(k => k !== t);
    const at = (s, i) => { const d = sub(S[s][i].c, S[s][j].c); return S[s][j].A.map(a => dot(a, d)); };
    W.bodies.forEach((_, i) => {
      if (i === j) return;
      for (let s = 1, p = at(0, i); s < S.length; s++) { const q = at(s, i);
        if (p[t] * q[t] < 0 && o.every(k => Math.abs(p[k]) < b.h[k] && Math.abs(q[k]) < b.h[k])) out.push([i, j, s, len(sub(S[s - 1][i].v, S[s - 1][j].v))]);
        p = q; }
    });
  });
  return out;
}
function report(name, W, rows) {
  const A = I.analyse(W, rows), S = A.S, lim = C.SLOP + C.MAXCORR + C.g * C.h ** 2, pairs = {};
  A.G.forEach((g, s) => g.forEach((gs, i) => gs.forEach(gp => {
    if (gp.j >= 0 && gp.j < i || -gp.gap <= lim) return;
    const k = `${NAMES[i]}/${gp.j >= 0 ? NAMES[gp.j] : gp.other}`, e = pairs[k] ||= {deep: 0, steps: 0, at: 0, last: 0};
    e.steps++; e.last = s; if (-gp.gap > e.deep) { e.deep = -gp.gap; e.at = s; }
  })));
  console.log(`== ${name}: ${rows.length - 1} steps`);
  const th = through(W, S);
  console.log(`  through a thin body: ${th.length ? th.map(([i, j, s, v]) => `${NAMES[i]}→${NAMES[j]} step ${s} (${v.toFixed(0)} px/s)`).join(', ') : 'none'}`);
  const ps = Object.entries(pairs).sort((a, b) => b[1].deep - a[1].deep);
  console.log(`  overlaps over ${lim.toFixed(1)} px: ${ps.length} pairs` + ps.slice(0, 9).map(([k, e]) => `\n    ${k}: ${e.deep.toFixed(1)} px at step ${e.at}, ${e.steps} steps, last ${e.last}`).join(''));
  const e = I.energyCheck(W, A), st = I.settle(W, A);
  console.log(`  energy: ${e.bad ? `${e.bad} of ${e.n} steps too high; ${e.worst.what}` : 'ok'}`);
  console.log(`  settle: ${st.bad ? st.worst.what : 'all asleep'}`.replace(/body (\d+)/g, (_, k) => NAMES[k]));
  const first = W.bodies.map((_, i) => { let s = S.length - 1; while (s > 0 && S[s - 1][i].sc > C.SLEEP_K + 0.5) s--; return s; });
  console.log(`  asleep for good at step: ${first.map((s, i) => `${NAMES[i]} ${s}`).join(', ')}`);
  const bad = S.at(-1).map((s, i) => [i, s]).filter(([, s]) => s.c.some(x => !isFinite(x)) || Math.abs(s.c[0]) > WX + 1 || Math.abs(s.c[2]) > WZ + 1 || s.c[1] > 1);
  if (bad.length) console.log(`  OUT OF THE TRAY: ${bad.map(([i, s]) => NAMES[i] + ' ' + s.c.map(x => x.toFixed(0))).join('; ')}`);
}
(async () => {
  const src = fs.readFileSync(page, 'utf8'), b = SIM ? null : await launch(), p = b && await open(b, page, {viewport: {width: 1000, height: 760}});
  if (p) await waitPhys(p, 200);
  const S = p ? await stepper(p, src) : sim(src), bodies = bodyInfo(src).map(x => I.massProps(x, C.DENS)), n = bodies.length, keys = I.keysFor(n);
  const W = {C, bodies, planes, statics: []}, idle = {GI: 0, GT: 0, GOX: 0, GOY: 0, GOZ: 0, att: 0, kick: 0, rst: 0};
  const at = (c, q = [1, 0, 0, 0], v = [0, 0, 0], w = [0, 0, 0]) => ({c, q, v, w, sc: 0});
  const run = async (st, steps, more) => (await S.run({...Object.assign({}, ...st.map((s, i) => I.pack(i, s))), ...idle, ...more}, steps, keys, {axis: 150, norm: +process.env.SPIN || 0})).rows;
  const range = seeds.split('-').map(Number);
  if (mode === 'scenes') for (const [name, sc] of Object.entries(JSON.parse(fs.readFileSync(page.replace('.html', '.json'))).scenes))
    report(name, W, await run(sc.map(o => at(o.p, I.quatEuler(...o.rot), o.v, o.w)), 480));
  if (['drops', 'trace', 'dump'].includes(mode)) for (let k = range[0]; k <= (range[1] ?? range[0]); k++) {
    const r = I.rng(k * 77 + 5), u = (a, z) => a + (z - a) * r(), st = [];
    for (let i = 0; i < n; i++) for (let t = 0; ; t++) {   // (clear of the walls and each other)
      const s = at([u(-230, 230), u(-240, -20), u(-140, 140)], I.quatEuler(u(-3, 3), u(-1.5, 1.5), u(-3, 3)), [u(-300, 300), u(-200, 200), u(-300, 300)], [u(-4, 4), u(-4, 4), u(-4, 4)]);
      if (planes.every(pl => I.planeGap(bodies[i], {...s, A: I.axes(I.rotm(s.q))}, pl) > 2) &&
          st.every((o, j) => I.pairGap(bodies[i], {...s, A: I.axes(I.rotm(s.q))}, bodies[j], {...o, A: I.axes(I.rotm(o.q))}) > 1)) { st.push(s); break; }
      if (t > 20000) throw new Error('no room for ' + NAMES[i]);
    }
    if (mode === 'dump') { console.log(JSON.stringify({[`drop${k}`]: st.map(({c, q, v, w}) => ({p: c, rot: euler(q), v, w}))})); continue; }
    const rows = await run(st, 480);
    if (mode === 'drops') { report(`drop ${k}`, W, rows); continue; }
    const [i, a, z] = [id(process.argv[5]), +process.argv[6], +process.argv[7]], A = I.analyse(W, rows);
    for (let s = a; s <= z; s++) { const o = A.S[s][i], wl = o.A.map(u => dot(u, o.w));
      console.log(`${s} c ${o.c.map(x => x.toFixed(1)).join(' ')} v ${o.v.map(x => x.toFixed(0)).join(' ')} spin about its axes ${wl.map(x => x.toFixed(1)).join(' ')} sc ${o.sc.toFixed(0)} | ` +
        A.G[s][i].filter(g => g.gap < 0.5).map(g => `${g.j >= 0 ? NAMES[g.j] : g.other} ${g.gap.toFixed(1)}`).join(', ')); }
  }
  if (mode === 'throws') {
    // zero g through the page's radio: the stepper reads --gy off the page
    if (p) await p.evaluate(() => { document.getElementById('LS').style.setProperty('--gy', '0'); document.getElementById('g-zero').checked = true; });
    const speeds = [100, 200, 300, 450, 600, 900, 1300, 2000, 3000];
    for (const target of (process.argv[4] || 'sheet,tabletop,tile,domino1,plank').split(',')) for (const shot of ['marble', 'crumb1', 'chip', 'toothpick', 'needle', 'domino2', 'block', 'ball']) {
      const j = id(target), i = id(shot), h = bodies[j].h, t = h.indexOf(Math.min(...h)), out = [];
      for (const v of speeds) for (const phase of [0, 0.5]) {
        // the target's thin axis turned to x; the shot flies along +x, its longest axis first
        const Q = {0: [1, 0, 0, 0], 1: I.quatEuler(0, 0, Math.PI / 2)}[t], L = bodies[i].k === 'box' ? bodies[i].h[0] : bodies[i].r;
        const st = NAMES.map((_, k) => ({...at([600 + 300 * k, -3000, 3000]), sc: C.SLEEP_K + 1}));
        st[j] = at([40, -140, 0], Q); st[i] = at([40 - h[t] - L - 6 - phase * v * C.h, -140, 0], [1, 0, 0, 0], [v, 0, 0]);
        const rows = await run(st, 14, {gy: 0}), Ss = I.analyse(W, rows).S, last = Ss.at(-1);
        out.push([v, Ss.some((s, q) => q && s[i].c[0] > s[j].c[0]) ? 'T' : '.']);
      }
      const by = speeds.map(v => out.filter(o => o[0] === v).map(o => o[1]).join('')).join(' ');
      console.log(`${shot.padEnd(9)} at ${target.padEnd(9)} ${by}`);
    }
    console.log(`(speeds ${speeds.join(' ')} px/s, two phases each; T: went through)`);
  }
  if (b) await b.close();
})().catch(e => { console.error(e); process.exit(1); });
