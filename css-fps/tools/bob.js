// bob.js page.html [drop] [body] [x]: a body dropped into a portal, logged per frame (in the page, rAF; harness only).
// Two floor portals, A at x -100 and B at x 150 (z 250); body `body` (default 3, the top box of the stack) starts upright and awake
// `drop` above A's plane (default 15: its bottom that high) at x offset `x` from A's centre (35: it lands on the rim).
// Prints ms and the body's X Y Z VY OA OB OC (its orientation: css-physics/src/solver/orient.py) SC (sleep counter: 46 is asleep), plus the portals' surfaces and x.
//   node tools/bob.js out/cascade.html 15 3 0     between two floor portals: bobs, comes to rest half in each, sleeps
//   node tools/bob.js out/cascade.html 15 3 35    lands on A's rim, tips about it and falls in turning
//   node tools/bob.js out/cascade.html 0 0 0      the player stepping in: bobs, rests half in each (never crosses)
//   node tools/bob.js out/cascade.html 200 0 0    the player falling in from 200: crosses, each pass peaks lower
// Env: NOPORTAL=1 keeps the scene's portals (A on the left wall at z 40, B on the back wall); INI='ix3=-420,ivx3=-900'
// sets more start values (#INI names without the dashes; applied last), e.g. a box thrown at A's rim:
//   NOPORTAL=1 INI='ix3=-420,iy3=-90,iz3=70,ivx3=-900,ivy3=-200' node tools/bob.js out/cascade.html
// NM=X0,Y0 logs more registers first; MS (default 6000) how long; EVERY=n every nth frame; PZ the player's start z
// (380: both floor portals in view; not for the player itself); SHOTS=300,700 screenshots at those ms (out/bob-<k>.png).
const fs = require('fs'), path = require('path');
const L = require('./lib.js'), O = require('../../css-physics/tools/lib/orient.js');
const [src, drop = 15, body = 3, xo = 0] = process.argv.slice(2);
const r1 = v => Math.round(v * 10) / 10;
(async () => {
  const page = path.join(path.dirname(src), `_bob${process.pid}.html`);
  const info = JSON.parse(fs.readFileSync(src, 'utf8').match(/<!--BODYINFO (.*?)-->/)[1]);
  const B = +body, A = [-100, 250], Bp = [150, 250];
  const h = info.bodies[B].k === 'box' ? info.bodies[B].h[1] : info.bodies[B].r;     // (its half-height upright)
  const set = (ini, k, v) => ini.replace(new RegExp(`--${k}:[^;}]*`), `--${k}:${v}`);
  let html = fs.readFileSync(src, 'utf8').replace(/#INI\{[^}]*\}/, ini => {
    const pv = process.env.NOPORTAL ? {} : {iPAs: 1, iPAx: A[0], iPAy: 0, iPAz: A[1], iPBs: 1, iPBx: Bp[0], iPBy: 0, iPBz: Bp[1]};
    for (const [k, v] of Object.entries(O.startValues({...pv,
      [`ix${B}`]: A[0] + +xo, [`iy${B}`]: -(h + +drop), [`iz${B}`]: A[1], [`isc${B}`]: 0,
      [`iqw${B}`]: 1, [`iqx${B}`]: 0, [`iqy${B}`]: 0, [`iqz${B}`]: 0, ...(B ? {iz0: +(process.env.PZ || 380)} : {})}))) ini = set(ini, k, v);
    // INI='k=v,...': more start values (raw #INI names without the dashes), applied last; NOPORTAL=1 keeps the scene's portals
    for (const kv of (process.env.INI || '').split(',').filter(Boolean)) { const [k, v] = kv.split('='); ini = set(ini, k, v); }
    return ini;
  });
  fs.writeFileSync(page, html);
  const t = await L.open(page);
  fs.unlinkSync(page);
  if (process.env.CSS) await t.p.addStyleTag({content: process.env.CSS});     // (harness only: e.g. tint the ghosts)
  const NM = (process.env.NM || '').split(',').filter(Boolean).concat([`X${B}`, `Y${B}`, `Z${B}`, `VY${B}`, `OA${B}`, `OB${B}`, `OC${B}`, `SC${B}`, 'PAs', 'PBs', 'PAx', 'PBx']);
  await t.p.evaluate(nm => { const s = getComputedStyle(document.getElementById('LS')); const log = window.__log = []; const t0 = performance.now();
    const f = () => { if (window.__log !== log) return; log.push([Math.round(performance.now() - t0), ...nm.map(n => parseFloat(s.getPropertyValue('--' + n)))]); requestAnimationFrame(f); };
    requestAnimationFrame(f); }, NM);
  const shots = (process.env.SHOTS || '').split(',').filter(Boolean).map(Number), t0 = Date.now();
  for (const [k, ms] of shots.entries()) { await t.p.waitForTimeout(Math.max(0, ms - (Date.now() - t0))); await t.p.screenshot({path: `out/bob-${k}.png`}); }
  await t.p.waitForTimeout(Math.max(0, +(process.env.MS || 6000) - (Date.now() - t0)));
  const log = await t.p.evaluate(() => window.__log);
  if (process.env.SHOT) await t.p.screenshot({path: process.env.SHOT});
  await t.b.close();
  console.log('ms ' + NM.join(' '));
  const every = +(process.env.EVERY || 1);
  log.forEach((r, k) => { if (k % every === 0) console.log(r.map(r1).join(' ')); });
})();
