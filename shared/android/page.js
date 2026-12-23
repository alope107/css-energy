// A page on the emulator's screen (start.sh), touched by kernel events (touch.py play) and read over CDP, or with BROWSER=firefox
// over Marionette (firefox.sh). For checks that a slow emulator can't decide: what the browser told the page (every touch event,
// logged) must be what the fingers did, in order, none cancelled; and in every frame each pointer of the page must be on, and where, as
// the page was told its own finger was, at that frame's time or since (the emulator's frames are drawn up to 0.4 s after theirs; a phone's
// within the frame). Firefox has a pointer for a finger that lands alone, and for no other.
//   const p = await require('…/shared/android/page.js').open(url, {tap: [x, y], pointers: [{is: id => …, at: [x, y] | '<js: [x, y]>'}, …],
//                                                                   read: '<js: () => () => [[dx, dy] | null for each pointer, …more]>'});
//   const r = await p.run([[ms, 'down', finger, X, Y], [ms, 'move', …], [ms, 'up', finger], …]);     X, Y: p.scr(x, y) of a place on the page
// tap: a place on the screen that may be tapped to find where the page is. at: the pointer's origin, page px; dx, dy are from
// it. read: called once, for the function that reads the page on every frame. r.s: [[time, ...what read() gave, the frame's own time], …], r.log: [[time, event, [[finger, target's id, x, y], …],
// cancelable, timeStamp], …].
const {execFileSync} = require('child_process');
const path = require('path');
const sleep = ms => new Promise(r => setTimeout(r, ms));
const play = ev => execFileSync('python3', ['-I', path.join(__dirname, 'touch.py'), 'play', ev.slice().sort((a, b) => a[0] - b[0]).map(e => e.join(' ')).join('; ')], {encoding: 'utf8'}).trim();

// landings and lifts in order, as the page was told and as the fingers did them. (A long press is told too, as a contextmenu event:
// it takes no touch away by itself, so the verdict says it and judges what comes after)
const order = r => r.log.filter(e => !['touchmove', 'contextmenu'].includes(e[1])).map(e => `${e[1].replace('touch', '')} ${e[2].map(c => c[0]).join('+')}`).join(', ');
// (of one report Android tells the lifts first, then the landings, each by finger)
const did = E => E.filter(e => e[1] !== 'move').sort((a, b) => a[0] - b[0] || (b[1] === 'up') - (a[1] === 'up') || a[2] - b[2]).map(e => `${e[1] === 'down' ? 'start' : 'end'} ${e[2]}`).join(', ');
const moves = r => r.log.filter(e => e[1] === 'touchmove');
// what the page was told, moves counted
const told = log => { const o = []; for (const [t, k, c, can] of log) { if (k === 'touchmove') { const l = o[o.length - 1]; if (l && l.k === k) { l.n++; l.can += can; } else o.push({k, n: 1, can: +can}); } else o.push({k, s: `${k.replace('touch', '')} ${c.map(x => x[0] + ':' + x[1]).join(',')} @${(t - log[0][0]).toFixed(0)}`}); } return o.map(e => e.s || `${e.n} moves (${e.can} cancelable)`).join(', '); };

// the tab on the screen: {ev: evaluates an expression, go: to a URL, close}
const FIREFOX = process.env.BROWSER === 'firefox';
async function firefox(port) {
  const m = await require('../js/marionette.js').connect(port);
  return {ev: x => m.page(x => window.eval(x), x), go: url => m.navigate(url), close: () => m.end()};
}
async function chromium(port) {
  const ts = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).filter(t => t.type === 'page');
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
  return {ev, go: url => send('Page.navigate', {url}), close: () => ws.close()};
}

