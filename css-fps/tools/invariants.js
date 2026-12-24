// node tools/invariants.js [page] [--seeds 1-6|3,5] [--families tumble,drop,rest,corner] [--quick] [--dump] [--out DIR] [--sim]
// Physical invariants on seeded random scenes in the game's room, step by step (pass/fail; `make invariants`,
// `make invariants-quick`). css-physics's checker on this page (../css-physics/tools/invariants.js has the families,
// ../css-physics/tools/lib/invariants.js the checks and their tolerances, lib/stepper.js how a step is run): the
// level's bodies (the lab's three cubes, the brick and two balls; the player, body 0, stands asleep in a corner and is
// an obstacle, not judged), its room and platforms (static boxes for the gaps), one scene per family and seed:
//   tumble (zero g), drop (8 s, must settle), rest (on the floor and on each other), corner (a ball past a cube's corner
//   or edge, three per seed).
// The page (default out/cascade.html, `make page`) is used as built; each failing scene is also written as a copy of
// the page starting from it (#INI, as lib.js openAt does; zero g scenes with --gy: 0), DIR/seed<k>-<scene>.html, to
// watch live (--pages: every scene). DIR/report.html: the run as a page. --quick: seeds 1-2. SEEDS=, FAMILIES= work as
// the flags. JOBS seeds at once (half the threads; 1 in Firefox), each on a page of its own.
// --sim: without a browser (../css-physics/tools/lib/sim.js), some hundred times as fast, JOBS processes (5, niced): enough
// to try a change or compare two versions over many seeds; the evidence is a run in Chrome (../css-physics/tools/
// invariants.js says why). --json F: every scene's verdicts to F, --against F: what changed since that run.
// Exit 1 on a failure, 2 if the harness breaks.
// Seeds 1-8 are in the root's `make check`. Of 1-200 three fail (2026-12-24, --sim), all drop depth: 23, a cube 3.6 px into the
// floor for a step; 152, just over the limit; 186, a cube 19 px into another for two steps. (The platforms are one-way: a body that meets one from below isn't judged on it until it is out.)
const L = require('./lib.js');
const {waitPhys} = require('../../css-physics/tools/lib/physics.js');
const {stepper} = require('../../css-physics/tools/lib/stepper.js');
const {sim, shareOut} = require('../../css-physics/tools/lib/sim.js');
const I = require('../../css-physics/tools/lib/invariants.js');
const R = require('../../css-physics/tools/lib/invreport.js');
const fs = require('fs'), path = require('path');
const V = require('../../shared/js/verdict.js')();

const argv = process.argv.slice(2), flag = k => argv.includes(k), opt = (k, d) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : d; };
const range = s => s.split(',').flatMap(p => { const m = p.match(/^(\d+)-(\d+)$/); return m ? Array.from({length: +m[2] - +m[1] + 1}, (_, i) => +m[1] + i) : [+p]; });
const QUICK = flag('--quick') || process.env.QUICK === '1';
const SEEDS = range(opt('--seeds', process.env.SEEDS || (QUICK ? '1-2' : '1-8')));
const FAMS = opt('--families', process.env.FAMILIES || 'tumble,drop,rest,corner').split(',');
const OUT = opt('--out', 'out/inv'), DUMP = flag('--dump'), PAGES = flag('--pages'), SIM = flag('--sim');
const PAGE = argv.find(a => a.endsWith('.html')) || 'out/cascade.html';
const CORNER_PASSES = 3;
const HERE = path.join(__dirname, '..');
const PLAYER = 0;

let C;     // the page's physics settings (world())

