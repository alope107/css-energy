// selfview.js page.html [name:key=val,key=val ...]: screenshots of the player seen through the portals (out/selfview/<name>.png).
// Default views: the rover's right side, its front, its back (far).
// Each view is #INI overrides (openAt names); WAIT=ms before the shot (default 1800).
const fs = require('fs'), path = require('path');
const L = require('../tools/lib.js');
const [src, ...args] = process.argv.slice(2);
const WAIT = +(process.env.WAIT || 1800);
const dir = path.join(path.dirname(src), 'selfview');
fs.mkdirSync(dir, {recursive: true});
// (the free corner at +x -z: a portal on the wall ahead, the other on the wall to the right, each 160 away)
const DEF = {
  right: 'ix0=400,iz0=-400,iYT=0,iPAs=5,iPAx=400,iPAz=-560,iPBs=4,iPBx=560,iPBz=-400',
  front: 'ix0=400,iz0=-400,iYT=1.5708,iPAs=4,iPAx=560,iPAz=-400,iPBs=5,iPBx=400,iPBz=-560',
  back: 'ix0=400,iz0=-470,iYT=0,iPAs=5,iPAx=400,iPAz=-560,iPBs=6,iPBx=400,iPBz=560',
};
const views = args.length ? args : Object.entries(DEF).map(([k, v]) => `${k}:${v}`);
(async () => {
  for (const v of views) {
    const [name, kv] = v.split(':');
    const ini = Object.fromEntries(kv.split(',').map(s => s.split('=')));
    const gun = ini.gun; delete ini.gun;     // gun=N: pick gun N first (the muzzle's colour)
    const t = await L.openAt(src, ini, {page: {viewport: {width: 960, height: 540}, deviceScaleFactor: 2}});
    await t.p.mouse.move(480, 270);
    if (gun) { await L.ready(t); await L.gun(t, +gun); await t.p.mouse.move(480, 270); }
    await t.p.waitForTimeout(WAIT);
    const out = path.join(dir, `${name}.png`);
    await t.p.screenshot({path: out});
    console.log(out);
    await t.b.close();
  }
})();
