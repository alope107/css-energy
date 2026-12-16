// reduce.css: each output's drawn text against the expected string drawn by a reference span (Unifont: whole-pixel
// advances). Also: two scopes don't mix, an empty scope gives 0, a value's children add nothing, and the boxes
// add no scrollable overflow.
const fmt = (v, d) => new Intl.NumberFormat('en-US', { minimumFractionDigits: d, maximumFractionDigits: d }).format(v);
const CASES = [
  ['sum', fmt(1016.8, 2)], ['count', '4'], ['avg', fmt(254.2, 2)], ['max', fmt(1000, 2)], ['min', fmt(0.05, 2)],
  ['sum2', fmt(1234567 + 7654321 + 3000, 0)], ['sum3', '0'], ['sum4', fmt(1.5, 1)],
];
module.exports = {
  page: 'pages/reduce.html',
  async check(t) {
    // the text is the output's child's ::before; shoot a box at its place holding just that text
    const bad = [];
    for (const [id, want] of CASES) {
      const r = await t.eval(([id, want]) => {
        const o = document.getElementById(id), i = o.firstElementChild;
        const before = getComputedStyle(i, '::before');
        const b = o.getBoundingClientRect();   // translated by -100%: its bottom-right is the text's top-left
        const ref = document.createElement('span'); ref.className = 'ref'; ref.textContent = want;
        ref.style.cssText = `position: fixed; left: 600px; top: ${b.bottom}px; font: 16px/20px Unifont`;
        document.body.appendChild(ref);
        const rr = ref.getBoundingClientRect();
        return { x: b.right, y: b.bottom, w: rr.width, h: rr.height, rx: rr.left, ry: rr.top, content: before.content.slice(0, 30) };
      }, [id, want]);
      const clip = (x, y) => ({ x, y, width: Math.ceil(r.w) + 8, height: 20 });
      const [a, b] = [await t.page.screenshot({ clip: clip(r.x, r.y) }), await t.page.screenshot({ clip: clip(r.rx, r.ry) })];
      const { PNG } = require(require('path').join(__dirname, '..', '..', 'node_modules', 'pngjs'));
      const d = t.diff(PNG.sync.read(a), PNG.sync.read(b), 24);
      await t.eval(() => document.querySelector('span.ref').remove());
      if (d > 0) bad.push(`${id} want ${want} (diff ${d.toFixed(3)} at ${Math.round(r.x)},${Math.round(r.y)})`);
    }
    t.ok('outputs draw the expected numbers', !bad.length, `${CASES.length - bad.length}/${CASES.length}` + (bad.length ? '; ' + bad.join('; ') : ''));
    const o = await t.eval(() => ({ sw: document.scrollingElement.scrollWidth, cw: document.scrollingElement.clientWidth,
      sh: document.scrollingElement.scrollHeight, bh: document.body.getBoundingClientRect().bottom }));
    t.ok('no added scrollable overflow', o.sw <= o.cw && o.sh <= Math.max(o.bh, 600) + 1, JSON.stringify(o));
  },
};
