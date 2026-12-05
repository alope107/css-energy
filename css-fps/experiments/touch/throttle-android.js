// node experiments/touch/throttle-android.js: on the Android emulator (../../../shared/android: start.sh with
// SERVE_DIR=css-fps and throttle.html), kernel-level touches through Android's input path into Chromium: a pad pushed
// and rested, with the inputs' touch-action none and auto, and a resting thumb still or wobbling. Per run: the touch
// moves the slider got while resting (per second over the last second, the longest gap).
const {execFileSync} = require('child_process');
const TOUCH = require('path').join(__dirname, '../../../shared/android/touch.py');
const sleep = ms => new Promise(r => setTimeout(r, ms));
const touch = (...a) => execFileSync('python3', ['-I', TOUCH, ...a.map(String)], {stdio: 'inherit'});
(async () => {
  const ts = (await (await fetch('http://127.0.0.1:9222/json/list')).json()).filter(t => t.type === 'page' && t.url.includes('throttle.html'));
  const ws = new WebSocket(ts[0].webSocketDebuggerUrl); let id = 0; const pend = new Map();
  ws.onmessage = e => { const m = JSON.parse(e.data); if (pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); } };
  await new Promise(r => ws.onopen = r);
  const send = (method, params = {}) => new Promise(res => { const i = ++id; pend.set(i, res); ws.send(JSON.stringify({id: i, method, params})); });
  const ev = async x => { const m = await send('Runtime.evaluate', {expression: x, returnByValue: true, awaitPromise: true}); return m.result && m.result.result && m.result.result.value; };
  const runs = [];
  for (const ta of (process.env.TA || 'none,auto').split(',')) {
    await send('Page.navigate', {url: `http://127.0.0.1:8790/experiments/touch/throttle.html?ta=${ta}${process.env.BLOCK ? '&block=1' : ''}`}); await sleep(6000);
    // calibration: a tap at a known screen point in an empty spot, read back as client coordinates
    await ev(`window.CAL=[];addEventListener('touchstart',e=>CAL.push([e.touches[0].clientX,e.touches[0].clientY]),{capture:true,once:true});1`);
    touch('tap', 360, 500); await sleep(2000);
    const cal = (await ev('CAL'))[0], dpr = await ev('devicePixelRatio');
    const ox = 360 / dpr - cal[0], oy = 500 / dpr - cal[1];
    const scr = (x, y) => [Math.round((x + ox) * dpr), Math.round((y + oy) * dpr)];
    const c = await ev(`(()=>{const r=document.getElementById('wA').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()`);
    for (const jit of (process.env.JIT || '0,0.3,1').split(',').map(Number)) {
      await sleep(1500);
      touch('rest', ...scr(c[0], c[1] + (+(process.env.PUSH ?? 60)) / 2), ...scr(c[0], c[1] - (+(process.env.PUSH ?? 60)) / 2), 300, +(process.env.HOLD || 2000), '--jitter-px', jit);
      await sleep(1500);
      const s = await ev('summary()'); const q = s.A.last;
      runs.push({ta, jitter: jit, ...q});
      console.log(`touch-action ${ta}, rest wobble ${jit} px: ${q ? `${q.moves} moves in ${(q.len / 1000).toFixed(1)} s, last 1 s of the rest: ${q.last1}, longest gap ${q.gap.toFixed(0)} ms, value changes ${q.ch}` : 'no touch seen'}`);
    }
  }
  ws.close();
})();
