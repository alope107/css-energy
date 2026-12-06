// composited.js page.html: which CSS animations run on the compositor, and why the others don't (trace 'Animation' events)
const L = require('../tools/lib.js');
const T = require('../../shared/js/trace.js');
(async () => {
  const t = await L.open(process.argv[2]);
  const {events} = await T.record(t.p, {categories: 'blink.animations,devtools.timeline,disabled-by-default-devtools.timeline'}, () => t.p.waitForTimeout(2500));
  const seen = {};
  for (const e of events) {
    if (e.name !== 'Animation') continue;
    const d = (e.args && (e.args.data || e.args)) || {};
    const k = `${d.name || d.displayName || '?'} composite=${d.compositeFailed ?? ''} ${JSON.stringify(d.unsupportedProperties || '')}`;
    seen[k] = (seen[k] || 0) + 1;
  }
  for (const [k, n] of Object.entries(seen).sort((a, b) => b[1] - a[1]).slice(0, 30)) console.log(String(n).padStart(5), k);
  await t.b.close();
})();
