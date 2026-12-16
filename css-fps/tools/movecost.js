// movecost.js page.html [ms]: style recalc per pass (median, ms) with every body awake, dropped over and around two
// floor portals (A at x -100, B at x 150, z 250: falling in, bonking the rims, bobbing), for ab.js:
//   node ../shared/js/ab.js -p movepass 'node tools/movecost.js {}' a.html b.html
const L = require('./lib.js');
const T = require('../../shared/js/trace.js');
(async () => {
  const src = process.argv[2], ms = +(process.argv[3] || 2000);
  const spots = [[-130, 250], [-60, 250], [-100, 300], [150, 250], [110, 210], [190, 290], [-100, 190], [150, 320], [20, 250]];
  const ini = {iPAs: 1, iPAx: -100, iPAy: 0, iPAz: 250, iPBs: 1, iPBx: 150, iPBy: 0, iPBz: 250};
  const nb = require('fs').readFileSync(src, 'utf8').match(/#INI\{[^}]*\}/)[0].match(/--ix\d+:/g).length - 1;  // (the page's bodies)
  spots.slice(0, nb).forEach(([x, z], j) => Object.assign(ini, {[`ix${j + 1}`]: x, [`iy${j + 1}`]: -80 - 40 * j, [`iz${j + 1}`]: z, [`isc${j + 1}`]: 0}));
  const t = await L.openAt(src, ini);
  await t.p.waitForTimeout(300);
  const {events} = await T.record(t.p, {categories: T.CATS.timeline}, () => t.p.waitForTimeout(ms));
  const st = T.durations(events, 'UpdateLayoutTree');
  console.log(`movepass ${T.median(st).toFixed(3)} passes ${st.length}`);
  await t.b.close();
})();
