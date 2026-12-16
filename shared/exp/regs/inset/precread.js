// precread.js page.html [-v] — read a prec.py page: per test value v, the readback --x<i> = v - floor(v) (offset
// keyframes, so 6 significant digits show the error) and its error. BROWSER=firefox|webkit through css-physics's
// launcher. Prints the largest |error| per magnitude band as JSON.
const { launch } = require('/workspaces/css-energy/css-physics/tools/lib/physics.js');
const { fileUrl } = require('/workspaces/css-energy/shared/js/browser.js');
(async () => {
  const [pg, flag] = process.argv.slice(2);
  const b = await launch(); const p = await b.newPage({ viewport: { width: 400, height: 300 } });
  await p.goto(fileUrl(pg)); await p.waitForTimeout(800);
  const r = await p.evaluate(() => new Promise(res => requestAnimationFrame(() => requestAnimationFrame(() => {
    const vals = JSON.parse(document.getElementById('vals').textContent);
    const c = getComputedStyle(document.getElementById('L0'));
    res(vals.map(([v, o], i) => [v, o, c.getPropertyValue('--x' + i).trim()]));
  }))));
  const rows = r.map(([v, o, x]) => ({ v, x, err: +x - (v - o) }));
  if (flag === '-v') for (const w of rows) console.log(String(w.v).padStart(20), w.x.padStart(12), w.err.toExponential(3).padStart(12));
  const bands = [[0, 1], [1, 65536], [65536, 262144], [262144, 1048576.5], [1048576.5, 1 << 26]];
  const out = {};
  for (const [lo, hi] of bands) {
    const s = rows.filter(w => w.v >= lo && w.v < hi); if (!s.length) continue;
    out[`<${hi}`] = +Math.max(...s.map(w => Math.abs(w.err))).toPrecision(3);
  }
  const ints = rows.filter(w => Number.isInteger(w.v));
  console.log(JSON.stringify({ page: pg.split('/').pop(), browser: ['firefox', 'webkit'].includes(process.env.BROWSER) ? process.env.BROWSER : 'chromium',
    maxAbsErrByBand: out, intsExact: `${ints.filter(w => w.err === 0).length}/${ints.length}`, nan: rows.filter(w => Number.isNaN(w.err)).length }));
  await b.close();
})();
