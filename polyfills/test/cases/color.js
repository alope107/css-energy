// contrast-color(): against the native function in this engine and a WCAG 2.1 reference.
// color-contrast(): against a WCAG 2.1 reference (first highest-contrast candidate). device-cmyk(): the naive formula.
// --color-scheme-dark under color-scheme: dark and light.
module.exports = {
  page: 'pages/color.html',
  async check(t) {
    const r = await t.eval(() => {
      const cv = document.createElement('canvas'); cv.width = cv.height = 1;
      const probe = cv.getContext('2d', { willReadFrequently: true });
      // any CSS colour -> 8-bit sRGB, through a canvas pixel (serializations differ: rgb(), color(srgb 0..1), …)
      const rgb = c => { const e = document.createElement('span'); e.style.color = c; document.body.append(e); const v = getComputedStyle(e).color; e.remove();
        probe.clearRect(0, 0, 1, 1); probe.fillStyle = v; probe.fillRect(0, 0, 1, 1); return [...probe.getImageData(0, 0, 1, 1).data.slice(0, 3)]; };
      const lin = c => { c /= 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
      const Y = c => 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2]);
      const ratio = (a, b) => { const x = Y(a), y = Y(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
      const out = { cc: [], cn: [], cm: [] };
      for (const el of document.querySelectorAll('.cc')) {
        const s = el.style, bg = rgb(s.getPropertyValue('--color-contrast-bg'));
        const cands = [1, 2, 3, 4].map(k => s.getPropertyValue(`--color-contrast-${k}`)).filter(Boolean).map(rgb);
        let best = 0; cands.forEach((c, k) => { if (ratio(bg, c) > ratio(bg, cands[best]) + 1e-9) best = k; });
        const got = rgb(getComputedStyle(el).color);
        const margin = cands.map(c => ratio(bg, c)).sort((a, b) => b - a);
        out.cc.push({ got, want: cands[best], close: margin[0] - margin[1] < 1e-4 });
      }
      for (const el of document.querySelectorAll('.cn')) {
        const bg = rgb(el.style.getPropertyValue('--contrast-color-bg')), cs = getComputedStyle(el);
        const want = ratio(bg, [255, 255, 255]) >= ratio(bg, [0, 0, 0]) ? [255, 255, 255] : [0, 0, 0];
        out.cn.push({ got: rgb(cs.color), native: rgb(cs.outlineColor), want, bg });
      }
      for (const el of document.querySelectorAll('.cm')) out.cm.push({ v: el.style.getPropertyValue('--device-cmyk'), got: rgb(getComputedStyle(el).color) });
      const w = id => getComputedStyle(document.getElementById(id)).width;
      out.flags = ['d1', 'd2', 'l1', 'root1'].map(w);
      return out;
    });
    const eq = (a, b, tol = 1) => a && b && a.every((x, i) => Math.abs(x - b[i]) <= tol);
    const ccBad = r.cc.filter(x => !eq(x.got, x.want) && !x.close);
    t.ok('color-contrast', !ccBad.length, `${r.cc.length - ccBad.length}/${r.cc.length}` + (ccBad.length ? `; e.g. got ${ccBad[0].got} want ${ccBad[0].want}` : ''));
    const cnBad = r.cn.filter(x => !eq(x.got, x.want));
    t.ok('contrast-color vs WCAG', !cnBad.length, `${r.cn.length - cnBad.length}/${r.cn.length}` + (cnBad.length ? `; e.g. bg ${cnBad[0].bg} got ${cnBad[0].got}` : ''));
    if (await t.has('color', 'contrast-color(red)')) {
      const nBad = r.cn.filter(x => !eq(x.got, x.native));
      t.ok('contrast-color vs native', !nBad.length, `${r.cn.length - nBad.length}/${r.cn.length} agree` + (nBad.length ? `; e.g. bg ${nBad[0].bg}: polyfill ${nBad[0].got}, native ${nBad[0].native}` : ''));
    } else t.skip('contrast-color vs native', 'no native contrast-color()');
    const cmWant = [[179, 34, 34], [0, 255, 255], [0, 0, 0], [255, 255, 255], [102, 204, 0]];
    const cmBad = r.cm.filter((x, i) => !eq(x.got, cmWant[i]));
    t.ok('device-cmyk', !cmBad.length, r.cm.map(x => `${x.v} → ${x.got}`).join('; '));
    t.ok('color-scheme flag', r.flags.join() === '20px,20px,10px,10px', r.flags.join());
  },
};
