// The custom functions against references: OKHSL and OKHSV against culori (8-bit sRGB, ±1), the HDR spaces against
// color.js (XYZ-D65, media white = 1), and the simple ones by value. Firefox has no @function: skipped there.
const path = require('path');
const Color = require(path.join(__dirname, '..', '..', 'node_modules', 'colorjs.io')).default;
module.exports = {
  page: 'pages/functions.html',
  viewport: { width: 800, height: 600 },
  async check(t) {
    const supported = await t.eval(() => { const s = new CSSStyleSheet(); s.replaceSync('@function --f() { result: 1px; }'); return s.cssRules.length > 0; });
    if (!supported) { t.skip('all', 'no @function in this engine'); return; }
    const { converter, parse } = await import(path.join(__dirname, '..', '..', 'node_modules', 'culori', 'src', 'index.js'));
    const toRgb = converter('rgb'), toXyz = converter('xyz65');
    const cells = await t.eval(() => [...document.querySelectorAll('.c')].map(e => ({ f: e.dataset.f, a: +e.dataset.a, b: +e.dataset.b, c: +e.dataset.c, got: getComputedStyle(e).color })));
    const okBad = [], hdrBad = [];
    for (const x of cells) {
      if (x.f === 'okhsl' || x.f === 'okhsv') {
        const ref = toRgb(x.f === 'okhsl' ? { mode: 'okhsl', h: x.a, s: x.b, l: x.c } : { mode: 'okhsv', h: x.a, s: x.b, v: x.c });
        const got = toRgb(parse(x.got));
        const d = got ? Math.max(...['r', 'g', 'b'].map(k => Math.abs(Math.min(1, Math.max(0, got[k])) * 255 - Math.min(1, Math.max(0, ref[k])) * 255))) : 999;
        if (!(d <= 1.01)) okBad.push(`${x.f}(${x.a}, ${x.b}, ${x.c}) Δ${d.toFixed(2)} got ${x.got}`);
      } else {
        const space = { 'rec2100-pq': 'rec2100pq', 'rec2100-linear': 'rec2020-linear', jzazbz: 'jzazbz', jzczhz: 'jzczhz' }[x.f];
        const ref = new Color(space, [x.a, x.b, x.c]).to('xyz-d65').coords;
        const got = toXyz(parse(x.got));
        const d = got ? Math.max(...[got.x - ref[0], got.y - ref[1], got.z - ref[2]].map(Math.abs)) / Math.max(1e-3, ...ref.map(Math.abs)) : 999;
        if (!(d < 2e-3)) hdrBad.push(`${x.f}(${x.a}, ${x.b}, ${x.c}) rel ${d.toExponential(1)} got ${x.got} want xyz ${ref.map(v => v.toFixed(4))}`);
      }
    }
    const nOk = cells.filter(x => x.f.startsWith('okhs')).length, nHdr = cells.length - nOk;
    t.ok('okhsl / okhsv vs culori', !okBad.length, `${nOk - okBad.length}/${nOk}` + (okBad.length ? '; ' + okBad.slice(0, 3).join('; ') : ''));
    t.ok('rec2100 / jzazbz vs color.js', !hdrBad.length, `${nHdr - hdrBad.length}/${nHdr}` + (hdrBad.length ? '; ' + hdrBad.slice(0, 3).join('; ') : ''));
    const r = await t.eval(() => { const w = id => getComputedStyle(document.getElementById(id)).width, c = id => getComputedStyle(document.getElementById(id)).color;
      return { cm: w('cm'), mp: w('mp'), cpi: w('cpi'), fl: w('fl'), tn: w('tn'), ld1: w('ld1'), ld2: w('ld2'), mix: c('mix'), mix2: c('mix2'),
        img: getComputedStyle(document.getElementById('img')).backgroundImage, cc: c('cc'), cc2: c('cc2'), cmyk: c('cmyk') }; });
    t.ok('calc-mix', r.cm === '150px', r.cm);
    t.ok('media-progress', r.mp === '50px', `${r.mp} (800px between 400 and 1200)`);
    t.ok('container-progress', r.cpi === '50px', `${r.cpi} (300px of 600)`);
    t.ok('fluid', r.fl === '30px', r.fl);
    t.ok('to-number', r.tn === '20px', r.tn);
    t.ok('light-dark for lengths', r.ld1 === '10px' && r.ld2 === '20px', `${r.ld1} ${r.ld2}`);
    const rgb = s => toRgb(parse(s)), near = (a, b) => ['r', 'g', 'b'].every(k => Math.abs(a[k] - b[k]) < 0.01);
    t.ok('color-mix of 3', near(rgb(r.mix), { r: 0.5, g: 0.25, b: 0.25 }), r.mix);
    const m2 = parse(r.mix2);
    t.ok('color-mix under 100%: alpha', m2 && Math.abs((m2.alpha ?? 1) - 0.5) < 0.01 && near(rgb(r.mix2), { r: 0.6, g: 0, b: 0.4 }), r.mix2);
    t.ok('image()', /linear-gradient/.test(r.img) && /rgb\(1, 2, 3\)/.test(r.img), r.img.slice(0, 60));
    t.ok('contrast-color', near(rgb(r.cc), { r: 0, g: 0, b: 0 }) && near(rgb(r.cc2), { r: 1, g: 1, b: 1 }), `${r.cc} ${r.cc2}`);
    t.ok('device-cmyk', near(rgb(r.cmyk), { r: 0.7, g: 0.133, b: 0.133 }), r.cmyk);
    const s = await t.shot('#str'), px = x => [...s.data.slice((5 * s.width + x) * 4, (5 * s.width + x) * 4 + 3)];
    t.ok('stripes', px(20).join() === '255,0,0' && px(80).join() === '0,0,255', `${px(20)} | ${px(80)}`);
  },
};
