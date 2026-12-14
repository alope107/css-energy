// shots.js page.html name:x,z,yaw[,pitchdeg] ...: screenshots from viewpoints with the cursor parked in the
// dead zone (the view holds still), into out/vis/<name>.png. Harness only. WAIT=ms (default 2000), W/H viewport.
const fs = require('fs'), path = require('path');
const L = require('../../tools/lib.js');
const [src, ...views] = process.argv.slice(2);
const WAIT = +(process.env.WAIT || 2000), W = +(process.env.W || 960), H = +(process.env.H || 540);
const dir = path.join(path.dirname(src), 'vis'); fs.mkdirSync(dir, {recursive: true});
(async () => {
  const sh = L.shared();
  for (const v of views) {
    const [name, spec] = v.split(':');
    const [x, z, yaw] = spec.split(',').map(Number);
    const t = await L.openAt(src, {ix0: x, iz0: z, iYT: yaw * Math.PI / 180}, {browser: await sh.browser(), viewport: {width: W, height: H}});
    await t.p.mouse.move(W / 2, H / 2);
    await t.p.waitForTimeout(WAIT);
    await t.p.screenshot({path: path.join(dir, name + '.png')});
    console.log(name);
    await t.b.close();
  }
  await sh.close();
})();
