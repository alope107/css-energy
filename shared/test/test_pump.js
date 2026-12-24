// test_pump.js : pump.js on a small page, pass/fail (the headless shell; ~5 s). Run it after a Chrome upgrade or a change
// to pump.js: every check that runs on frames issued by the harness rests on this.
const P = require('../js/pump.js'), V = require('../js/verdict.js')();
const fs = require('fs'), os = require('os'), path = require('path');
const PAGE = `<!doctype html><style>
*{touch-action:none}
@property --t{syntax:'<number>';inherits:false;initial-value:0}
@keyframes t{to{--t:1000}} @keyframes x{to{transform:translateX(500px)}}
#c{animation:t 1000s linear;} #m{position:absolute;top:0;width:10px;height:10px;background:red;animation:x 5s linear}
#h{position:absolute;left:100px;top:100px;width:50px;height:50px;background:blue} #h:hover{background:lime} #h:active{background:rgb(1,2,3)}
#s{position:absolute;left:300px;top:100px;width:50px;height:50px;overflow:scroll} #s>i{display:block;height:5000px}
</style><div id=c></div><div id=m></div><div id=h></div><div id=s><i></i></div><input id=i autofocus>`;
(async () => {
  if (!P.available()) { V.ok('shell', process.platform !== 'linux', 'no chrome-headless-shell beside this Chrome: the checks run in real time'); return V.done(); }
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'pump-')), f = path.join(dir, 'p.html'); fs.writeFileSync(f, PAGE);
  const url = 'file://' + f, b = await P.launch(), view = { viewport: { width: 640, height: 480 } };
  const T = p => p.evaluate(() => [+getComputedStyle(document.getElementById('c')).getPropertyValue('--t'), document.getElementById('m').getBoundingClientRect().x]);
  try {
    const p = await b.newPage(view); await p.goto(url);
    // a wait is that much page time, whatever it took
    await p.pump.frames(1); const n0 = p.pump.n, a = await T(p), w0 = Date.now(); await p.waitForTimeout(3000); const z = await T(p), wall = Date.now() - w0;
    V.ok('wait', p.pump.n - n0 === 180 && Math.abs(z[0] - a[0] - 3) < 1e-3 && Math.abs(z[1] - a[1] - 300) < 0.1, `3 s: ${p.pump.n - n0} frames, the page's animations moved ${(z[0] - a[0]).toFixed(4)} s and ${(z[1] - a[1]).toFixed(2)} px (want 3, 300), in ${wall} ms`);
    // reading, keys and buttons take none
    const n1 = p.pump.n; for (let k = 0; k < 20; k++) await T(p); await p.keyboard.down('a'); await p.keyboard.up('a'); await p.mouse.down(); await p.mouse.up();
    V.ok('no frame', p.pump.n === n1, `20 reads, a key and a click: ${p.pump.n - n1} frames`);
    // a page function that needs frames gets as many as it needs
    const n2 = p.pump.n, r = await p.evaluate(k => new Promise(res => { let n = 0; const t0 = performance.now(); (function g(t) { if (n++ < k) requestAnimationFrame(g); else res([n, performance.now() - t0]); })(); }), 30);
    V.ok('evaluate', r[0] === 31 && p.pump.n - n2 === 30 && Math.abs(r[1] - 500) < 1, `30 animation frames in ${p.pump.n - n2} frames, ${r[1].toFixed(1)} ms on the page's clock`);
    const v = await p.evaluate(x => ({ ...x, n: NaN, i: -Infinity, z: -0, u: undefined, s: 'é' }), { a: [1, null, 'b'] });
    V.ok('values', Number.isNaN(v.n) && v.i === -Infinity && Object.is(v.z, -0) && 'u' in v && v.u === undefined && v.s === 'é' && v.a[1] === null && (await p.evaluate(() => {})) === undefined, `NaN, -Infinity, -0, undefined and null come back as they are`);
    const err = await p.evaluate(() => { throw new Error('boom'); }).catch(e => e.message); V.ok('error', /boom/.test(err), err.split('\n')[0]);
    // flows side by side share the clock: 1 s beside ten times 100 ms is 1 s
    const n3 = p.pump.n, order = []; await Promise.all([p.waitForTimeout(1000).then(() => order.push('A')), (async () => { for (let k = 0; k < 9; k++) { await p.waitForTimeout(100); await T(p); } order.push('B'); })()]);
    V.ok('side by side', p.pump.n - n3 === 60 && order.join('') === 'BA', `1 s beside 9 × 100 ms: ${p.pump.n - n3} frames, ${order.join(' then ')}`);
    // input
    const bg = () => p.evaluate(() => getComputedStyle(document.getElementById('h')).backgroundColor), c0 = await bg(); await p.mouse.move(120, 120); const c1 = await bg(); await p.mouse.down(); const c2 = await bg(); await p.mouse.up(); await p.mouse.move(10, 300); const c3 = await bg();
    V.ok('pointer', [c0, c1, c2, c3].join(' ') === 'rgb(0, 0, 255) rgb(0, 255, 0) rgb(1, 2, 3) rgb(0, 0, 255)', `${c0}; over it ${c1}; pressed ${c2}; off it ${c3}`);
    await p.click('#i'); await p.keyboard.press('Control+a'); await p.keyboard.type('hey'); await p.mouse.move(320, 120); await p.mouse.wheel(0, 100); await p.waitForTimeout(500);
    const [val, top] = await p.evaluate(() => [document.getElementById('i').value, document.getElementById('s').scrollTop]); V.ok('keys, wheel', val === 'hey' && top === 100, `typed "${val}", scrolled ${top}`);
    const shot = await p.screenshot(); V.ok('screenshot', shot.length > 80 && shot.readUInt32BE(16) === 640, `a PNG of ${shot.readUInt32BE(16)} × ${shot.readUInt32BE(20)}`);
    await p.close();
    // a finger: a landing and a lift are at the page when the call ends, a move a frame later (the first move never comes, as in
    // any Chrome), a second finger's too, and after the page changed its size; a tap clicks. (touch-action: none, as the
    // games' controls have)
    const t = await b.newPage({ viewport: { width: 400, height: 640 }, hasTouch: true, isMobile: true }); await t.goto(url);
    await t.evaluate(() => { window.EV = []; for (const n of ['touchstart', 'touchmove', 'touchend', 'click']) addEventListener(n, e => EV.push(n + (e.touches ? e.touches.length : '')), { passive: true }); });
    const F = require('../js/touch.js').fingers(await t.context().newCDPSession(t)), got = [], did = async () => got.push((await t.evaluate(() => EV.splice(0))).join());
    await F.down(0, [120, 120]); await did(); await F.to(0, [150, 130]); await F.to(0, [180, 130]); await t.pump.frames(1); await did(); await F.down(1, [200, 300]); await did(); await F.lift(0); await did(); await F.lift(1); await did();
    await t.setViewportSize({ width: 640, height: 400 }); await t.waitForTimeout(100); await t.locator('#h').tap(); await t.waitForTimeout(100); await did(); await t.close();
    V.ok('touch', got.join(' ') === 'touchstart1 touchmove1 touchstart2 touchend1 touchend0 touchstart1,touchend0,click', `down, two moves, a second down, up, up; the page resized, a tap: ${got.join(' ')}`);
    // the same every time: 6 pages at once, one with the harness slowed down between its steps
    const runs = await Promise.all([...Array(6).keys()].map(async k => { const q = await b.newPage(view); await q.goto(url); const log = [];
      for (const [x, y] of [[120, 120], [300, 300], [110, 140]]) { await q.mouse.move(x, y); if (k === 3) await new Promise(r => setTimeout(r, 60)); await q.waitForTimeout(130); log.push(await T(q), await q.evaluate(() => getComputedStyle(document.getElementById('h')).backgroundColor)); }
      log.push(await q.evaluate(() => [document.timeline.currentTime, performance.now()])); await q.close(); return JSON.stringify([log, q.pump.n]); }));
    V.ok('repeats', new Set(runs).size === 1, `${runs.length} pages at once, one with a slow harness: ${new Set(runs).size} result${new Set(runs).size > 1 ? 's: ' + [...new Set(runs)].slice(0, 2).join(' | ') : ', the page\'s clock at ' + JSON.parse(runs[0])[0].at(-1).join(', ')}`);
    // the animations' clock starts off the frames' grid, so a page's times have the digits they have on a screen
    const off = await Promise.all([{}, { phase: 36 }, { phase: 0 }].map(async o => { const q = await b.newPage({ ...view, ...o }); await q.goto(url); await q.pump.frames(5);
      const [t, now] = await q.evaluate(() => [+getComputedStyle(document.getElementById('c')).getPropertyValue('--t'), document.timeline.currentTime - 1e6]); await q.close(); return Math.round((t * 1000 - now) * 1000); }));
    V.ok('phase', off.join() === '16,36,0', `the animations start ${off.join(', ')} us before a frame (the default, {phase: 36}, {phase: 0})`);
    // a slow machine and an uneven one: the same page time in fewer frames
    const slow = await Promise.all([20, 'uneven'].map(async fps => { const q = await b.newPage({ ...view, fps }); await q.goto(url); await q.pump.frames(1); const n = q.pump.n, a = await T(q); await q.waitForTimeout(3000); const z = await T(q); await q.close(); return [q.pump.n - n, z[0] - a[0]]; }));
    V.ok('slow', slow[0][0] === 60 && Math.abs(slow[0][1] - 3) < 1e-3 && slow[1][0] > 95 && slow[1][0] < 115 && slow[1][1] >= 2.999 && slow[1][1] < 3.11, `3 s at 20 fps: ${slow[0][0]} frames, ${slow[0][1].toFixed(3)} s; uneven: ${slow[1][0]} frames, ${slow[1][1].toFixed(3)} s`);
    const q = await b.newPage({ ...view, paced: true }); await q.goto(url); await q.pump.frames(1); await new Promise(r => setTimeout(r, 300));     // (a harness that thinks for 300 ms, a loaded machine: no catching up)
    const t0 = Date.now(); await q.waitForTimeout(500); const took = Date.now() - t0; await q.close();
    V.ok('paced', took > 470, `500 ms of page time in ${took} ms after a pause of 300: never faster than the real clock`);
  } finally { await b.close(); fs.rmSync(dir, { recursive: true, force: true }); }
})().then(V.done, V.crash);
