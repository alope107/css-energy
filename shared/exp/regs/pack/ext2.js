// ext2.js — two independent wide values on ONE view timeline: one read from the timeline's start offset, one from its
// end offset (the end inset / the subject's size move the end without moving the start).
//   NODE_PATH=… taskset -c 4,5 node ext2.js [write] [n]       (ENGINE=firefox|webkit: Playwright's builds)
// Scroller H px, subject at top 0. Value a (ticks of 1/16 px) moves the start: end inset ei = H - a/16 px.
// Value b moves the end: start inset si = b/16 - L px (write=inset), or the subject's height h = L - b/16 px... (write=size,
// with si = 0): end = h - si. Each value is unpacked by a 20-bit and a low field (steps), each on a fixed-length range:
//   a: animation-range: cover -½tick, cover + L px - ½tick       (anchored at the timeline's start)
//   b: animation-range: cover 100% - L px - ½tick, cover 100% - ½tick   (anchored at its end)
// Fields: hi = floor(v / 2^k) via steps over the whole range; lo = v mod 2^k via iteration-count + steps.
const B = require('/workspaces/css-energy/shared/js/browser.js').profile('physics');
const write = process.argv[2] || 'inset', n = +(process.argv[3] || 3000);
let seed = 4242; const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
// Each value's range is a fixed L px (T = 16 L ticks). Range offsets are float Lengths: L + 1/32 px must be exact in a
// float, so L <= 2^18 px (22 bits per value; L=524288 to see 2^19 fail)
const H = 1 << 20, L = +(process.env.L || (1 << 18)), T = L * 16, LB = L, TB = T;
const K = 1 << 12;                              // lo field 12 bits, hi field the rest
const ws = [];
for (const a of [0, 1, K - 1, K, K + 1, T - 4, T / 2]) for (const b of [0, 1, K - 1, K, TB - 4]) ws.push([a, b]);
while (ws.length < n) ws.push([Math.floor(rnd() * (T - 4)), Math.floor(rnd() * (TB - 4))]);
const st = ([a, b]) => write === 'inset' ? `view-timeline-inset:${b / 16 - LB}px ${H - a / 16}px`
                                         : `height:${LB - b / 16}px;view-timeline-inset:0px ${H - a / 16}px`;
const SH = 0.03125;
const ra = `cover calc(0% - ${SH}px) cover calc(0% + ${L - SH}px)`, rb = `cover calc(100% - ${LB + SH}px) cover calc(100% - ${SH}px)`;
const fields = [['ah', ra, 1, T / K], ['al', ra, T / K, K], ['bh', rb, 1, TB / K], ['bl', rb, TB / K, K], ['a20', ra, 1, 1 << 20], ['b20', rb, 1, 1 << 20]];
const want = ([a, b], k) => [Math.floor(a / K), a % K, Math.floor(b / K), b % K, Math.floor(a / (T >> 20)) - 524288, Math.floor(b / (T >> 20)) - 524288][k];   // 20-bit fields signed: |v| < 1e6 survives var()   // 20-bit fields signed: |v| < 1e6 survives var()
// steps over the whole range: S steps (iteration count 1); low field: count T/K, steps(K)
const css = fields.map(([nm]) => `@property --${nm} { syntax: "<number>"; inherits: true; initial-value: -1; }
@property --g${nm} { syntax: "<number>"; inherits: true; initial-value: -1; }`).join('\n') + `
body { margin: 0; }
.w { height: 1px; overflow: hidden; }
.sc { position: relative; height: ${H}px; width: 4px; overflow: hidden; }
.s { position: absolute; left: 0; top: 0; width: 1px; height: 0; view-timeline: --t block; }
.s > b { display: block; animation: ${fields.map(([nm]) => `k${nm} linear both`).join(', ')};
  animation-timeline: ${fields.map(() => '--t').join(', ')};
  animation-iteration-count: ${fields.map(f => f[2]).join(', ')};
  animation-timing-function: ${fields.map(([nm, r, c, S]) => `steps(${S}, end)`).join(', ')};
  animation-range: ${fields.map(f => f[1]).join(', ')}; }
.s u { display: block; ${fields.map(([nm]) => `--g${nm}: calc(var(--${nm}) + 0);`).join(' ')} }
${fields.map(([nm, r, c, S]) => S === 1 << 20 ? `@keyframes k${nm} { from { --${nm}: -524288; } to { --${nm}: 524288; } }` : `@keyframes k${nm} { from { --${nm}: 0; } to { --${nm}: ${S}; } }`).join('\n')}`;
const html = `<!DOCTYPE html><html><head><style>${css}</style></head><body>${ws.map(w => `<div class=w><div class=sc><i class=s style="${st(w)}"><b><u></u></b></i></div></div>`).join('')}</body></html>`;
(async () => {
  const b = process.env.ENGINE ? await require('playwright')[process.env.ENGINE].launch(process.env.ENGINE === 'webkit' ? { executablePath: '/ms-playwright/webkit-2359/pw_run.sh' } : { firefoxUserPrefs: { 'layout.css.scroll-driven-animations.enabled': true } }) : await B.launch();
  const p = await b.newPage(); await p.setContent(html);
  await p.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
  const got = await p.evaluate(names => [...document.querySelectorAll('.s')].map(s => {
    const rd = e => e.computedStyleMap ? (m => n => m.get(n).value)(e.computedStyleMap()) : (c => n => parseFloat(c.getPropertyValue(n)))(getComputedStyle(e));
    const c = rd(s.firstChild.firstChild); return names.map(nm => c('--g' + nm));
  }), fields.map(f => f[0]));
  const VER = b.version(); await b.close();
  console.log(JSON.stringify({ browser: process.env.ENGINE || 'chromium', version: VER, write, n: ws.length }));
  fields.forEach(([nm], k) => {
    let bad = 0; const ex = [];
    ws.forEach((w, i) => { const e = want(w, k); if (got[i][k] !== e) { bad++; if (ex.length < 4) ex.push({ a: w[0], b: w[1], want: e, got: got[i][k] }); } });
    console.log(JSON.stringify({ field: nm, wrong: bad, ex }));
  });
})();
