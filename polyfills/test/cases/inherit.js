// inherit(): depth to 120 levels (no limit), a multiplicative chain, partial chains; toggle() by if() and by the
// container-query pattern; a second toggle channel cycling 3 values through an unrelated marked element.
module.exports = {
  page: 'pages/inherit.html',
  async check(t) {
    const r = await t.eval(() => {
      const cs = (el, p) => getComputedStyle(el).getPropertyValue(p).trim();
      const out = { depth: [], scale: [], parity: [] };
      let el = document.querySelector('#deep > .n'), d = 1;
      while (el) { out.depth.push([+cs(el, '--depth'), d]); out.scale.push([+cs(el, '--scale'), 0.5 ** d]); el = el.querySelector(':scope > .n'); d++; }
      out.deepest = cs(document.getElementById('deepest'), '--depth');
      out.card = cs(document.getElementById('card5'), '--hue');
      out.ifStyles = ['a1', 'a2', 'a3', 'a4'].map(i => getComputedStyle(document.getElementById(i)).fontStyle);
      out.cqStyles = ['c1', 'c2', 'c3', 'c4'].map(i => getComputedStyle(document.getElementById(i)).fontStyle);
      out.idx = ['a1', 'a2', 'a3', 'a4'].map(i => cs(document.getElementById(i), '--toggle-index'));
      out.ul = ['u1', 'u2', 'u3', 'u4'].map(i => cs(document.getElementById(i), '--toggle-2-index'));
      out.ulStyle = ['u1', 'u2', 'u3', 'u4'].map(i => getComputedStyle(document.getElementById(i)).listStyleType);
      return out;
    });
    const badD = r.depth.filter(([a, b]) => a !== b);
    t.ok('depth 1..120', r.depth.length === 120 && !badD.length, badD.length ? `wrong at ${badD.slice(0, 3)}` : `${r.depth.length} levels`);
    t.ok('deepest', r.deepest === '121', r.deepest);
    // getComputedStyle serializes about 6 decimals: compare to 1e-6 absolute
    const badS = r.scale.filter(([a, b]) => Math.abs(a - b) > 1e-6);
    t.ok('scale 0.5^d', !badS.length, badS.length ? `wrong at ${JSON.stringify(badS.slice(0, 2))}` : 'ok');
    t.ok('hue chain', r.card === '150', `card5 hue ${r.card} (5 levels × 30)`);
    t.ok('toggle index', r.idx.join() === '0,1,0,1', r.idx.join());
    t.ok('toggle by container query', r.cqStyles.join() === 'italic,normal,italic,normal', r.cqStyles.join());
    if (await t.has('width', 'if(style(--x: 1): 1px; else: 2px)')) t.ok('toggle by if()', r.ifStyles.join() === 'italic,normal,italic,normal', r.ifStyles.join());
    else t.skip('toggle by if()', 'no if() in this engine');
    t.ok('second channel', r.ul.join() === '0,1,2,0', r.ul.join());
    if (await t.has('width', 'if(style(--x: 1): 1px; else: 2px)')) t.ok('list markers', r.ulStyle.join() === 'disc,circle,square,disc', r.ulStyle.join());
  },
};
