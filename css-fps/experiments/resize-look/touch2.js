// touch2.js (harness only): a grip session (#gL) plus fingers that land off the grip (#rp button, #rr range).
const B = require('../../../shared/js/browser.js').profile('physics');
(async () => {
  const b = await B.launch({ignoreDefaultArgs: ['--hide-scrollbars']});
  const ctx = await b.newContext({viewport: {width: 800, height: 400}, hasTouch: true, isMobile: true, deviceScaleFactor: 2});
  const p = await ctx.newPage();
  await p.goto('file://' + __dirname + '/touch2.html');
  const cdp = await ctx.newCDPSession(p);
  await p.evaluate(() => {
    window.log = []; const t0 = performance.now();
    new MutationObserver(rs => { for (const r of rs) log.push('W ' + r.target.getAttribute('style')); }).observe(document.getElementById('gL'), {attributes: true, attributeFilter: ['style']});
    for (const t of ['pointerdown','pointermove','pointerup','pointercancel','click'])
      document.addEventListener(t, e => log.push(t + ' ' + e.pointerId + ' ' + (e.target.id || e.target.nodeName)), {passive: true});
    document.getElementById('rr').addEventListener('input', e => log.push('range ' + e.target.value));
  });
  const pts = {};
  const send = (type, list) => cdp.send('Input.dispatchTouchEvent', {type, touchPoints: list.map(id => ({x: pts[id][0], y: pts[id][1], id, radiusX: 5, radiusY: 5, force: 1}))});
  const down = async (id, x, y) => { pts[id] = [x, y]; await send('touchStart', [id]); await p.waitForTimeout(40); };
  const up = async (id) => { await send('touchEnd', [id]); delete pts[id]; await p.waitForTimeout(40); };
  const move = async (id, dx, dy, n = 3) => { for (let i = 0; i < n; i++) { pts[id][0] += dx; pts[id][1] += dy; await send('touchMove', Object.keys(pts).map(Number)); await p.waitForTimeout(20); } await p.waitForTimeout(30); };
  const dump = async (label) => { const l = await p.evaluate(() => log.splice(0)); const act = await p.evaluate(() => document.getElementById('rp').matches(':active'));
    console.log(label.padEnd(44), '| active(rp)=' + act, '|', [...new Set(l)].join(' ; ')); };
  const reset = async () => { if (Object.keys(pts).length) await send('touchEnd', Object.keys(pts).map(Number)); for (const id of Object.keys(pts)) delete pts[id]; await p.waitForTimeout(80); await p.evaluate(() => log.splice(0)); };

  console.log('== S1: L on the grip first, then R on the button');
  await down(1, 200, 250); await dump('L down on grip');
  await move(1, 10, 0); await dump('L moves +10x x3');
  await down(2, 600, 300); await dump('R down on button');
  await move(2, 0, -10); await dump('R moves -10y x3');
  await move(1, 0, 10); await dump('L moves +10y x3');
  await up(2); await dump('R up');
  await move(1, 10, 0); await dump('L moves +10x x3');
  await down(2, 650, 300); await dump('R down on button again');
  await move(2, -10, 0); await dump('R moves -10x x3');
  await up(1); await dump('L up (first finger)');
  await move(2, -10, 0); await dump('R moves -10x x3');
  await up(2); await dump('R up (last)');
  await down(3, 600, 300); await dump('new finger on button, no session');
  await move(3, 0, -10); await dump('it moves');
  await up(3); await dump('it lifts');
  await reset();
  console.log('== S2: R on the button first, then L on the grip');
  await down(2, 600, 300); await dump('R down on button');
  await move(2, 0, -10); await dump('R moves');
  await down(1, 200, 250); await dump('L down on grip');
  await move(2, 0, -10); await dump('R moves');
  await move(1, 10, 0); await dump('L moves');
  await up(1); await dump('L up');
  await move(2, 0, -10); await dump('R moves');
  await up(2); await dump('R up');
  await reset();
  console.log('== S3: L on the grip, R on the range');
  await down(1, 200, 250); await move(1, 10, 0, 1); await dump('L down + move');
  await down(2, 600, 100); await dump('R down on range');
  await move(2, 20, 0); await dump('R moves +20x x3');
  await up(2); await up(1); await dump('both up');
  await b.close();
})();
