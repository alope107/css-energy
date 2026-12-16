// int.js — a register read back as an animated <integer>: does it cross var() with every digit, end to end?
//   NODE_PATH=… taskset -c 4,5 node int.js <layout> [n]        (ENGINE=firefox|webkit: Playwright's builds)
// Register value w in ticks (TPX ticks per px). Readback: @keyframes from {--x: 0} to {--x: T} on the whole timeline
// (cover), --x registered <integer>, so the interpolated value is rounded to w. A child splits it in calc:
//   --hi: round(down, var(--x) / 4096), --lo: mod(var(--x), 4096)  (both < 1e6, so they survive var() anywhere)
// and --d: calc(var(--x) - w) (literal w), 0 if var() kept every digit.
// layouts: px20 (1 px ticks, 2^20 px: the cross-browser one), t24 (1/16 px ticks, 2^20 px), t29 (1/16 px, top + inset, 2^25 px)
const B = require('/workspaces/css-energy/shared/js/browser.js').profile('physics');
const layout = process.argv[2] || 't24', n = +(process.argv[3] || 3000);
let seed = 99; const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
const C = { px20: { Hpx: 1 << 20, TPX: 1 }, t24: { Hpx: 1 << 20, TPX: 16 }, t29: { Hpx: (1 << 25) - 64, TPX: 16 } }[layout];
const T = C.Hpx * C.TPX;
const write = w => {
  const off = w / C.TPX;
  if (layout !== 't29') return `top:${C.Hpx - off}px`;
  const hi = Math.floor(off / 64) * 64, lo = off - hi;
  return `top:${C.Hpx - hi}px;view-timeline-inset:${lo}px ${-lo}px`;
};
const ws = [0, 1, 2, 4095, 4096, 4097, T - 4, T - 3, T - 2, T - 1, T >> 1];
while (ws.length < n) ws.push(Math.floor(rnd() * (T - 1)));
const css = `@property --x { syntax: "<integer>"; inherits: true; initial-value: -1; }
@property --hi { syntax: "<number>"; inherits: true; initial-value: -1; }
@property --lo { syntax: "<number>"; inherits: true; initial-value: -1; }
@property --d { syntax: "<number>"; inherits: true; initial-value: -1; }
body { margin: 0; }
.w { height: 1px; overflow: hidden; }
.sc { position: relative; height: ${C.Hpx}px; width: 4px; overflow: hidden; }
.s { position: absolute; left: 0; top: 0; width: 1px; height: 0; view-timeline: --t block; }
.s > b { display: block; animation: q linear both; animation-timeline: --t; }
.s u { display: block; --hi: round(down, var(--x) / 4096); --lo: mod(var(--x), 4096); }
@keyframes q { from { --x: 0; } to { --x: ${T}; } }`;
const html = `<!DOCTYPE html><html><head><style>${css}</style></head><body>${ws.map(w => `<div class=w><div class=sc><i class=s style="${write(w)}"><b><u style="--d:calc(var(--x) - ${w})"></u></b></i></div></div>`).join('')}</body></html>`;
(async () => {
  const b = process.env.ENGINE ? await require('playwright')[process.env.ENGINE].launch(process.env.ENGINE === 'webkit' ? { executablePath: '/ms-playwright/webkit-2359/pw_run.sh' } : { firefoxUserPrefs: { 'layout.css.scroll-driven-animations.enabled': true } }) : await B.launch();
  const p = await b.newPage(); await p.setContent(html);
  await p.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
  const got = await p.evaluate(() => [...document.querySelectorAll('.s u')].map(u => {
    const c = getComputedStyle(u); return ['--hi', '--lo', '--d'].map(n => parseFloat(c.getPropertyValue(n)));
  }));
  const VER = b.version(); await b.close();
  let bad = 0, badD = 0; const ex = [];
  ws.forEach((w, i) => { const [hi, lo, d] = got[i]; const ok = hi === Math.floor(w / 4096) && lo === w % 4096; if (!ok) { bad++; if (ex.length < 6) ex.push({ w, hi, lo, d }); } if (d !== 0) badD++; });
  console.log(JSON.stringify({ browser: process.env.ENGINE || 'chromium', version: VER, layout, T, n: ws.length, wrongFields: bad, dNonzero: badD, ex }));
})();
