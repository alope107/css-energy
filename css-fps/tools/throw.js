// throw.js page.html: pick box 4 with the tractor, aim at portal B on the back wall, launch it; it must come out of A
const L = require('./lib.js');
const r1 = v => Math.round(v * 10) / 10;
(async () => {
  const t = await L.openAt(process.argv[2], L.TWO);     // (the game starts with no portals since 2026-12-16: the lab's old pair)
  await t.p.waitForTimeout(1800);
  const NM = ['X4', 'Y4', 'Z4', 'VX4', 'VY4', 'VZ4', 'GI', 'PAx', 'PAy', 'PAz', 'PBx', 'PBy', 'PBz'];
  let s = await L.state(t.p, NM);
  let [x, y] = await L.project(t, [s.X4, s.Y4, s.Z4]);
  await L.click(t, x, y);
  await t.p.waitForTimeout(900);
  s = await L.state(t.p, NM);
  console.log('held', s.GI, [s.X4, s.Y4, s.Z4].map(r1).join(','));
  [x, y] = await L.project(t, [s.PBx, s.PBy, s.PBz]);
  await t.p.mouse.move(x, y); await t.p.waitForTimeout(500);
  await t.p.screenshot({path: 'out/throw-aim.png'});
  await L.click(t, x, y);
  let seen = false;
  for (let k = 0; k < 40; k++) {
    s = await L.state(t.p, NM);
    console.log(k, [s.X4, s.Y4, s.Z4, s.VX4, s.VY4, s.VZ4].map(r1).join(' '));
    if (!seen && s.X4 < -400) { seen = true; await t.p.screenshot({path: 'out/throw-out.png'}); }
    await t.p.waitForTimeout(40);
  }
  await t.b.close();
})();
