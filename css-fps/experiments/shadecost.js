// shadecost.js page.html: style recalc per pass (median, ms) with every body moving under the island, for ab.js
// (harness only). The page's start state is rewritten: bodies 1-9 start awake in a 3 x 3 grid under the island
// (gen.py PLATS[3]: centre 300,120, bottom 146), thrown outward and up, so they fly through its shade and its edge, hit
// the floor and the walls and tumble. MODE=walk instead holds the up arrow from the normal start (only the player moves).
//   WRITE=out/drop.html node experiments/shadecost.js page.html: only write the rewritten page (for tools/restyled.js)
//   node ../shared/js/ab.js -r 10 -p shadepass 'node experiments/shadecost.js {}' out/a.html out/b.html
const fs = require('fs'), path = require('path');
const L = require('../tools/lib.js');
const T = require('../../shared/js/trace.js');
(async () => {
  const src = process.argv[2], ms = +(process.argv[3] || 2000), walk = process.env.MODE === 'walk';
  let html = fs.readFileSync(src, 'utf8');
  if (!walk) {
    html = html.replace(/#INI\{[^}]*\}/, ini => {
      for (let i = 1; i <= 9; i++) {
        const gx = (i - 1) % 3 - 1, gz = Math.floor((i - 1) / 3) - 1;
        const set = (k, v) => { ini = ini.replace(new RegExp(`--${k}${i}:[^;}]*`), `--${k}${i}:${v}`); };
        set('ix', 300 + 60 * gx); set('iy', -80); set('iz', 120 + 60 * gz);
        set('ivx', 260 * gx + 40 * (i % 2)); set('ivy', -250 - 30 * (i % 3)); set('ivz', 260 * gz - 40 * (i % 2));
        set('iwx', 2 * gz); set('iwz', -2 * gx); set('isc', 0);
      }
      return ini;
    });
  }
  const page = path.join(path.dirname(src), `_shade${process.pid}.html`);
  fs.writeFileSync(page, html);
  if (process.env.WRITE) { fs.renameSync(page, process.env.WRITE); return; }    // WRITE=out.html: only write the page
  const t = await L.open(page, {viewport: {width: 1280, height: 720}});
  await t.p.mouse.move(640, 360);
  if (walk) await t.p.waitForTimeout(2500);
  const {events} = await T.record(t.p, {categories: T.CATS.timeline}, () => walk ? L.hold(t, 'ArrowUp', ms) : t.p.waitForTimeout(ms));
  const st = T.durations(events, 'UpdateLayoutTree');
  const sum = st.reduce((a, b) => a + b, 0);
  console.log(`shadepass ${T.median(st).toFixed(3)} passes ${st.length} styletotal ${sum.toFixed(0)}`);
  await t.b.close();
  fs.unlinkSync(page);
})();
