// node experiments/lab/lab.js <experiments> <page|dir> ... [n=500] [seed=1] [v=1]: the solver's known weak spots, each as a few hundred random
// scenes of one kind, stepped without a browser (tools/lib/sim.js: seconds, not minutes) and summed up in one line per
// page, so variants of the solver stand side by side. A measurement, not a pass/fail check.
// JOBS processes at once (8).
//   <dir>  a css-physics checkout (its generator builds the lab's page: the bodies below); a .html is used as it is
// Experiments (EXPERIMENTS below has what each measures): corner, press, floor, pair, drop, lean, wedge, two, stack, spin, ledge
const {sim} = require('../../tools/lib/sim.js'), I = require('../../tools/lib/invariants.js');
const fs = require('fs'), os = require('os'), path = require('path'), {execFileSync} = require('child_process');

const BODIES = [['cube', [25, 25, 25]], ['big', [40, 40, 40]], ['brick', [30, 15, 15]], ['plank', [45, 8, 16]], ['crumb', [10, 9, 10]], ['slab', [40, 9, 40]],
  ['pole', [10, 40, 10]], ['small', [18, 18, 18]], ['grain', [4, 4, 4]], ['needle', [100, 3, 3]], ['beam', [62, 9, 32], 0.6], ['cube2', [25, 25, 25]],
  ['ball', 28], ['marble', 14], ['ball2', 22], ['bead', 6]];
const id = n => BODIES.findIndex(b => b[0] === n), WX = 280, WZ = 180, CEIL = 280;
const {add, sub, mul, dot, cross, len} = I.vec;
const Q = I.quatEuler, axesOf = q => I.axes(I.rotm(q));

function pageOf(dir) {
  const js = path.join(os.tmpdir(), `lab-${process.pid}.json`), html = path.join(os.tmpdir(), `lab-${process.pid}.html`);
  const bodies = BODIES.map(([, s, dens], k) => (Array.isArray(s) ? {k: 'box', h: s, col: `#${(k + 1) * 111 % 1000 + 100}`, ...(dens ? {dens} : {})} : {k: 'sph', r: s, col: '#5aa9e6'}));
  fs.writeFileSync(js, JSON.stringify({bodies, scenes: {lab: bodies.map((_, k) => ({p: [-260 + 35 * k, -250, 0]}))}}));
  execFileSync('python3', ['src/build3d.py', html], {cwd: dir, stdio: ['ignore', 'ignore', 'pipe'], env: {...process.env, BODIES_JSON: js, COUNTS: '16', NBOX_FIX: '12', PLAIN: '1', SCENE: 'lab', SCENE_LIST: 'lab'}});
  const s = fs.readFileSync(html, 'utf8');
  fs.unlinkSync(js); fs.unlinkSync(html);
  return s;
}

