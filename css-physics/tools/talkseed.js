// node tools/talkseed.js [--seeds 1-1500] [--page out/talk.html]: which SEEDs of src/talk.py give the talk's page a start that stands, with
// the solver as it is: the triangle in 2D, then the pyramid, and the ball knocks it over, as tools/talkcheck.js judges them,
// at four speeds of the physics (a slow machine takes fewer steps between two drops). The page's own CSS without a browser
// (lib/sim.js), JOBS processes (5, niced). A change to the solver, the shapes or talk.css's times may need a new seed: most
// starts fall over. Prints those that pass, with the furthest any cube stands from its place (px), and the page's own.
// The evidence for one is `make talk-check`.
const {sim, shareOut} = require('./lib/sim');
const fs = require('fs'), os = require('os'), path = require('path'), {execFileSync} = require('child_process');
const argv = process.argv.slice(2), opt = (k, d) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : d; };
const [FROM, TO] = opt('--seeds', '1-1500').split('-').map(Number), HERE = path.join(__dirname, '..');
const PAGE = opt('--page', path.join(os.tmpdir(), `talkseed-${process.pid}.html`)), PY = `import sys, json
sys.path[:0] = ['src', '../shared/py']
import talk
from rigid3d import canon
from solver import orient
out = {'own': talk.SEED, 'place': [talk.place(i) for i in range(talk.BALL)], 'front': talk.FRONT, 'seeds': {}}
for s in [talk.SEED, *range(int(sys.argv[1]), int(sys.argv[2]) + 1)]:
    talk.SEED = s
    out['seeds'][s] = [orient.register_state(canon(b)) for b in talk.scenes()['pyramid']]
print(json.dumps(out))`;
const SPEEDS = [[0.45, 0.7], [0.6, 0.1], [0.8, 0.5], [1, 0.2]];     // [physics time per real time, which part of a step the sequence starts at], the ones most fall at first
const KEYS = ['X', 'Y', 'Z', 'OA', 'OB', 'OC', 'VX', 'VY', 'VZ', 'WX', 'WY', 'WZ'];

// talk.css's times: when each cube enters (s)
function times(css) {
  const s = k => +css.match(new RegExp(`--${k}:([\\d.]+)s`))[1], frames = n => [...css.match(new RegExp(`@keyframes ${n}\\{((?:[\\d.]+%\\{[^}]*\\})+)`))[1].matchAll(/([\d.]+)%\{--entered:(\d+)\}/g)].map(m => [+m[1] / 100, +m[2]]);
  const long = n => +css.match(new RegExp(`${n} ([\\d.]+)s`))[1];
  return {dropped: s('dropped'), fill: s('fill'), thrown: s('throw'), play: s('play'),
    drops: frames('talk-drop').map(([f, n]) => [f * long('talk-drop'), n]), fills: frames('talk-fill').map(([f, n]) => [s('fill') + f * long('talk-fill'), n])};
}