async function open(url, {tap = [360, 400], pointers, read, style = '', port = FIREFOX ? +(process.env.FF_PORT || 2929) : 9222}) {
  const {ev, go, close} = await (FIREFOX ? firefox : chromium)(port);
  if (process.env.RELOAD !== '0') { await go(url); await sleep(6000); }
  // what the browser tells the page (passive listeners: they change nothing), and where the page is on the screen: one tap, read back
  await ev(`if(!window.LOG){window.LOG=[];for(const t of ['touchstart','touchmove','touchend','touchcancel','pointercancel','contextmenu'])addEventListener(t,e=>LOG.push([performance.now(),t,e.changedTouches?[...e.changedTouches].map(x=>[x.identifier,x.target.id,x.clientX,x.clientY]):[],e.cancelable,e.timeStamp]),{capture:true,passive:true})}LOG.length=0;1`);
  play([[0, 'down', 0, ...tap], [80, 'up', 0]]);
  let log; for (let k = 0; k < 40; k++) { await sleep(500); log = await ev('LOG'); if (log.some(e => /end|cancel/.test(e[1]))) break; }     // (a heavy page can take seconds to see it)
  await sleep(700);
  const cal = log.find(e => e[1] === 'touchstart'), dpr = await ev('devicePixelRatio');
  if (!cal) throw new Error('the calibration tap never arrived');
  const ox = tap[0] / dpr - cal[2][0][2], oy = tap[1] / dpr - cal[2][0][3], scr = (x, y) => [Math.round((x + ox) * dpr), Math.round((y + oy) * dpr)];
  for (const P of pointers) if (typeof P.at === 'string') P.at = await ev(P.at);
  await ev(`if(!window.S){const st=document.createElement('style');st.textContent=${JSON.stringify(style)};document.head.append(st);window.S=[];const read=(${read})();const f=ra=>{S.push([performance.now(),...read(),ra]);requestAnimationFrame(f)};requestAnimationFrame(f)}1`);
  console.log(`screen: dpr ${dpr}, the page at ${ox.toFixed(1)}, ${oy.toFixed(1)}; ${await ev('navigator.userAgent.match(/(Chrome|Firefox).[0-9.]+/)[0]')}`);

  // (read once the page has heard every lift and drawn 5 frames since, a minute at most: a heavy page is seconds behind the fingers)
  const run = async events => { await ev('S.length=LOG.length=0;1'); const said = play(events), lifts = events.filter(e => e[1] === 'up').length;
    for (let k = 0; k < 120; k++) { await sleep(500); if (await ev(`(()=>{const e=LOG.filter(e=>/^touch(end|cancel)/.test(e[1]));return e.reduce((n,x)=>n+x[2].length,0)>=${lifts}&&S.filter(s=>s[0]>e[e.length-1][0]).length>4})()`)) break; }
    const s = await ev('S'), log = await ev('LOG'); return {s, log, said, fps: s.length / (s[s.length - 1][0] - s[0][0]) * 1000}; };
  // the page's frames against what it was told: at a time, a pointer's finger, px from its origin, or null
  const near = (r, x, y) => r && Math.abs(r[0] - x) < 1.5 && Math.abs(r[1] - y) < 1.5;
  const follows = r => {
    // the landings a pointer goes by: all of them, or in Firefox those beside no other finger
    const led = new Set(), down = new Set();
    r.log.forEach(([, k, c], n) => c.forEach(([i]) => { if (k === 'touchstart') { if (!FIREFOX || !down.size) led.add(`${n}:${i}`); down.add(i); } else if (/end|cancel/.test(k)) down.delete(i); }));
    const state = ({is, at}, t) => { let id = null, o = null; for (const [n, [u, k, c]] of r.log.entries()) { if (u > t) break; for (const [i, el, x, y] of c) if (is(el) && (k === 'touchstart' ? led.has(`${n}:${i}`) : id === i)) { if (k === 'touchstart' || k === 'touchmove') { id = i; o = [x - at[0], y - at[1]]; } else { id = null; o = null; } } } return o; };
    const same = (q, w) => w ? near(q, ...w) : !q, bad = [], N = pointers.length; let on = 0, late = 0;
    r.s.forEach((q, n) => { if (n < 2) return; const ra = q[q.length - 1]; on += q.slice(1, 1 + N).some(Boolean); late = Math.max(late, q[0] - ra);
      const prev = r.s[n - 1], from = prev[prev.length - 1] - 35, times = [from, ...r.log.map(e => e[0]).filter(t => t > from && t <= q[0])];     // (a read in a frame gives the last one's; an event's time is rounded up to a 60th)
      pointers.forEach((P, k) => { if (!times.some(t => same(q[k + 1], state(P, t)))) bad.push([n, k, q[k + 1], state(P, from), state(P, q[0])]); }); });
    return {ok: !bad.length && on > 3, say: `${r.s.length} frames at ${r.fps.toFixed(1)} fps (up to ${late.toFixed(0)} ms late), ${on} with a finger down: ${bad.length ? `${bad.length} not as told, e.g. ${JSON.stringify(bad[0])}` : 'each as told'}`};
  };
  // {ok, say}: the browser told the page what the fingers did, and every frame shows it
  const verdict = (r, E) => { const f = follows(r), o = order(r), w = did(E), long = r.log.find(e => e[1] === 'contextmenu');
    return {ok: f.ok && o === w, say: `${o === w ? 'told what the fingers did, nothing cancelled' : `TOLD ${o}; the fingers: ${w}`}${long ? `, a long press at ${(long[0] - r.log[0][0]).toFixed(0)} ms` : ''}; ${f.say}`}; };
  return {ev, dpr, scr, run, follows, verdict, close};
}
module.exports = {FIREFOX, open, order, did, told, moves, sleep};
