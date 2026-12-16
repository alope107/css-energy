// types.js — which registered types keep more than 6 significant digits when read through var()?
//   NODE_PATH=… taskset -c 4,5 node types.js        (ENGINE=firefox|webkit for Playwright's builds)
// For each syntax, <b> gets an exact computed value (a literal, an animated keyframe value, a calc()) of 1048575.25
// units, and its child <u> reads it with var() into a <number>/<length>… of the same syntax plus 0.
const B = require('/workspaces/css-energy/shared/js/browser.js').profile('physics');
const V = 1048575.25;
const types = [['number', '', '<number>'], ['integer', '', '<integer>'], ['length', 'px', '<length>'], ['percentage', '%', '<percentage>'],
  ['angle', 'deg', '<angle>'], ['time', 's', '<time>'], ['lp', 'px', '<length-percentage>']];
const val = (u, v) => `${v}${u}`;
let css = 'body{margin:0}\n';
for (const [n, u, syn] of types) {
  const v = n === 'integer' ? Math.floor(V) : V;
  css += `@property --${n} { syntax: "${syn}"; inherits: true; initial-value: ${val(u, 0)}; }
@property --${n}2 { syntax: "${syn}"; inherits: true; initial-value: ${val(u, 0)}; }
@keyframes k${n} { from { --${n}: ${val(u, v)}; } to { --${n}: ${val(u, v)}; } }
.lit .${n} { --${n}: ${val(u, v)}; }
.calc .${n} { --${n}: calc(${val(u, v)} * 1); }
.anim .${n} { animation: k${n} 1000s linear both paused; }
.${n} > u { --${n}2: calc(var(--${n}) - ${val(u, Math.floor(V))}); }
`;
}
const html = `<!DOCTYPE html><html><head><style>${css}</style></head><body>` +
  ['lit', 'calc', 'anim'].map(m => `<div class=${m}>` + types.map(([n]) => `<b class=${n}><u></u></b>`).join('') + '</div>').join('') + '</body></html>';
(async () => {
  const b = process.env.ENGINE ? await require('playwright')[process.env.ENGINE].launch(process.env.ENGINE === 'webkit' ? { executablePath: '/ms-playwright/webkit-2359/pw_run.sh' } : {}) : await B.launch();
  const p = await b.newPage(); await p.setContent(html);
  await p.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
  const out = await p.evaluate(types => ['lit', 'calc', 'anim'].map(m => [m, ...types.map(([n]) => {
    const e = document.querySelector(`.${m} .${n} > u`);
    const tom = (el, p) => { if (!el.computedStyleMap) return getComputedStyle(el).getPropertyValue(p).trim(); const v = el.computedStyleMap().get(p); return v && 'value' in v ? v.value + (v.unit && v.unit !== 'number' ? v.unit : '') : String(v); };
    return tom(e.parentNode, '--' + n) + ' -> ' + tom(e, '--' + n + '2');
  })]), types);
  console.log((process.env.ENGINE || 'chromium') + ' ' + b.version() + '   value ' + V + ' (integer: ' + Math.floor(V) + ')   b\'s value -> its child\'s calc(var() - 1048575): 0.25 (integer: 0) if var() kept every digit, else ~5');
  for (const r of out) { console.log(r[0]); r.slice(1).forEach((s, i) => console.log('  ' + types[i][2].padEnd(22) + s)); }
  await b.close();
})();
