// block-step-size rounds 3 lines (60px) up to 75px and centres the content (Chrome only: calc-size()); fit-content()
// between min-content and the length; stretch fills the 400px container minus the margins.
module.exports = {
  page: 'pages/sizing.html',
  async check(t) {
    const r = await t.eval(() => {
      const box = id => document.getElementById(id).getBoundingClientRect();
      const span = document.getElementById('bcs').getClientRects();
      return { bs: box('bs').height, bc: box('bc').height, b0: box('b0').height, firstLine: span[0].top - box('bc').top,
        f1: box('f1').width, f2: box('f2').width, f3: box('f3').width, f0: box('f0').width, st: box('st').width,
        shortW: (() => { const s = document.createElement('span'); s.textContent = 'short'; document.body.append(s); const w = s.getBoundingClientRect().width; s.remove(); return w; })(),
        unbW: (() => { const s = document.createElement('span'); s.textContent = 'unbreakable'; document.body.append(s); const w = s.getBoundingClientRect().width; s.remove(); return w; })() };
    });
    if (await t.has('block-size', 'calc-size(auto, size)')) {
      t.ok('block-step rounds up', r.b0 === 60 && r.bs === 75, `plain ${r.b0}px, stepped ${r.bs}px`);
      t.ok('block-step-align: center', r.bc === 75 && Math.abs(r.firstLine - 7.5) <= 0.5, `first line at +${r.firstLine}`);
    } else t.ok('no calc-size: unchanged', r.bs === r.b0, `${r.bs}px`);
    t.ok('fit-content(150px) of long text', r.f1 === 150, `${r.f1}px`);
    t.ok('fit-content(150px) of short text', Math.abs(r.f2 - r.shortW) < 1, `${r.f2}px (max-content ${r.shortW.toFixed(1)})`);
    t.ok('fit-content(5px): min-content', Math.abs(r.f3 - r.unbW) < 1, `${r.f3}px (min-content ${r.unbW.toFixed(1)})`);
    t.ok('plain block untouched', r.f0 === 400, `${r.f0}px`);
    t.ok('stretch', r.st === 380, `${r.st}px`);
  },
};
