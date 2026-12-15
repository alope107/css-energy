// Linking every polyfill at once must change nothing on elements that use none of them: every computed property
// (custom properties aside) of every element equals the page without the polyfills, UA styles of form controls
// and your own :where() rules included. Run with the native paths too (NATIVE=1) and stripped (the default).
module.exports = {
  page: 'pages/inert.html',
  async check(t) {
    const snap = () => t.eval(() => [...document.querySelectorAll('#m, #m *')].map(e => {
      const cs = getComputedStyle(e), o = {};
      for (const p of cs) if (!p.startsWith('--')) o[p] = cs.getPropertyValue(p);
      return [e.tagName.toLowerCase() + (e.className ? '.' + e.className : ''), o];
    }));
    const kids = await t.eval(() => [...document.querySelectorAll('#child, #child *')].map(e => { const c = getComputedStyle(e);
      return [e.tagName, c.clipPath, c.borderTopLeftRadius, c.backgroundImage, c.blockSize]; }));
    const parent = await t.eval(() => { const c = getComputedStyle(document.getElementById('shaped')); return [c.clipPath !== 'none' || c.borderTopLeftRadius !== '0px', c.backgroundImage !== 'none']; });
    t.ok('set on a parent: applies there', parent.every(Boolean), JSON.stringify(parent));
    t.ok('set on a parent: nothing leaks to children', kids.every(([tag, clip, r, bg]) => clip === 'none' && bg === 'none' && (tag === 'BUTTON' || r === '0px')),
      JSON.stringify(kids));
    const withPf = await snap();
    await t.page.goto('http://pf.test/test/pages/inert-bare.html');
    const bare = await snap();
    const diffs = [];
    // Firefox has no if(), so text-effects.css sets paint-order: stroke fill on every HTML element there; with no
    // stroke it paints nothing differently (and Firefox keeps text-shadow under it).
    const exempt = p => t.engine === 'firefox' && p === 'paint-order';
    withPf.forEach(([tag, o], i) => { for (const p in o) if (o[p] !== bare[i][1][p] && !exempt(p)) diffs.push(`${tag} ${p}: ${bare[i][1][p]} → ${o[p]}`); });
    t.ok('no computed style changes on plain elements', !diffs.length, diffs.length ? `${diffs.length}: ${diffs.slice(0, 6).join('; ')}` : `${withPf.length} elements`);
  },
};
