// node tools/invariants.js [--seeds 1-6|3,5] [--families tumble,drop,rest,corner] [--quick] [--dump] [--pages] [--out DIR]
// Physical invariants on seeded random scenes, step by step (pass/fail; `make invariants`, `make invariants-quick`).
// Each seed draws a body set (4 boxes, 2-4 spheres, random sizes; built with BODIES_JSON into DIR/seed<k>.html, which
// has one scene radio per scene) and one scene per family:
//   tumble   zero g, every body flying and spinning in the tray: apart, spin, depth, energy
//   drop     gravity, dropped and thrown from random heights: apart, spin, depth, energy, settle (8 s)
//   rest     gravity, placed at rest flat on the floor and on each other (overhanging, centre of mass supported):
//            rest, depth, settle
//   corner   zero g, a sphere passing a resting box's corner or edge, nearer than a square corner would reach (the
//            hypot bug's), three passes per seed: apart, depth
// The engine runs one step at a time from each scene's state (lib/stepper.js: synchronous, so machine load can't
// change what it sees), and every step is judged (lib/invariants.js has the checks and why each tolerance is what it
// is). One verdict line per family and check; a failing one names the worst case (seed, step, bodies, measured and
// allowed) and every failing scene follows with the command that reproduces it and a page that starts from it
// (DIR/seed<k>-<scene>.html, zero g ticked where the scene has none; --pages: every scene's). DIR/report.html: the run
// as a page. --quick: seeds 1-2. --dump: the steps around each failure, per body. SEEDS=, FAMILIES= work as the flags.
// --sim: no browser: the page's own CSS runs in JavaScript (lib/sim.js, checked against Chrome by tools/simcheck.js), ~50
// times as fast, JOBS seeds at once (8): for trying a change on hundreds of seeds (`--sim --seeds 1-200`: ~1.5 min, nearly
// all of it building the pages). --src DIR: another checkout's css-physics/ to build the pages from; --json F: the verdicts
// as JSON; --against F: what changed since those (each scene and check that passed and fails now, or the other way).
// Exit 1 on a failure, 2 if the harness breaks.
// Seeds 1-8 are in the root's `make check`. They pass (2026-12-22, RATE 60) but for one known limit (KNOWN below: seed 3,
// printed as KNOWN, and a failure again if it gets deeper or longer). Past them four fail at 60, a scene each: 16, 22,
// 31 and 34, all depth, 3-8 px for a few steps (34: 12); at 90 it was 15 (tumble energy: +0.7%), 22 and 34.
// Why: docs/HISTORY.md "RATE 60", "Stability".
const {launch, open, bodyInfo, waitPhys} = require('./lib/physics');
const {stepper} = require('./lib/stepper');
const {sim} = require('./lib/sim');
const I = require('./lib/invariants');
const R = require('./lib/invreport');
const fs = require('fs'), path = require('path'), {execFileSync, fork} = require('child_process');
const V = require('../../shared/js/verdict.js')();

const argv = process.argv.slice(2), flag = k => argv.includes(k), opt = (k, d) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : d; };
const range = s => s.split(',').flatMap(p => { const m = p.match(/^(\d+)-(\d+)$/); return m ? Array.from({length: +m[2] - +m[1] + 1}, (_, i) => +m[1] + i) : [+p]; });
const QUICK = flag('--quick') || process.env.QUICK === '1';
const SEEDS = range(opt('--seeds', process.env.SEEDS || (QUICK ? '1-2' : '1-8')));
const FAMS = opt('--families', process.env.FAMILIES || 'tumble,drop,rest,corner').split(',');
const OUT = opt('--out', 'out/inv'), DUMP = flag('--dump'), PAGES = flag('--pages');
const CORNER_PASSES = 3;
// failures accepted as the solver's limits (the user's call, 2026-12-22: a few pixels for a few steps), only as bad as
// this: the scene's deepest overlap, and how many steps × contacts break the limit
const KNOWN = [{rate: 60, seed: 3, scene: 'drop', check: 'depth', deepest: 6, bad: 3,
  why: 'a landing box\'s edge spins into the box falling beside it: no edge-edge contact, docs/HISTORY.md "RATE 60"'}];
