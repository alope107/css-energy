// levelview.js page.html x,z,yaw[,height] ...: a screenshot from each viewpoint (the player started there, yaw in
// degrees, 0 = looking along -z; height of the player's centre, default resting on the floor), into out/levelview/<n>.png.
// The page's #INI is rewritten per viewpoint (a temporary copy beside the page); WAIT=ms before the shot (default 1500).
const fs = require('fs'), path = require('path');
const L = require('../tools/lib.js');
const [src, ...views] = process.argv.slice(2);
const WAIT = +(process.env.WAIT || 1500);
const dir = path.join(path.dirname(src), 'levelview');
fs.mkdirSync(dir, {recursive: true});
const set = (ini, k, v) => ini.replace(new RegExp(`--${k}:[^;}]*`), `--${k}:${v}`);
(async () => {
  for (const [n, v] of views.entries()) {
    const [x, z, yaw, h] = v.split(',').map(Number);
    const page = path.join(path.dirname(src), `_lv${process.pid}.html`);
    fs.writeFileSync(page, fs.readFileSync(src, 'utf8').replace(/#INI\{[^}]*\}/, ini => {
      for (const [k, val] of Object.entries({ix0: x, iz0: z, iy0: -(h || 22), ivx0: 0, ivy0: 0, ivz0: 0, iYT: yaw * Math.PI / 180}))
        ini = set(ini, k, val);
      return ini;
    }));
    const t = await L.open(page);
    fs.unlinkSync(page);
    await t.p.waitForTimeout(WAIT);
    const out = path.join(dir, `${n}.png`);
    await t.p.screenshot({path: out});
    const s = await L.state(t.p, ['X0', 'Y0', 'Z0']);
    console.log(`${out}: from ${v} (player now at ${s.X0.toFixed(0)},${s.Y0.toFixed(0)},${s.Z0.toFixed(0)})`);
    await t.b.close();
  }
})();
