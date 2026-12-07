// focus.js page.html: "click to play" (ui.css .fz), pass/fail. The keys reach the game only while #app has the focus;
// without it a layer over the game says so, and a click on it gives the focus back without doing anything else.
//   load     the layer is hidden (#app autofocused)
//   shown    #app blurred: the layer shows
//   click    a click on it (100 ms): #app focused, the layer gone, and no shot (portal A didn't move),
//            no jump, no gun change (the click toggles #jp like Enter: it must count as the pointer's)
//   long     the same with a 600 ms press (longer than the pointer's 0.3 s hold, --mph)
//   window   the focus comes back and the press comes at once (a click into the window from another one: the window,
//            and so #app's :focus, comes back before the press is hit-tested): the press still lands on the layer
//   keys     then Enter steps the gun and Space jumps: the keys reach the game again
// (with the rift gun in hand: a press that reached the grid would open portal A)
const L = require('./lib.js');
let fails = 0;
const ok = (name, cond, msg) => { console.log(`${cond ? 'PASS' : 'FAIL'} ${name}: ${msg}`); if (!cond) fails++; };
const NM = ['WP', 'PAs', 'PAx', 'PAz', 'PBs', 'PBx', 'PBz', 'Y0', 'VY0'];
(async () => {
  const t = await L.open(process.argv[2] || 'out/riftlab.html');
  const {p} = t;
  const A = await L.arena(t);
  await p.mouse.move(A.cx, A.cy); await p.waitForTimeout(2500);
  const shown = () => p.evaluate(() => { const c = getComputedStyle(document.querySelector('.fz')); return c.display !== 'none' && c.visibility === 'visible'; });
  const focused = () => p.evaluate(() => document.activeElement && document.activeElement.id === 'app');
  ok('load', !(await shown()) && await focused(), `layer ${await shown() ? 'shown' : 'hidden'}, #app ${await focused() ? 'focused' : 'not focused'}`);
  // the rift gun (Enter: gun 1), so a press that reached the grid would move portal A
  await L.tap(t, 'Enter'); await p.waitForTimeout(500);
  for (const [name, ms, back] of [['click', 100], ['long', 600], ['window', 100, true]]) {
    await p.evaluate(() => document.activeElement.blur()); await p.waitForTimeout(700);
    const vis = await shown();
    if (name === 'click') ok('shown', vis, `#app blurred: layer ${vis ? 'shown' : 'hidden'}`);
    const s0 = await L.state(p, NM), ymin = {v: s0.Y0};
    await p.mouse.move(A.cx, A.top + 300 * A.u);
    if (back) await p.evaluate(() => document.getElementById('app').focus());     // (then the press, with no frame between)
    await p.mouse.down(); await p.waitForTimeout(ms); await p.mouse.up();
    for (let k = 0; k < 12; k++) { await p.waitForTimeout(80); ymin.v = Math.min(ymin.v, (await L.state(p, ['Y0'])).Y0); }
    await p.waitForTimeout(400);     // (the layer lingers 0.4 s after the focus comes back)
    const s1 = await L.state(p, NM);
    const moved = ['x', 'z'].some(c => Math.abs(s1[`PA${c}`] - s0[`PA${c}`]) > 0.5 || Math.abs(s1[`PB${c}`] - s0[`PB${c}`]) > 0.5);
    const jumped = s0.Y0 - ymin.v > 5;
    ok(name, await focused() && !(await shown()) && s1.WP === s0.WP && !moved && !jumped,
       `${ms} ms press: #app ${await focused() ? 'focused' : 'not focused'}, layer ${await shown() ? 'shown' : 'hidden'}, gun ${s0.WP} -> ${s1.WP}, ` +
       `portals ${moved ? 'moved' : 'still'}, rose ${(s0.Y0 - ymin.v).toFixed(1)}`);
  }
  {
    const w0 = (await L.state(p, ['WP'])).WP;
    await L.tap(t, 'Enter'); await p.waitForTimeout(500);
    const w1 = (await L.state(p, ['WP'])).WP;
    const y0 = (await L.state(p, ['Y0'])).Y0; let ymin = y0;
    await L.tap(t, ' ');
    for (let k = 0; k < 10; k++) { await p.waitForTimeout(60); ymin = Math.min(ymin, (await L.state(p, ['Y0'])).Y0); }
    ok('keys', w1 !== w0 && y0 - ymin > 20, `Enter: gun ${w0} -> ${w1}; Space: rose ${(y0 - ymin).toFixed(1)}`);
  }
  await t.b.close();
  console.log(fails ? `${fails} failed` : 'all passed');
  process.exit(fails ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
