// Flags at the start, the middle and the end of a scroller in both axes, and on one with nothing to scroll; where
// scroll-state() is native, the same answers as the native queries (on a twin scroller without the polyfill:
// the polyfill's animated flags stop native queries matching in Chrome, bugs/chrome-scroll-state-animated-inherited-property.html).
module.exports = {
  page: 'pages/scroll-state.html',
  async check(t) {
    if (!await t.has('animation-timeline', 'scroll()')) { t.skip('all', 'no scroll-driven animations: the flags stay 0 (documented)'); return; }
    const read = async () => { await t.page.waitForTimeout(150); return t.eval(() => {
      const f = (id, p) => getComputedStyle(document.getElementById(id)).getPropertyValue(p).trim();
      const n = (p) => getComputedStyle(document.getElementById('cn')).getPropertyValue(p).trim() || '0'; // native, on a scroller without the polyfill
      return { a: ['top', 'bottom', 'left', 'right', 'x', 'y'].map(d => f('an', '--scrollable-' + d)).join(''),
        b: ['top', 'bottom', 'left', 'right', 'x', 'y'].map(d => f('bn', '--scrollable-' + d)).join(''),
        native: [n('--nt'), n('--nb'), n('--nl'), n('--nr')].join('') }; }); };
    const nativeOk = await t.eval(() => { const s = new CSSStyleSheet(); s.replaceSync('@container scroll-state(scrollable: top) { a {} }'); return true; }) && t.engine === 'chromium';
    const steps = [['start', 0, 0, '010111'], ['middle', 150, 200, '111111'], ['end', 300, 400, '101011']];
    for (const [name, y, x, want] of steps) {
      await t.eval(([y, x]) => { for (const id of ['a', 'c']) { const s = document.getElementById(id); s.scrollTop = y; s.scrollLeft = x; } }, [y, x]);
      const r = await read();
      t.ok(`${name}: top bottom left right x y`, r.a === want, r.a);
      if (nativeOk) t.ok(`${name}: same as native`, r.native === want.slice(0, 4), `native ${r.native}`);
    }
    const r = await read();
    t.ok('nothing to scroll', r.b === '000000', r.b);
  },
};
