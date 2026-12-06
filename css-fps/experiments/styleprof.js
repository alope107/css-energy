// styleprof.js page.html: self time of the trace events inside style passes while walking (which parts of a style
// recalc cost: rule matching, cascade, custom properties, container queries...), per pass
const L = require('../tools/lib.js');
const T = require('../../shared/js/trace.js');
(async () => {
  const t = await L.open(process.argv[2]);
  await t.p.waitForTimeout(2500);
  const cats = T.CATS.frames + ',disabled-by-default-blink.debug,blink.debug,disabled-by-default-blink_style';
  const {events} = await T.record(t.p, {categories: cats}, () => process.env.IDLE ? t.p.waitForTimeout(1500) : L.hold(t, 'ArrowUp', 1500));
  const passes = T.durations(events, 'UpdateLayoutTree').length;
  const rows = T.selfTime(events).sort((a, b) => b[2] - a[2]).slice(0, 30);
  console.log('passes', passes);
  for (const [n, tot, self, c] of rows) console.log(`${(self / passes).toFixed(3).padStart(8)} self ${(tot / passes).toFixed(3).padStart(8)} tot ms/pass ${(c / passes).toFixed(1).padStart(7)}/pass  ${n}`);
  if (process.env.SAVE) T.saveTrace(events, process.env.SAVE);
  await t.b.close();
})();
