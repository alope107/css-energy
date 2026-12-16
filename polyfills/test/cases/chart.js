// chart.css: bar lengths against value / axis top, the axis top and ticks against the 1-2-5 rule, the pie's slices
// by pixel colour at known angles. The tallest column is checked on its own: Chrome gives the grid item that sets
// the row's height 0 in its container units (why the chart draws from an empty child).
function nice(max, n) {
  const T = Math.max(1, Math.min(5, n - 1)), raw = max / T, g = 10 ** Math.floor(Math.log10(raw) + 1e-6), r = raw / g;
  const S = g * (r > 5.0001 ? 10 : r > 2.0001 ? 5 : r > 1.0001 ? 2 : 1);
  return { S, A: Math.ceil(max / S - 1e-4) * S };
}
module.exports = {
  page: 'pages/chart.html',
  async check(t) {
    const px = s => parseFloat(s);
    for (const id of ['col', 'col2']) {
      const r = await t.eval(id => {
        const ul = document.getElementById(id), cs = getComputedStyle(ul);
        const em = parseFloat(cs.fontSize), P = parseFloat(cs.height) - 3 * em;
        return { P, em, items: [...ul.children].map(li => { const i = li.firstElementChild, b = getComputedStyle(i, '::before'), a = getComputedStyle(i, '::after');
          return { d: parseFloat(li.style.getPropertyValue('--datum')), h: parseFloat(b.height), lab: 1.4 * parseFloat(b.fontSize), top: parseFloat(a.top), op: +a.opacity }; }) };
      }, id);
      const { S, A } = nice(Math.max(...r.items.map(x => x.d)), r.items.length);
      const bad = r.items.filter(x => Math.abs((x.h - x.lab) - x.d / A * r.P) > 0.6).map(x => `${x.d}: ${(x.h - x.lab).toFixed(1)} want ${(x.d / A * r.P).toFixed(1)}`);
      t.ok(`${id}: bar heights = value / axis top ${A}`, !bad.length, bad.join('; ') || `${r.items.length} bars, P ${r.P}px`);
      const maxItem = r.items.reduce((a, b) => b.d > a.d ? b : a);
      t.ok(`${id}: the tallest column too`, Math.abs((maxItem.h - maxItem.lab) - maxItem.d / A * r.P) <= 0.6, `${(maxItem.h - maxItem.lab).toFixed(1)}px`);
      const ticks = r.items.map((x, k) => ({ k, shown: x.op > 0.5, y: -x.top - 0.6 * r.em }));
      const nT = Math.round(A / S);
      const tbad = ticks.filter(x => x.shown !== (x.k <= nT) || (x.shown && Math.abs(x.y - x.k * S / A * r.P) > 0.6)).map(x => `tick ${x.k}: shown ${x.shown} y ${x.y.toFixed(1)}`);
      t.ok(`${id}: ticks every ${S}, up to ${A}`, !tbad.length, tbad.join('; ') || `${Math.min(nT + 1, r.items.length)} labels`);
    }
    const bars = await t.eval(() => { const ul = document.getElementById('bars'), em = parseFloat(getComputedStyle(ul).fontSize), cw = ul.clientWidth;
      return [...ul.children].map(li => ({ d: parseFloat(li.style.getPropertyValue('--datum')), w: parseFloat(getComputedStyle(li.firstElementChild, '::before').width), room: cw - 11.5 * em })); });
    const bA = nice(Math.max(...bars.map(b => b.d)), bars.length).A;
    const bb = bars.filter(b => Math.abs(b.w - b.d / bA * b.room) > 0.6).map(b => `${b.d}: ${b.w.toFixed(1)} want ${(b.d / bA * b.room).toFixed(1)}`);
    t.ok(`bars: widths = value / ${bA} of the room`, !bb.length, bb.join('; ') || `${bars.length} bars`);
    const sp = await t.eval(() => [...document.getElementById('spark').children].map(b => ({ d: parseFloat(b.style.getPropertyValue('--datum')),
      h: parseFloat(getComputedStyle(b.firstElementChild, '::before').height), em: parseFloat(getComputedStyle(b).fontSize) })));
    const sMax = Math.max(...sp.map(x => x.d));
    const sb = sp.filter(x => Math.abs(x.h - Math.max(0.08 * x.em, x.d / sMax * x.em)) > 0.3);
    t.ok('sparkline heights = value / max', !sb.length, sb.map(x => `${x.d}: ${x.h}`).join('; ') || sp.map(x => x.h.toFixed(1)).join(' '));
    const shot = await t.shot('#pie');
    const pieSize = 160, c = pieSize / 2;
    const at = deg => { const a = (deg - 90) * Math.PI / 180, x = Math.round(c + Math.cos(a) * c * 0.6), y = Math.round(c + Math.sin(a) * c * 0.6), o = (y * shot.width + x) * 4;
      return [shot.data[o], shot.data[o + 1], shot.data[o + 2]]; };
    // A 30 of 60: 0-180°, B 10: 180-240°, C 20: 240-360°
    const want = [[30, [255, 0, 0]], [170, [255, 0, 0]], [190, [0, 128, 0]], [230, [0, 128, 0]], [250, [0, 0, 255]], [350, [0, 0, 255]]];
    const pbad = want.filter(([deg, rgb]) => at(deg).some((v, i) => Math.abs(v - rgb[i]) > 8)).map(([deg, rgb]) => `${deg}°: ${at(deg)} want ${rgb}`);
    t.ok('pie slices at the right angles', !pbad.length, pbad.join('; ') || `${want.length} angles`);
  },
};
