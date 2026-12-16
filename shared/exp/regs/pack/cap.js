// cap.js — end-to-end capacity of one view-timeline register (correctness only, no timing).
//   NODE_PATH=/workspaces/css-energy/css-physics/node_modules taskset -c 4,5 node cap.js [mode] [n]
// Each cell: a scroller of height H (overflow hidden), a subject <i> (height 0) whose own view timeline drives an
// animation on its child <b>: @keyframes q { from {--x: H} to {--x: 0} }, so --x reads back the subject's offset v.
// The child <u> reads var(--x) into --y: calc(var(--x) + 0) (the value a reader sees after crossing var()).
// Values are read with Typed OM (computedStyleMap: doubles, no serialization).
const B = require('/workspaces/css-energy/shared/js/browser.js').profile('physics');
const mode = process.argv[2] || 'pos', n = +(process.argv[3] || 2000);
let seed = 12345; const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;

// each mode: H, and for a wanted v the cell's inline style (write path) ; v in px
const modes = {
  // literal top, fine fractions: where is v quantized?  (v < 2^18 px so the float Length is exact at 1/64 px)
  pos:      { H: 1 << 20, gen: () => Math.floor(rnd() * (1 << 18) * 64) / 64, st: v => `top:${v}px` },
  // literal top, whole px over 2^25 range (float Length exact up to 2^24)
  posbig:   { H: 33554368, gen: () => Math.floor(rnd() * 33554368), st: v => `top:${v}px` },
  // top 0, insets carry v (LayoutUnit), fine fractions over 2^24 px
  inset:    { H: 1 << 24, gen: () => Math.floor(rnd() * (1 << 24) * 64) / 64, st: v => `view-timeline-inset:${-v}px ${v}px` },
  // top carries multiples of 64 px, inset the rest (1/64 px): 2^25 px * 64
  posinset: { H: 33554368, gen: () => Math.floor(rnd() * 33554368 * 64) / 64,
              st: v => { const hi = Math.floor(v / 64) * 64, lo = v - hi; return `top:${hi}px;view-timeline-inset:${-lo}px ${lo}px`; } },
  // write through var(): top: calc(1px * var(--n)), --n calc()-computed on the parent (what the projects do)
  varpos:   { H: 1 << 20, gen: () => Math.floor(rnd() * (1 << 20) * 64) / 64, st: v => `--n:calc(${v} + 0)`, cls: 'vp' },
  // write through two vars: top: calc(1px * (var(--a) * 4096 + var(--b)))
  var2pos:  { H: 1 << 20, gen: () => Math.floor(rnd() * (1 << 20) * 64) / 64,
              st: v => { const a = Math.floor(v / 4096); return `--a:calc(${a} + 0);--b:calc(${v - a * 4096} + 0)`; }, cls: 'v2' },
};
const M = modes[mode];
const vals = Array.from({ length: n }, M.gen);
vals[0] = 0; vals[1] = M.H - 1; vals[2] = 1 / 64; vals[3] = M.H / 2 + 1 / 64;
const css = `
@property --x { syntax: "<number>"; inherits: true; initial-value: -1; }
@property --y { syntax: "<number>"; inherits: true; initial-value: -1; }
@property --n { syntax: "<number>"; inherits: true; initial-value: 0; }
@property --a { syntax: "<number>"; inherits: true; initial-value: 0; }
@property --b { syntax: "<number>"; inherits: true; initial-value: 0; }
body { margin: 0; }
.w { height: 1px; overflow: hidden; }
.sc { position: relative; height: ${M.H}px; width: 4px; overflow: hidden; }
.s { position: absolute; left: 0; top: 0; width: 1px; height: 0; view-timeline: --t block; }
.vp .s { top: calc(1px * var(--n)); }
.v2 .s { top: calc(1px * (var(--a) * 4096 + var(--b))); }
.s > b { display: block; animation: q linear both; animation-timeline: --t; }
.s u { display: block; --y: calc(var(--x) + 0); }
@keyframes q { from { --x: ${M.H}; } to { --x: 0; } }`;
const cell = v => M.cls ? `<div class="w ${M.cls}" style="${M.st(v)}"><div class=sc><i class=s><b><u></u></b></i></div></div>`
                        : `<div class=w><div class=sc><i class=s style="${M.st(v)}"><b><u></u></b></i></div></div>`;
const html = `<!DOCTYPE html><html><head><style>${css}</style></head><body>${vals.map(cell).join('')}</body></html>`;
(async () => {
  const b = await B.launch(); const p = await b.newPage();
  await p.setContent(html);
  await p.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
  const got = await p.evaluate(() => [...document.querySelectorAll('.s')].map(s => {
    const x = s.firstChild.computedStyleMap().get('--x'), y = s.firstChild.firstChild.computedStyleMap().get('--y');
    return [x.value, y.value];
  }));
  await b.close();
  // error of x (raw) and y (after var) in px, and in units of 1/16 px
  const stat = k => {
    const e = got.map((g, i) => g[k] - vals[i]); const a = e.map(Math.abs);
    const max = Math.max(...a); const worst = a.indexOf(max);
    const exact16 = e.filter(d => Math.abs(d * 16 - Math.round(d * 16)) < 1e-6).length;  // error a multiple of 1/16
    const within = q => a.filter(d => d <= q + 1e-9).length;
    return { maxErr: max, worstV: vals[worst], worstGot: got[worst][k], exact: within(0), le1_64: within(1 / 64), le1_16: within(1 / 16), lt1_8: within(1 / 8 - 1e-9), le1: within(1), errMul16: exact16 };
  };
  const bias = got.reduce((s, g, i) => s + (g[0] - vals[i]), 0) / n;
  console.log(JSON.stringify({ mode, n, H: M.H, raw: stat(0), afterVar: stat(1), meanRawErr: bias }));
  if (process.env.V) for (let i = 0; i < 12; i++) console.log(vals[i], got[i][0], got[i][1]);
})();
