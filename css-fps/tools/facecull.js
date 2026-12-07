// facecull.js page.html [eyes] [portals]: face culling (gen.py "Face culling", cull.py) hides no face that can be seen,
// PASS/FAIL. Geometric, not pictures: a picture comparison also flags faces that show through a face Chrome itself
// failed to draw (it happens at some poses in rooms, culled or not), so this checks the page's rules against ray casts.
// The culled sets are read from the page's rules (@container style(--ecel: c) / style(--qc?: c)). Then:
//   eyes: random points in free space (eye heights 60-420); for each face the point's cell hides, rays from the point
//         to points on the face (every 5 units), every block an occluder: any unblocked ray is a hidden face in view;
//   portals: random portal ellipses on walls and the floor; the window hides what the cell 20 in front of the portal's
//         centre hides, checked from points on the ellipse (and 2 in front of it) the same way.
//   node tools/facecull.js out/rooms.html 3000 300
const fs = require('fs');
const src = process.argv[2], NE = +(process.argv[3] || 3000), NP = +(process.argv[4] || 300);
const html = fs.readFileSync(src, 'utf8');
const info = JSON.parse(html.match(/<!--BODYINFO (.*?)-->/)[1]);
const {plats, consts: C} = info;
const WX = +C.WX, WZ = +C.WZ, CEIL = +C.CEIL, PW = +C.PW, PH = +C.PH;
// the cell grid, from the .cam rule
const m = html.match(/--ecel:calc\(clamp\(0, round\(down, \(var\(--ex\) \+ [\d.]+\) \/ ([\d.]+), 1\), (\d+)\) \+ (\d+) \*/);
if (!m) { console.log('no face culling in this page'); process.exit(0); }
const CS = +m[1], NX = +m[2] + 1;
const hidden = {eye: {}, win: {}};
// (a cell's rule sets --cu<block><face>:1 on the .room for each face it hides: the eye's on .cam>.room, A's window's,
// keyed on --qcB, on .pA .vc>.room)
for (const r of html.matchAll(/@container style\(--(ecel|qcB): (\d+)\)\{[^{]*\{([^}]*)\}/g))
  hidden[r[1] === 'ecel' ? 'eye' : 'win'][+r[2]] = [...r[3].matchAll(/--cu(\d+)([a-z]):1/g)].map(q => [+q[1], q[2]]);
if (!Object.keys(hidden.eye).length || !Object.keys(hidden.win).length) { console.log('FAIL facecull: no culling rules found in the page (the rule format changed?)'); process.exit(1); }
const cellOf = (x, z) => Math.min(NX - 1, Math.max(0, Math.floor((x + WX) / CS))) + NX * Math.max(0, Math.floor((z + WZ) / CS));
// blocks, y down
const B = plats.map(p => [[p.x - p.hx, p.x + p.hx], [-p.top, -p.bot], [p.z - p.hz, p.z + p.hz]]);
const FP = {t: [1, -1], u: [1, 1], l: [0, -1], r: [0, 1], b: [2, -1], f: [2, 1]};
function facePts(k, fc) {
  const b = B[k], [a, sg] = FP[fc], c = sg > 0 ? b[a][1] : b[a][0], o = [0, 1, 2].filter(i => i !== a), pts = [];
  const n1 = Math.max(2, Math.ceil((b[o[0]][1] - b[o[0]][0]) / 5) + 1), n2 = Math.max(2, Math.ceil((b[o[1]][1] - b[o[1]][0]) / 5) + 1);
  for (let i = 0; i < n1; i++) for (let j = 0; j < n2; j++) {
    const p = [0, 0, 0];
    p[a] = c + sg * 0.3;
    p[o[0]] = b[o[0]][0] + 0.3 + (b[o[0]][1] - b[o[0]][0] - 0.6) * i / (n1 - 1);
    p[o[1]] = b[o[1]][0] + 0.3 + (b[o[1]][1] - b[o[1]][0] - 0.6) * j / (n2 - 1);
    pts.push(p);
  }
  return {pts, a, c, sg};
}
const FC = {};
const fpts = (k, fc) => FC[k + fc] || (FC[k + fc] = facePts(k, fc));
function blocked(p, q) {
  for (const b of B) {
    let t0 = 0, t1 = 1, out = false;
    for (let a = 0; a < 3 && !out; a++) {
      const d = q[a] - p[a], lo = b[a][0] + 0.01, hi = b[a][1] - 0.01;
      if (Math.abs(d) < 1e-9) { if (p[a] <= lo || p[a] >= hi) out = true; continue; }
      let u0 = (lo - p[a]) / d, u1 = (hi - p[a]) / d;
      if (u0 > u1) [u0, u1] = [u1, u0];
      t0 = Math.max(t0, u0); t1 = Math.min(t1, u1);
      if (t0 >= t1) out = true;
    }
    if (!out) return true;
  }
  return false;
}
const inside = p => B.some(b => [0, 1, 2].every(a => b[a][0] < p[a] && p[a] < b[a][1]));
let seed = +(process.env.SEED || 12345);
const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
function seen(eyes, faces) {     // the first face seen from one of the points, or null
  for (const [k, fc] of faces) {
    const {pts, a, c, sg} = fpts(k, fc);
    for (const e of eyes) {
      if (sg * (e[a] - c) <= 0.3) continue;
      for (const q of pts) if (!blocked(e, q)) return [k, fc, e, q];
    }
  }
  return null;
}
let bad = 0, checked = 0;
for (let n = 0; n < NE; n++) {
  let e;
  do e = [(rnd() * 2 - 1) * (WX - 2), -(60 + rnd() * Math.min(360, CEIL - 70)), (rnd() * 2 - 1) * (WZ - 2)]; while (inside(e));
  const hid = hidden.eye[cellOf(e[0], e[2])] || [];
  checked += hid.length;
  const s = seen([e], hid);
  if (s) { bad++; if (bad <= 10) console.log(`FAIL eye at ${e.map(v => v.toFixed(0))} (cell ${cellOf(e[0], e[2])}): face ${s[0]}${s[1]} is hidden but seen (to ${s[3].map(v => v.toFixed(0))})`); }
}
// portals: on a room wall, a marked block side or the floor, the ellipse whole
const sides = [];
const drawn = new Set((info.drawn || []).map(([k, f]) => k + f));
for (const [k, p] of plats.entries()) if (p.portal) for (const fc of 'lrbf') if (drawn.has(k + fc)) sides.push([k, fc]);
let pbad = 0, pchk = 0;
for (let n = 0; n < NP; n++) {
  let c, t, b, nn;
  const kind = rnd();
  if (kind < 0.3) { c = [(rnd() * 2 - 1) * (WX - PW), 0, (rnd() * 2 - 1) * (WZ - PH)]; t = [1, 0, 0]; b = [0, 0, 1]; nn = [0, -1, 0]; }
  else if (kind < 0.6 || !sides.length) {
    const w = Math.floor(rnd() * 4), y = -(PH + rnd() * (CEIL - 2 * PH));
    if (w < 2) { const x = w ? WX : -WX; c = [x, y, (rnd() * 2 - 1) * (WZ - PW)]; t = [0, 0, 1]; b = [0, 1, 0]; nn = [w ? -1 : 1, 0, 0]; }
    else { const z = w === 3 ? WZ : -WZ; c = [(rnd() * 2 - 1) * (WX - PW), y, z]; t = [1, 0, 0]; b = [0, 1, 0]; nn = [0, 0, w === 3 ? -1 : 1]; }
  } else {
    const [k, fc] = sides[Math.floor(rnd() * sides.length)], p = plats[k], [a, sg] = FP[fc];
    const u = a === 0 ? [p.z, p.hz] : [p.x, p.hx];
    if (u[1] < PW || p.top - p.bot < 2 * PH) continue;
    const uu = u[0] + (rnd() * 2 - 1) * (u[1] - PW), y = -(p.bot + PH + rnd() * (p.top - p.bot - 2 * PH));
    c = a === 0 ? [p.x + sg * p.hx, y, uu] : [uu, y, p.z + sg * p.hz];
    t = a === 0 ? [0, 0, 1] : [1, 0, 0]; b = [0, 1, 0]; nn = a === 0 ? [sg, 0, 0] : [0, 0, sg];
  }
  const cel = cellOf(c[0] + 20 * nn[0], c[2] + 20 * nn[2]);
  const hid = hidden.win[cel] || [];
  pchk += hid.length;
  const eyes = [];
  for (let i = 0; i < 12; i++) for (const r of [0, 0.5, 1]) {
    const ang = i / 12 * 2 * Math.PI;
    eyes.push([0, 1, 2].map(a => c[a] + r * (Math.cos(ang) * PW * t[a] + Math.sin(ang) * PH * b[a]) + 2 * nn[a]));
  }
  const s = seen(eyes.filter(e => !inside(e)), hid);
  if (s) { pbad++; if (pbad <= 10) console.log(`FAIL portal at ${c.map(v => v.toFixed(0))} facing ${nn} (cell ${cel}): face ${s[0]}${s[1]} hidden in its window but seen from ${s[2].map(v => v.toFixed(0))}`); }
}
console.log(`${bad || pbad ? 'FAIL' : 'PASS'} facecull: ${NE} eye points (${checked} hidden faces checked), ${NP} portals (${pchk}); ${bad} eye points and ${pbad} portals see a hidden face`);
process.exit(bad || pbad ? 1 : 0);