function judge(S, C, T, place, front, start) {
  const n = place.length, ball = n, all = [...Array(n + 1).keys()], cubes = all.slice(0, n), squares = all.slice(0, front);
  const first = Object.assign(S.base(), ...start.map((b, i) => Object.fromEntries(KEYS.map((k, j) => [k + i, b[j]]))));
  const off = (st, is) => [Math.max(...is.map(i => Math.hypot(st['X' + i] - place[i][0], st['Z' + i] - place[i][2]))), Math.max(...is.map(i => Math.abs(st['Y' + i] - place[i][1]))),
    Math.max(...is.map(i => 4 * 180 / Math.PI * Math.atan(Math.hypot(st['OA' + i], st['OB' + i], st['OC' + i]))))];
  const stands = (st, is) => { const [a, y, t] = off(st, is); return a < 36 && y < 3 && t < 15 && is.every(i => st['SC' + i] >= C.SLEEP_K + 0.5) ? a : 0; };     // (talkcheck.js stand)
  let most = 0;
  const flat = [];
  for (const three of [0, 1]) for (const [j, [speed, phase]] of SPEEDS.entries()) {     // (2D at every speed first: most fall there)
    let st = three ? flat[j] : {...first}, k = 0;
    const real = () => (k + phase) / C.RATE / speed, now = (at, t) => at.reduce((e, [s, m]) => (t >= s ? m : e), 0);
    // (a cube that has fallen or slid off won't come back: looked at as each next one but one enters)
    const run = (until, entered, in2D) => { let had = -1;
      for (; real() < until; k++) { const e = entered(real()); if (e !== had && had > 1) { const [a, y, t] = off(st, all.slice(0, Math.min(had, n) - 1)); if (a > 36 || y > 20 || t > 30) return false; } had = e; st = S.step({...st, entered: e, flat: in2D}); }
      // (at half speed the last one hasn't come to rest by then: it may)
      for (let j = 0; speed < 0.8 && j < 120 && all.some(i => i < entered(until) && st['SC' + i] < C.SLEEP_K + 0.5); j++) st = S.step({...st, entered: entered(until), flat: in2D});
      return true; };
    if (!three) {
      if (!run(T.dropped + 0.3, t => now(T.drops, t), 1)) return null;
      const tri = stands(st, squares); if (!tri) return null;
      most = Math.max(most, tri); flat.push(st);
      continue;
    }
    if (!run(T.fill, () => front, 1) || !run(T.thrown - 0.02, t => now(T.fills, t), 0)) return null;
    const pyr = stands(st, cubes); if (!pyr) return null;
    most = Math.max(most, pyr);
    run(T.play + 2, () => n + 1, 0);
    const moved = cubes.filter(i => Math.hypot(...[0, 1, 2].map(a => st['XYZ'[a] + i] - place[i][a])) > 20).length;
    if (!(st['Y' + (front - 1)] > -100 && moved >= 0.6 * n && all.every(i => Math.abs(st['X' + i]) < 283 && Math.abs(st['Z' + i]) < 183 && st['Y' + i] < 3 && st['Y' + i] > -283))) return null;
  }
  return most;
}

(async () => {
  if (argv.includes('--worker')) {
    const src = fs.readFileSync(PAGE, 'utf8'), S = sim(src), C = JSON.parse(src.match(/<!--ENGINE (.*?)-->/)[1]), {own, place, front, seeds} = JSON.parse(fs.readFileSync(PAGE + '.json', 'utf8')), T = times(src);
    process.on('message', seed => { const most = judge(S, C, T, place, front, seeds[seed]); if (most || seed === own) console.log(`${seed === own ? "the page's, " : ''}${seed}: ${most ? `stands, at most ${most.toFixed(1)} px from a place` : 'falls'}`); process.send({seed, most}); });
    return;
  }
  const built = !argv.includes('--page');
  if (built) execFileSync('python3', ['src/build3d.py', PAGE], {cwd: HERE, stdio: ['ignore', 'ignore', 'inherit'], env: {...process.env, TALK: '1', PLAIN: '1'}});
  const starts = execFileSync('python3', ['-c', PY, FROM, TO], {cwd: HERE, maxBuffer: 1e9}), D = JSON.parse(starts);
  fs.writeFileSync(PAGE + '.json', starts);
  const all = await shareOut(__filename, ['--page', PAGE], [D.own, ...[...Array(TO - FROM + 1).keys()].map(k => FROM + k)]), good = all.slice(1).filter(r => r.most).sort((a, b) => a.most - b.most);
  console.log(`${good.length} of ${FROM}-${TO} stand${good.length ? `, the best ${good.slice(0, 5).map(r => r.seed).join(', ')}` : ''}`);
  fs.unlinkSync(PAGE + '.json'); if (built) fs.unlinkSync(PAGE);
})().catch(e => { console.error(e.stack); process.exit(2); });
