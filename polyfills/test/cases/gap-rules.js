// Rules in a 3×2 grid: blue exactly in the two column gaps' and one row gap's centre lines, nowhere else
// (not in the container's padding, not on items); the same for a wrapping flex container with no padding;
// and the polyfill against the native rendering where the engine has gap decorations.
function blue(png, x, y) { const o = (y * png.width + x) * 4; return png.data[o + 2] > 150 && png.data[o] < 80; }
function analyse(png, pad, cols, rows, w, h, gap) {
  const colX = [], rowY = [];
  for (let c = 1; c < cols; c++) colX.push(pad + c * w + (c - 1) * gap + gap / 2 - 1, pad + c * w + (c - 1) * gap + gap / 2);
  for (let r = 1; r < rows; r++) rowY.push(pad + r * h + (r - 1) * gap + gap / 2 - 1, pad + r * h + (r - 1) * gap + gap / 2);
  const W = cols * w + (cols - 1) * gap, H = rows * h + (rows - 1) * gap;
  let bad = 0, n = 0;
  for (let y = 0; y < png.height; y++) for (let x = 0; x < png.width; x++) {
    const inContent = x >= pad && x < pad + W && y >= pad && y < pad + H;
    const want = inContent && (colX.includes(x) || rowY.includes(y));
    n++; if (blue(png, x, y) !== want) bad++;
  }
  return { bad, n };
}
module.exports = {
  page: 'pages/gap-rules.html',
  async check(t) {
    const g = analyse(await t.shot('#p'), 10, 3, 2, 60, 40, 16);
    if (t.engine === 'webkit') t.skip('grid with padding', `no overflow-clip-margin: the outer edge shows in the padding (documented); ${g.bad} pixels`);
    else t.ok('grid', g.bad === 0, `${g.bad} of ${g.n} pixels wrong`);
    const f = analyse(await t.shot('#pf'), 0, 3, 2, 60, 40, 16);
    // with NATIVE=1 Chrome draws the rules itself, and its joins differ from the reference by a few pixels
    const nat = process.env.NATIVE && await t.has('row-rule', '1px solid');
    t.ok('flex', nat ? f.bad < f.n * 0.005 : f.bad === 0, `${f.bad} of ${f.n} pixels wrong`);
    if (await t.has('row-rule', '1px solid')) {
      const d = t.diff(await t.shot('#p'), await t.shot('#n'), 12);
      t.ok('polyfill vs native', d === 0, `${(d * 100).toFixed(2)}% pixels differ`);
    }
  },
};
