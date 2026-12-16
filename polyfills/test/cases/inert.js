// Linking every polyfill at once must change nothing on elements that use none of them: every computed property
// (custom properties aside) of every element equals the page without the polyfills, UA styles of form controls
// and your own :where() rules included. Run with the native paths too (NATIVE=1) and stripped (the default).
module.exports = {
  page: 'pages/inert.html',
  async check(t) {
    // Internal names are global when files are linked together: one file's registered --_x breaks another's.
    // Sharing is allowed only where a file reads another's on purpose (chart reads format's content, quiz reads
    // reduce's anchor, functions reads color's light/dark flag) or where the name is an anchor name.
    const fs = require('fs'), path = require('path'), dir = path.join(__dirname, '../../src');
    const shared = new Set(['--_fc', '--_rs', '--_ld', '--_cc']), owners = {};
    for (const f of fs.readdirSync(dir).filter(f => f.endsWith('.css')))
      for (const n of new Set(fs.readFileSync(path.join(dir, f), 'utf8').match(/--_[A-Za-z0-9_-]+/g) || []))
        (owners[n] ??= []).push(f);
    const clash = Object.entries(owners).filter(([n, fs]) => fs.length > 1 && !shared.has(n)).map(([n, fs]) => `${n}: ${fs.join(', ')}`);
    t.ok('no internal name in two files', !clash.length, clash.join('; ') || `${Object.keys(owners).length} names`);
    const snap = () => t.eval(() => [...document.querySelectorAll('#m, #m *')].map(e => {
      const cs = getComputedStyle(e), o = {};
      for (const p of cs) if (!p.startsWith('--')) o[p] = cs.getPropertyValue(p);
      return [e.tagName.toLowerCase() + (e.className ? '.' + e.className : ''), o];
    }));
    const kids = await t.eval(() => [...document.querySelectorAll('#child, #child *')].map(e => { const c = getComputedStyle(e);
      return [e.tagName, c.clipPath, c.borderTopLeftRadius, c.backgroundImage, c.blockSize]; }));
    const parent = await t.eval(() => { const c = getComputedStyle(document.getElementById('shaped')); return [c.clipPath !== 'none' || c.borderTopLeftRadius !== '0px']; });
    t.ok('set on a parent: applies there', parent.every(Boolean), JSON.stringify(parent));
    t.ok('set on a parent: nothing leaks to children', kids.every(([tag, clip, r, bg]) => clip === 'none' && bg === 'none' && (tag === 'BUTTON' || r === '0px')),
      JSON.stringify(kids));
    const withPf = await snap();
    await t.page.goto('http://pf.test/test/pages/inert-bare.html');
    const bare = await snap();
    const diffs = [];
    withPf.forEach(([tag, o], i) => { for (const p in o) if (o[p] !== bare[i][1][p]) diffs.push(`${tag} ${p}: ${bare[i][1][p]} → ${o[p]}`); });
    t.ok('no computed style changes on plain elements', !diffs.length, diffs.length ? `${diffs.length}: ${diffs.slice(0, 6).join('; ')}` : `${withPf.length} elements`);
  },
};
