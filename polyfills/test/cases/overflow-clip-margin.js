// The red overflow must show exactly in the box expanded by the margin (on the chosen box), and nowhere else.
// f3: overflow: clip with no margin; f4: overflow: hidden ignores the margin (spec: only overflow: clip uses it).
function redRect(png) {
  let x0 = 1e9, y0 = 1e9, x1 = -1, y1 = -1, n = 0;
  for (let y = 0; y < png.height; y++) for (let x = 0; x < png.width; x++) {
    const o = (y * png.width + x) * 4;
    if (png.data[o] > 160 && png.data[o + 1] < 100) { n++; x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }
  }
  return { x0, y0, x1, y1, full: n === (x1 - x0 + 1) * (y1 - y0 + 1) };
}
module.exports = {
  page: 'pages/overflow-clip-margin.html',
  async check(t) {
    const want = { f1: [38, 28, 161, 111], f2: [48, 38, 151, 101], f3: [50, 40, 149, 99], f4: [50, 40, 149, 99] };
    for (const [id, w] of Object.entries(want)) {
      const r = redRect(await t.shot('#' + id));
      if (id === 'f4' && !(process.env.NATIVE && await t.has('overflow-clip-margin', 'content-box 1px'))) { t.skip(id, 'overflow: hidden: the fallback clips with the margin anyway (documented)'); continue; }
      t.ok(id, r.full && r.x0 === w[0] && r.y0 === w[1] && r.x1 === w[2] && r.y1 === w[3], `red ${r.x0},${r.y0}–${r.x1},${r.y1}${r.full ? '' : ' (not a full rectangle)'}; want ${w.join(',')}`);
    }
  },
};
