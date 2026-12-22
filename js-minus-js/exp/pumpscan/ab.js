// ab.js ROUNDS: interleaved, a fresh browser per run: today's page (dist/js_in_css.xhtml, FizzBuzz: Run -> --rbready, the
// scan alone) against single pumped sweeps (mkscan.py, the same 8 rows, 64 columns; an isolated page, no compiler or CPU).
// Both are timed by polling a computed style every 4-10 ms, which forces style updates: rough, but the same for both.
const { path, JMJ, OUT, launch, fileUrl } = require('./common.js');
const today = async b => { const p = await b.newPage({ viewport: { width: 1300, height: 950 } });
  await p.goto(fileUrl(path.join(JMJ, 'dist', 'js_in_css.xhtml'))); await p.waitForTimeout(2500);
  return p.evaluate(() => new Promise(res => { const app = document.getElementById('app'), t0 = performance.now(); document.getElementById('run').click();
    const poll = () => { const t = performance.now() - t0; if (getComputedStyle(app).getPropertyValue('--rbready').trim() === '1') res(t); else if (t > 20000) res(NaN); else setTimeout(poll, 10); }; poll(); })); };
const pumped = async (b, f) => { const p = await b.newPage(); await p.goto(fileUrl(path.join(OUT, f)));
  return p.evaluate(() => new Promise(res => { const top = document.getElementById('top'), s = +top.dataset.start, e = +top.dataset.end; let tA = null; const t0 = performance.now();
    const poll = () => { const v = +getComputedStyle(top).getPropertyValue('--n'), now = performance.now();
      if (tA === null && v >= s) tA = now; if (tA !== null && v >= e) res(now - tA); else if (now - t0 > 30000) res(NaN); else setTimeout(poll, 4); }; poll(); })); };
(async () => {
  const R = +(process.argv[2] || 5), runs = { 'today: scan (Run -> rbready)': [], 'pumped D16 HOLD2': [], 'pumped D32 HOLD2': [] };
  for (let r = 0; r < R; r++) for (const [k, fn] of [['today: scan (Run -> rbready)', today], ['pumped D16 HOLD2', b => pumped(b, 'latch_once_d16_h2.html')], ['pumped D32 HOLD2', b => pumped(b, 'latch_once_d32_h2.html')]]) {
    const b = await launch(); runs[k].push(await fn(b)); await b.close(); }
  for (const [k, v] of Object.entries(runs)) { const s = [...v].sort((a, b) => a - b); console.log(k.padEnd(30), `median ${s[s.length >> 1].toFixed(0)} ms`, `(${s.map(x => x.toFixed(0)).join(', ')})`); }
})();
