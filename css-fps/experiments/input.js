const B = require('../../../../../shared/js/browser.js').profile('physics');
(async () => {
  const b = await B.launch(); const p = await B.open(b, process.argv[2] || 'input.html', {viewport:{width:960,height:540}});
  await p.waitForTimeout(500);
  const st = () => p.evaluate(() => { const s = getComputedStyle(document.getElementById('hud')); return [scrollX, scrollY, s.getPropertyValue('--mx'), s.getPropertyValue('--my')]; });
  console.log('start', await st());
  const cdp = await p.context().newCDPSession(p);
  const key = async (type, k, code, rep) => cdp.send('Input.dispatchKeyEvent', {type, key:k, code, windowsVirtualKeyCode: {ArrowUp:38,ArrowDown:40,ArrowLeft:37,ArrowRight:39}[k], autoRepeat: !!rep});
  for (const k of ['ArrowDown','ArrowRight']) {
    const s0 = await st(); const t0 = Date.now();
    await key('rawKeyDown', k, k);
    for (let i = 0; i < 30; i++) { await p.waitForTimeout(33); await key('rawKeyDown', k, k, true); }
    await key('keyUp', k, k);
    await p.waitForTimeout(400);
    const s1 = await st(); console.log(k, 'after 1s held:', s1, 'delta', s1[0]-s0[0], s1[1]-s0[1], 'ms', Date.now()-t0);
  }
  await b.close();
})();
