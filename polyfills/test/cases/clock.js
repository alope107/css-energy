// clock.css: the drawn text (Unifont, against a reference span) at load and after moving every animation's clock
// forward (document.getAnimations(): the harness's stand-in for waiting).
const { PNG } = require(require('path').join(__dirname, '..', '..', 'node_modules', 'pngjs'));
const hms = (s, sec = true) => [Math.floor(s / 3600) % 24, Math.floor(s / 60) % 60, s % 60].slice(0, sec ? 3 : 2).map(n => String(n).padStart(2, '0')).join(':');
const ago = s => { const [u, d] = s < 60 ? ['second', 1] : s < 3600 ? ['minute', 60] : s < 86400 ? ['hour', 3600] : ['day', 86400];
  const v = Math.floor(s / d); return `${v} ${u}${v === 1 ? '' : 's'} ago`; };
const left = (s, days) => { s = Math.max(0, s); if (!s) return 'ended';
  const d = Math.floor(s / 86400), h = Math.floor(s / 3600) % 24 + (days ? 0 : d * 24), m = Math.floor(s / 60) % 60, x = s % 60;
  return (days ? `${d}d ${String(h).padStart(2, '0')}` : `${h}`) + `:${String(m).padStart(2, '0')}:${String(x).padStart(2, '0')} left`; };
const CASES = t => [['c1', hms(49510 + t)], ['c2', hms((86395 + t) % 86400)], ['c3', hms(3600 + t, false)],
  ['a1', ago(t)], ['a2', ago(59 + t)], ['a3', ago(3590 + t)], ['a4', ago(90000 + t)],
  ['d1', left(7985 - t)], ['d2', left(100000 - t, true)], ['d3', left(5 - t)]];
module.exports = {
  page: 'pages/clock.html',
  async check(t) {
    const ct = () => t.eval(() => +getComputedStyle(document.getElementById('c1')).getPropertyValue('--_wt'));
    const t0 = await ct(); await t.page.waitForTimeout(2200); const t1 = await ct();
    t.ok('ticks in real time', t1 - t0 >= 2 && t1 - t0 <= 3, `${t0} → ${t1} in 2.2 s`);
    for (const secs of [0, 7, 3725]) {
      await t.eval(s => { for (const a of document.getAnimations()) { a.pause(); a.currentTime = s * 1000 + 100; } }, secs);
      const bad = [];
      for (const [id, want] of CASES(secs)) {
        await t.eval(([id, want]) => { const e = document.getElementById(id), r = document.createElement('span');
          r.id = 'ref'; r.textContent = want; r.style.cssText = 'position: fixed; left: 400px; top: 300px; white-space: pre';
          document.body.append(r); e.style.cssText += '; position: fixed; left: 400px; top: 340px; display: inline-block'; }, [id, want]);
        // not t.shot: its animations: 'disabled' fast-forwards finite animations, the clock to its tenth day
        const shot = async sel => PNG.sync.read(await t.page.locator(sel).screenshot({ animations: 'allow' }));
        const [a, b] = [await shot('#' + id), await shot('#ref')];
        await t.eval(id => { document.getElementById('ref').remove(); const e = document.getElementById(id); e.style.position = e.style.left = e.style.top = e.style.display = ''; }, id);
        if (t.diff(a, b, 24) > 0) bad.push(`${id} want "${want}" (${a.width} vs ${b.width} px)`);
      }
      t.ok(`after ${secs} s`, !bad.length, bad.join('; ') || `${CASES(secs).length} labels`);
    }
  },
};
