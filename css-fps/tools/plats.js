// plats.js page.html: bodies on and against every platform (PLATS, from the page's BODYINFO), PASS/FAIL. Per platform,
// two page loads: a box dropped on the middle of its top (rests on it) and a sphere thrown at a side that isn't
// against a room wall (bounces off: never more than 4 into it, ends outside); a sphere dropped on the middle (rests on
// it) and, on a platform 120 across or more, the big box dropped with its centre 12 inside an edge (rests on it). Then
// for each platform beside a higher one (a gap under half the box): a box on the lower top pushed into the higher's side stops
// against it and stays on the top (a body near two platforms at once: two slots, gen.py sl_near). ~4 s per page.
// (Not tested: a body bridging a gap between two tops, its centre over neither, isn't held by them: gen.py plat_face.)
// Walls (levels/rooms.json): a top at the ceiling or too small for the box isn't dropped on; only drawn sides with room
// in front of them are thrown at; the bodies a run doesn't use are parked on the floor clear of every block.
//   node tools/plats.js out/riftlab.html          (ONLY=k,k,...: those platforms only; NOPAIRS=1: no neighbour pushes)
// gen.py's test geometry: XPAIR=1 (two blocks 20 apart, 50 different in height), XSTAIR=1 (a stair: four slots), XPLATS=n.
const fs = require('fs'), path = require('path');
const L = require('./lib.js');
const src = process.argv[2], MS = +(process.env.MS || 3500);
const r1 = v => Math.round(v * 10) / 10;
const info = JSON.parse(fs.readFileSync(src, 'utf8').match(/<!--BODYINFO (.*?)-->/)[1]);
const {plats, consts: C} = info;
const WX = +C.WX, WZ = +C.WZ, CEIL = +C.CEIL;
const drawn = info.drawn ? new Set(info.drawn.map(([k, f]) => `${k}${f}`)) : null;
const only = process.env.ONLY ? new Set(process.env.ONLY.split(',').map(Number)) : null;
// a floor point (x, z) at least c clear of every block standing below height y
const clear = (x, z, c, y = 1e9) => Math.abs(x) < WX - c && Math.abs(z) < WZ - c &&
  plats.every(p => p.bot > y || Math.abs(x - p.x) > p.hx + c || Math.abs(z - p.z) > p.hz + c);
// parking spots: the lab's two rows first, then a grid over the room
const SPOTS = [];
for (let j = 0; j < 10; j++) SPOTS.push([-200 + 90 * (j % 5), j < 5 ? 0 : 90]);
for (let z = -WZ + 60; z < WZ - 60; z += 90) for (let x = -WX + 60; x < WX - 60; x += 90) SPOTS.push([x, z]);
const set = (ini, k, v) => ini.replace(new RegExp(`--${k}:[^;}]*`), `--${k}:${v}`);
let fails = 0;
const report = (ok, name, msg) => { if (!ok) fails++; console.log(`${ok ? 'PASS' : 'FAIL'} ${name}: ${msg}`); };

// a page with the bodies' start states set (vals: #INI names without the dashes), logging the registers nm per frame
// (every body the run doesn't place is parked asleep on the floor in two rows around z 0, x -200 to 160)
async function run(vals, nm) {
  const page = path.join(path.dirname(src), `_plats${process.pid}.html`);
  const used = new Set(Object.keys(vals).map(k => +k.match(/\d+$/)[0]));
  const taken = [...used].map(i => [vals[`ix${i}`], vals[`iz${i}`]]);
  const spots = SPOTS.filter(([x, z]) => clear(x, z, 75, 80) && taken.every(([a, b]) => Math.hypot(x - a, z - b) > 250));
  let j = 0;
  for (let i = 1; i < info.bodies.length; i++) if (!used.has(i)) {
    const [x, z] = spots[j++];
    vals = {...upright(i), [`ix${i}`]: x, [`iy${i}`]: -hh(i), [`iz${i}`]: z, [`isc${i}`]: 46,
            [`ivx${i}`]: 0, [`ivy${i}`]: 0, [`ivz${i}`]: 0, ...vals};
  }
  fs.writeFileSync(page, fs.readFileSync(src, 'utf8').replace(/#INI\{[^}]*\}/, ini => {
    for (const [k, v] of Object.entries(vals)) ini = set(ini, k, v);
    return ini;
  }));
  const t = await L.open(page);
  fs.unlinkSync(page);
  await t.p.evaluate(nm => { const s = getComputedStyle(document.getElementById('LS')); const log = window.__log = [];
    const f = () => { log.push(nm.map(n => parseFloat(s.getPropertyValue('--' + n)))); requestAnimationFrame(f); };
    requestAnimationFrame(f); }, nm);
  await t.p.waitForTimeout(MS);
  const log = await t.p.evaluate(() => window.__log);
  await t.b.close();
  return log.map(row => Object.fromEntries(nm.map((n, j) => [n, row[j]])));
}
const upright = i => ({[`iqw${i}`]: 1, [`iqx${i}`]: 0, [`iqy${i}`]: 0, [`iqz${i}`]: 0, [`isc${i}`]: 0});
const hh = i => info.bodies[i].k === 'box' ? info.bodies[i].h[1] : info.bodies[i].r;

