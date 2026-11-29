// place.js: one screenshot of a page with the player placed at x,z facing yaw (harness only)
//   node experiments/place.js page.html out.png [x,z,yaw] [mouseX,mouseY] [WxH] [wait ms]
const fs = require('fs'), path = require('path');
const L = require('../tools/lib.js');
(async () => {
  const [src, png, pos, mouse, size, wait] = process.argv.slice(2);
  const [W, H] = (size || '1920x1080').split('x').map(Number);
  let page = src;
  if (pos) {
    const [x, z, yaw] = pos.split(',').map(Number);
    page = path.join(path.dirname(src), '_shot.html');
    fs.writeFileSync(page, fs.readFileSync(src, 'utf8').replace(/#INI\{--ix0:[^;]*;--iy0:[^;]*;--iz0:[^;]*/, `#INI{--ix0:${x};--iy0:-22;--iz0:${z}`)
      .replace(/--iYT:[^;]*;/, `--iYT:${yaw || 0};`));
  }
  const t = await L.open(page, {viewport: {width: W, height: H}});
  const [mx, my] = (mouse || `${W / 2},${H / 2}`).split(',').map(Number);
  await t.p.mouse.move(mx, my);
  await t.p.waitForTimeout(+(wait || 1500));
  await t.p.screenshot({path: png});
  await t.b.close();
  if (page !== src) fs.unlinkSync(page);
})();