const HERE = path.join(__dirname, '..'), SRC = path.resolve(opt('--src', HERE));     // (SRC: whose generator builds the pages)
const SIM = flag('--sim'), JOBS = +(process.env.JOBS || 8);

const gen = fs.readFileSync(path.join(SRC, 'src/gen3d.py'), 'utf8');
const C = I.solverConsts();     // (the pages are built in this environment too: RATE=)
const tray = gen.match(/^WX, WZ, CEIL = int\((\d+) \* TRAY\), int\((\d+) \* TRAY\), (\d+)/m);
if (!tray) throw new Error("gen3d.py: can't find the tray (WX, WZ, CEIL)");
const [WX, WZ, CEIL] = tray.slice(1).map(Number);

// the seed's bodies: 4 boxes (the widgets style needs boxes 0-3: art3d.py; BODIES_JSON scenes put 4 box slots before
// the spheres: gen3d.py _extend), then 2-4 spheres
function bodySet(seed) {
  const r = I.rng(seed * 1013 + 17), nb = 4, ns = r.int(2, 4), cols = ['#f2b134', '#ed6a5a', '#9b8cff', '#d6d3cc', '#5aa9e6', '#ff8fb1', '#7bd389', '#ff9f43'];
  const bodies = [];
  for (let k = 0; k < nb; k++) bodies.push({k: 'box', h: [r.int(10, 40), r.int(9, 30), r.int(10, 40)], col: cols[k], ...(r() < 0.25 ? {dens: 0.6} : {})});
  for (let k = 0; k < ns; k++) bodies.push({k: 'sph', r: r.int(14, 30), col: cols[4 + k]});
  return {nb, ns, bodies};
}
function world(set, info) {
  const bodies = info.map((b, i) => I.massProps({...b, dens: set.bodies[i].dens}, C.DENS));
  const planes = [
    {name: 'floor', n: [0, -1, 0], p: [0, 0, 0]}, {name: 'ceiling', n: [0, 1, 0], p: [0, -CEIL, 0]},
    {name: 'wall -x', n: [1, 0, 0], p: [-WX, 0, 0]}, {name: 'wall +x', n: [-1, 0, 0], p: [WX, 0, 0]},
    {name: 'wall -z', n: [0, 0, 1], p: [0, 0, -WZ]}, {name: 'wall +z', n: [0, 0, -1], p: [0, 0, WZ]}];
  return {C, bodies, planes, statics: [], box: {x: [-WX, WX], y: [-CEIL, 0], z: [-WZ, WZ]}, mid: [0, -CEIL / 2, 0], floorY: 0,
          parking: [[-WX + 45, -WZ + 45], [WX - 45, -WZ + 45], [-WX + 45, WZ - 45], [WX - 45, WZ - 45], [0, -WZ + 45], [0, WZ - 45]]};
}
// ZYX Euler angles of q (rigid3d.py quat(ax, ay, az): R = Rz Ry Rx), for the page's scene
function euler(q) {
  const m = I.rotm(q);
  return [Math.atan2(m[2][1], m[2][2]), Math.asin(Math.max(-1, Math.min(1, -m[2][0]))), Math.atan2(m[1][0], m[0][0])];
}
// a scene as BODIES_JSON's scene list: 4 box slots (unused ones parked off to the side), then the spheres
function sceneJson(set, sc) {
  const st = sc.state, out = [];
  const one = i => ({p: ['X', 'Y', 'Z'].map(f => +st[f + i].toFixed(4)), rot: euler(I.qFrom(st['OA' + i], st['OB' + i], st['OC' + i])).map(v => +v.toFixed(6)),
    v: ['VX', 'VY', 'VZ'].map(f => +st[f + i].toFixed(4)), w: ['WX', 'WY', 'WZ'].map(f => +st[f + i].toFixed(4))});
  for (let k = 0; k < 4; k++) out.push(k < set.nb ? one(k) : {p: [0, -500, 0]});
  for (let k = 0; k < set.ns; k++) out.push(one(set.nb + k));
  return out;
}

