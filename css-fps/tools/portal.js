// portal.js page.html: shoot portal A onto the floor ahead, walk into it, and follow the player out of B
const L = require('./lib.js');
const NM = ['X0', 'Y0', 'Z0', 'VX0', 'VY0', 'VZ0', 'yt', 'SC0', 'PAs', 'PAx', 'PAz', 'PBs'];
const r1 = v => Math.round(v * 10) / 10;
(async () => {
  const t = await L.openAt(process.argv[2], L.TWO);     // (the game starts with no portals since 2026-12-16: the lab's old pair)
  await t.p.waitForTimeout(1500);
  await L.gun(t, 1);
  await L.click(t, 480, 400);      // the floor ahead
  await t.p.waitForTimeout(300);
  let s = await L.state(t.p, NM);
  console.log('A placed', JSON.stringify(Object.fromEntries(Object.entries(s).map(([k, v]) => [k, r1(v)]))));
  await t.p.mouse.move(480, 200);
  const log = [];
  const t0 = Date.now();
  const walk = L.hold(t, 'ArrowUp', 1400);
  let shot = 0;
  while (Date.now() - t0 < 3200) {
    s = await L.state(t.p, NM);
    log.push([Date.now() - t0, ...['X0', 'Y0', 'Z0', 'VX0', 'VY0', 'VZ0', 'SC0'].map(k => r1(s[k]))]);
    if (shot < 4 && Date.now() - t0 > 1000 + shot * 450) await t.p.screenshot({path: `out/portal-${shot++}.png`});
    await t.p.waitForTimeout(50);
  }
  await walk;
  console.log('ms X0 Y0 Z0 VX0 VY0 VZ0 SC0');
  let last = '';
  for (const row of log) { const k = row.slice(1).join(' '); if (k !== last) console.log(row.join(' ')); last = k; }
  await t.b.close();
})();
