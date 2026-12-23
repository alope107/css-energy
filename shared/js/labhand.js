// labhand.js: a touch check that someone's own fingers do, on a real phone, and the harness judges. On every phone that has the
// device lab's page open (`make lab`: ../README.md#device-lab) it says what to do, one thing at a time, and records what the browser told
// the page and what the page showed on every frame. PASS: in every frame each pointer of the page was on, and where, as the page was told
// its own finger was, at that frame's time or since (../android/page.js's rule: the emulator's checks go by it too); no touch was taken
// away (touchcancel); and as many fingers were down at once as the thing takes.
//   require('…/shared/js/labhand.js')({page: 'out/cascade.html',
//     pointers: [{is: id => …, at: '<js: [x, y]>'}, …], read: () => () => [[dx, dy] | null, …],       as page.js's open(): is it this pointer's (the
//                                                       touched element's id); its origin, page px; what the page shows of each, from there
//     asks: {name: ['what to do', seconds from the first touch, fingers at once], …}});      the command line picks some: name,name
const L = require('./lab.js'), { follows, told } = require('../android/page.js');
module.exports = function byHand({ page, pointers, read, asks }) {
  const V = require('./verdict.js')(), only = process.argv[2] && process.argv[2].split(',');
  return (async () => {
    const b = await L.launch({ fingers: true });
    try {
      const p = await b.newPage({ viewport: null }); await p.goto(page);
      for (const [name, [say, seconds = 6, fingers = 1]] of Object.entries(asks)) {
        if (only && !only.includes(name)) continue;
        let r; try { r = await p.ask(say, { seconds, read }); } catch (e) { V.ok(name, false, e.message); continue; }
        // (the origins after it: the phone may have been turned to do it)
        const at = await p.evaluate(js => js.map(x => (0, eval)(x)), pointers.map(q => q.at)), f = follows(r, pointers.map((q, i) => ({ ...q, at: at[i] })), 2.5);
        const t = L.tally(r), lost = t.n('touchcancel'), ok = f.ok && !lost && t.most >= fingers;
        V.ok(name, ok, `${t.most < fingers ? `ONLY ${t.most} finger(s) at once, not ${fingers}; ` : ''}${L.touches(r)}; ${f.say}`); if (!ok) console.log('  told: ' + told(r.log));
      }
    } finally { await b.close(); }
  })().then(V.done, V.crash);
};
