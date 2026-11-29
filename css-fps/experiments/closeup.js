// closeup.js: screenshots of the view with the player started d units in front of portal B (harness only)
//   node experiments/closeup.js out/riftlab.html [out/closeup] [d1,d2,...] [WxH]
const fs = require('fs'), path = require('path');
const L = require('../tools/lib.js');
(async () => {
  const src = process.argv[2], pre = process.argv[3] || 'out/closeup';
  const ds = (process.argv[4] || '300,120,50').split(',').map(Number);
  const [W, H] = (process.argv[5] || '960x540').split('x').map(Number);
  const html = fs.readFileSync(src, 'utf8');
  for (const d of ds) {
    const tmp = path.join(path.dirname(src), `_closeup${d}.html`);
    fs.writeFileSync(tmp, html.replace(/#INI\{--ix0:[^;]*;--iy0:[^;]*;--iz0:[^;]*/, `#INI{--ix0:260;--iy0:-22;--iz0:${-560 + d}`));
    const t = await L.open(tmp, {viewport: {width: W, height: H}});
    await t.p.mouse.move(W / 2, H / 2);
    await t.p.waitForTimeout(1500);
    await t.p.screenshot({path: `${pre}-${d}.png`});
    console.log(`${pre}-${d}.png`);
    await t.b.close();
    fs.unlinkSync(tmp);
  }
})();
