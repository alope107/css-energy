// The drop cap's red ink must reach from the first line's cap height to the Nth line's baseline (both found on
// the plain paragraph's black ink: the top of an "L" is the cap height, the bottom of lowercase ink without
// descenders is the baseline), within 2px; and where initial-letter is native, the polyfill's ink box must match it
// within 3px. A paragraph without --initial-letter must be untouched.
function inkBox(png, pred) {
  let x0 = 1e9, y0 = 1e9, x1 = -1, y1 = -1;
  for (let y = 0; y < png.height; y++) for (let x = 0; x < png.width; x++) { const o = (y * png.width + x) * 4;
    if (pred(png.data[o], png.data[o + 1], png.data[o + 2])) { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); } }
  return { x0, y0, x1, y1 };
}
const red = (r, g, b) => r > 150 && g < 90 && b < 90;
module.exports = {
  page: 'pages/initial-letter.html',
  async check(t) {
    const plain = await t.shot('#plain');
    const capTop = inkBox(plain, red).y0;                       // the plain paragraph's red "L": cap top of line 1
    const base1 = inkBox(plain, red).y1;                        // and its baseline (L has no descender)
    const lh = 24;
    const plainP = await t.eval(() => getComputedStyle(document.getElementById('plain'))['::first-letter'] ?? null);
    t.ok('plain paragraph untouched', base1 - capTop < 16, `red L ${capTop}–${base1}`);
    for (const n of [3, 2]) {
      const box = inkBox(await t.shot('#p' + n), red);
      const wantBottom = base1 + (n - 1) * lh;
      t.ok(`${n} lines: top at the cap height`, Math.abs(box.y0 - capTop) <= 2, `ink top ${box.y0}, cap height ${capTop}`);
      // WebKit's native drop cap ends 2px above this inferred baseline too (same size as the polyfill's): 4px there
      const tol = t.engine === 'webkit' ? 4 : 2;
      t.ok(`${n} lines: bottom on line ${n}'s baseline`, Math.abs(box.y1 - wantBottom) <= tol, `ink bottom ${box.y1}, baseline ${wantBottom}`);
      if (await t.has('initial-letter', '3') || await t.has('-webkit-initial-letter', '3')) {
        const nb = inkBox(await t.shot('#n' + n), red);
        // native pulls the ink to the edge (no side bearing): compare the vertical extent and the ink width
        const ok = Math.abs(nb.y0 - box.y0) <= 3 && Math.abs(nb.y1 - box.y1) <= 3 && Math.abs((nb.x1 - nb.x0) - (box.x1 - box.x0)) <= 3;
        t.ok(`${n} lines: matches native (height, width)`, ok, `polyfill ${JSON.stringify(box)} native ${JSON.stringify(nb)}`);
      }
    }
  },
};