// a page's engine: run({body: {c, q, v, w}}, steps, {gy, awake}) -> the states per step of the scene's bodies, analysed
function engine(src) {
  const S = sim(src), rate = +(src.match(/<!--ENGINE (.*?)-->/) ? JSON.parse(src.match(/<!--ENGINE (.*?)-->/)[1]).RATE : 60);
  const C = I.solverConsts({RATE: String(rate)}), n = BODIES.length, all = I.keysFor(n);
  const shapes = BODIES.map(([, s, dens]) => I.massProps(Array.isArray(s) ? {k: 'box', h: s, dens} : {k: 'sph', r: s, dens}, C.DENS));
  const planes = [{name: 'floor', n: [0, -1, 0], p: [0, 0, 0]}, {name: 'ceiling', n: [0, 1, 0], p: [0, -CEIL, 0]}, {name: 'wall -x', n: [1, 0, 0], p: [-WX, 0, 0]},
    {name: 'wall +x', n: [-1, 0, 0], p: [WX, 0, 0]}, {name: 'wall -z', n: [0, 0, 1], p: [0, 0, -WZ]}, {name: 'wall +z', n: [0, 0, -1], p: [0, 0, WZ]}];
  const parked = Object.assign({}, ...BODIES.map((_, i) => I.pack(i, {c: [-400 + 50 * i, -720, 380], q: [1, 0, 0, 0], v: [0, 0, 0], w: [0, 0, 0], sc: C.SLEEP_K + 1})));
  return {C, shapes, planes, h: C.h, run(bodies, steps, {gy = C.GRAV, awake = false, each = null} = {}) {
    const ids = Object.keys(bodies).map(Number), keys = ids.flatMap(i => I.FIELDS.map(f => f + i));
    const st = {...parked, gy, GYP: gy, GI: 0, ...Object.assign({}, ...ids.map(i => I.pack(i, {q: [1, 0, 0, 0], v: [0, 0, 0], w: [0, 0, 0], sc: 0, ...bodies[i]})))};
    const W3 = ids.flatMap(i => [`WX${i}`, `WY${i}`, `WZ${i}`]);
    const keep = s => { for (const w of W3) s[w] = Math.max(-150, Math.min(150, s[w])); if (awake) for (const i of ids) s[`SC${i}`] = 0; if (each) each(s); };   // (the live registers' range)
    const {rows} = S.run(st, steps, keys, keep);
    const W = {C, gy, bodies: ids.map(i => shapes[i]), planes, statics: []};
    return {ids, W, S: rows.map(r => I.unpack(r, ids.length)), at: i => ids.indexOf(i), energy: s => I.energy(W, s)};
  }};
}
const planeGap = (b, s, pl) => dot(pl.n, sub(s.c, pl.p)) - (b.k === 'box' ? b.h.reduce((a, h, k) => a + h * Math.abs(dot(s.A[k], pl.n)), 0) : b.r);
const extents = (b, q) => { const A = axesOf(q); return [0, 1, 2].map(r => (b.k === 'box' ? b.h.reduce((a, h, k) => a + h * Math.abs(A[k][r]), 0) : b.r)); };
const randQ = r => Q(r.range(-Math.PI, Math.PI), r.range(-1.5, 1.5), r.range(-Math.PI, Math.PI));
const gain = (run, from = 0) => { const e = run.S.slice(from).map(run.energy); return Math.max(...e) / e[0]; };
// how far it moved a second over its last `sec` seconds
const creep = (E, run, i, sec = 2) => { const a = run.S.at(-1)[i], b = run.S.at(-1 - Math.round(sec / E.h))[i]; return len(sub(a.c, b.c)) / sec; };

