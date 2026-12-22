// hands.js page.html ... [hold,nab,drop,walk,wall,stack]: what a player's hands and feet do, one physics step at a time (the
// stepper: ../../css-physics/tools/lib/stepper.js), so load changes nothing and two step rates compare in game time.
// Harness only.
//   hold   the tractor holding each body, 3 s: in the air, on the floor, on a wall, and while the view turns at 1.5 rad/s:
//          its fastest move over the last second, px/s (0: steady; turning, about 1.5 x its distance from the eye)
//   nab    a block of the sleeping stack taken from under the others, from 12 places round it: how many of the blocks
//          above are left asleep in the air
//   drop   the player over each platform (clear of the balls on them), thrown down from just under the ceiling at 0 to
//          1500 px/s and at four phases of a step: how many go through the top
//   walk   from standing to full speed, and to a stop
//   wall   walking into the back wall straight, at 20 and at 40 degrees: how far it still moves to and fro, px, over the
//          last of 2 s
//   stack  the first three boxes stacked in each order of their indexes (bottom first), 3 s from rest: how far the top
//          one sank, px, and whether all three slept
// VERBOSE=1: every case.
const fs = require('fs');
const L = require('../tools/lib.js');
const {waitPhys} = require('../../css-physics/tools/lib/physics.js');
const {stepper} = require('../../css-physics/tools/lib/stepper.js');
const args = process.argv.slice(2), pages = args.filter(a => a.endsWith('.html'));
const ONLY = (args.find(a => !a.endsWith('.html')) || 'hold,nab,drop,walk,wall,stack').split(',');
const VERB = process.env.VERBOSE === '1', r1 = v => Math.round(v * 10) / 10;
async function one(page) {
  const src = fs.readFileSync(page, 'utf8');
  const t = await L.open(page, {viewport: {width: 960, height: 540}});
  await waitPhys(t.p, 300);
  const S = await stepper(t.p, src), info = t.info, c = info.consts, RATE = c.RATE, SK = c.SLEEP_K, N = info.bodies.length;
  const sec = s => Math.round(s * RATE), names = S.names.filter(n => n !== 'TP' && n !== 'DB');
  const last = r => Object.fromEntries(names.map((n, k) => [n, r.rows[r.rows.length - 1][k]]));
  // (the start state settled: the stack asleep; the pointer in the middle, so the aim is straight ahead)
  const base = {...await S.base(), GI: 0, GT: 0, WP: 0, rst: 0, att: 0, sx: 0, sy: 0};
  const go = async (st, n) => last(await S.run(st, n, names));
  const rest = await go(base, sec(4));
  const look = (st, x, z, pt) => {     // the player at x, z looking at pt
    const ey = -22 - c.EYE, d = [pt[0] - x, pt[1] - ey, pt[2] - z];
    return {...st, X0: x, Y0: -22, Z0: z, VX0: 0, VY0: 0, VZ0: 0, SC0: 0, YT: (Math.atan2(d[0], -d[2]) + 2 * Math.PI) % (2 * Math.PI), YP: 0,
            PT: Math.atan2(-d[1], Math.hypot(d[0], d[2])), RL: 0, OX: 0, OY: 0, OZ: 0};
  };
  const out = {push: l => console.log(`  ${l}`)};
  console.log(`${page} (RATE ${RATE})`);
  if (ONLY.includes('hold')) {
    const res = {};
    for (let i = 1; i < N; i++) for (const [nm, x, z, at] of [['air', 100, 380, [100, -120, 0]], ['floor', 100, 380, [100, 40, 300]], ['wall', 460, 300, [560, -80, 300]], ['turn', 100, 300, [100, -100, 0]]]) {
      let st = look(rest, x, z, at);
      st = {...st, GI: i + 1};
      const K = [`X${i}`, `Y${i}`, `Z${i}`, 'GI'], rows = [];
      if (nm === 'turn') { for (let k = 0; k < sec(3); k++) { st.YT = (st.YT + 1.5 / RATE + 2 * Math.PI) % (2 * Math.PI) ; st = await go(st, 1); rows.push(K.map(q => st[q])); } }
      else rows.push(...(await S.run(st, sec(3), K)).rows);
      const tail = rows.slice(-sec(1)), step = tail.slice(1).map((q, k) => Math.hypot(q[0] - tail[k][0], q[1] - tail[k][1], q[2] - tail[k][2]));
      const shake = Math.max(...step) * RATE;     // px/s
      (res[nm] = res[nm] || []).push(shake);
      if (VERB) console.log(`  ${page} hold ${nm} body ${i}: shake ${r1(shake)} px/s, ends ${tail[tail.length - 1].map(r1)}; nearest the player ${r1(Math.min(...rows.map(q => Math.hypot(q[0] - x, q[2] - z))))}`);
    }
    out.push('hold, fastest in the last second, px/s: ' + Object.entries(res).map(([k, v]) => `${k} ${v.map(Math.round)}`).join('; '));
  }
  if (ONLY.includes('nab')) {
    let left = 0, n = 0; const bad = [];
    for (const b of [1, 2]) for (let k = 0; k < 12; k++) {
      const a = k / 6 * Math.PI + 0.1, d = k % 2 ? 260 : 420, x = Math.max(-530, Math.min(530, -60 + d * Math.sin(a))), z = Math.max(-430, Math.min(530, -120 + d * Math.cos(a)));
      const st = {...look(rest, x, z, [rest['X' + b], rest['Y' + b], rest['Z' + b]]), GI: b + 1};
      const e = await go(st, sec(1.5));
      for (let j = b + 1; j <= 3; j++) { n++; const f = e['SC' + j] > SK + 0.5 && Math.abs(e['Y' + j] - rest['Y' + j]) < 2 && Math.abs(e['Y' + b] - rest['Y' + b]) + Math.hypot(e['X' + b] - rest['X' + b], e['Z' + b] - rest['Z' + b]) > 60;
        if (f) { left++; bad.push(`${b} from ${Math.round(x)},${Math.round(z)}: ${j}`); } }
    }
    out.push(`nab: ${left} of ${n} blocks above left asleep in the air${VERB ? ' ' + bad.join('; ') : ''}`);
  }
  if (ONLY.includes('drop')) {
    const res = {};
    for (const v of [0, 300, 600, 900, 1200, 1500]) for (let k = 0; k < info.plats.length; k++) for (let ph = 0; ph < 4; ph++) {
      const P = info.plats[k], y0 = -c.CEIL + 24 + ph * v / RATE / 4 + ph * 2;
      const e = await go({...rest, X0: P.x + 0.6 * P.hx, Y0: y0, Z0: P.z + 0.3 * P.hz, VX0: 0, VY0: v, VZ0: 0, SC0: 0}, sec(0.7));
      const thr = e.Y0 > -P.top;
      (res[v] = res[v] || [0, 0])[1]++; if (thr) { res[v][0]++; if (VERB) console.log(`  through ${info.plats[k].top}-${info.plats[k].bot} at ${v} px/s, phase ${ph}: ends ${[e.X0, e.Y0, e.Z0].map(r1)}`); }
    }
    out.push('drop, through the top: ' + Object.entries(res).map(([v, [a, b]]) => `${v} px/s ${a}/${b}`).join(', '));
  }
  if (ONLY.includes('walk')) {
    const st = {...rest, X0: 450, Z0: 450, YT: 0, YP: 0, PT: 0, SC0: 0};
    // (the walk itself, not the arrows' latch: fW set over #LT's)
    const K = ['Z0', 'VZ0'];
    const fW = v => t.p.evaluate(v => document.getElementById('LT').style.setProperty('--fW', v), v);
    await fW(1); const up = (await S.run(st, sec(1), K)).rows, v = up.map(r => -r[1]), vmax = Math.max(...v); await fW(0);
    const st2 = {...st, VZ0: -vmax}, down = (await S.run(st2, sec(1), K)).rows.map(r => -r[1]);
    const first = (a, f) => a.findIndex(f) / RATE;
    out.push(`walk: ${r1(vmax)} px/s, 90% after ${first(v, x => x > 0.9 * vmax).toFixed(3)} s, under 10% ${first(down, x => x < 0.1 * vmax).toFixed(3)} s after letting go, ${r1(down.reduce((a, x) => a + x, 0) / RATE)} px on`);
  }
  if (ONLY.includes('wall')) {
    const res = [];
    for (const a of [0, 20, 40]) {
      await t.p.evaluate(() => document.getElementById('LT').style.setProperty('--fW', 1));
      const z = (await S.run({...rest, X0: -300, Z0: 430, YT: Math.PI - a * Math.PI / 180, YP: 0, PT: 0, SC0: 0}, sec(2), ['Z0', 'X0'])).rows.slice(-sec(1)).map(r => r[0]);
      await t.p.evaluate(() => document.getElementById('LT').style.removeProperty('--fW'));
      res.push(`${a} deg ${r1(Math.max(...z) - Math.min(...z))} (at ${r1(c.WZ - 22 - Math.max(...z))} from it)`);
    }
    out.push('wall, to and fro: ' + res.join(', '));
  }
  if (ONLY.includes('stack')) {
    const res = [];
    for (const o of [[1, 2, 3], [1, 3, 2], [2, 1, 3], [2, 3, 1], [3, 1, 2], [3, 2, 1]]) {
      const st = {...rest, X0: 450, Z0: 450}; let y = 0;
      for (const b of o) { const hy = info.bodies[b].h[1]; Object.assign(st, {[`X${b}`]: 100, [`Y${b}`]: -(y + hy), [`Z${b}`]: 200, [`SC${b}`]: 0});
        for (const q of ['OA', 'OB', 'OC', 'VX', 'VY', 'VZ', 'WX', 'WY', 'WZ']) st[q + b] = 0; y += 2 * hy; }
      const top = o[2], e = await go(st, sec(3));
      res.push(`${o.join('')} ${r1(e['Y' + top] - st['Y' + top])}${o.every(b => e['SC' + b] > SK + 0.5) ? '' : ' (awake)'}`);
    }
    out.push('stack, the top sank: ' + res.join(', '));
  }
  await t.b.close();
}
(async () => { for (const p of pages) await one(p); })().catch(e => { console.error(e); process.exit(2); });