// the world from the page's BODYINFO (shapes, room, platforms) and the level's densities (levels/*.css --density)
function world(bi, level) {
  const dens = [...fs.readFileSync(level, 'utf8').matchAll(/^lv-body\s*\{([^}]*)\}/gm)].map(m => +((m[1].match(/--density:\s*([\d.]+)/) || [])[1] || 1));
  if (dens.length !== bi.bodies.length) throw new Error(`${level}: ${dens.length} bodies, the page has ${bi.bodies.length}`);
  const {WX, WZ, CEIL} = bi.consts;
  // (at the page's RATE, with the one setting that is css-fps's own)
  C = {...I.solverConsts({RATE: String(bi.consts.RATE)}), SLEEP_DX: bi.consts.SLEEP_DX};
  const bodies = bi.bodies.map((b, i) => I.massProps({...b, dens: dens[i]}, C.DENS));
  const planes = [
    {name: 'floor', n: [0, -1, 0], p: [0, 0, 0]}, {name: 'ceiling', n: [0, 1, 0], p: [0, -CEIL, 0]},
    {name: 'wall -x', n: [1, 0, 0], p: [-WX, 0, 0]}, {name: 'wall +x', n: [-1, 0, 0], p: [WX, 0, 0]},
    {name: 'wall -z', n: [0, 0, 1], p: [0, 0, -WZ]}, {name: 'wall +z', n: [0, 0, -1], p: [0, 0, WZ]}];
  const statics = bi.plats.map((pl, k) => ({name: `platform ${k}`, oneway: true, c: [pl.x, -(pl.top + pl.bot) / 2, pl.z], h: [pl.hx, (pl.top - pl.bot) / 2, pl.hz]}));
  return {C, bodies, planes, statics, skip: [PLAYER], box: {x: [-WX, WX], y: [-CEIL, 0], z: [-WZ, WZ]}, floorY: 0,
          mid: [-100, -200, 250], parking: [[500, 500], [500, -500], [200, 500], [500, 250], [0, 500]],
          fixed: {[PLAYER]: {c: [-WX + 80, -bodies[PLAYER].r, WZ - 80], q: [1, 0, 0, 0], v: [0, 0, 0], w: [0, 0, 0], sc: C.SLEEP_K + 1}}};
}

// a copy of the page starting from a scene (#INI's start values; lib.js openAt's form), for watching it live
function scenePage(src, sc, n, file) {
  const st = sc.state, ini = {};
  for (let i = 0; i < n; i++) {
    Object.assign(ini, {[`ix${i}`]: st['X' + i], [`iy${i}`]: st['Y' + i], [`iz${i}`]: st['Z' + i], [`ioa${i}`]: st['OA' + i], [`iob${i}`]: st['OB' + i], [`ioc${i}`]: st['OC' + i],
      [`ivx${i}`]: st['VX' + i], [`ivy${i}`]: st['VY' + i], [`ivz${i}`]: st['VZ' + i], [`iwx${i}`]: st['WX' + i], [`iwy${i}`]: st['WY' + i], [`iwz${i}`]: st['WZ' + i],
      [`isc${i}`]: st['SC' + i] > C.SLEEP_K + 0.5 ? C.SLEEP_K + 1 : 0});
  }
  let html = src.replace(/#INI\{[^}]*\}/, s => Object.entries(ini).reduce((s, [k, v]) => {
    const r = new RegExp(`--${k}:[^;}]*`); if (!r.test(s)) throw new Error(`no --${k} in #INI`); return s.replace(r, `--${k}:${+(+v).toFixed(6)}`); }, s));
  if (sc.gy === 0) html = html.replace('</style>', '#app{--gy:0!important}</style>');
  fs.writeFileSync(file, html);
}