// each: a scene from the random stream -> {metric: number}; the metrics are summed up as their medians, 90th percentiles, maxima and, with a
// limit in `over`, the share past it
const EXPERIMENTS = {
  // zero g: one body into an edge or a corner of the tray at 50-600 px/s, spinning: the energy it leaves with (1: elastic)
  corner: {over: {gain: 1.001}, one(E, r) {
    const i = r.pick([0, 2, 3, 4, 5, 6]), b = E.shapes[i], q = randQ(r), e = extents(b, q), kinds = r.int(2, 3), sides = [r.pick([-1, 1]), r.pick([-1, 1]), r.pick([-1, 1])];
    const free = kinds === 2 ? r.int(0, 2) : -1, room = [WX, CEIL / 2, WZ], mid = [0, -CEIL / 2, 0], sp = r.range(50, 600);
    const v = sides.map((s, k) => (k === free ? r.range(-0.3, 0.3) : s * r.range(0.3, 1)) * sp), t = r.range(0.01, 0.05);
    const c = mid.map((m, k) => (k === free ? m + r.range(-30, 30) : m + sides[k] * (room[k] - e[k] - r.range(0, 1.5)) - v[k] * t));
    const run = E.run({[i]: {c, q, v, w: mul(r.dir(), r.range(0, 8))}}, 40, {gy: 0});
    return {gain: gain(run)};
  }},
  // zero g: a heavy body thrown at a light one resting on a wall, any way round: how deep the light one goes into the wall
  press: {over: {deep: 1.5, gain: 1.02}, one: (E, r) => press(E, r, false)},
  // the same onto a light body on the floor, with gravity
  floor: {over: {deep: 1.5}, one: (E, r) => press(E, r, true)},
  // a light body on the floor, under a heavy one that sleeps tilted a little on it, 0.5-3 px deep: how fast the light one shoots out
  squeeze: {over: {fast: 300}, one(E, r) {
    const l = r.pick([2, 4, 7, 13, 8, 0]), L = E.shapes[l], hv = r.pick([1, 5, 10, 12].filter(k => k !== l)), H = E.shapes[hv], q = Q(r.range(-0.15, 0.15), r.range(-3, 3), r.range(-0.15, 0.15));
    const top = L.k === 'box' ? 2 * L.h[1] : 2 * L.r, run = E.run({[l]: {c: [0, -top / 2, 0], q: Q(0, r.range(-3, 3), 0)},
      [hv]: {c: [r.range(-0.5, 0.5) * H.R, -top - extents(H, q)[1] + r.range(0.5, 3), r.range(-0.5, 0.5) * H.R], q, sc: r() < 0.7 ? E.C.SLEEP_K + 1 : 0}}, 30), i = run.at(l);
    return {fast: Math.max(...run.S.map(s => len(s[i].v))), jump: Math.max(...run.S.slice(1).map((s, k) => len(sub(s[i].c, run.S[k][i].c))))};
  }},
  // zero g: two boxes meeting in the air: energy
  pair: {over: {gain: 1.005}, one(E, r) {
    const [i, j] = two(r, [0, 1, 2, 3, 4, 5, 6, 7]), u = r.dir(), sp = r.range(30, 700), R = E.shapes[i].R + E.shapes[j].R, off = mul(cross(u, r.dir()), r.range(0, 0.6) * R);
    const c = [0, -140, 0], run = E.run({[i]: {c: add(add(c, mul(u, -(R + 4) / 2)), off), q: randQ(r), v: mul(u, sp / 2), w: mul(r.dir(), r.range(0, 8))},
      [j]: {c: add(c, mul(u, (R + 4) / 2)), q: randQ(r), v: mul(u, -sp / 2), w: mul(r.dir(), r.range(0, 8))}}, Math.min(60, Math.round(2.2 * R / sp / E.h) + 8), {gy: 0});
    return {gain: gain(run), deep: Math.max(0, ...run.S.map(s => -I.pairGap(run.W.bodies[0], s[0], run.W.bodies[1], s[1])))};
  }},
  // one body dropped on the floor: energy gained, time to sleep, how deep
  drop: {over: {gain: 1.005, asleep: 7.9}, one(E, r) {
    const i = r.pick([0, 1, 2, 3, 4, 5, 6, 7]), run = E.run({[i]: {c: [0, -r.range(60, 230), 0], q: randQ(r), v: [r.range(-250, 250), 0, r.range(-150, 150)], w: mul(r.dir(), r.range(0, 8))}}, 480);
    const s = run.S.findIndex(x => x[0].sc > E.C.SLEEP_K + 0.5);
    return {gain: gain(run), asleep: (s < 0 ? run.S.length : s) * E.h, deep: Math.max(...run.S.map(x => -planeGap(run.W.bodies[0], x[0], E.planes[0])))};
  }},
  // needles and slivers dropped: energy, the spin they reach (a half turn a step is 188 rad/s), awake at the end
  spin: {over: {gain: 1.02, asleep: 7.9}, one(E, r) {
    const i = r.pick([8, 9, 9, 9, 6]), run = E.run({[i]: {c: [0, -r.range(80, 230), 0], q: randQ(r), v: [r.range(-300, 300), 0, r.range(-200, 200)], w: mul(r.dir(), r.range(0, 8))}}, 480);
    const s = run.S.findIndex(x => x[0].sc > E.C.SLEEP_K + 0.5);
    return {gain: gain(run), spin: Math.max(...run.S.map(x => len(x[0].w))), asleep: (s < 0 ? run.S.length : s) * E.h};
  }},
  // a box leaning from another's edge to the floor, kept awake 6 s: its creep and its supports', px/s over the last 2 s; its shake, px
  lean: {over: {creep: 0.5}, one: lean},
  // a plank with one end on the floor, wedged between a box and a wall, kept awake: how fast it moves at the end, how far it bounces
  wedge: {over: {move: 1}, one(E, r) {
    const p = r.pick([3, 2]), P = E.shapes[p], b = r.pick([0, 7, 2]), B = E.shapes[b], tilt = r.range(0.5, 1.2), yaw = r.range(-0.15, 0.15);
    // (the plank leans on the wall +x with its foot on the floor, the box pushed against its lower side)
    const q = I.qmul(Q(0, yaw, 0), Q(0, 0, -tilt)), e = extents(P, q), c = [WX - e[0] + 0.1, -e[1], 0];
    const foot = c[0] - e[0], run = E.run({[p]: {c, q}, [b]: {c: [foot - B.h[0] + r.range(-0.2, 6), -B.h[1], r.range(-6, 6)], q: Q(0, r.range(-0.1, 0.1), 0)}}, 480, {awake: true});
    const tail = run.S.slice(-Math.round(2 / E.h)), mean = [0, 1, 2].map(k => tail.reduce((a, s) => a + s[0].c[k], 0) / tail.length);
    return {move: creep(E, run, 0), bounce: Math.max(...tail.map(s => len(sub(s[0].c, mean)))), speed: tail.reduce((a, s, k) => a + (k ? len(sub(s[0].c, tail[k - 1][0].c)) : 0), 0) / (tail.length * E.h)};
  }},
  // a box at rest on two others, kept awake: how far it slides in 3 s
  two: {over: {slide: 1}, one(E, r) {
    const top = r.pick([3, 5, 10]), T = E.shapes[top], [a, b] = two(r, [0, 11, 7, 2].filter(k => k !== top)), A = E.shapes[a], B = E.shapes[b], hy = 18;
    // (supports of one height: the smaller stands on nothing, so only equal ones)
    const [i, j] = A.h[1] === B.h[1] ? [a, b] : [0, 11], H = E.shapes[i].h[1], gap = r.range(0.5, 0.95) * T.h[0], s = r.range(-0.2, 0.2);
    const run = E.run({[i]: {c: [-gap, -H, r.range(-5, 5)], q: Q(0, s, 0)}, [j]: {c: [gap, -H, r.range(-5, 5)], q: Q(0, r.range(-0.2, 0.2), 0)}, [top]: {c: [r.range(-0.2, 0.2) * gap, -2 * H - T.h[1], 0], q: Q(0, r.range(-0.1, 0.1), 0)}}, 180, {awake: true});
    const k = run.at(top);
    return {slide: len(sub(run.S.at(-1)[k].c, run.S[0][k].c))};
  }},
  // a stack of three to six boxes in any order, kept awake 5 s: the most two overlap, how far the top moves
  stack: {over: {deep: 1}, one(E, r) {
    const pool = [0, 1, 2, 5, 7, 10, 11], n = r.int(3, 6), order = [];
    while (order.length < n) { const k = r.pick(pool); if (!order.includes(k)) order.push(k); }
    let y = 0; const st = {};
    for (const k of order) { const h = E.shapes[k].h[1]; st[k] = {c: [r.range(-4, 4), y - h, r.range(-4, 4)], q: Q(0, r.range(-0.3, 0.3), 0)}; y -= 2 * h; }
    const run = E.run(st, 300, {awake: true}), last = run.S.at(-1), top = run.at(order.at(-1));
    let deep = 0;
    order.slice(1).forEach((k, m) => { const a = run.at(k), b = run.at(order[m]); deep = Math.max(deep, -I.pairGap(run.W.bodies[a], last[a], run.W.bodies[b], last[b])); });
    return {deep, top: len(sub(last[top].c, run.S[0][top].c))};
  }},
  // a box over another's edge, its centre of mass inside it, kept awake 3 s: creep, px/s
  ledge: {over: {creep: 0.5}, one(E, r) {
    const [t, b] = two(r, [0, 1, 2, 3, 5, 7, 10, 11]), T = E.shapes[t], B = E.shapes[b], a = r.range(0, 2 * Math.PI), f = r.range(0, 0.85), yaw = r.range(-3, 3);
    const run = E.run({[b]: {c: [0, -B.h[1], 0]}, [t]: {c: [f * B.h[0] * Math.cos(a), -2 * B.h[1] - T.h[1], f * B.h[2] * Math.sin(a)], q: Q(0, yaw, 0)}}, 240, {awake: true}), i = run.at(t);
    return {creep: creep(E, run, i, 2), moved: len(sub(run.S.at(-1)[i].c, run.S[0][i].c))};
  }},
};
function two(r, ids) { const a = r.pick(ids), b = r.pick(ids.filter(k => k !== a)); return [a, b]; }
function press(E, r, floor) {
  const l = r.pick([2, 4, 7, 13, 8]), L = E.shapes[l], hv = r.pick([1, 5, 10, 12, 0]), H = E.shapes[hv];
  // the wall: +x (or the floor); the light body flat on it, turned about the normal; the heavy one comes in along it, off centre
  const up = floor ? [0, -1, 0] : [-1, 0, 0], at = floor ? [0, 0, 0] : [WX, -140, 0], spin = r.range(-3, 3), k = r.int(0, 2);
  const lay = [I.quatEuler(0, 0, Math.PI / 2), [1, 0, 0, 0], I.quatEuler(Math.PI / 2, 0, 0)][k], ql = floor ? I.qmul(Q(0, spin, 0), lay) : I.qmul(I.qmul(Q(0, 0, Math.PI / 2), Q(0, spin, 0)), lay);
  const eL = L.k === 'box' ? L.h[k] : L.r, side = floor ? [r.range(-1, 1), 0, r.range(-1, 1)] : [0, r.range(-1, 1), r.range(-1, 1)], sp = r.range(50, 500);
  const cl = add(at, mul(up, eL)), ch = add(add(cl, mul(up, eL + H.R + r.range(2, 12))), mul(side, 0.6 * (L.R)));
  const run = E.run({[l]: {c: cl, q: ql}, [hv]: {c: ch, q: randQ(r), v: mul(up, -sp), w: mul(r.dir(), r.range(0, 6))}}, 45, {gy: floor ? E.C.GRAV : 0}), i = run.at(l), pl = E.planes[floor ? 0 : 3];
  const over = run.S.map(s => -planeGap(L, s[i], pl));
  return {deep: Math.max(...over), steps: over.filter(d => d > 1.5).length / over.length, gain: gain(run)};
}
function lean(E, r) {
  const t = r.pick([3, 2, 5, 10]), T = E.shapes[t], b = r.pick([0, 7, 1].filter(k => 2 * E.shapes[k].h[1] < 1.7 * T.h[0])), B = E.shapes[b], H = 2 * B.h[1];
  // the leaning box's underside passes over the top edge of the other (at x = B.h[0]) and its low end rests on the floor
  const a = Math.asin(Math.min(0.95, H / (2 * T.h[0] * r.range(0.62, 0.95)))), yaw = r.range(-0.6, 0.6), q0 = Q(0, 0, a);   // (turned down toward +x)
  const ax = [Math.cos(a), Math.sin(a), 0], up = [Math.sin(a), -Math.cos(a), 0], foot = H / Math.tan(a);   // the lower end's distance from the edge
  const low = [B.h[0] + foot, 0, 0], c = add(add(low, mul(ax, -T.h[0])), mul(up, T.h[1]));
  const run = E.run({[b]: {c: [0, -B.h[1], 0], q: Q(0, 0, 0)}, [t]: {c: [c[0], c[1] - 0.05, r.range(-8, 8)], q: I.qmul(Q(0, yaw * 0.3, 0), q0)}}, 360, {awake: true}), i = run.at(t), j = run.at(b);
  const tail = run.S.slice(-Math.round(1 / E.h)), up1 = run.S.at(-1)[i].A[1][1];
  return {creep: creep(E, run, i), support: creep(E, run, j), shake: Math.max(...tail.slice(1).map((s, k) => Math.abs(s[i].c[1] - tail[k][i].c[1]))), flat: Math.abs(up1) > 0.995 ? 1 : 0};
}

