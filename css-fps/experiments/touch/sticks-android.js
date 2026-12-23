// node experiments/touch/sticks-android.js [apart,rate,taps,long,limit]: the touch controls alone (sticks-page.py, out/sticks.html) in
// Chromium on the Android emulator (../../../shared/android; from the checkout's root: SERVE_DIR=$PWD bash
// shared/android/start.sh http://127.0.0.1:8790/css-fps/out/sticks.html): touches from the kernel, through Android's own input
// path. Two things are held together, so a slow emulator (1-6 fps) can't decide a check: what Chrome told the page (every
// touch event, logged) must be what the fingers did, in order, none cancelled; and in every frame each stick must be on, and
// where, as the page was told its own finger was, at that frame's time or since (a latch goes by the frame's own time, and the
// emulator's frames are drawn up to 0.4 s after theirs; a phone's within the frame):
//   apart: two thumbs landing, resting (no events at all), moving and lifting, each on its own;
//   rate:  both pushed and trembling: the moves come one by one and cancelable (a page that lets a finger pan gets 5 a second,
//          uncancelable), and the sticks follow them;
//   taps:  taps of 10-30 ms, fire's and the view's too, with a thumb down: each counted once, none leaves a stick on (two presses of one
//          button before any frame is drawn count as one: the button's other half isn't up yet);
//   long:  a thumb still for 8 s (a long press) while the other works;
//   limit: Chrome's own, on Android only (its components/input/touch_timeout_handler.cc): a finger that lands while no other is
//          down must be seen by the page within 1 s. Here the page blocks itself for a while and a thumb lands meanwhile: seen
//          sooner it's kept; seen later it's cancelled, and no finger's moves are told until all have lifted (then all is well).
const {execFileSync} = require('child_process');
const path = require('path');
const V = require('../../../shared/js/verdict.js')();
const TOUCH = path.join(__dirname, '../../../shared/android/touch.py'), PAGE = process.env.PAGE || 'http://127.0.0.1:8790/css-fps/out/sticks.html';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const play = ev => execFileSync('python3', ['-I', TOUCH, 'play', ev.sort((a, b) => a[0] - b[0]).map(e => e.join(' ')).join('; ')], {encoding: 'utf8'}).trim();
(async () => {
  const ts = (await (await fetch('http://127.0.0.1:9222/json/list')).json()).filter(t => t.type === 'page');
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
  if (!ws) throw new Error('no page on the screen');
  if (process.env.RELOAD !== '0') { await send('Page.navigate', {url: PAGE}); await sleep(6000); }
  // what Chrome tells the page (passive listeners: they change nothing), and where the page is on the screen: one tap, read back
  await ev(`if(!window.LOG){window.LOG=[];for(const t of ['touchstart','touchmove','touchend','touchcancel','pointercancel','contextmenu'])addEventListener(t,e=>LOG.push([performance.now(),t,e.changedTouches?[...e.changedTouches].map(x=>[x.identifier,x.target.id,x.clientX,x.clientY]):[],e.cancelable,e.timeStamp]),{capture:true,passive:true})}LOG.length=0;1`);
  play([[0, 'down', 0, 360, 400], [80, 'up', 0]]); await sleep(1200);
  const cal = (await ev('LOG')).find(e => e[1] === 'touchstart'), dpr = await ev('devicePixelRatio');
  if (!cal) throw new Error('the calibration tap never arrived');
  const ox = 360 / dpr - cal[2][0][2], oy = 400 / dpr - cal[2][0][3], scr = (x, y) => [Math.round((x + ox) * dpr), Math.round((y + oy) * dpr)];
  const mid = await ev(`['.skA .skb','.skB .skb','.tbF','.vs'].map(q=>{const r=document.querySelector(q).getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})`);
  console.log(`screen: dpr ${dpr}, the page at ${ox.toFixed(1)}, ${oy.toFixed(1)}; sticks at ${JSON.stringify(mid)}; ${await ev('navigator.userAgent.match(/Chrome.[0-9.]+/)[0]')}`);
  // (plain discs: the emulator draws in software, and the looks aren't what's tested)
  await ev(`if(!window.S){const st=document.createElement('style');st.textContent='.ski,.tb{background:#fff5!important;box-shadow:none!important;border:0!important}';document.head.append(st);window.S=[];const g=['A','B'].map(P=>[getComputedStyle(document.querySelector('.sk'+P)),'--th'+P]),c=getComputedStyle(document.querySelector('.cnt'));
    const f=ra=>{S.push([performance.now(),...g.map(([s,t])=>Math.abs(+s.getPropertyValue(t))>.1?[+(+s.getPropertyValue('--skp')).toFixed(2),+(+s.getPropertyValue('--skq')).toFixed(2)]:null),Math.round(+c.getPropertyValue('--thP')),ra]);requestAnimationFrame(f)};requestAnimationFrame(f)}1`);
  const at = (P, x, y) => scr(mid[P][0] + x, mid[P][1] + y);
  const run = async events => { await ev('S.length=LOG.length=0;1'); const said = play(events); await sleep(1000); const s = await ev('S'), log = await ev('LOG'); return {s, log, said, fps: s.length / (s[s.length - 1][0] - s[0][0]) * 1000}; };
  const near = (r, x, y) => r && Math.abs(r[0] - x) < 1.5 && Math.abs(r[1] - y) < 1.5;
  // the page's frames against what it was told: at a time, a stick's finger, px from its middle, or null
  const follows = r => {
    const state = (P, t) => { let id = null, o = null; for (const [u, k, c] of r.log) { if (u > t) break; for (const [i, el, x, y] of c) if (el[1] === 'AB'[P] && (k === 'touchstart' || id === i)) { if (k === 'touchstart' || k === 'touchmove') { id = i; o = [x - mid[P][0], y - mid[P][1]]; } else { id = null; o = null; } } } return o; };
    const same = (q, w) => w ? near(q, ...w) : !q, bad = []; let on = 0, old = 0;
    r.s.forEach((q, n) => { if (n < 2) return; on += !!(q[1] || q[2]); old = Math.max(old, q[0] - q[4]);
      const from = r.s[n - 1][4] - 35, times = [from, ...r.log.map(e => e[0]).filter(t => t > from && t <= q[0])];     // (a read in a frame gives the last one's; an event's time is rounded up to a 60th)
      for (const P of [0, 1]) if (!times.some(t => same(q[P + 1], state(P, t)))) bad.push([n, 'AB'[P], q[P + 1], state(P, from), state(P, q[0])]); });
    return {ok: !bad.length && on > 3, say: `${r.s.length} frames at ${r.fps.toFixed(1)} fps (up to ${old.toFixed(0)} ms late), ${on} with a thumb down: ${bad.length ? `${bad.length} not as told, e.g. ${JSON.stringify(bad[0])}` : 'each as told'}`};
  };
  // landings and lifts in order, as the page was told and as the fingers did them
  const order = r => r.log.filter(e => e[1] !== 'touchmove').map(e => `${e[1].replace('touch', '')} ${e[2].map(c => c[0]).join('+')}`).join(', ');
  const did = E => E.filter(e => e[1] !== 'move').map(e => `${e[1] === 'down' ? 'start' : 'end'} ${e[2]}`).join(', ');
  const moves = r => r.log.filter(e => e[1] === 'touchmove'), uncancelable = r => moves(r).filter(e => !e[3]).length;
  const check = (name, r, E, more = true, say = '') => { const f = follows(r), o = order(r), w = did(E);
    V.ok(name, f.ok && o === w && more, `${o === w ? 'told what the fingers did, nothing cancelled' : `TOLD ${o}; the fingers: ${w}`}; ${f.say}${say}; ${r.said}`); if (!f.ok || o !== w || !more) console.log('  told: ' + told(r.log)); };
  // what the page was told, moves counted
  const told = log => { const o = []; for (const [t, k, c, can] of log) { if (k === 'touchmove') { const l = o[o.length - 1]; if (l && l.k === k) { l.n++; l.can += can; } else o.push({k, n: 1, can: +can}); } else o.push({k, s: `${k.replace('touch', '')} ${c.map(x => x[0] + ':' + x[1]).join(',')} @${(t - log[0][0]).toFixed(0)}`}); } return o.map(e => e.s || `${e.n} moves (${e.can} cancelable)`).join(', '); };
  const only = (process.argv[2] || 'apart,rate,taps,long,limit').split(',');
  if (only.includes('apart')) {
    const E = [[0, 'down', 0, ...at(0, 0, -10)], [100, 'move', 0, ...at(0, 0, -30)], [200, 'move', 0, ...at(0, 0, -50)],
      [1000, 'down', 1, ...at(1, 10, 0)], [3000, 'up', 1], [3600, 'down', 1, ...at(1, -20, 20)], [4600, 'up', 0], [5200, 'down', 0, ...at(0, -40, 0)], [6200, 'up', 1], [6900, 'up', 0]];
    for (let t = 1100; t < 2700; t += 50) E.push([t, 'move', 1, ...at(1, 45 * Math.cos(t / 150), 45 * Math.sin(t / 150))]);
    E.push([2750, 'move', 1, ...at(1, 30, 40)]);
    for (let t = 4700; t < 5100; t += 50) E.push([t, 'move', 1, ...at(1, (t - 4900) / 5, 20)]);
    check('apart', await run(E), E);
  }
  if (only.includes('rate')) {
    const E = [[0, 'down', 0, ...at(0, 0, 0)], [30, 'down', 1, ...at(1, 0, 0)]];
    for (let k = 1; k <= 10; k++) E.push([30 + 20 * k, 'move', 0, ...at(0, 0, -5 * k)], [30 + 20 * k, 'move', 1, ...at(1, 5 * k, 0)]);
    let n = 0; for (let t = 300; t < 4300; t += 40) { n++; E.push([t, 'move', 0, ...at(0, (n % 4) * 2 - 3, -50)], [t, 'move', 1, ...at(1, 50, (n % 4) * 2 - 3)]); }
    E.push([4400, 'up', 0], [4500, 'up', 1]);
    const r = await run(E), m = moves(r), sec = (m[m.length - 1][0] - m[0][0]) / 1000;
    check('rate', r, E, !uncancelable(r), `; ${m.length} moves told in ${sec.toFixed(1)} s, ${uncancelable(r)} of them uncancelable`);
  }
  if (only.includes('taps')) {
    const E = [[0, 'down', 0, ...at(0, 0, -40)], [7000, 'up', 0]], T = [];
    [10, 20, 30, 10, 15, 25].forEach((d, k) => { const [P, bit] = [[2, 1], [3, 4]][k % 2]; T.push(bit); E.push([700 + k * 900, 'down', 1, ...at(P, 0, P === 3 ? -60 : 0)], [700 + k * 900 + d, 'up', 1]); });
    E.push([6300, 'down', 1, ...at(1, 20, 20)], [6312, 'up', 1]);
    const r = await run(E), bits = v => (v & 1) + (v >> 2 & 1), flips = r.s.map(x => x[3]).reduce((n, v, k, a) => k ? n + bits(v ^ a[k - 1]) : 0, 0);
    const last = {}; let want = 0; for (const [, k, c] of r.log) if (k === 'touchstart') for (const [, el] of c) if (/[FV]$/.test(el)) { want += last[el[1]] !== el; last[el[1]] = el; }
    check('taps', r, E, flips === want, `; ${flips} presses counted of ${T.length}, ${T.length - want} on a button not drawn since its last`);
  }
  if (only.includes('long')) {
    const E = [[0, 'down', 0, ...at(0, 30, -30)], [8200, 'up', 0]];
    for (let j = 0; j < 3; j++) { const t0 = 700 + j * 2500; E.push([t0, 'down', 1, ...at(1, 0, 10)]); for (let t = t0 + 60; t < t0 + 900; t += 60) E.push([t, 'move', 1, ...at(1, (t - t0) / 20, 10)]); E.push([t0 + 1300, 'up', 1]); }
    check('long', await run(E), E);
  }
  if (only.includes('limit')) {
    // a tap; from 60 ms after its lift (Chrome has its answer then: until it has, the limit is still off) the page is busy for n ms
    await ev(`if(!window.BUSY){window.BUSY=[0];addEventListener('touchend',()=>{const n=BUSY[0];BUSY[0]=0;if(n)setTimeout(()=>{const t=performance.now();while(performance.now()-t<n);},60)},{passive:true})}1`);
    const thumb = (n, push) => [[0, 'down', 0, ...at(3, 0, -60)], [40, 'up', 0], [450, 'down', 0, ...at(0, 0, -10)], [n + 900, 'move', 0, ...at(0, 0, -45)],
      [n + 1500, 'down', 1, ...at(1, 0, 0)], [n + 1700, 'move', 1, ...at(1, 15, 0)], [n + 1900, 'move', 1, ...at(1, 30, 0)], [n + 2600, 'up', 1], [n + 2800, 'up', 0]];
    // (how long the landing waited: from Android's time for it to the page's; Chrome's second starts a little later. Again while it missed the busy time)
    const landing = async (n, fits) => { for (let k = 0; k < 5; k++) { await ev(`BUSY[0]=${n};1`); const E = thumb(n), r = await run(E), l = r.log.find(e => e[1] === 'touchstart' && /A$/.test(e[2][0][1])), w = l ? l[0] - l[4] : 0;
      if (fits(w)) return {E, r, w: w.toFixed(0)}; } throw new Error(`no landing in the ${n} ms the page was busy`); };
    const a = await landing(900, w => w > 300 && w < 1000), b = await landing(2500, w => w > 1500), c = {E: thumb(0)}; c.r = await run(c.E);
    const cancelled = b.r.log.some(e => e[1] === 'touchcancel'), other = b.r.log.filter(e => e[1] === 'touchmove' && e[2].some(x => /B$/.test(x[1]))).length, good = q => order(q.r) === did(q.E) && follows(q.r).ok;
    V.ok('limit', good(a) && cancelled && !other && good(c), `a landing seen after ${a.w} ms: ${good(a) ? 'kept' : 'NOT AS TOLD: ' + told(a.r.log)}; after ${b.w} ms: ${cancelled ? 'cancelled' : 'KEPT'}, ${other} of the other thumb's moves told; all lifted, the next ones: ${good(c) ? 'as the fingers did' : told(c.r.log)}`);
  }
  ws.close(); V.done();
})().catch(e => { console.error(e); process.exit(1); });
