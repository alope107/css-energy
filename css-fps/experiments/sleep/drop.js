// node experiments/sleep/drop.js page.html [seed=1] [capS=20] : how css-fps settles and how good its sleep is (the
// sleep knobs: css-physics/src/rigid3d.py sleep_params). Every body but the player is dropped from 160–340 above a
// random point of the lab's middle, turned and spinning at random (seeded), and the page runs with no input until every
// body has slept for 1 s (or capS of physics time). Then it reopens from that state with every body awake and at rest
// and runs again: a body that slept at rest hardly moves; one frozen mid-motion carries on. Prints one JSON line:
// settle and again (asleepAt in physics s, null: never; wakes; awake), worst (largest px and rad moved, how many bodies
// moved more than 2 px or 0.05 rad), moved per body. css-physics/experiments/sleep/rewake.js does the same there.
const L = require('../../tools/lib');
const fs = require('fs');
(async () => {
  const page = process.argv[2], seed = +(process.argv[3] || 1), T = +(process.argv[4] || 20);
  const html = fs.readFileSync(page, 'utf8');
  const K = +(html.match(/min\((\d+), var\(--SC1\) \+ 1\)/) || [0, 45])[1];
  const ORI = (html.match(/"orient": "(\w+)"/) || [])[1] || 'quat';
  const n = JSON.parse(html.match(/<!--BODYINFO (.*?)-->/)[1]).bodies.length;
  let r = seed * 9301 + 49297; const rnd = () => (r = (r * 9301 + 49297) % 233280) / 233280;
  const unit = q => { const l = Math.hypot(...q); return q.map(c => c / l * (q[0] < 0 ? -1 : 1)); };
  const ini = {};
  for (let i = 1; i < n; i++) {
    const q = unit([rnd() - 0.5, rnd() - 0.5, rnd() - 0.5, rnd() - 0.5]);
    Object.assign(ini, {[`ix${i}`]: +(rnd() * 500 - 250).toFixed(1), [`iy${i}`]: -(160 + rnd() * 180).toFixed(1),
      [`iz${i}`]: +(rnd() * 400 - 250).toFixed(1), [`iqw${i}`]: q[0], [`iqx${i}`]: q[1], [`iqy${i}`]: q[2], [`iqz${i}`]: q[3],
      [`iwx${i}`]: +(rnd() * 6 - 3).toFixed(2), [`iwy${i}`]: +(rnd() * 6 - 3).toFixed(2), [`iwz${i}`]: +(rnd() * 6 - 3).toFixed(2),
      [`isc${i}`]: 0});
  }
  const OF = ORI === 'quat' ? ['QX', 'QY', 'QZ'] : ['OA', 'OB', 'OC'];
  const decode = ([a, b, c]) => { if (ORI === 'quat') return [Math.sqrt(Math.max(0, 1 - a * a - b * b - c * c)), a, b, c];
    if (ORI === 'euler') { const h = t => [Math.cos(t / 2), Math.sin(t / 2)], [ca, sa] = h(a), [cb, sb] = h(b), [cc, sc] = h(c);
      return [cc * cb * ca + sc * sb * sa, cc * cb * sa - sc * sb * ca, cc * sb * ca + sc * cb * sa, sc * cb * ca - cc * sb * sa]; }
    if (ORI === 'rotvec') { const t = Math.hypot(a, b, c), k = Math.sin(t / 2) / Math.max(t, 1e-9); return [Math.cos(t / 2), a * k, b * k, c * k]; }
    const s = a * a + b * b + c * c; return [(1 - s) / (1 + s), 2 * a / (1 + s), 2 * b / (1 + s), 2 * c / (1 + s)]; };
  const go = async ini => {
    const t = await L.openAt(page, ini);
    const res = await t.p.evaluate(([n, T, K, OF]) => new Promise(res => {
      const s = getComputedStyle(document.getElementById('LS')), g = k => +s.getPropertyValue('--' + k);
      let pt = 0, last = performance.now(), since = null, wakes = 0, prev = null;
      const f = () => {
        const now = performance.now(); pt += Math.min(now - last, 2000 / 90) / 1000; last = now;
        const asleep = Array.from({length: n - 1}, (_, i) => g('SC' + (i + 1)) > K + 0.5);
        if (prev) asleep.forEach((a, i) => { if (prev[i] && !a) wakes++; });
        prev = asleep; since = asleep.every(Boolean) ? (since ?? pt) : null;
        if ((since !== null && pt - since >= 1) || pt >= T)
          return res({run: {asleepAt: since === null ? null : +since.toFixed(2), wakes, awake: asleep.map((a, i) => a ? null : i + 1).filter(x => x !== null)},
                      B: Array.from({length: n}, (_, i) => ({x: g('X' + i), y: g('Y' + i), z: g('Z' + i), o: OF.map(k => g(k + i))}))});
        requestAnimationFrame(f);
      };
      requestAnimationFrame(f);
    }), [n, T, K, OF]);
    await t.b.close();
    return res;
  };
  const A = await go(ini);
  const ini2 = {};
  for (let i = 1; i < n; i++) {
    const o = A.B[i], q = unit(decode(o.o));
    Object.assign(ini2, {[`ix${i}`]: +o.x.toFixed(4), [`iy${i}`]: +o.y.toFixed(4), [`iz${i}`]: +o.z.toFixed(4),
      [`iqw${i}`]: q[0], [`iqx${i}`]: q[1], [`iqy${i}`]: q[2], [`iqz${i}`]: q[3], [`isc${i}`]: 0});
  }
  const B = await go(ini2);
  const angle = (p, q) => 2 * Math.acos(Math.min(1, Math.abs(p.reduce((s, v, j) => s + v * q[j], 0))));
  const moved = A.B.slice(1).map((o, k) => { const e = B.B[k + 1];
    return [+Math.hypot(e.x - o.x, e.y - o.y, e.z - o.z).toFixed(2), +angle(decode(o.o), decode(e.o)).toFixed(4)]; });
  console.log(JSON.stringify({page, seed, K, settle: A.run, again: B.run, at: A.B.slice(1).map(o => [o.x, o.y, o.z].map(Math.round)),
    worst: {px: Math.max(...moved.map(m => m[0])), rad: Math.max(...moved.map(m => m[1])), n: moved.filter(m => m[0] > 2 || m[1] > 0.05).length}, moved}));
})();
