// rate.js (harness only): a slow one-finger drag on grip.html's grip, 60 moves over ~1 s; counts the grip's writes and
// frames. FEAT=SyntheticPointerActions sends CDP touches through the synthetic gesture path (non-blocking like a
// phone's when the page has only passive handlers), where Blink's 200 ms throttle of lone async touchmoves can show.
const B = require('../../../shared/js/browser.js').profile('physics');
(async () => {
  const extraArgs = process.env.FEAT ? ['--enable-features=' + process.env.FEAT] : [];
  const b = await B.launch({ignoreDefaultArgs: ['--hide-scrollbars'], extraArgs});
  const ctx = await b.newContext({viewport: {width: 800, height: 400}, hasTouch: true, isMobile: true, deviceScaleFactor: 2});
  const p = await ctx.newPage(); await p.goto('file://' + __dirname + '/' + (process.env.PAGE || 'grip.html'));
  const cdp = await ctx.newCDPSession(p);
  await p.evaluate(() => { window.W = []; window.fr = 0; (function f() { fr++; requestAnimationFrame(f); })();
    new MutationObserver(rs => W.push(performance.now())).observe(document.getElementById('g'), {attributes: true, attributeFilter: ['style']}); });
  const t = (type, x, y) => cdp.send('Input.dispatchTouchEvent', {type, touchPoints: type === 'touchEnd' ? (process.env.FEAT ? [] : [{x, y, id: 1}]) : [{x, y, id: 1, radiusX: 5, radiusY: 5, force: 1}]});
  await t('touchStart', 600, 200); await p.waitForTimeout(100);
  const f0 = await p.evaluate(() => (W.length = 0, fr));
  const t0 = Date.now();
  for (let i = 1; i <= 60; i++) { await t('touchMove', 600 + i * 2, 200 + i); await p.waitForTimeout(16); }
  const dt = Date.now() - t0;
  const r = await p.evaluate(f0 => ({writes: W.length, frames: fr - f0, gaps: W.slice(1).map((x, i) => Math.round(x - W[i])).filter((g, i, a) => true)}), f0);
  await t('touchEnd', 720, 260);
  const big = r.gaps.filter(g => g > 100).length;
  console.log(`${process.env.FEAT || 'default CDP'}: 60 moves in ${dt} ms -> ${r.writes} write records over ${r.frames} frames; gaps > 100 ms: ${big}; max gap ${Math.max(0, ...r.gaps)} ms`);
  await b.close();
})();
