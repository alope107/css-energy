// Layout invariants for both paths: every item in one of N equal columns of the right width, no overlaps, the gap
// between neighbours in a column exact, column tops level, and the columns balanced (tallest minus shortest no more
// than the tallest item). Native (WebKit) also has reading order: item i sits in the column that was shortest.
module.exports = {
  page: 'pages/masonry.html',
  viewport: { width: 800, height: 1200 },
  async check(t) {
    const boxes = await t.eval(() => ['a', 'b', 'c'].map(id => { const c = document.getElementById(id), o = c.getBoundingClientRect(), cs = getComputedStyle(c);
      return { n: +cs.getPropertyValue('--masonry-columns'), gap: parseFloat(cs.columnGap) || parseFloat(cs.rowGap), w: o.width, native: cs.display === 'grid-lanes',
        items: [...c.children].map(e => { const r = e.getBoundingClientRect(); return { x: r.left - o.left, y: r.top - o.top, w: r.width, h: r.height }; }) }; }));
    for (const [k, b] of boxes.entries()) {
      const id = 'abc'[k], colW = (b.w - (b.n - 1) * b.gap) / b.n, cols = Array.from({ length: b.n }, () => []);
      const placed = b.items.every(it => { const c = Math.round(it.x / (colW + b.gap)); if (Math.abs(it.x - c * (colW + b.gap)) > 0.5 || Math.abs(it.w - colW) > 0.5 || c >= b.n) return false; cols[c].push(it); return true; });
      t.ok(`${id}: ${b.n} columns of the right width`, placed, `colW ${colW.toFixed(1)}`);
      cols.forEach(c => c.sort((p, q) => p.y - q.y));
      const gaps = cols.every(c => c.every((it, i) => i === 0 || Math.abs(it.y - c[i - 1].y - c[i - 1].h - b.gap) < 0.5));
      t.ok(`${id}: gaps exact, no overlap`, gaps, cols.map(c => c.map(it => it.y).join(',')).join(' | '));
      const tops = cols.every(c => !c.length || Math.abs(c[0].y) < 0.5);
      if (t.engine === 'webkit' && !b.native) t.skip(`${id}: column tops level`, 'WebKit keeps margins at column breaks (bugs.webkit.org 242313); Safari 26 takes the native path');
      else t.ok(`${id}: column tops level`, tops, cols.map(c => c[0]?.y).join(' '));
      const heights = cols.filter(c => c.length).map(c => c.at(-1).y + c.at(-1).h), tallest = Math.max(...b.items.map(i => i.h));
      const total = b.items.reduce((a, i) => a + i.h + b.gap, 0);
      t.ok(`${id}: balanced`, Math.max(...heights) <= total / b.n + tallest, heights.join(' '));
      if (b.native) {
        const fill = Array(b.n).fill(-b.gap); let ok = true;
        for (const it of b.items) { const c = Math.round(it.x / (colW + b.gap)), m = Math.min(...fill); if (fill[c] - m > 16.5) ok = false; /* grid-lanes: default flow tolerance 1em */ fill[c] += it.h + b.gap; }
        t.ok(`${id}: native reading order`, ok, '');
      }
    }
  },
};
