// compositor frames (screencast) while an arrow key is held: is the fixed game layer still?
const L = require('../tools/lib.js');
const fs = require('fs');
(async () => {
  const t = await L.open(process.argv[2]);
  await t.p.waitForTimeout(1200);
  const frames = [];
  t.cdp.on('Page.screencastFrame', async f => { frames.push(f.data); await t.cdp.send('Page.screencastFrameAck', {sessionId: f.sessionId}); });
  await t.cdp.send('Page.startScreencast', {format: 'png', everyNthFrame: 1});
  const fps0 = t.p.evaluate(() => new Promise(r => { let n = 0; const t0 = performance.now(); const f = () => { n++; if (performance.now() - t0 < 1500) requestAnimationFrame(f); else r(n / 1.5); }; requestAnimationFrame(f); }));
  await L.hold(t, 'ArrowUp', 1500);
  console.log('rAF fps while walking', await fps0);
  await t.cdp.send('Page.stopScreencast');
  console.log('frames', frames.length);
  frames.slice(-12).forEach((d, k) => fs.writeFileSync(`out/jit-${k}.png`, Buffer.from(d, 'base64')));
  await t.b.close();
})();
