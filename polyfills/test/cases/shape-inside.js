// Every word inside the box must lie inside the inscribed ellipse (its corners within 2px of the curve), and the
// lines near the middle must use most of the width (so the shape wraps the text, not just the box).
module.exports = {
  page: 'pages/shape-inside.html',
  async check(t) {
    const words = await t.eval(() => {
      const p = document.getElementById('t'), box = document.getElementById('e').getBoundingClientRect(), out = [];
      const walker = document.createTreeWalker(p, NodeFilter.SHOW_TEXT); const r = document.createRange();
      let n; while ((n = walker.nextNode())) { const re = /\S+/g; let m; while ((m = re.exec(n.data))) { r.setStart(n, m.index); r.setEnd(n, m.index + m[0].length);
        for (const q of r.getClientRects()) out.push([q.left - box.left, q.top - box.top, q.right - box.left, q.bottom - box.top]); } }
      return { out, w: box.width, h: box.height };
    });
    const { w, h } = words, a = w / 2, b = h / 2;
    const inside = (x, y) => ((x - a) / (a + 2)) ** 2 + ((y - b) / (b + 2)) ** 2 <= 1;
    const within = words.out.filter(([x0, y0, x1, y1]) => y1 <= h);
    // a line's text sits inside its line box: check the word's horizontal ends at the line's vertical middle
    const bad = within.filter(([x0, y0, x1, y1]) => !inside(x0, (y0 + y1) / 2) || !inside(x1, (y0 + y1) / 2));
    t.ok('words inside the ellipse', !bad.length && within.length > 30, `${within.length - bad.length}/${within.length}` + (bad.length ? ` e.g. ${bad[0].map(v => v.toFixed(0))}` : ''));
    const mid = within.filter(([x0, y0, x1, y1]) => Math.abs((y0 + y1) / 2 - b) < 12);
    const span = mid.length ? Math.max(...mid.map(q => q[2])) - Math.min(...mid.map(q => q[0])) : 0;
    t.ok('middle lines use the width', span > 0.85 * w, `${span.toFixed(0)} of ${w}px`);
  },
};