// one seed's scenes stepped (S: the page in the browser, or simulated) and judged: {results, lines, ms, steps}
async function runSeed(seed, S, W, bi, src) {
  const n = W.bodies.length, idx = W.bodies.map((_, i) => i).filter(i => i !== PLAYER), keys = I.keysFor(n);
  const results = [], lines = [];
  let ms = 0, steps = 0;
  for (const fam of FAMS) {
    const reps = fam === 'corner' ? CORNER_PASSES : 1;
    for (let k = 0; k < reps; k++) {
      const sc = I.scene(W, fam, seed * 10 + k, idx);
      if (!sc) { lines.push(`seed ${seed} ${fam}: couldn't place a scene (SKIP)`); continue; }
      sc.name = reps > 1 ? `${fam}${k + 1}` : fam;
      // the player: asleep in its corner, still
      Object.assign(sc.state, I.pack(PLAYER, W.fixed[PLAYER]));
      const r = await S.run({...sc.state, GI: 0, rst: 0, att: 0}, sc.steps, keys);
      ms += r.ms * sc.steps; steps += sc.steps;
      const Wg = {...W, gy: sc.gy};
      const {out, A} = R.judge(Wg, sc, r.rows);
      const file = path.join(OUT, `seed${seed}-${sc.name}.html`);
      const res = {seed, family: sc.family, name: sc.name, note: sc.note, checks: out,
        repro: `node tools/invariants.js ${PAGE} --seeds ${seed} --families ${sc.family} --dump   (in css-fps/)`,
        view: `css-fps/${file} (the live game from the same start${sc.gy === 0 ? ', zero g' : ''}; the player is parked in a corner: turn to look)`};
      results.push(res);
      if (PAGES || (!SIM && Object.values(out).some(c => c.bad))) {
        scenePage(src, sc, n, file);
        res.viewHtml = `<a href="${path.basename(file)}">${path.basename(file)}</a>${sc.gy === 0 ? ' (zero g)' : ''}; the player is parked in a corner (turn to look); reset replays it`;
      } else res.view = null;
      if (DUMP) for (const [ck, c] of Object.entries(out)) if (c.bad) lines.push(`seed ${seed} ${sc.name} ${ck}: ${c.worst.what}`, ...R.dump(Wg, A, c.worst.step, c.worst.bodies));
    }
  }
  return {seed, results, lines, ms, steps};
}

function load() {
  const src = fs.readFileSync(PAGE, 'utf8'), bi = JSON.parse(src.match(/<!--BODYINFO (.*?)-->/)[1]);
  return {src, bi, W: world(bi, path.join(HERE, process.env.LEVEL || 'levels/lab.css'))};
}

if (flag('--worker')) {
  const {src, bi, W} = load(), S = sim(src);
  process.on('message', seed => runSeed(seed, S, W, bi, src).then(r => process.send(r), e => { console.error(e.stack); process.exit(1); }));
} else (async () => {
  fs.mkdirSync(OUT, {recursive: true});
  const {src, bi, W} = load();
  let all = [];
  if (SIM) all = await shareOut(__filename, argv, SEEDS);
  else {
    L.onFrames();     // (for L.JOBS() pages at once; the steps themselves are synchronous)
    const shared = L.shared(), browser = await shared.browser();
    await V.run(SEEDS, async (seed, k) => {
      const t = await L.open(PAGE, {browser, viewport: {width: 960, height: 540}});
      await waitPhys(t.p, 300);
      all[k] = await runSeed(seed, await stepper(t.p, src), W, bi, src);
      await t.b.close();
    }, L.JOBS());
    await shared.close();
  }
  const results = all.flatMap(r => r.results), sum = k => all.reduce((s, r) => s + r[k], 0);
  all.forEach(r => r.lines.forEach(l => console.log(l)));
  console.log(`${SEEDS.length} seeds, ${results.length} scenes, ${sum('steps')} steps at ${(sum('ms') / Math.max(1, sum('steps'))).toFixed(SIM ? 2 : 1)} ms a step ` +
    (SIM ? '(simulated: ../css-physics/tools/lib/sim.js)' : '(synchronous: load stretches it, changes nothing)'));
  R.verdicts(V, results, FAMS);
  R.compare(results, opt('--json'), opt('--against'));
  fs.writeFileSync(path.join(OUT, 'report.html'), R.html('css-fps invariants', results, FAMS, V.summary(),
    `${PAGE}; seeds ${SEEDS.join(',')}; families ${FAMS.join(',')}; ${new Date().toISOString()}; room ±${bi.consts.WX} × ±${bi.consts.WZ}, ceiling ${bi.consts.CEIL}, ${W.statics.length} platforms; solver ${JSON.stringify(C)}`));
  console.log(`report: ${path.join(OUT, 'report.html')}`);
  V.done();
})().catch(V.crash);
