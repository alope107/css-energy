// lastpos.js page.html ...: is a body's register position less its velocity times a step where it was a step before (what
// gen.py's SMOOTH draws between, "The view between steps")? One physics step at a time (hands.js's stepper). Per scene:
// the largest and the mean error of that, px, and what drawing ahead instead (position + velocity x a step) overshoots by.
// A portal crossing is left out of both (the position jumps), and counted. Harness only.
const fs = require('fs');
const L = require('../tools/lib.js');
const {waitPhys} = require('../../css-physics/tools/lib/physics.js');
const {stepper} = require('../../css-physics/tools/lib/stepper.js');
const r2 = v => Math.round(v * 100) / 100;
(async () => {
  for (const page of process.argv.slice(2)) {
    const t = await L.openAt(page, L.TWO, {viewport: {width: 960, height: 540}});
    await waitPhys(t.p, 300);
    const S = await stepper(t.p, fs.readFileSync(page, 'utf8')), RATE = t.info.consts.RATE, h = 1 / RATE, sec = s => Math.round(s * RATE);
    const names = S.names.filter(n => n !== 'TP' && n !== 'DB');
    const last = r => Object.fromEntries(names.map((n, k) => [n, r.rows[r.rows.length - 1][k]]));
    const base = {...await S.base(), GI: 0, GT: 0, WP: 0, rst: 0, att: 0, sx: 0, sy: 0};
    const rest = last(await S.run(base, sec(4), names));
    const key = v => t.p.evaluate(v => document.getElementById('LT').style.setProperty('--fW', v), v);
    const at = o => ({...rest, X0: 100, Y0: -22, Z0: 300, VX0: 0, VY0: 0, VZ0: 0, SC0: 0, YT: 0, YP: 0, PT: 0, RL: 0, OX: 0, OY: 0, OZ: 0, ...o});
    const scene = async (name, i, st, phases) => {
      const F = ['X', 'Y', 'Z', 'VX', 'VY', 'VZ'].map(q => q + i), rows = [];
      for (const [fw, s, turn] of phases) { await key(fw);
        for (let k = 0; k < (turn ? sec(s) : 1); k++) { if (turn) st = {...st, YT: (st.YT + turn * h + 6.2831853) % 6.2831853};
          const r = await S.run(st, turn ? 1 : sec(s), names); st = last(r); rows.push(...r.rows.slice(rows.length ? 1 : 0).map(q => F.map(n => q[names.indexOf(n)]))); } }
      let back = [], ahead = [], cross = 0;
      for (let k = 1; k < rows.length; k++) { const [a, b] = [rows[k - 1], rows[k]], d = (p, q) => Math.hypot(...[0, 1, 2].map(j => p[j] - q[j]));
        if (d(a, b) > 150) { cross++; continue; }
        back.push(d([0, 1, 2].map(j => b[j] - b[j + 3] * h), a)); ahead.push(d([0, 1, 2].map(j => a[j] + a[j + 3] * h), b)); }
      const s = v => `${r2(Math.max(...v))} (mean ${r2(v.reduce((x, y) => x + y, 0) / v.length)})`;
      console.log(`  ${name.padEnd(34)} last position off by ${s(back).padEnd(20)} ahead overshoots ${s(ahead)}${cross ? `; ${cross} crossing` : ''}`);
    };
    console.log(`${page} (RATE ${RATE})`);
    await scene('walk 1 s, stop', 0, at({X0: 450, Z0: 450}), [[1, 1], [0, 0.5]]);
    await scene('walk into the back wall', 0, at({X0: -300, Z0: 430, YT: Math.PI}), [[1, 1.5]]);
    await scene('... at 40 degrees', 0, at({X0: -300, Z0: 430, YT: Math.PI - 0.7}), [[1, 1.5]]);
    await scene('fall 400, land', 0, at({X0: 450, Y0: -420, Z0: 450}), [[0, 1.2]]);
    await scene('fall at 1000 px/s, land', 0, at({X0: 450, Y0: -420, Z0: 450, VY0: 1000}), [[0, 0.6]]);
    await scene('walk through a wall portal', 0, at({X0: -300, Z0: 40, YT: 1.5 * Math.PI}), [[1, 1.5]]);
    await scene('held body, standing', 1, at({GI: 2}), [[0, 2]]);
    await scene('held body, walking', 1, at({X0: 450, Z0: 500, GI: 2}), [[0, 1.5], [1, 1.5], [0, 1]]);
    await scene('held body, turning 2.4 rad/s', 1, at({GI: 2}), [[0, 1.5], [0, 1.5, 2.4], [0, 1]]);
    await scene('box dropped on the floor', 1, at({X1: 300, Y1: -400, Z1: 300, SC1: 0}), [[0, 1.5]]);
    await t.b.close();
  }
})().catch(e => { console.error(e); process.exit(2); });
