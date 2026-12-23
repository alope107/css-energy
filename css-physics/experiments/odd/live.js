// live.js page.html scene [seconds]: the live page (not stepped): presses the scene's button and logs, per second, the
// fastest body, spins at the registers' limit and bodies under the floor; then who is awake (harness only)
const {launch, open, vars, bodyInfo} = require('../../tools/lib/physics'), fs = require('fs');
(async () => {
  const [f, sc, secs = '12'] = process.argv.slice(2), N = bodyInfo(fs.readFileSync(f, 'utf8')), names = [];
  const NAMES = ['needle', 'plank', 'sheet', 'tabletop', 'pole', 'toothpick', 'domino1', 'domino2', 'domino3', 'tile', 'crumb1', 'crumb2', 'chip', 'block', 'marble', 'ball'];
  N.forEach((_, i) => { for (const k of ['X', 'Y', 'Z', 'VX', 'VY', 'VZ', 'WX', 'WY', 'WZ', 'SC']) names.push(k + i); });
  const b = await launch(), p = await open(b, f, {viewport: {width: 1100, height: 800}});
  const r = await p.locator(`#lb-${sc}`).boundingBox(); await p.mouse.move(r.x + 5, r.y + 5); await p.mouse.down(); await p.waitForTimeout(150); await p.mouse.up();
  let maxW = 0, limit = new Set(), last;
  const t0 = Date.now(), out = [];
  for (let sec = 1; sec <= +secs; sec++) {
    let top = [0, ''];
    while (Date.now() - t0 < sec * 1000) {
      const v = (await vars(p, '#LS', names)).map(Number);
      last = N.map((_, i) => v.slice(i * 10, i * 10 + 10));
      last.forEach((o, i) => { const s = Math.hypot(...o.slice(3, 6)), w = Math.max(...o.slice(6, 9).map(Math.abs)); if (s > top[0]) top = [s, NAMES[i]]; maxW = Math.max(maxW, w); if (w > 149) limit.add(NAMES[i]); });
      await p.waitForTimeout(15);
    }
    out.push(`${top[0].toFixed(0)} ${top[1]}`);
  }
  console.log(`${sc}: fastest per second (px/s): ${out.join(' | ')}\n  spin up to ${maxW.toFixed(0)} rad/s; at the limit: ${[...limit].join(', ') || 'none'}`);
  console.log(`  centre under the floor: ${last.map((o, i) => [o[1], NAMES[i]]).filter(o => o[0] > 0).map(o => `${o[1]} ${o[0].toFixed(1)} px`).join(', ') || 'none'}; awake: ${last.map((o, i) => [o[9], NAMES[i]]).filter(o => o[0] < 30.5).map(o => o[1]).join(', ') || 'none'}`);
  await p.screenshot({path: `out/live-${sc}.png`}); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
