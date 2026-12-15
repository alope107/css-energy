// corner-shape: every pixel of each polyfilled box against the superellipse inequality (pixels within ~1px of the
// curve are skipped: antialiasing), and the native rendering against the same reference where the engine has it.
function inside(x, y, w, h, corners) {
  // corners: {tl:[R,K], tr, br, bl}; returns true/false for a point
  const test = (lx, ly, R, K) => { // lx, ly: distances from the corner point along the edges
    if (lx >= R || ly >= R || R <= 0) return true;
    if (Math.abs(K) > 500) return K > 0 ? true : !(lx < R && ly < R);
    const n = 2 ** Math.abs(K);
    if (K >= 0) { const u = (R - lx) / R, v = (R - ly) / R; return u ** n + v ** n <= 1; }
    const u = lx / R, v = ly / R; return u ** n + v ** n >= 1;
  };
  return test(x, y, ...corners.tl) && test(w - x, y, ...corners.tr) && test(w - x, h - y, ...corners.br) && test(x, h - y, ...corners.bl);
}
function compare(png, corners) {
  let bad = 0, n = 0;
  for (let y = 0; y < png.height; y++) for (let x = 0; x < png.width; x++) {
    const o = (y * png.width + x) * 4, red = png.data[o] > 160 && png.data[o + 1] < 100;
    const samples = [[0.5, 0.5], [-0.6, 0.5], [1.6, 0.5], [0.5, -0.6], [0.5, 1.6]].map(([dx, dy]) => inside(x + dx, y + dy, png.width, png.height, corners));
    if (!samples.every(s => s === samples[0])) continue;
    n++; if (red !== samples[0]) bad++;
  }
  return { bad, n };
}
module.exports = {
  page: 'pages/corner-shape.html',
  async check(t) {
    const native = await t.has('corner-shape', 'bevel');
    const cells = await t.eval(() => [...document.querySelectorAll('.poly')].map(e => e.id.slice(2)));
    for (const name of cells) {
      const corners = await t.eval(id => {
        const s = document.getElementById(id).style, g = p => s.getPropertyValue(p).trim();
        const R = c => parseFloat(g(`--corner-${c}-radius`) || g('--corner-radius')), K = c => parseFloat(g(`--corner-${c}-shape`) || g('--corner-shape'));
        return Object.fromEntries(['tl', 'tr', 'br', 'bl'].map(c => [c, [R(c), K(c)]]));
      }, 'p-' + name);
      const p = compare(await t.shot('#p-' + name), corners);
      t.ok(`polyfill ${name}`, p.bad <= 2, `${p.bad} of ${p.n} pixels off`);
      if (native) {
        const q = compare(await t.shot('#n-' + name), corners);
        t.ok(`native ${name} matches the same reference`, q.bad <= 2, `${q.bad} of ${q.n} pixels off`);
      }
    }
    if (!native) t.skip('native', 'no corner-shape in this engine');
  },
};