// one seed: its page, its scenes stepped and judged. browser: null to simulate the page. Returns {results, ms, steps}
async function runSeed(seed, browser) {
  const results = [];
  let ms = 0, steps = 0;
  const set = bodySet(seed), n = set.bodies.length, idx = set.bodies.map((_, i) => i);
  const W0 = world(set, set.bodies.map(x => ({k: x.k, h: x.h || null, r: x.r || null})));
  // the scenes first (they need only the shapes), so the page can carry them
  const scenes = [];
  for (const fam of FAMS) {
    const reps = fam === 'corner' ? CORNER_PASSES : 1;
    for (let k = 0; k < reps; k++) {
      const sc = I.scene(W0, fam, seed * 10 + k, idx);
      if (!sc) { console.log(`seed ${seed} ${fam}: couldn't place a scene (SKIP)`); continue; }
      sc.name = reps > 1 ? `${fam}${k + 1}` : fam;
      scenes.push(sc);
    }
  }
  const page = path.resolve(OUT, `seed${seed}.html`), js = path.resolve(OUT, `seed${seed}.json`);
  const build = (file, env) => execFileSync('python3', ['src/build3d.py', file], {cwd: SRC, stdio: ['ignore', 'ignore', 'pipe'],
    env: {...process.env, BODIES_JSON: js, COUNTS: String(n), NBOX_FIX: String(set.nb), PLAIN: '1', ...env}});
  fs.writeFileSync(js, JSON.stringify({bodies: set.bodies, scenes: Object.fromEntries(scenes.map(sc => [sc.name, sceneJson(set, sc)]))}));
  build(page, {SCENE: scenes[0].name, SCENE_LIST: scenes.map(s => s.name).join(',')});
  const src = fs.readFileSync(page, 'utf8'), info = bodyInfo(src);
  const W = world(set, info);
  const p = browser && await open(browser, page, {viewport: {width: 1000, height: 760}});
  if (p) await waitPhys(p, 300);
  const S = p ? await stepper(p, src) : sim(src);
  const keys = I.keysFor(n);
  for (const sc of scenes) {
    // (nothing held, no press)
    const r = await S.run({...sc.state, GI: 0, GT: 0, GOX: 0, GOY: 0, GOZ: 0, att: 0, kick: 0, rst: 0}, sc.steps, keys);
    ms += r.ms * sc.steps; steps += sc.steps;
    const Wg = {...W, gy: sc.gy};
    const {out, A} = R.judge(Wg, sc, r.rows);
    for (const k of KNOWN) if (k.seed === seed && k.scene === sc.name && k.rate === Math.round(C.RATE)) {
      const c = out[k.check];
      if (!c.bad) console.log(`NOTE seed ${seed} ${sc.name} ${k.check} passes now: take it out of KNOWN (tools/invariants.js)`);
      else if (c.bad <= k.bad && c.deepest <= k.deepest) {
        console.log(`KNOWN seed ${seed} ${sc.name} ${k.check}: ${c.deepest.toFixed(2)} px deep, ${c.bad} steps over the limit (accepted up to ${k.deepest} px, ${k.bad} steps): ${k.why}`);
        c.bad = 0; c.known = true;
      }
    }
    const res = {seed, family: sc.family, name: sc.name, note: sc.note, checks: out,
      repro: `node tools/invariants.js --seeds ${seed} --families ${sc.family} --dump   (in css-physics/)`};
    results.push(res);
    if (DUMP) for (const [ck, c] of Object.entries(out)) if (c.bad) {
      console.log(`seed ${seed} ${sc.name} ${ck}: ${c.worst.what}`);
      for (const l of R.dump(Wg, A, c.worst.step, c.worst.bodies)) console.log(l);
    }
    // a page per failing scene (every scene with --pages) that starts from it, zero g ticked where the scene has none:
    // the live engine from the same start (it follows the stepped run until contacts amplify the rounding)
    if (!PAGES && (SIM || !Object.values(out).some(c => c.bad))) continue;
    const one = path.join(OUT, `seed${seed}-${res.name}.html`);
    build(path.resolve(one), {SCENE: res.name, SCENE_LIST: res.name});
    if (sc.gy === 0) {
      const h = fs.readFileSync(one, 'utf8'), z = h.replace('id="g-down" checked>', 'id="g-down">').replace('id="g-zero">', 'id="g-zero" checked>');
      if (!z.includes('id="g-zero" checked>') || z.includes('id="g-down" checked>')) throw new Error(`${one}: can't tick zero g (page3d.html's gravity radios)`);
      fs.writeFileSync(one, z);
    }
    res.view = `css-physics/${one} (the live engine from the scene's start${sc.gy === 0 ? ', zero g' : ''}; pressing the scene's button replays it)`;
    res.viewHtml = `<a href="${path.basename(one)}">${path.basename(one)}</a>${sc.gy === 0 ? ' (zero g)' : ''}; pressing the scene's button replays it`;
  }
  if (p) await p.close();
  return {results, ms, steps};
}

