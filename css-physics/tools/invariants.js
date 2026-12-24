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
// JOBS seeds at once (half the threads; 1 outside Chromium), each on a page of its own.
// --sim: no browser: the page's own CSS runs in JavaScript (lib/sim.js), ~50 times as fast, JOBS processes (5, niced). Enough
// to try a change, or to compare two versions over hundreds of seeds (`--sim --seeds 1-200`: ~2 min, nearly all of it
// building the pages). Not the evidence for one: that is a run in Chrome, whose arithmetic it only imitates (tools/
// simcheck.js holds it to Chrome's next states, so run that after changing sim.js, or when the CSS uses a new function).
// --src DIR: another checkout's css-physics/ to build the pages from; --json F: the verdicts as JSON; --against F: what
// changed since those (each scene and check that passed and fails now, or the other way).
// Exit 1 on a failure, 2 if the harness breaks.
// Seeds 1-8 are in the root's `make check`. They pass (2026-12-22, RATE 60) but for one known limit (KNOWN below: seed 3,
// printed as KNOWN, and a failure again if it gets deeper or longer). Past them, of 9-300 (2026-12-24, --sim), these fail:
// drop depth 16, 35, 49, 75, 77, 85, 89, 131, 141, 209, 256, 267, 275, 285 and 288, tumble depth 234 (3-13 px for a few steps;
// 141 just over the limit), drop energy 293. Why: docs/HISTORY.md "Bodies pushed into floors and walls", "RATE 60".
const {launch, open, bodyInfo, waitPhys, onFrames, JOBS} = require('./lib/physics');
const {stepper} = require('./lib/stepper');
const {sim, shareOut} = require('./lib/sim');
const I = require('./lib/invariants');
const R = require('./lib/invreport');
const fs = require('fs'), path = require('path'), run = require('util').promisify(require('child_process').execFile);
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
const SIM = flag('--sim');
if (!SIM) onFrames();     // (for JOBS() pages at once; the steps themselves are synchronous)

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

// one seed: its page, its scenes stepped and judged. browser: null to simulate the page. Returns {seed, results, lines (to
// print), ms, steps}
async function runSeed(seed, browser) {
  const results = [], lines = [], say = l => lines.push(l);
  let ms = 0, steps = 0;
  const set = bodySet(seed), n = set.bodies.length, idx = set.bodies.map((_, i) => i);
  const W0 = world(set, set.bodies.map(x => ({k: x.k, h: x.h || null, r: x.r || null})));
  // the scenes first (they need only the shapes), so the page can carry them
  const scenes = [];
  for (const fam of FAMS) {
    const reps = fam === 'corner' ? CORNER_PASSES : 1;
    for (let k = 0; k < reps; k++) {
      const sc = I.scene(W0, fam, seed * 10 + k, idx);
      if (!sc) { say(`seed ${seed} ${fam}: couldn't place a scene (SKIP)`); continue; }
      sc.name = reps > 1 ? `${fam}${k + 1}` : fam;
      scenes.push(sc);
    }
  }
  const page = path.resolve(OUT, `seed${seed}.html`), js = path.resolve(OUT, `seed${seed}.json`);
  const build = (file, env) => run('python3', ['src/build3d.py', file], {cwd: SRC, maxBuffer: 2 ** 26,
    env: {...process.env, BODIES_JSON: js, COUNTS: String(n), NBOX_FIX: String(set.nb), PLAIN: '1', ...env}});
  fs.writeFileSync(js, JSON.stringify({bodies: set.bodies, scenes: Object.fromEntries(scenes.map(sc => [sc.name, sceneJson(set, sc)]))}));
  await build(page, {SCENE: scenes[0].name, SCENE_LIST: scenes.map(s => s.name).join(',')});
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
      if (!c.bad) say(`NOTE seed ${seed} ${sc.name} ${k.check} passes now: take it out of KNOWN (tools/invariants.js)`);
      else if (c.bad <= k.bad && c.deepest <= k.deepest) {
        say(`KNOWN seed ${seed} ${sc.name} ${k.check}: ${c.deepest.toFixed(2)} px deep, ${c.bad} steps over the limit (accepted up to ${k.deepest} px, ${k.bad} steps): ${k.why}`);
        c.bad = 0; c.known = true;
      }
    }
    const res = {seed, family: sc.family, name: sc.name, note: sc.note, checks: out,
      repro: `node tools/invariants.js --seeds ${seed} --families ${sc.family} --dump   (in css-physics/)`};
    results.push(res);
    if (DUMP) for (const [ck, c] of Object.entries(out)) if (c.bad) {
      say(`seed ${seed} ${sc.name} ${ck}: ${c.worst.what}`);
      R.dump(Wg, A, c.worst.step, c.worst.bodies).forEach(say);
    }
    // a page per failing scene (every scene with --pages) that starts from it, zero g ticked where the scene has none:
    // the live engine from the same start (it follows the stepped run until contacts amplify the rounding)
    if (!PAGES && (SIM || !Object.values(out).some(c => c.bad))) continue;
    const one = path.join(OUT, `seed${seed}-${res.name}.html`);
    await build(path.resolve(one), {SCENE: res.name, SCENE_LIST: res.name});
    if (sc.gy === 0) {
      const h = fs.readFileSync(one, 'utf8'), z = h.replace('id="g-down" checked>', 'id="g-down">').replace('id="g-zero">', 'id="g-zero" checked>');
      if (!z.includes('id="g-zero" checked>') || z.includes('id="g-down" checked>')) throw new Error(`${one}: can't tick zero g (page3d.html's gravity radios)`);
      fs.writeFileSync(one, z);
    }
    res.view = `css-physics/${one} (the live engine from the scene's start${sc.gy === 0 ? ', zero g' : ''}; pressing the scene's button replays it)`;
    res.viewHtml = `<a href="${path.basename(one)}">${path.basename(one)}</a>${sc.gy === 0 ? ' (zero g)' : ''}; pressing the scene's button replays it`;
  }
  if (p) await p.close();
  return {seed, results, lines, ms, steps};
}

if (flag('--worker')) {
  process.on('message', seed => runSeed(seed, null).then(r => process.send(r), e => { console.error(e.stack); process.exit(1); }));
} else (async () => {
  fs.mkdirSync(OUT, {recursive: true});
  let all = [];
  if (SIM) all = await shareOut(__filename, argv, SEEDS);
  else {
    const b = await launch();
    await V.run(SEEDS, async (seed, k) => { all[k] = await runSeed(seed, b); }, JOBS());
    await b.close();
  }
  all.forEach(r => r.lines.forEach(l => console.log(l)));
  const results = all.flatMap(r => r.results), sum = k => all.reduce((s, r) => s + r[k], 0);
  console.log(`${SEEDS.length} seeds, ${results.length} scenes, ${sum('steps')} steps at ${(sum('ms') / Math.max(1, sum('steps'))).toFixed(SIM ? 2 : 1)} ms a step ` +
    (SIM ? '(simulated: lib/sim.js)' : '(synchronous: load stretches it, changes nothing)'));
  R.verdicts(V, results, FAMS);
  R.compare(results, opt('--json'), opt('--against'));
  fs.writeFileSync(path.join(OUT, 'report.html'), R.html('css-physics invariants', results, FAMS, V.summary(),
    `seeds ${SEEDS.join(',')}; families ${FAMS.join(',')}; ${new Date().toISOString()}; tray ±${WX} × ±${WZ}, ceiling ${CEIL}; solver ${JSON.stringify(C)}`));
  console.log(`report: ${path.join(OUT, 'report.html')}`);
  V.done();
})().catch(V.crash);
