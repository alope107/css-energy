// wincull.js page.html [steps]: a portal window is switched off (content-visibility: hidden, gen.py --wof) only when
// its portal isn't on the screen, PASS/FAIL. Turns the view a full circle in short hovers of the left turn zone; at
// each stop projects points on each portal's rim through the camera (lib.js project) and compares with the window's
// --wof: a portal with any rim point on the screen (in front of the eye) must have --wof 0 (a window off while in view
// is a hole in the picture). Also counts the stops where a window was off (the saving). INI= as in bob.js.
//   node tools/wincull.js out/cascade.html
const V = require('../../shared/js/verdict.js')();
const L = require('./lib.js');
const src = process.argv[2], steps = +(process.argv[3] || 40);
(async () => {
  const t = await L.openAt(src, /rooms/.test(src) ? L.ROOMS_TWO : L.TWO);     // (no portals at the start since 2026-12-16: both windows were off and it checked nothing)
  await t.p.waitForTimeout(2500);
  const c = t.info.consts, A = await L.arena(t), PW = +c.PW, PH = +c.PH;
  let bad = 0, off = 0, seen = 0;
  for (let k = 0; k < steps; k++) {
    await t.p.mouse.move(A.cx - (c.VW / 2 - 30) * A.u, A.cy); await t.p.waitForTimeout(90);
    await t.p.mouse.move(A.cx, A.cy); await t.p.waitForTimeout(350);
    const st = await t.p.evaluate(() => ['A', 'B'].map(P => {
      const e = document.querySelector(`.cam>.p${P}>.win`), cs = getComputedStyle(e), r = getComputedStyle(document.getElementById('LS'));
      const v = n => parseFloat(r.getPropertyValue('--' + n));
      return {P, wof: +cs.getPropertyValue('--wof'), c: [v(`P${P}x`), v(`P${P}y`), v(`P${P}z`)],
              t: ['x', 'y', 'z'].map(a => v(`${P}t${a}`)), b: ['x', 'y', 'z'].map(a => v(`${P}b${a}`))};
    }));
    for (const s of st) {
      let vis = false;
      for (let j = 0; j < 16 && !vis; j++) {
        const a = j / 16 * 2 * Math.PI, p = s.c.map((x, i) => x + Math.cos(a) * PW * s.t[i] + Math.sin(a) * PH * s.b[i]);
        const [x, y, front] = await L.project(t, p);
        const vw = await t.p.viewportSize();
        if (front && x >= 0 && x <= vw.width && y >= 0 && y <= vw.height) vis = true;
      }
      if (vis) seen++;
      if (s.wof) off++;
      if (vis && s.wof) { bad++; console.log(`  at stop ${k}: portal ${s.P} on the screen, its window off`); }
    }
  }
  V.ok('wincull', !bad, `${steps} stops, portals on screen ${seen} times, windows off ${off} times, off while on screen ${bad}`);
  await t.b.close();
  V.done();
})().catch(V.crash);
