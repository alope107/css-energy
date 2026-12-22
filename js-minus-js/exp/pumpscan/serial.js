// serial.js: the serial floor. One block per row (as the editor has), SCAN stepped 1..64 with a forced layout each,
// the rows' sentinels read after each step. No probes, latches or registers: what reshaping + reading alone costs.
const { fs, path, OUT, FIZZ, launch, fileUrl, esc } = require('./common.js');
(async () => {
  const b = await launch();
  for (const rows of [8, 24]) {
    const lines = Array.from({ length: rows }, (_, k) => FIZZ[k % FIZZ.length]);
    const f = path.join(OUT, 'serial.html');
    fs.writeFileSync(f, `<!doctype html><meta charset="utf-8"><style>@font-face { font-family: P; src: url(probe64.woff2); font-display: block; }
      body { margin: 0; font: 16px/24px P; white-space: pre; }</style>
      <div id="ed">${lines.map(l => `<div><span>${esc(l)}</span><span class="s">⁘</span></div>`).join('')}</div>`);
    const res = [];
    for (let rep = 0; rep < 5; rep++) {
      const p = await b.newPage(); await p.goto(fileUrl(f)); await p.evaluate(() => document.fonts.ready); await p.waitForTimeout(100);
      res.push(await p.evaluate(() => {
        const ed = document.getElementById('ed'), s = [...document.querySelectorAll('.s')], out = [], t0 = performance.now();
        for (let j = 1; j <= 64; j++) { ed.style.fontVariationSettings = `'SCAN' ${j}`; out.push(s.map(e => e.offsetWidth)); }
        return { ms: performance.now() - t0, row0: out.map(w => (w[0] ? String.fromCharCode(w[0] + 31) : '')).join('') };
      }));
      await p.close();
    }
    res.sort((a, b) => a.ms - b.ms);
    console.log(`${rows} rows: 64 serial reshape+read steps, median ${res[2].ms.toFixed(1)} ms (${(res[2].ms / 64).toFixed(2)} ms a step); row 0 read ${JSON.stringify(res[2].row0)}`);
  }
  await b.close();
})();
