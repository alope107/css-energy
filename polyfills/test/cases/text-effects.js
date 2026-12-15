// The spread shadow and the outside stroke against the plain glyphs dilated by a disc in Node: the inked area of
// the effect must be the dilated glyph mask, the black area must be the original glyphs (the letters keep their
// weight), ignoring a 1px band at each boundary (antialiasing; the stroke's corners are mitred, not round).
function mask(png, f) { const m = new Uint8Array(png.width * png.height); for (let i = 0; i < m.length; i++) m[i] = f(png.data[i * 4], png.data[i * 4 + 1], png.data[i * 4 + 2]); return m; }
function dilate(m, w, h, r) {
  const o = new Uint8Array(m.length), off = [];
  for (let dy = -Math.ceil(r); dy <= r; dy++) for (let dx = -Math.ceil(r); dx <= r; dx++) if (dx * dx + dy * dy <= r * r) off.push([dx, dy]);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (m[y * w + x]) for (const [dx, dy] of off) { const X = x + dx, Y = y + dy; if (X >= 0 && Y >= 0 && X < w && Y < h) o[Y * w + X] = 1; }
  return o;
}
function compare(got, want, w, h) {
  const inner = dilate(want, w, h, 0), grown = dilate(want, w, h, 1.5);
  const shrunk = dilate(want.map(v => 1 - v), w, h, 1.5).map(v => 1 - v);
  let bad = 0;
  for (let i = 0; i < got.length; i++) { if (grown[i] !== shrunk[i]) continue; if (got[i] !== want[i]) bad++; }
  return bad;
}
module.exports = {
  page: 'pages/text-effects.html',
  async check(t) {
    const plain = await t.shot('#plain'), w = plain.width, h = plain.height;
    const ink = mask(plain, (r, g, b) => (r + g + b) < 384 ? 1 : 0);
    for (const [id, r] of [['s', 4], ['k', 3]]) {
      const img = await t.shot('#' + id);
      if (img.width !== w || img.height !== h) { t.ok(id, false, 'size differs'); continue; }
      const any = mask(img, (r, g, b) => (r + g + b) < 600 ? 1 : 0), black = mask(img, (r, g, b) => r < 110 && g < 110 && b < 110 ? 1 : 0);
      const badInk = compare(any, dilate(ink, w, h, r), w, h), badBlack = compare(black, ink, w, h);
      t.ok(`${id === 's' ? 'spread shadow' : 'outside stroke'} covers the glyphs dilated by ${r}px`, badInk < 60, `${badInk} pixels off`);
      t.ok(`${id === 's' ? 'spread shadow' : 'outside stroke'} keeps the glyphs`, badBlack < 20, `${badBlack} pixels off`);
    }
  },
};
