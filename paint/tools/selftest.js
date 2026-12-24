// selftest.js — checks that selftest/site reports a correct host as all PASS and lights the right test for each
// simulated host fault (serve.js --fault). ~10 s, ~4 s with SHARDS=4 (below).
//
//   node tools/selftest.js
//
// Expected:            A     B     C     D
//   correct host       PASS  PASS  PASS  PASS
//   --fault target     PASS  PASS  WAIT  PASS     (_headers matched on the rewrite target)
//   --fault strip      FAIL  WAIT  WAIT  WAIT     (Use-As-Dictionary stripped; A reads "NO DCZ")
//   --fault vary       PASS  PASS  PASS  STALE    (Vary: * dropped)
// Prints `PASS host: lights` or `FAIL host: lights` per host, then `PASS 4/4` or `FAIL k of 4: hosts`
// (../../shared/js/verdict.js); exit 1 on a failure, 2 if the harness crashed.
const path = require('path');
const V = require('../../shared/js/verdict.js')();
const { PAINT, serve, profileDir, sleep } = require('./lib.js');

const LIGHT = id => getComputedStyle(document.querySelector('#' + id + ' .v b'), '::after').content.replace(/"/g, '');
const EXPECT = {
  none:   { ta: 'PASS', tb: 'PASS', tc: 'PASS', td: 'PASS' },
  target: { ta: 'PASS', tb: 'PASS', tc: 'WAIT', td: 'PASS' },
  strip:  { ta: 'NO DCZ', tb: 'WAIT', tc: 'WAIT', td: 'WAIT' },
  vary:   { ta: 'PASS', tb: 'PASS', tc: 'PASS', td: 'STALE' },
};

// SHARDS=N checks N hosts at once (make test-selftest does), each with its own server, profile and browser; lines print in
// the order above.
//
// A dictionary can be read a little after its response has come, how long depends on the machine's load, and nothing says
// when: so a page is reloaded until its lights are as expected, for 30 s. A light that must stay WAIT is right from the
// start: a faulty host's lights count only in a look begun after the correct host's have all come on.
(async () => {
  const faults = Object.keys(EXPECT), put = V.inOrder(), on = {}; let next = 0;
  const shards = Math.max(1, Math.min(+(process.env.SHARDS || 1), faults.length));
  await Promise.all(Array.from({ length: shards }, async () => { for (let i; (i = next++) < faults.length;) put(i, faults[i], ...await host(faults[i])); }));

  async function host(fault) {
    const srv = await serve(path.join(PAINT, 'selftest', 'site'), ...(fault === 'none' ? [] : ['--fault', fault]));
    const prof = await profileDir();
    try {
      const c = await prof.ctx(), pg = c.pages()[0] || await c.newPage(), got = {};
      const lights = async (...tests) => {
        for (const t0 = Date.now(); ;) {
          const late = fault === 'none' || on[tests[0]] || Date.now() - t0 > 30000;
          await sleep(300); await pg.reload();
          for (const t of tests) got[t] = await pg.evaluate(LIGHT, t);
          if (late && (tests.every(t => got[t] === EXPECT[fault][t]) || Date.now() - t0 > 30000)) break;
        }
        if (fault === 'none') on[tests[0]] = true;
      };
      await pg.goto(srv.base + '/'); await lights('ta', 'tb', 'tc');              // the first load writes, a reload reads
      await pg.click('text=start the chain');
      for (let i = 1; i <= 3; i++) { await pg.waitForURL('**/chain/' + i); await sleep(300); await pg.click('text=next'); }
      await pg.waitForURL('**/chain/4');
      await lights('td');
      const ok = Object.keys(EXPECT[fault]).every(t => got[t] === EXPECT[fault][t]);
      await c.close();
      return [ok, `A ${got.ta}  B ${got.tb}  C ${got.tc}  D ${got.td}`];
    } finally { srv.stop(); prof.remove(); }
  }
})().then(V.done, V.crash);
