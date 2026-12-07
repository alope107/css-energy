// verdict.js — the one pass/fail format every check prints (shared/README.md#passfail; verdict.py is the same in
// Python). One line per check, `PASS name: detail` or `FAIL name: detail`, then a last line `PASS n/n` (exit 0) or
// `FAIL k of n: names` (exit 1). A harness that crashes prints `FAIL harness: <stack>` and exits 2.
//   const V = require('../../shared/js/verdict.js')();
//   V.ok('walk', dist > 100, `forward ${dist}`);
//   ...
//   V.done();                       // or main().then(V.done, V.crash)
// The exit status is the verdict; logged.sh needs no -p for a harness that uses this.
module.exports = function verdict() {
  const fails = []; let n = 0;
  const ok = (name, cond, detail = '') => {
    n++; console.log(`${cond ? 'PASS' : 'FAIL'} ${name}${detail ? ': ' + detail : ''}`);
    if (!cond) fails.push(name);
    return !!cond;
  };
  const summary = () => fails.length
    ? `FAIL ${fails.length} of ${n}: ${fails.slice(0, 10).join(', ')}${fails.length > 10 ? ', …' : ''}` : `PASS ${n}/${n}`;
  const done = () => { console.log(summary()); process.exit(fails.length ? 1 : 0); };
  const crash = e => { console.log(`FAIL harness: ${e && e.stack || e}`); process.exit(2); };
  return { ok, done, crash, summary, get failed() { return fails.length; }, get count() { return n; } };
};
module.exports.PASS_RE = '^PASS ([0-9]+)/\\1$';
