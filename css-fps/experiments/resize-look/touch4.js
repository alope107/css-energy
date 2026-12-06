// touch3.js (harness only): CDP touches on touch4.html. Checks: the clamped grip writes S0 + (p - d) every time,
// the inherit child reads it, and the transition latch keeps L's and R's latest samples apart, also when both
// fingers move in one CDP call.
const B = require('../../../shared/js/browser.js').profile('physics');
(async () => {
  const b = await B.launch({ignoreDefaultArgs: ['--hide-scrollbars']});
  const ctx = await b.newContext({viewport: {width: 800, height: 400}, hasTouch: true, isMobile: true, deviceScaleFactor: 2});
  const p = await ctx.newPage();
  await p.goto('file://' + __dirname + '/touch4.html');
  const cdp = await ctx.newCDPSession(p);
  const pts = {};
  const send = (type, ids) => cdp.send('Input.dispatchTouchEvent', {type, touchPoints: ids.map(id => ({x: pts[id][0], y: pts[id][1], id, radiusX: 5, radiusY: 5, force: 1}))});
  const down = async (id, x, y) => { pts[id] = [x, y]; await send('touchStart', [id]); await p.waitForTimeout(40); };
  const up = async (id) => { await send('touchEnd', [id]); delete pts[id]; await p.waitForTimeout(40); };
  const move = async (ms, n = 3) => { for (let i = 0; i < n; i++) { for (const [id, dx, dy] of ms) { pts[id][0] += dx; pts[id][1] += dy; } await send('touchMove', Object.keys(pts).map(Number)); await p.waitForTimeout(20); } await p.waitForTimeout(40); };
  const see = async (label) => { const v = await p.evaluate(() => { const s = getComputedStyle(document.getElementById('v')), r = n => Math.round(parseFloat(s.getPropertyValue('--' + n)));
      return `sample ${r('sx')},${r('sy')}  L ${r('Lx')},${r('Ly')}  R ${r('Rx')},${r('Ry')}  inline "${document.getElementById('g').getAttribute('style') || ''}"  pad ${document.getElementById('pad').value}`; });
    console.log(label.padEnd(40), v); };
  await see('start');
  await down(1, 600, 200); await move([[1, 10, 5]]); await see('R lands at 600,200 on grip, +30,+15');
  await down(2, 150, 300); await see('L lands on the pad at 150,300');
  await move([[2, 20, 0]]); await see('L moves +60x (session: written)');
  await move([[1, -10, 0]]); await see('R moves -30x');
  await move([[1, 5, 0], [2, 0, -10]]); await see('both in one call: R +15x, L -30y');
  await up(1); await see('R lifts (session ends)');
  await move([[2, 10, 0]]); await see('L moves +30x (pad again?)');
  await down(1, 700, 100); await see('R lands at 700,100');
  await move([[1, 0, 10]]); await see('R moves +30y');
  await move([[2, -10, 0]]); await see('L moves -30x');
  await up(2); await up(1); await see('both lift');
  await down(1, 650, 200); await move([[1, -40, 0]], 6); await see('R alone swipes 240 left (still R?)');
  await down(2, 100, 300); await move([[2, 0, 10]]); await see('L lands + moves +30y');
  await move([[1, -30, 0]], 3); await see('R swipes on left: now 330 left of landing');
  await up(1); await up(2);
  await b.close();
})();
