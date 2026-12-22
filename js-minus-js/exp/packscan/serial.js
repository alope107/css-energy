// serial.js: what a reshape + read costs a step, no latches: the page's font (jmj-pump: a column a sentinel) against the packed one
// (6 columns a step, from one leading sentinel: its width, and its place in a right-aligned row). Checks every code.
const { fs, path, OUT, launch, fileUrl, esc, code } = require('./common.js');
const FIZZ = fs.readFileSync(path.join(__dirname, '../../tests/suite/fizzbuzz.js'), 'utf8').trimEnd().split('\n');
(async () => {
  const b = await launch(); const U = +(process.env.U || .25);
  const hard = Array.from({ length: 24 }, (_, k) => Array.from({ length: 64 }, (_, j) => String.fromCharCode(32 + (k * 37 + j * 11 + (j * j >> 3)) % 95)).join('').slice(0, 64 - k).replace(/ +$/, ''));
  for (const [name, rows] of [['fizzbuzz', FIZZ], ['24 rows', hard]]) for (const kind of ['old', 'pack']) {
    const f = path.join(OUT, `serial-${kind}.html`), W = 2 ** 22 * U + 100;
    const font = kind === 'old' ? 'old.woff2' : 'pack.woff2';
    fs.writeFileSync(f, `<!doctype html><meta charset="utf-8"><style>@font-face { font-family: P; src: url(${font}); font-display: block; }
      body { margin: 0; font: 16px/24px P; } #ed { white-space: pre; ${kind === 'pack' ? `width: ${W}px; text-align: right; text-rendering: geometricPrecision` : ''} } #fr { overflow: hidden; width: 700px; height: 600px; }</style>
      <div id="fr"><div id="ed">${rows.map(l => `<div><span class="s">⁘</span>${esc(l)}</div>`).join('')}</div></div>`);
    const res = [];
    for (let rep = 0; rep < (kind === 'old' ? 1 : 7); rep++) {
      const p = await b.newPage(); await p.goto(fileUrl(f)); await p.evaluate(() => document.fonts.ready); await p.waitForTimeout(100);
      res.push(await p.evaluate(({ kind, U, W, steps }) => {
        const ed = document.getElementById('ed'), s = [...document.querySelectorAll('.s')], out = [], t0 = performance.now(), ts = [];
        for (let j = 1; j <= steps; j++) { const t = performance.now(); ed.style.fontVariationSettings = `'SCAN' ${j}`; void ed.offsetHeight;
          out.push(s.map(e => { const r = e.getBoundingClientRect(); return kind === 'old' ? [r.width] : [r.width / U, (W - r.right) / U]; })); ts.push(performance.now() - t); }
        return { ms: ts.reduce((a, b) => a + b), ts, out };
      }, { kind, U, W, steps: kind === 'old' ? 64 : 11 }));
      await p.close();
    }
    let bad = 0; const o = res[0].out;
    rows.forEach((l, k) => { for (let j = 0; j < 64; j++) {
      const got = kind === 'old' ? o[j][k][0] : Math.floor(Math.round(o[j / 6 | 0][k][j % 6 / 3 | 0]) / 128 ** (j % 3)) % 128;
      if (got !== code(l, j)) { if (bad++ < 3) console.log(k, j, got, code(l, j), o[j / 6 | 0][k]); } } });
    res.sort((a, b) => a.ms - b.ms);
    console.log(`${name.padEnd(9)} ${kind.padEnd(4)}: ${res[0].ts.length} steps, median ${res[res.length >> 1].ms.toFixed(1)} ms (${(res[res.length >> 1].ms / res[0].ts.length).toFixed(2)} a step); wrong codes ${bad}/${rows.length * 64}`);
  }
  await b.close();
})();