// ---- the command line: a page per checkout, then the scenes in chunks over JOBS processes
const args = process.argv.slice(2), num = (k, d) => +(args.find(a => a.startsWith(k + '=')) || `=${d}`).split('=')[1];
const metrics = (E, name, k) => EXPERIMENTS[name].one(E, I.rng(num('seed', 1) * 100003 + k * 7919 + name.length));
const fmt = x => (Math.abs(x) >= 1e5 ? x.toExponential(1) : Math.abs(x) >= 100 ? x.toFixed(0) : Math.abs(x) >= 10 ? x.toFixed(1) : x.toFixed(3));
const CHUNK = 25;

async function main() {
  const names = args[0] === 'all' ? Object.keys(EXPERIMENTS) : args[0].split(','), pages = args.slice(1).filter(a => !/^\w+=/.test(a)), n = num('n', 500), {fork} = require('child_process');
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'lab-'));
  const htmls = pages.map((p, k) => { if (p.endsWith('.html')) return path.resolve(p); const f = path.join(tmp, `${k}.html`); fs.writeFileSync(f, pageOf(p)); return f; });
  // (a job: a chunk of one experiment's scenes on one page; a process keeps the last page's engine)
  const jobs = [], res = {};
  htmls.forEach((html, p) => names.forEach(name => { for (let k = 0; k < n; k += CHUNK) jobs.push({html, p, name, from: k, to: Math.min(n, k + CHUNK)}); }));
  await Promise.all(Array.from({length: Math.min(jobs.length, num('jobs', +process.env.JOBS || 8))}, () => new Promise((ok, bad) => {
    const w = fork(__filename, ['--worker', ...args.filter(a => /^\w+=/.test(a))]), next = () => { const j = jobs.shift(); if (j) w.send(j); else { w.disconnect(); ok(); } };
    w.on('message', ({p, name, from, got}) => { got.forEach((m, k) => { ((res[name] = res[name] || {})[p] = res[name][p] || [])[from + k] = m; }); next(); });
    w.on('exit', c => c && bad(new Error(`worker: exit ${c}`)));
    next();
  })));
  fs.rmSync(tmp, {recursive: true});
  for (const name of names) {
    console.log(`== ${name} (${n} scenes)`);
    pages.forEach((page, p) => {
      const all = res[name][p], over = EXPERIMENTS[name].over || {};
      console.log(`  ${Object.keys(all[0]).map(key => {
        const xs = all.map(m => (Number.isFinite(m[key]) ? m[key] : Infinity)), s = [...xs].sort((a, b) => a - b), q = f => s[Math.min(s.length - 1, Math.floor(f * s.length))], lim = over[key];
        return `${key} ${fmt(q(0.5))}/${fmt(q(0.9))}/${fmt(s.at(-1))}` + (lim ? ` (${(100 * xs.filter(x => x > lim).length / xs.length).toFixed(1)}% > ${lim})` : '') + (num('v', 0) ? ` #${xs.indexOf(s.at(-1))}` : '');
      }).join('; ')}   ${path.basename(page) === 'css-physics' ? path.basename(path.dirname(path.resolve(page))) : path.basename(page)}`);
    });
  }
  console.log('(median/90th percentile/maximum)');
}
if (args[0] === '--worker') {
  let last = null, E = null;
  process.on('message', ({html, p, name, from, to}) => {
    if (html !== last) { E = engine(fs.readFileSync(html, 'utf8')); last = html; }
    process.send({p, name, from, got: Array.from({length: to - from}, (_, k) => metrics(E, name, from + k))});
  });
} else if (require.main === module) main().catch(e => { console.error(e.stack); process.exit(1); });
module.exports = {EXPERIMENTS, engine, pageOf, BODIES};
