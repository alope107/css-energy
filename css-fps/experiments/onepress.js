// one arrow press, then a hold with an OS-like repeat delay: scrollY over time (harness only)
const L = require('../tools/lib.js');
(async () => {
  const t = await L.open(process.argv[2] || 'experiments/input.html');
  await t.p.waitForTimeout(500);
  await t.p.evaluate(() => { window.log = []; const f = () => { log.push([Math.round(performance.now()), scrollY]); requestAnimationFrame(f); }; requestAnimationFrame(f); });
  const send = (type, rep) => t.cdp.send('Input.dispatchKeyEvent', {type, key: 'ArrowDown', code: 'ArrowDown', windowsVirtualKeyCode: 40, autoRepeat: !!rep});
  const t0 = await t.p.evaluate(() => performance.now());
  await send('rawKeyDown'); await t.p.waitForTimeout(60); await send('keyUp');
  await t.p.waitForTimeout(400);
  const log = await t.p.evaluate(() => log);
  let prev = null;
  for (const [ms, y] of log) if (y !== prev) { console.log(Math.round(ms - t0), y); prev = y; }
  await t.b.close();
})();