// --sim: the seeds shared out among JOBS processes; each seed's lines and results in the seeds' order
function simulateAll() {
  return new Promise((done, fail) => {
    const todo = [...SEEDS], got = {};
    let open = 0;
    const start = () => {
      const w = fork(__filename, [...argv, '--worker'], {stdio: ['ignore', 'inherit', 'inherit', 'ipc']}), give = () => (todo.length ? w.send(todo.shift()) : w.disconnect());
      open++;
      w.on('message', m => { if (m.error) return fail(new Error(m.error)); got[m.seed] = m; give(); });
      w.on('exit', c => { if (c) fail(new Error(`a worker left with ${c}`)); else if (!--open) done(SEEDS.map(s => got[s])); });
      give();
    };
    for (let k = 0; k < Math.min(JOBS, SEEDS.length); k++) start();
  });
}

if (flag('--worker')) {
  const lines = [], say = console.log;
  console.log = (...a) => lines.push(a.join(' '));
  process.on('message', async seed => {
    try { process.send({seed, ...await runSeed(seed, null), lines: lines.splice(0)}); } catch (e) { process.send({error: e.stack}); }
  });
} else (async () => {
  fs.mkdirSync(OUT, {recursive: true});
  const b = SIM ? null : await launch(), all = [];
  if (SIM) for (const r of await simulateAll()) { r.lines.forEach(l => console.log(l)); all.push(r); }
  else for (const seed of SEEDS) all.push(await runSeed(seed, b));
  if (b) await b.close();
  const results = all.flatMap(r => r.results), sum = k => all.reduce((s, r) => s + r[k], 0);
  console.log(`${SEEDS.length} seeds, ${results.length} scenes, ${sum('steps')} steps at ${(sum('ms') / Math.max(1, sum('steps'))).toFixed(SIM ? 2 : 1)} ms a step ` +
    (SIM ? '(simulated: lib/sim.js)' : '(synchronous: load stretches it, changes nothing)'));
  R.verdicts(V, results, FAMS);
  // every scene's verdicts, and against an earlier run's
  const flat = Object.fromEntries(results.map(r => [`${r.seed} ${r.name}`, Object.fromEntries(Object.entries(r.checks).map(([k, c]) => [k, {bad: c.bad, x: c.worst ? +c.worst.x.toFixed(3) : 0, ...(k === 'depth' ? {deepest: +c.deepest.toFixed(2)} : {}), what: c.bad ? c.worst.what : undefined}]))]));
  if (opt('--json')) fs.writeFileSync(opt('--json'), JSON.stringify(flat));
  if (opt('--against')) {
    const was = JSON.parse(fs.readFileSync(opt('--against'), 'utf8')), changed = {fixed: [], broken: []};
    for (const [sc, cs] of Object.entries(flat)) for (const [k, c] of Object.entries(cs)) {
      const o = (was[sc] || {})[k];
      if (o && !o.bad !== !c.bad) changed[c.bad ? 'broken' : 'fixed'].push(`${sc} ${k}: ${c.bad ? c.what : o.what}`);
    }
    for (const [k, l] of Object.entries(changed)) { console.log(`${k}: ${l.length}`); l.forEach(x => console.log(`  ${x}`)); }
  }
  fs.writeFileSync(path.join(OUT, 'report.html'), R.html('css-physics invariants', results, FAMS, V.summary(),
    `seeds ${SEEDS.join(',')}; families ${FAMS.join(',')}; ${new Date().toISOString()}; tray ±${WX} × ±${WZ}, ceiling ${CEIL}; solver ${JSON.stringify(C)}`));
  console.log(`report: ${path.join(OUT, 'report.html')}`);
  V.done();
})().catch(V.crash);
