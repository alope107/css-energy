// play.js page.html: a scripted session (walk, turn, tractor, rift, through a portal) printing the state after each step
const L = require('./lib.js');
const NM = ['X0', 'Y0', 'Z0', 'yt', 'YO', 'GI', 'WP', 'PAs', 'PAx', 'PAy', 'PAz', 'PBs', 'PBx', 'PBy', 'PBz', 'X3', 'Y3', 'Z3'];
const r1 = v => Math.round(v * 10) / 10;
(async () => {
  const t = await L.open(process.argv[2]);
  const show = async (what, shot) => {
    const s = await L.state(t.p, NM);
    console.log(what.padEnd(28), Object.entries(s).map(([k, v]) => `${k}=${r1(v)}`).join(' '));
    if (shot) await t.p.screenshot({path: `out/play-${shot}.png`});
    return s;
  };
  await t.p.waitForTimeout(1500);
  await show('start', 'start');
  await t.p.mouse.click(480, 300); await t.p.waitForTimeout(300);
  await show('after a click on nothing');
  await L.hold(t, 'ArrowUp', 1000); await t.p.waitForTimeout(400);
  await show('after 1 s of up', 'walk');
  await L.hold(t, 'ArrowRight', 500); await t.p.waitForTimeout(400);
  await show('after 0.5 s of right');
  await L.hold(t, 'ArrowLeft', 500); await t.p.waitForTimeout(400);
  await show('after 0.5 s of left');
  // tractor: aim at box 3 (the top of the stack) and click
  let s = await L.state(t.p, ['X3', 'Y3', 'Z3']);
  let [x, y, vis] = await L.project(t, [s.X3, s.Y3, s.Z3]);
  console.log('box 3 on screen at', r1(x), r1(y), vis);
  await L.click(t, x, y);
  await t.p.waitForTimeout(800);
  await show('after the pick', 'held');
  await L.click(t, x, y - 60);
  await t.p.waitForTimeout(150);
  await show('just after the launch', 'launch');
  await t.p.waitForTimeout(1500);
  await show('1.5 s later');
  // rift A onto the floor ahead
  await L.press(t, '.slot.sl1'); await t.p.waitForTimeout(200);
  await show('weapon 2 picked');
  [x, y] = await L.project(t, [s.X3 + 0, 0, s.Z3 + 200]);
  await L.click(t, 480 * 1, 470);
  await t.p.waitForTimeout(400);
  await show('after shooting A at the floor', 'floorportal');
  await L.press(t, '.slot.sl0'); await t.p.waitForTimeout(200);
  await show('weapon 1 picked');
  await t.b.close();
})();
