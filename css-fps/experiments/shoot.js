// shoot.js page.html x,z,yaw gun px,py,pz [px,py,pz ...]: the player starts at (x, z) facing yaw (degrees), picks gun
// (1: portal A, 2: portal B; a point written g:px,py,pz uses gun g), aims at each world point (y up: height) and fires; prints where the portal landed (surface,
// centre, block + 1), or that the shot was blocked. SHOT=out/x.png saves a screenshot after the last shot.
const fs = require('fs'), path = require('path');
const L = require('../tools/lib.js');
const [src, at, gun, ...pts] = process.argv.slice(2);
const set = (ini, k, v) => ini.replace(new RegExp(`--${k}:[^;}]*`), `--${k}:${v}`);
(async () => {
  const [x, z, yaw] = at.split(',').map(Number);
  const page = path.join(path.dirname(src), `_shoot${process.pid}.html`);
  fs.writeFileSync(page, fs.readFileSync(src, 'utf8').replace(/#INI\{[^}]*\}/, ini => {
    for (const [k, v] of Object.entries({ix0: x, iz0: z, iYT: yaw * Math.PI / 180})) ini = set(ini, k, v);
    return ini;
  }));
  const t = await L.open(page);
  fs.unlinkSync(page);
  await t.p.waitForTimeout(1500);
  for (const pa of pts) {
    const [gs, p] = pa.includes(':') ? pa.split(':') : [gun, pa];
    for (let k = 0; k < 4 && (await L.state(t.p, ['WP'])).WP !== +gs; k++) { await L.tap(t, 'Enter'); await t.p.waitForTimeout(250); }
    const P = +gs === 1 ? 'A' : 'B';
    const [px, py, pz] = p.split(',').map(Number);
    const before = await L.state(t.p, [`P${P}n`]);
    const [cx, cy] = await L.aim(t, [px, -py, pz]);
    await L.click(t, cx, cy); await t.p.waitForTimeout(600);
    const s = await L.state(t.p, [`P${P}s`, `P${P}x`, `P${P}y`, `P${P}z`, `P${P}g`, `P${P}n`]);
    const r = v => Math.round(v * 10) / 10;
    console.log(`at ${p}: ${s[`P${P}n`] === before[`P${P}n`] ? 'blocked (no new portal)' : `portal ${P} on surface ${Math.round(s[`P${P}s`])}, block ${Math.round(s[`P${P}g`]) - 1}, centre ${r(s[`P${P}x`])},${r(-s[`P${P}y`])},${r(s[`P${P}z`])} (y up)`}`);
  }
  if (process.env.LOOK) { const [lx, ly, lz] = process.env.LOOK.split(',').map(Number); await L.face(t, [lx, -ly, lz]); await t.p.waitForTimeout(600); }
  if (process.env.SHOT) await t.p.screenshot({path: process.env.SHOT});
  await t.b.close();
})();
