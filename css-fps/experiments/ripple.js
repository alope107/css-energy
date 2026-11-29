// ripple.js: shoot portal A at a wall point and screenshot the opening and the ripple (harness only)
//   node experiments/ripple.js page.html [out prefix] [WxH]
const L = require('../tools/lib.js');
(async () => {
  const [src, pre = 'out/ripple', size = '1920x1080'] = process.argv.slice(2);
  const [W, H] = size.split('x').map(Number);
  const t = await L.open(src, {viewport: {width: W, height: H}});
  await t.p.mouse.move(W / 2, H / 2);
  await t.p.waitForTimeout(1500);
  await L.press(t, '.gr .q1'); await t.p.waitForTimeout(300);
  const [x, y] = await L.aim(t, [-330, -160, -560]);     // the far wall, left of the stack
  await t.p.mouse.move(x, y); await t.p.waitForTimeout(300);
  const n0 = (await L.state(t.p, ['PAn'])).PAn;
  await t.p.mouse.down(); await t.p.waitForTimeout(60); await t.p.mouse.up();
  // then slow the page's animations (RATE env, default 0.1) so the screenshots land where named
  const rate = +(process.env.RATE || 0.1);
  await t.p.waitForTimeout(30);
  await t.cdp.send('Animation.enable'); await t.cdp.send('Animation.setPlaybackRate', {playbackRate: rate});
  const t0 = Date.now();
  for (const ms of (process.env.TIMES || '60,150,250,400,600,900').split(',').map(Number)) {
    const at = ms / rate;
    await t.p.waitForTimeout(Math.max(0, at - (Date.now() - t0)));
    await t.p.screenshot({path: `${pre}-${ms}.png`});
    console.log(ms, 'taken at', ((Date.now() - t0) * rate).toFixed(0), 'ms page time');
  }
  const st = await L.state(t.p, ['PAn', 'PAs', 'PAx', 'PAy', 'PAz']);
  console.log('PAn before', n0, 'after', st);
  await t.b.close();
})();
