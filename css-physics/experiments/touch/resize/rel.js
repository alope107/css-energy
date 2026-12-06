// rel.js (harness): drag the resize handle in rel.html by CDP touches; per frame --tdx/--tdy/--act and the marker's
// distance from the finger. FEAT=SyntheticPointerActions for the phone-like (non-blocking) path.
const B = require('../../../../shared/js/browser.js').profile('physics');
(async () => {
  const extraArgs = process.env.FEAT ? ['--enable-features=' + process.env.FEAT] : [];
  const b = await B.launch({ignoreDefaultArgs: ['--hide-scrollbars'], extraArgs});
  const ctx = await b.newContext({viewport: {width: 412, height: 800}, hasTouch: true, isMobile: true, deviceScaleFactor: 2.625});
  const p = await ctx.newPage(); await p.goto('file://' + __dirname + '/' + (process.env.PAGE || 'rel.html'));
  const c = await ctx.newCDPSession(p);
  await p.waitForTimeout(300);
  const st = () => p.evaluate(() => { const ti = getComputedStyle(document.getElementById('TI')), ha = getComputedStyle(document.querySelector('.ha'));
    const m = document.getElementById('mk').getBoundingClientRect();
    return {tdx: +ti.getPropertyValue('--tdx'), tdy: +ti.getPropertyValue('--tdy'), act: +ha.getPropertyValue('--act'), w: document.getElementById('h').style.width,
      mx: m.x + m.width / 2, my: m.y + m.height / 2}; });
  const s0 = await st(); console.log('rest', JSON.stringify(s0));
  const T = (type, x, y) => c.send('Input.dispatchTouchEvent', {type, touchPoints: type === 'touchEnd' ? [] : [{x, y, id: 1, radiusX: 5, radiusY: 5, force: 1}]});
  const x0 = s0.mx, y0 = s0.my; await T('touchStart', x0, y0); await p.waitForTimeout(50);
  let x = x0, y = y0;
  for (let i = 1; i <= 30; i++) { x = x0 + i * 3; y = y0 - i * 2; await T('touchMove', x, y); await p.waitForTimeout(16);
    if (i % 10 == 0) { const s = await st(); console.log(`move ${i}: finger (${x.toFixed(0)},${y.toFixed(0)}) marker off by ${(s.mx - x).toFixed(1)},${(s.my - y).toFixed(1)}  tdx ${s.tdx.toFixed(1)} tdy ${s.tdy.toFixed(1)} act ${s.act} w ${s.w}`); } }
  for (const ms of [50, 100, 200, 400]) { await p.waitForTimeout(ms === 50 ? 50 : ms / 2); const s = await st(); console.log(`still ${ms}ms: act ${s.act} tdx ${s.tdx.toFixed(1)} marker off ${(s.mx - x).toFixed(1)},${(s.my - y).toFixed(1)}`); }
  await T('touchMove', x + 5, y); await p.waitForTimeout(40); console.log('moved again:', JSON.stringify(await st()));
  await T('touchEnd'); await p.waitForTimeout(300); console.log('lifted +300ms:', JSON.stringify(await st()));
  // second press: starts from the rest base again
  await T('touchStart', x0, y0); await p.waitForTimeout(30); await T('touchMove', x0 - 20, y0 + 10); await p.waitForTimeout(40);
  console.log('second press, moved -20,+10:', JSON.stringify(await st())); await T('touchEnd');
  await b.close();
})();
