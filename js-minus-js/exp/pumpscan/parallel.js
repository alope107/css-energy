// parallel.js: the ceiling. If the program text were available to many elements at once, how long does ONE style +
// layout take that reads every column of every row in parallel (one element per (row, column), SCAN = column + 1)?
// 'row': each element holds its own row. 'whole': each holds the whole program on one line (what one attr()-duplicated
// string would give). Checks the 'row' reads against the text.
const { fs, path, OUT, FIZZ, launch, fileUrl, esc, code } = require('./common.js');
function page(rows, mode) {
  const whole = FIZZ.join(' ');
  let cells = '';
  for (let k = 0; k < rows; k++) for (let j = 0; j < 64; j++)   // plain spans: <i>/<b> synthesize a style, a font of its own, a run of its own
    cells += `<p style="font-variation-settings:'SCAN' ${j + 1}"><span>${esc(mode === 'whole' ? whole : (FIZZ[k] || ''))}</span><span class="s">⁘</span></p>`;
  return `<!doctype html><meta charset="utf-8"><style>
    @font-face { font-family: P; src: url(probe64.woff2); font-display: block; }
    body { margin: 0; font: 16px/24px P; white-space: pre; } #grid { display: none; contain: layout; } #grid p { margin: 0; height: 24px; }
  </style><div>warm up the font</div><div id="grid">${cells}</div>`;
}
(async () => {
  const b = await launch();
  for (const [rows, mode] of [[8, 'row'], [24, 'row'], [8, 'whole'], [24, 'whole']]) {
    const times = []; let ok = null;
    for (let rep = 0; rep < 5; rep++) {
      const f = path.join(OUT, 'parallel.html'); fs.writeFileSync(f, page(rows, mode));
      const p = await b.newPage(); await p.goto(fileUrl(f)); await p.evaluate(() => document.fonts.ready);
      const r = await p.evaluate(() => {
        const g = document.getElementById('grid');
        const t0 = performance.now(); g.style.display = 'block'; void document.body.offsetHeight; const t1 = performance.now();
        return { ms: t1 - t0, w: [...g.querySelectorAll('.s')].map(e => Math.round(e.getBoundingClientRect().width)) };
      });
      times.push(r.ms);
      if (mode === 'row' && ok === null) ok = Array.from({ length: rows }, (_, k) => k).every(k => Array.from({ length: 64 }, (_, j) => j).every(j => r.w[k * 64 + j] === code(FIZZ[k] || '', j)));
      await p.close();
    }
    times.sort((a, b) => a - b);
    console.log(`${String(rows * 64).padStart(5)} elements, ${mode.padEnd(5)} text: one style+layout median ${times[2].toFixed(1)} ms (min ${times[0].toFixed(1)}, max ${times[4].toFixed(1)})` + (ok === null ? '' : `; every column read right: ${ok}`));
  }
  await b.close();
})();
