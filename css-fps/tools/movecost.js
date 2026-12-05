// movecost.js page.html [ms]: style recalc per pass (median, ms) with every body awake, dropped over and around two
// floor portals (A at x -100, B at x 150, z 250: falling in, bonking the rims, bobbing), for ab.js:
//   node ../shared/js/ab.js -p movepass 'node tools/movecost.js {}' a.html b.html
const fs = require('fs'), path = require('path');
const L = require('./lib.js');
const T = require('../../shared/js/trace.js');
(async () => {
  const src = process.argv[2], ms = +(process.argv[3] || 2000);
  const page = path.join(path.dirname(src), `_move${process.pid}.html`);
  const set = (ini, k, v) => ini.replace(new RegExp(`--${k}:[^;}]*`), `--${k}:${v}`);
  const spots = [[-130, 250], [-60, 250], [-100, 300], [150, 250], [110, 210], [190, 290], [-100, 190], [150, 320], [20, 250]];
  fs.writeFileSync(page, fs.readFileSync(src, 'utf8').replace(/#INI\{[^}]*\}/, ini => {
    for (const [k, v] of Object.entries({iPAs: 1, iPAx: -100, iPAy: 0, iPAz: 250, iPBs: 1, iPBx: 150, iPBy: 0, iPBz: 250})) ini = set(ini, k, v);
    spots.forEach(([x, z], j) => { const i = j + 1; ini = set(set(set(set(ini, `ix${i}`, x), `iy${i}`, -80 - 40 * j), `iz${i}`, z), `isc${i}`, 0); });
    return ini;
  }));
  const t = await L.open(page);
  fs.unlinkSync(page);
  await t.p.waitForTimeout(300);
  const {events} = await T.record(t.p, {categories: T.CATS.timeline}, () => t.p.waitForTimeout(ms));
  const st = T.durations(events, 'UpdateLayoutTree');
  console.log(`movepass ${T.median(st).toFixed(3)} passes ${st.length}`);
  await t.b.close();
})();
