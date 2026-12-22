// node experiments/touch/thumbs-android.js [url part]: thumbs.html on the Android emulator (../../../shared/android; from the
// checkout's root: SERVE_DIR=$PWD bash shared/android/start.sh http://127.0.0.1:8790/css-fps/experiments/touch/thumbs.html),
// kernel-level touches through Android's own input path into Chromium. The page's flags and readings are sampled
// every frame and held against what the fingers did:
//   apart: two thumbs landing, holding still (no events at all), moving and lifting each on its own;
//   rate:  both pushed and trembling: how many of the frames bring a new reading (Blink throttles some touches to 5 a second);
//   taps:  taps of 10-30 ms leave no flag on;
//   long:  a thumb still for 8 s (a long press) while the other works.
const {execFileSync} = require('child_process');
const path = require('path');
const V = require('../../../shared/js/verdict.js')();
const TOUCH = path.join(__dirname, '../../../shared/android/touch.py');
const sleep = ms => new Promise(r => setTimeout(r, ms));
const play = ev => execFileSync('python3', ['-I', TOUCH, 'play', ev.sort((a, b) => a[0] - b[0]).map(e => e.join(' ')).join('; ')], {encoding: 'utf8'}).trim();
(async () => {
  const part = process.argv[2] || 'thumbs.html';
  const ts = (await (await fetch('http://127.0.0.1:9222/json/list')).json()).filter(t => t.type === 'page' && t.url.includes(part));
  if (!ts.length) throw new Error(`no page with ${part}`);
  // (the tab on the screen: an earlier launch can have left others)
  let ws, ev, send;
  for (const t of ts) {
    ws = new WebSocket(t.webSocketDebuggerUrl); let id = 0; const pend = new Map();
    ws.onmessage = e => { const m = JSON.parse(e.data); if (pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); } };
    await new Promise(r => ws.onopen = r);
    send = (method, params = {}) => new Promise(res => { const i = ++id; pend.set(i, res); ws.send(JSON.stringify({id: i, method, params})); });
    ev = async x => { const m = await send('Runtime.evaluate', {expression: x, returnByValue: true, awaitPromise: true}); if (m.error || m.result.exceptionDetails) throw new Error(JSON.stringify(m).slice(0, 400)); return m.result.result.value; };
    if (await ev('document.visibilityState') === 'visible') break;
    ws.close(); ws = null;
  }
  if (!ws) throw new Error('no such page on the screen');
  if (process.env.RELOAD !== '0') { await send('Page.reload', {ignoreCache: true}); await sleep(8000); }
  // where the page is on the screen: one tap in an empty spot, read back
  await ev(`window.CAL=null;addEventListener('touchstart',e=>CAL=[e.touches[0].clientX,e.touches[0].clientY],{capture:true,once:true,passive:true});1`);
  play([[0, 'down', 0, 360, 500], [60, 'up', 0]]); await sleep(1500);
  const cal = await ev('CAL'), dpr = await ev('devicePixelRatio');
  if (!cal) throw new Error('the calibration tap never arrived');
  const ox = 360 / dpr - cal[0], oy = 500 / dpr - cal[1];
  const scr = (x, y) => [Math.round((x + ox) * dpr), Math.round((y + oy) * dpr)];
  const mid = await ev(`['wA','wB'].map(i=>{const r=document.getElementById(i).getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2,r.width]})`);
  console.log(`screen: dpr ${dpr}, the page at ${ox.toFixed(1)}, ${oy.toFixed(1)}; pads ${JSON.stringify(mid)}; ${await ev('navigator.userAgent')}`);
  await ev(`(()=>{const g=['A','B'].map(P=>[getComputedStyle(document.getElementById('w'+P)),document.getElementById('s'+P)]);window.S=[];window.C=0;
    const f=()=>{C++;S.push([performance.now(),...g.map(([c,s])=>s.matches('.d')?[+(+c.getPropertyValue('--dx')).toFixed(2),+(+c.getPropertyValue('--dy')).toFixed(2)]:null)]);requestAnimationFrame(f)};f();return 1})()`);
  const at = (P, x, y) => scr(mid[P][0] + x, mid[P][1] + y);
  const run = async (what, events) => { await ev('S.length=0;1'); const said = play(events); await sleep(1200); const s = await ev('S'); return {s, said, fps: s.length / (s[s.length - 1][0] - s[0][0]) * 1000}; };
  // the flags' changes in order: 'AB' each 1 or 0
  const changes = s => s.map(r => [r[0], (r[1] ? 1 : 0) + '' + (r[2] ? 1 : 0)]).filter((r, k, a) => !k || r[1] !== a[k - 1][1]);
  const near = (r, x, y) => r && Math.abs(r[0] - x) < 1.5 && Math.abs(r[1] - y) < 1.5;
  const only = (process.env.ONLY || 'apart,rate,taps,long').split(',');
  if (only.includes('apart')) {
    const E = [[0, 'down', 0, ...at(0, 0, -10)], [100, 'move', 0, ...at(0, 0, -30)], [200, 'move', 0, ...at(0, 0, -50)],
      [1000, 'down', 1, ...at(1, 10, 0)], [3000, 'up', 1], [3600, 'down', 1, ...at(1, -20, 20)], [4600, 'up', 0], [5200, 'down', 0, ...at(0, -40, 0)], [6200, 'up', 1], [6900, 'up', 0]];
    for (let t = 1100; t < 2700; t += 25) E.push([t, 'move', 1, ...at(1, 45 * Math.cos(t / 150), 45 * Math.sin(t / 150))]);
    E.push([2750, 'move', 1, ...at(1, 30, 40)]);
    for (let t = 4700; t < 5100; t += 25) E.push([t, 'move', 1, ...at(1, (t - 4900) / 5, 20)]);
    const r = await run('apart', E), c = changes(r.s), want = '00 10 11 10 11 01 11 10 00', got = c.map(x => x[1]).join(' ');
    // A still at (0, -50) from its push to its lift, whatever B does; B at (30, 40) from its last move to its lift
    const a = r.s.filter(x => x[1]), ka = a.findIndex(x => near(x[1], 0, -50)), a1 = a.slice(ka).filter((x, k, q) => x[0] < (c.find(y => y[1] === '01') || [1e18])[0]);
    const off = a1.filter(x => !near(x[1], 0, -50));
    V.ok('apart', got === want && ka >= 0 && !off.length, `${got}${got === want ? '' : ` (wanted ${want})`}; A still at 0,-50 for ${a1.length} frames${off.length ? `, off it in ${off.length}: ${JSON.stringify(off[0])}` : ''}; ${r.fps.toFixed(1)} fps; ${r.said}`);
    const t = [0, 1000, 3000, 3600, 4600, 5200, 6200, 6900], lag = c.slice(1).map((x, k) => x[0] - c[1][0] - t[k]);
    console.log(`  the changes against the fingers, ms: ${lag.map(v => v.toFixed(0)).join(' ')}`);
  }
  if (only.includes('rate')) {
    const E = [[0, 'down', 0, ...at(0, 0, 0)], [30, 'down', 1, ...at(1, 0, 0)]];
    for (let k = 1; k <= 10; k++) E.push([30 + 20 * k, 'move', 0, ...at(0, 0, -5 * k)], [30 + 20 * k, 'move', 1, ...at(1, 5 * k, 0)]);
    let n = 0; for (let t = 300; t < 4300; t += 20) { n++; E.push([t, 'move', 0, ...at(0, (n % 4) - 1.5, -50)], [t, 'move', 1, ...at(1, 50, (n % 4) * 1.5 - 2)]); }
    E.push([4400, 'up', 0], [4500, 'up', 1]);
    const r = await run('rate', E), q = r.s.filter(x => x[1] && x[2]), t0 = q[0][0] + 800, w = q.filter(x => x[0] > t0 && x[0] < t0 + 3000);
    const fresh = P => w.filter((x, k) => k && (x[P][0] !== w[k - 1][P][0] || x[P][1] !== w[k - 1][P][1])).length;
    const sec = (w[w.length - 1][0] - w[0][0]) / 1000;
    V.ok('rate', fresh(1) > .6 * w.length && fresh(2) > .6 * w.length, `new readings in ${fresh(1)} and ${fresh(2)} of ${w.length} frames (${(fresh(1) / sec).toFixed(1)} and ${(fresh(2) / sec).toFixed(1)} a second, ${(w.length / sec).toFixed(1)} fps); ${changes(r.s).map(x => x[1]).join(' ')}`);
  }
  if (only.includes('taps')) {
    const E = []; [10, 20, 30, 10, 15, 25].forEach((d, k) => { E.push([k * 300, 'down', k % 2, ...at(k % 2, 20, 20)], [k * 300 + d, 'up', k % 2]); });
    const r = await run('taps', E), c = changes(r.s);
    V.ok('taps', c[c.length - 1][1] === '00', `${c.map(x => x[1]).join(' ')}`);
  }
  if (only.includes('long')) {
    const E = [[0, 'down', 0, ...at(0, 30, -30)], [8200, 'up', 0]];
    for (let j = 0; j < 4; j++) { const t0 = 600 + j * 1900; E.push([t0, 'down', 1, ...at(1, 0, 10)]); for (let t = t0 + 40; t < t0 + 900; t += 40) E.push([t, 'move', 1, ...at(1, (t - t0) / 20, 10)]); E.push([t0 + 1200, 'up', 1]); }
    const r = await run('long', E), got = changes(r.s).map(x => x[1]).join(' '), want = '00 10 11 10 11 10 11 10 11 10 00';
    const a = r.s.filter(x => x[1]), off = a.filter(x => !near(x[1], 30, -30));
    V.ok('long', got === want && !off.length, `${got}${got === want ? '' : ` (wanted ${want})`}; A at 30,-30 in ${a.length - off.length} of ${a.length} frames`);
  }
  ws.close(); V.done();
})().catch(e => { console.error(e); process.exit(1); });
