// d3-css/tools/check.js: the gallery's geometry against the numbers d3 would compute, pass/fail
// (shared/README.md#passfail). Usage: node tools/check.js [index.html]
// Reads used values of the marks' pseudo-elements (getComputedStyle on an absolutely positioned box gives its used
// inset and size in px) and compares them with the data in the markup.
const path = require('path');
const B = require('../../shared/js/browser.js').profile('physics');
const V = require('../../shared/js/verdict.js')();

const near = (a, b, tol) => Math.abs(a - b) <= tol;
const fmt = x => (Math.round(x * 100) / 100).toString();

async function main() {
  const page = path.resolve(process.argv[2] || path.join(__dirname, '..', 'index.html'));
  const browser = await B.launch();
  const p = await browser.newPage({ viewport: { width: 900, height: 900 } });
  const errors = [];
  p.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  p.on('pageerror', e => errors.push(String(e)));
  await p.goto(B.fileUrl ? B.fileUrl(page) : 'file://' + page);
  await p.waitForTimeout(300);

  // helpers that run in the page
  await p.evaluate(() => {
    window.px = v => parseFloat(v);
    window.st = (e, ps) => getComputedStyle(e, ps || null);
    window.num = (e, ps, k) => parseFloat(getComputedStyle(e, ps || null).getPropertyValue(k));
    window.fig = sel => document.querySelector(sel);
    window.plot = f => { const s = getComputedStyle(f.querySelector(':scope > ol, :scope > ul'));
      return { pw: parseFloat(s.getPropertyValue('--d3-pw')), ph: parseFloat(s.getPropertyValue('--d3-ph')),
               ml: parseFloat(getComputedStyle(f).getPropertyValue('--ml')), mt: parseFloat(getComputedStyle(f).getPropertyValue('--mt')) }; };
  });

  // --- nice domains and ticks (d3.scaleLinear().domain([0, max]).nice(); ticks(5)) ---
  const axes = await p.evaluate(() => ['.d3.bar', '.d3.line', '.d3.area', '.d3.scatter', '.d3.calendar'].flatMap(sel =>
    [...fig(sel).querySelectorAll('.axis')].map(a => ({ sel: sel + ' ' + a.className,
      top: num(a, '::before', '--d3-top'), step: num(a, '::before', '--d3-step'), nt: num(a, '::before', '--d3-nt'),
      g: num(a, '::before', '--d3-g'), reset: st(a, '::before').counterReset }))));
  const want = { '.d3.bar axis y': [30, 5], '.d3.line axis y': [50, 10], '.d3.area axis y': [60000, 20000],
    '.d3.scatter axis y': [10, 2], '.d3.scatter axis x': [10, 2], '.d3.calendar axis y': [20, 5] };
  for (const a of axes) {
    const [top, step] = want[a.sel];
    V.ok(`nice ${a.sel}`, near(a.top, top, 1e-6 * top) && near(a.step, step, 1e-9 * top),
      `domain [0, ${a.top}] step ${a.step} (want [0, ${top}] step ${step})`);
  }
  const bar = axes.find(a => a.sel === '.d3.bar axis y');
  V.ok('tick labels bar', /i3 15 f3 0/.test(bar.reset) && /i6 30 f6 0/.test(bar.reset), bar.reset.slice(0, 60) + '…');
  const area = axes.find(a => a.sel === '.d3.area axis y');
  V.ok('tick labels area in k', area.g === 1 && /i2 40 f2 0/.test(area.reset), `g ${area.g}, ${area.reset.slice(0, 40)}…`);

  // --- bars: height = ph * v / niceMax ---
  const barCheck = async (label, key) => {
    const r = await p.evaluate(key => { const f = fig('.d3.bar'), P = plot(f), top = num(f.querySelector('.axis'), '::before', '--d3-top');
      return [...f.querySelectorAll('li')].map(li => ({ v: +li.dataset[key], h: px(st(li, '::before').height), x: li.getBoundingClientRect().x,
        exp: P.ph * +li.dataset[key] / top })); }, key);
    const bad = r.filter(b => !near(b.h, b.exp, 0.5));
    V.ok(label, !bad.length, bad.length ? bad.map(b => `v ${b.v}: ${fmt(b.h)} want ${fmt(b.exp)}`).join('; ') : `${r.length} bars, heights ph·v/max ±0.5px`);
    return r;
  };
  await barCheck('bar heights', 'v');

  // --- line: each segment starts at the previous point ---
  const seg = await p.evaluate(() => { const f = fig('.d3.line'), P = plot(f), out = [];
    const top = num(f.querySelector('.axis'), '::before', '--d3-top');
    for (const ol of f.querySelectorAll('ol')) {
      const lis = [...ol.children], n = lis.length;
      lis.forEach((li, i) => { if (!i) return; const s = st(li, '::before'), v0 = +lis[i - 1].dataset.v;
        out.push({ left: px(s.left), top: px(s.top), x0: P.ml + P.pw * (i - 1) / (n - 1), y0: P.mt + P.ph - P.ph * v0 / top - P.ph }); });
    }
    return out; });
  const segBad = seg.filter(s => !near(s.left, s.x0, 0.5) || !near(s.top, s.y0, 0.5));
  V.ok('line segments chain', !segBad.length, segBad.length ? `${segBad.length} of ${seg.length} off, e.g. ${JSON.stringify(segBad[0])}` : `${seg.length} segments start at the previous point ±0.5px`);

  // --- scatter: dots at (x, y) on both nice axes ---
  const sc = await p.evaluate(() => { const f = fig('.d3.scatter'), P = plot(f);
    return [...f.querySelectorAll('li')].map(li => { const s = st(li, '::after');
      return { cx: px(s.left) + 6, cy: px(s.top) + 6, ex: P.ml + P.pw * li.dataset.x / 10, ey: P.mt + P.ph - P.ph * li.dataset.v / 10 }; }); });
  const scBad = sc.filter(d => !near(d.cx, d.ex, 0.5) || !near(d.cy, d.ey, 0.5));
  V.ok('scatter positions', !scBad.length, scBad.length ? JSON.stringify(scBad[0]) : `${sc.length} dots ±0.5px`);

  // --- pie: start angle = running total / total ---
  for (const sel of ['.d3.pie:not(.donut)', '.d3.donut']) {
    const pie = await p.evaluate(sel => { const lis = [...fig(sel).querySelectorAll('li')];
      const tot = lis.reduce((a, li) => a + +li.dataset.v, 0); let acc = 0;
      return lis.map(li => { const a0 = num(li.querySelector('i'), '::before', '--d3-a0'), a1 = num(li.querySelector('i'), '::before', '--d3-a1');
        const r = { a0, a1, e0: acc / tot, e1: (acc + +li.dataset.v) / tot }; acc += +li.dataset.v; return r; }); }, sel);
    const pBad = pie.filter(s => !near(s.a0, s.e0, 2e-3) || !near(s.a1, s.e1, 2e-3));
    V.ok(`pie angles ${sel}`, !pBad.length, pBad.length ? JSON.stringify(pBad[0]) : `${pie.length} slices, angles ±0.002 turn`);
  }

  // --- partition: widths proportional to subtree sums ---
  const ice = await p.evaluate(() => { const f = fig('.d3.icicle'), out = [];
    const sum = li => li.querySelector(':scope > ol') ? [...li.querySelectorAll(':scope > ol > li')].reduce((a, c) => a + sum(c), 0) : +li.dataset.v;
    const root = f.querySelector(':scope > ol > li'), W = root.getBoundingClientRect().width, T = sum(root);
    for (const li of f.querySelectorAll('li')) out.push({ label: li.dataset.label, w: li.getBoundingClientRect().width, e: W * sum(li) / T });
    return out; });
  const iBad = ice.filter(c => !near(c.w, c.e, 0.5));
  V.ok('partition widths', !iBad.length, iBad.length ? iBad.slice(0, 3).map(c => `${c.label} ${fmt(c.w)} want ${fmt(c.e)}`).join('; ') : `${ice.length} cells ∝ subtree sum ±0.5px`);

  // --- tree: every link runs from its parent's node to its own ---
  const tr = await p.evaluate(() => { const f = fig('.d3.tree'), out = [], fx = f.getBoundingClientRect(), K = fx.width;
    for (const li of f.querySelectorAll('ul ul > li')) {
      const s = st(li, '::before'), me = li.querySelector(':scope > span').getBoundingClientRect();
      const par = li.parentElement.closest('li').querySelector(':scope > span').getBoundingClientRect();
      const left = px(s.left), w = px(s.width), top = px(s.top), h = px(s.height);
      out.push({ px: left + K, pe: par.x + par.width / 2 - fx.x, cx: left + w - K, ce: me.x + me.width / 2 - fx.x,
                 y0: top, y0e: par.bottom - fx.y, y1: top + h, y1e: me.top - fx.y });
    }
    return out; });
  const tBad = tr.filter(l => !near(l.px, l.pe, 0.5) || !near(l.cx, l.ce, 0.5) || !near(l.y0, l.y0e, 0.5) || !near(l.y1, l.y1e, 0.5));
  V.ok('tree links', !tBad.length, tBad.length ? `${tBad.length} of ${tr.length}: ${JSON.stringify(tBad[0])}` : `${tr.length} links parent → child ±0.5px`);

  // --- calendar: colour position = v / niceMax ---
  const cal = await p.evaluate(() => { const f = fig('.d3.calendar'), cell = 11, G = 20000;
    return [...f.querySelectorAll('li')].map(li => ({ v: +li.dataset.v, f: (G + cell - px(st(li, '::before').width)) / G })); });
  const cBad = cal.filter(c => !near(c.f, c.v / 20, 1e-3));
  V.ok('calendar colours', !cBad.length, cBad.length ? JSON.stringify(cBad[0]) : `${cal.length} days, ramp position v/max ±0.001`);

  // --- transition to data-v2, then sort ---
  await p.check('#bar-v2');
  await p.waitForTimeout(1300);
  await barCheck('bar heights after transition to data-v2', 'v2');
  await p.check('#bar-sort');
  await p.waitForTimeout(100);
  const sorted = await p.evaluate(() => [...fig('.d3.bar').querySelectorAll('li')].map(li => ({ v: +li.dataset.v2, x: li.getBoundingClientRect().x }))
    .sort((a, b) => a.x - b.x).map(b => b.v));
  V.ok('sort', sorted.every((v, i) => !i || sorted[i - 1] >= v), sorted.join(' '));

  // --- responsive: a narrower page rescales everything ---
  await p.setViewportSize({ width: 480, height: 900 });
  await p.waitForTimeout(200);
  await barCheck('bar heights at 480px', 'v2');
  const segN = await p.evaluate(() => { const f = fig('.d3.line'), P = plot(f), lis = [...f.querySelector('ol').children];
    return lis.slice(1).map((li, i) => Math.abs(px(st(li, '::before').left) - (P.ml + P.pw * i / (lis.length - 1)))).reduce((a, b) => Math.max(a, b), 0); });
  V.ok('line at 480px', segN <= 0.5, `worst segment start off by ${fmt(segN)}px`);

  V.ok('no console errors', !errors.length, errors.slice(0, 3).join(' | '));
  await browser.close();
}
main().then(V.done, V.crash);