(async () => {
  for (const [k, pt] of plats.entries()) {
    if (only && !only.has(k)) continue;
    const nm = [];
    for (const i of [1, 6, 7, 8]) nm.push(`X${i}`, `Y${i}`, `Z${i}`);
    // the side to throw at: one with room in front of it
    const sides = [[0, -1, 'l'], [0, 1, 'r'], [2, -1, 'b'], [2, 1, 'f']].filter(([a, sg, sd]) => {
      const c = (a === 0 ? pt.x + sg * (pt.hx + 90) : pt.z + sg * (pt.hz + 90));
      if (Math.abs(c) >= (a === 0 ? WX : WZ) - 30 || (drawn && !drawn.has(`${k}${sd}`))) return false;
      // (room in front: the throw's start and the path to the face clear of other blocks at the throw's height)
      const y = pt.bot === 0 ? Math.min(pt.top / 2, info.bodies[8].r + 1) : (pt.top + pt.bot) / 2;
      const o = a === 0 ? pt.z : pt.x;
      return [30, 70].every(d => {
        const q = (a === 0 ? pt.x + sg * (pt.hx + d) : pt.z + sg * (pt.hz + d));
        const [x, z] = a === 0 ? [q, o] : [o, q];
        return plats.every((p, kk) => kk === k || p.bot > y + 25 || p.top < y - 25 || Math.abs(x - p.x) > p.hx + 25 || Math.abs(z - p.z) > p.hz + 25);
      });
    });
    const [ax, sg] = sides[0] || [];
    // (at mid-height; on the floor beside a block that stands on it)
    const sy = pt.bot === 0 ? -Math.min(pt.top / 2, info.bodies[8].r + 1) : -(pt.top + pt.bot) / 2;
    const th = {x: pt.x, z: pt.z};
    th[ax === 0 ? 'x' : 'z'] += sg * ((ax === 0 ? pt.hx : pt.hz) + 70);
    const tag = `platform ${k} (x ${pt.x}, z ${pt.z}, top ${pt.top}${pt.bot ? ', bottom ' + pt.bot : ''})`;
    const onTop = (end, i) => Math.abs(end[`Y${i}`] + pt.top + hh(i)) < 3 && Math.abs(end[`X${i}`] - pt.x) < pt.hx + 2 && Math.abs(end[`Z${i}`] - pt.z) < pt.hz + 2;
    const at = (end, i) => `at ${r1(end[`X${i}`])},${r1(end[`Y${i}`])},${r1(end[`Z${i}`])} (on top: y ${-(pt.top + hh(i))})`;
    // (bodies 1 and 6 start where the scene had them: the stack above body 1 falls, away from the platforms)
    // (a top: not at the ceiling, and big enough for the box)
    const topok = pt.top + 2 * hh(1) + 15 < CEIL && Math.min(pt.hx, pt.hz) > hh(1) + 2;
    const drop = (i, d) => -(pt.top + hh(i) + Math.max(2, Math.min(d, CEIL - pt.top - 2 * hh(i) - 5)));     // (under the ceiling)
    if (!topok && ax === undefined) { console.log(`skip ${tag}: no top to drop on, no side to throw at`); continue; }
    let log = await run({...(topok ? {...upright(1), ix1: pt.x, iy1: drop(1, 60), iz1: pt.z} : {}),
                         ...(ax !== undefined ? {...upright(8), ix8: th.x, iy8: sy, iz8: th.z, [`iv${ax === 0 ? 'x' : 'z'}8`]: -sg * 500} : {})}, nm);
    let end = log[log.length - 1];
    if (topok) report(onTop(end, 1), `${tag} box`, at(end, 1));
    // the thrown sphere: its depth into the face it was thrown at, at worst (while it's beside the face)
    const face = (ax === 0 ? pt.x + sg * pt.hx : pt.z + sg * pt.hz), r = info.bodies[8].r, A = ax === 0 ? 'X8' : 'Z8', O = ax === 0 ? 'Z8' : 'X8';
    const oc = ax === 0 ? pt.z : pt.x, oh = ax === 0 ? pt.hz : pt.hx;
    let worst = -1e9;
    for (const row of log) {
      if (Math.abs(row[O] - oc) > oh || row.Y8 < -pt.top || row.Y8 > -pt.bot) continue;
      worst = Math.max(worst, r - sg * (row[A] - face));
    }
    if (ax !== undefined) report(worst < 4 && sg * (end[A] - face) > 0, `${tag} side`, `a sphere thrown at its ${'xz'[ax / 2]}${sg > 0 ? '+' : '-'} side: deepest ${r1(worst)} into it, ended at ${r1(end.X8)},${r1(end.Y8)},${r1(end.Z8)}`);
    if (!topok) continue;
    const edge = pt.hx >= 60 && pt.hz >= 60;
    log = await run({...upright(7), ix7: pt.x, iy7: drop(7, 80), iz7: pt.z,
                     ...(edge ? {...upright(6), ix6: pt.x - pt.hx + 12, iy6: drop(6, 40), iz6: pt.z - pt.hz + hh(6) + 4} : {})}, nm);
    end = log[log.length - 1];
    report(onTop(end, 7), `${tag} sphere`, at(end, 7));
    if (edge) report(onTop(end, 6), `${tag} edge`, `the big box 12 inside the edge: ${at(end, 6)}`);
  }
  // a box on a platform's top pushed into a higher neighbour's side (the gap under half the box): it stops against that side and
  // stays on the top (a body near two platforms at once: two slots, gen.py sl_near)
  const bh = hh(1);
  if (!process.env.NOPAIRS) for (let a = 0; a < plats.length; a++) for (let b = 0; b < plats.length; b++) {
    if (only && !only.has(a)) continue;
    const lo = plats[a], hi = plats[b];
    if (a === b || hi.top - lo.top < 30 || hi.bot > lo.top) continue;
    for (const ax of ['x', 'z']) {
      const o = ax === 'x' ? 'z' : 'x', h = ax === 'x' ? 'hx' : 'hz', ho = ax === 'x' ? 'hz' : 'hx';
      const sg = Math.sign(hi[ax] - lo[ax]);
      const gap = sg * (hi[ax] - lo[ax]) - hi[h] - lo[h];
      const olo = Math.max(lo[o] - lo[ho], hi[o] - hi[ho]), ohi = Math.min(lo[o] + lo[ho], hi[o] + hi[ho]);
      // (a gap of half the box or more: the box touches the higher side only with its centre past the lower top's
      // edge, and a top holds only centres over it (gen.py plat_face): it falls into the gap, as before the slots)
      if (gap < 0 || gap > bh - 5 || ohi - olo < 2 * bh + 10 || lo[h] < bh + 5) continue;
      const face = hi[ax] - sg * hi[h];
      const log = await run({...upright(1), [`i${ax}1`]: lo[ax], [`i${o}1`]: (olo + ohi) / 2, iy1: -(lo.top + bh + 2), [`iv${ax}1`]: sg * 300}, ['X1', 'Y1', 'Z1']);
      const A = ax.toUpperCase() + '1', end = log[log.length - 1];
      let worst = -1e9;
      for (const row of log) if (row.Y1 > -hi.top && row.Y1 < -hi.bot) worst = Math.max(worst, bh - sg * (face - row[A]));
      report(Math.abs(end.Y1 + lo.top + bh) < 3 && worst < 4, `platforms ${a} and ${b} against`,
        `a box on ${a}'s top pushed along ${ax} into ${b}'s side (${r1(gap)} away, ${hi.top - lo.top} higher): deepest ${r1(worst)} into it, ended at ${r1(end.X1)},${r1(end.Y1)},${r1(end.Z1)} (on ${a}: y ${-(lo.top + bh)})`);
    }
  }
  console.log(fails ? `${fails} failed` : 'all passed');
  process.exit(fails ? 1 : 0);
})();
