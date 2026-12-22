// verdict.js — the one pass/fail format every check prints (shared/README.md#passfail; verdict.py is the same in
// Python). One line per check, `PASS name: detail` or `FAIL name: detail`, then a last line `PASS n/n` (exit 0) or
// `FAIL k of n: names` (exit 1). A harness that crashes prints `FAIL harness: <stack>` and exits 2.
//   const V = require('../../shared/js/verdict.js')();
//   V.ok('walk', dist > 100, `forward ${dist}`);
//   ...
//   V.done();                       // or main().then(V.done, V.crash)
// No case at all is a failure, `FAIL 0 of 0: nothing was checked` (a name that matches no program, an empty folder).
// The exit status is the verdict; logged.sh needs no -p for a harness that uses this.
// Stopped (SIGTERM, SIGHUP: `timeout`, a closed terminal), it says so and exits 2 s later. Playwright closes its browsers
// on those signals and leaves the process running: the next check opened another, and `timeout` never ended.
// verdict({ quiet: true }) prints only the failures and the last line (for checks with hundreds of cases).
// V.inOrder(): for checks that finish out of order (shards): put(i, name, cond, detail, more) prints result i once
// 0..i-1 have printed, `more` (lines, e.g. what a failure got) after its own line.
module.exports = function verdict({ quiet = false } = {}) {
  const fails = []; let n = 0, stopped = false;
  const stop = sig => {
    if (stopped) return; stopped = true;
    console.log(`FAIL harness: stopped by ${sig} after ${n} result${n === 1 ? '' : 's'}`);
    setTimeout(() => process.exit(128 + require('os').constants.signals[sig]), 2000);     // (time for the browsers to close)
  };
  for (const s of ['SIGTERM', 'SIGHUP']) process.on(s, stop);
  const ok = (name, cond, detail = '') => {
    if (stopped) return !!cond;     // (what the closing browser fails isn't a result)
    n++;
    if (!cond || !quiet) console.log(`${cond ? 'PASS' : 'FAIL'} ${name}${detail ? ': ' + detail : ''}`);
    if (!cond) fails.push(name);
    return !!cond;
  };
  const inOrder = () => {
    const held = []; let next = 0;
    return (i, name, cond, detail, more) => {
      held[i] = [name, cond, detail, more];
      for (; held[next]; next++) { const [a, b, c, d] = held[next]; ok(a, b, c); if (d) console.log(d); }
    };
  };
  const summary = () => !n ? 'FAIL 0 of 0: nothing was checked' : fails.length
    ? `FAIL ${fails.length} of ${n}: ${fails.slice(0, 10).join(', ')}${fails.length > 10 ? ', …' : ''}` : `PASS ${n}/${n}`;
  const done = () => { if (stopped) return; console.log(summary()); process.exit(fails.length || !n ? 1 : 0); };
  const crash = e => { if (stopped) return; console.log(`FAIL harness: ${e && e.stack || e}`); process.exit(2); };
  return { ok, inOrder, done, crash, summary, get failed() { return fails.length; }, get count() { return n; } };
};
module.exports.PASS_RE = '^PASS ([1-9][0-9]*)/\\1$';
