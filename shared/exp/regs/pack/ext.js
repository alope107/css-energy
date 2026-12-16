// ext.js — unpack fields of one view-timeline register in the animation engine (no calc), check exactness.
//   NODE_PATH=… taskset -c 4,5 node ext.js <layout> <shift> [n]
// The register carries w ticks (1 tick = 1/16 px = the timeline's 1 µs): timeline time t = w.
// Field (P, S): floor((w mod P) / (P/S)) in [0, S): one animation on the register's timeline with
// animation-iteration-count T/P (T = all ticks) and steps(S, end); keyframes from {--f: 0} to {--f: S}.
// A linear field (S = 'lin'): (w mod P) as P · iteration progress (keyframes 0 → P), no steps.
// Read back after var() (a child's --g: calc(var(--f) + 0)) with Typed OM, compared with the exact value.
// layout: 'top24' (top only, T = 2^24: H = 2^20 px), 'pi29' (top + inset, T = 2^29: H = 2^25 px).
// shift: 0, or 1 = animation-range shifted by half a tick at both ends (boundaries fall between ticks).
const B = require('/workspaces/css-energy/shared/js/browser.js').profile('physics');
const layout = process.argv[2] || 'top24', shift = +(process.argv[3] || 0), n = +(process.argv[4] || 3000);
let seed = 777; const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
const L = {
  top24: { H: 1 << 20, fields: [[1 << 24, 1 << 12], [1 << 12, 1 << 12], [1 << 12, 'lin'], [1 << 16, 16], [1 << 24, 1 << 20]] },
  pi29:  { H: 1 << 25, fields: [[1 << 29, 1 << 15], [1 << 14, 1 << 14], [1 << 14, 'lin'], [1 << 29, 1 << 19], [1 << 10, 1 << 10]] },
}[layout];
// H = 2^25 exceeds LayoutUnit (max 33554431.98 px): use H - 64 px of scroller and keep w below its ticks
const Hpx = layout === 'pi29' ? (1 << 25) - 64 : L.H, T = Hpx * 16;
const write = w => {           // subject top (and inset) for timeline time w: offset = H - top - endInset = w/16
  const off = w / 16;          // px
  if (layout === 'top24') return `top:${Hpx - off}px`;
  const hi = Math.floor(off / 64) * 64, lo = off - hi;   // top a multiple of 64 px, inset the rest (1/16 px steps)
  return `top:${Hpx - hi}px;view-timeline-inset:${lo}px ${-lo}px`;  // end inset -lo: offset = H - top - endInset
};
const ws = [];
for (const [P] of L.fields) for (const k of [0, 1, 2, 3, 5, 77, 1000]) for (const d of [-1, 0, 1]) { const w = k * P + d; if (w >= 0 && w < T - 1) ws.push(w); }
ws.push(0, 1, T - 2, T - 3);  // the last tick (T - 1) is lost: within 1 µs of the end, progress is 1

while (ws.length < n) ws.push(Math.floor(rnd() * (T - 1)));
const nf = L.fields.length;
// iteration counts are with respect to the full scroller range: T ticks (the field period P divides 2^k, and T = H*16 may not: count = T/P, fractional)
const sh = shift ? ' calc(0% - 0.03125px)' : ' 0%', she = shift ? ' calc(100% - 0.03125px)' : ' 100%';
const props = L.fields.map((_, k) => `@property --f${k} { syntax: "<number>"; inherits: true; initial-value: -1; }
@property --g${k} { syntax: "<number>"; inherits: true; initial-value: -1; }`).join('\n');
const anims = L.fields.map(([P, S], k) => `f${k} linear both`).join(', ');
const css = `${props}
body { margin: 0; }
.w { height: 1px; overflow: hidden; }
.sc { position: relative; height: ${Hpx}px; width: 4px; overflow: hidden; }
.s { position: absolute; left: 0; top: 0; width: 1px; height: 0; view-timeline: --t block; }
.s > b { display: block; animation: ${anims}; animation-timeline: ${L.fields.map(() => '--t').join(', ')};
  animation-iteration-count: ${L.fields.map(([P]) => T / P).join(', ')};
  animation-timing-function: ${L.fields.map(([P, S]) => S === 'lin' ? 'linear' : `steps(${S}, end)`).join(', ')};
  animation-range: ${L.fields.map(() => `cover${sh} cover${she}`).join(', ')}; }
.s u { display: block; ${L.fields.map((_, k) => `--g${k}: calc(var(--f${k}) + 0);`).join(' ')} }
${L.fields.map(([P, S], k) => S === 'lin' && shift ? `@keyframes f${k} { from { --f${k}: -0.5; } to { --f${k}: ${P - 0.5}; } }` : `@keyframes f${k} { from { --f${k}: 0; } to { --f${k}: ${S === 'lin' ? P : S}; } }`).join('\n')}`;
const html = `<!DOCTYPE html><html><head><style>${css}</style></head><body>${ws.map(w => `<div class=w><div class=sc><i class=s style="${write(w)}"><b><u></u></b></i></div></div>`).join('')}</body></html>`;
const want = (w, [P, S]) => S === 'lin' ? w % P : Math.floor((w % P) / (P / S));
(async () => {
  // ENGINE=firefox|webkit: Playwright's own build (css-physics's node_modules); values read as serialized text there
  const b = process.env.ENGINE ? await require('playwright')[process.env.ENGINE].launch(process.env.ENGINE === 'webkit' ? { executablePath: '/ms-playwright/webkit-2359/pw_run.sh' } : { firefoxUserPrefs: { 'layout.css.scroll-driven-animations.enabled': true } }) : await B.launch();
  const p = await b.newPage();
  await p.setContent(html);
  await p.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
  const got = await p.evaluate(nf => [...document.querySelectorAll('.s')].map(s => {
    const rd = e => e.computedStyleMap ? (m => n => m.get(n).value)(e.computedStyleMap()) : (c => n => parseFloat(c.getPropertyValue(n)))(getComputedStyle(e));
    const a = rd(s.firstChild), c = rd(s.firstChild.firstChild);
    return Array.from({ length: nf }, (_, k) => [a('--f' + k), c('--g' + k)]);
  }), nf);
  const VER = b.version(); await b.close();
  const res = L.fields.map((F, k) => {
    let bad = 0, badRaw = 0, ex = [];
    ws.forEach((w, i) => { const e = want(w, F); if (got[i][k][1] !== e) { bad++; if (!ex.some(x => x.w === w) && ex.length < 8) ex.push({ w, want: e, raw: got[i][k][0], afterVar: got[i][k][1] }); }
      if (Math.abs(got[i][k][0] - e) > 1e-6) badRaw++; });
    return { field: `P=${F[0]} S=${F[1]}`, wrongAfterVar: bad, rawOff: badRaw, ex };
  });
  console.log(JSON.stringify({ browser: process.env.ENGINE || 'chromium', version: VER, layout, shift, n: ws.length, T }));for (const r of res) console.log(JSON.stringify(r));
})();
