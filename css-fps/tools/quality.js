// quality.js: the quality presets (ui.css "Quality presets"), pass/fail (harness only).
//   node tools/quality.js out/cascade.html
// For each preset, a click on its label in the picker: the radio is checked, the focus stays on #app, the click is no
// shot and no gun change, and doesn't move the player, and the page draws what the preset says (windows per level of the portal views,
// the rim, body shadows, textures, baked lighting, the windows' budget, the rover's detail, the platforms' shade on the bodies, the balls' cube: low and min draw plain discs and compute none of it). Then
// Space, Enter and the wheel over the picker still work. Box 4 starts asleep under the island, its start shade the build's (lit): the
// shade it shows at load and after min comes from the pulse that recomputes every body's (gen.py --rq), not from its waking.
const L = require('./lib.js'); L.onFrames();
const page = process.argv[2] || 'out/cascade.html';
const V = require('../../shared/js/verdict.js')(), ok = V.ok;
// what each preset draws: visible windows at depth 0, 1, 2 (two portals: the eye's two, then one per copy), rim, ...
const WANT = {
  qmin: {wins: [0, 0, 0], rim: 'none', shadow: false, tex: false, baked: false, qwa: '', rover: 'none', shade: 'off', ball: 'plain'},
  qlo:  {wins: [2, 0, 0], rim: 'still', shadow: false, tex: false, baked: true, qwa: '.25', rover: 'spin', shade: 'on', ball: 'plain'},
  qmed: {wins: [2, 2, 0], rim: 'still', shadow: true, tex: true, baked: true, qwa: '', rover: 'spin', shade: 'on', ball: 'cube'},
  qhi:  {wins: [2, 2, 2], rim: 'spin', shadow: true, tex: true, baked: true, qwa: '', rover: 'spin', shade: 'on', ball: 'cube'},
};
const drawn = p => p.evaluate(() => {
  // (what the preset draws, whatever is on screen: the eye's windows off screen are skipped, content-visibility, gen.py
  // --wof, and checkVisibility() counts what's in them as hidden; tools/wincull.js checks that culling. In Firefox,
  // without if(), the window's children are what's hidden: ffcompat's own-flag kind)
  if (!document.getElementById('nocull')) document.head.insertAdjacentHTML('beforeend', '<style id="nocull">.cam>.pt>.win,.cam>.pt>.win>*{content-visibility:visible!important}</style>');
  const wins = [0, 0, 0];
  for (const w of document.querySelectorAll('.pt>.win')) {
    let d = 0; for (let e = w.parentElement; e; e = e.parentElement) if (e.classList.contains('vc')) d++;
    if (w.checkVisibility()) wins[d]++;
  }
  const rim = document.querySelector('.cam>.pA>.rim'), cs = getComputedStyle(rim);
  const sh = document.querySelector('.cam>.bodies>.bw:not(.me)>.sh');
  // the player's rover in an eye's window copy (rover.py): drawn with its wheels spinning, or not drawn at all (min: no
  // windows, so it can't see itself; the eye's own view never shows it)
  const rv = document.querySelector('.cam>.pt>.win>.vc>.bodies>.me .rov');
  const shown = e => { for (; e; e = e.parentElement) if (getComputedStyle(e).display === 'none') return false; return true; };
  const rover = !rv || !shown(rv) ? 'none' : getComputedStyle(rv.querySelector('.rws')).animationName.includes('rspin') ? 'spin' : 'still';
  // box 4 under the island (gen.py SH<i>, 0.45 in full shade): shaded ('on'), or ('off', min) lit, with no shade computed
  // (#L0's NSH4 unset: so it is, too, while the box sleeps in the others), read back (the readers' lists) or laid out (the cells
  // holding only shade registers)
  const ls = +getComputedStyle(document.querySelector('.cam>.bodies>.w4')).getPropertyValue('--ls');
  const nsh = getComputedStyle(document.getElementById('L0')).getPropertyValue('--NSH4').trim();
  const rd = [...document.querySelectorAll('[id^=LR]')].reduce((n, e) => n + getComputedStyle(e).animationName.split(', ').length, 0);
  const cells = [...document.querySelectorAll('.regs i')].filter(e => getComputedStyle(e).display === 'none').length;
  // a ball with a material (gen.py BALLS): its cube drawn and its matrix computed ('cube'), or (low, min) a plain disc
  // with no matrix (--ud initial) and its wrapper reading no orientation ('plain'); 'n/a' on a level without them
  const bd = document.querySelector('.cam>.discs>.dw>.disc.tx');
  const nq = bd && getComputedStyle(bd.parentElement).animationName.split(', ').length;
  const ball = !bd ? 'n/a' : bd.querySelector('.q').checkVisibility() && +getComputedStyle(bd).getPropertyValue('--ud') > 0 ? 'cube'
    : !bd.querySelector('.q').checkVisibility() && +getComputedStyle(bd).getPropertyValue('--ud') === 0 ? 'plain' : '?';
  const shade = ls < 0.5 ? 'on' : ls === 1 && !nsh && cells > 0 ? 'off' : `? (ls ${ls}, NSH4 '${nsh}')`;
  return {
    rover, shade, ball, nq, shadeinfo: `ls ${ls}, ${rd} read-backs on the readers, ${cells} cells hidden`,
    wins, rim: !rim.checkVisibility() ? 'none' : cs.animationName.includes('rimspin') ? 'spin' : 'still',
    shadow: sh.checkVisibility(), tex: getComputedStyle(document.querySelector('.cam .k3')).backgroundImage.includes('url('),
    baked: getComputedStyle(document.querySelector('.cam .k3')).borderImageSource !== 'none',
    qwa: getComputedStyle(document.querySelector('.cam>.pA>.win')).getPropertyValue('--qwa').trim(),
    focus: document.activeElement && document.activeElement.id,
    checked: document.querySelector('input[name=q]:checked').id,
  };
});
const NM = ['X0', 'Y0', 'Z0', 'WP', 'PAn', 'PBn'];
(async () => {
  const t = await L.openAt(page, {...L.TWO, ix4: 300, iz4: 120});     // (the windows to count: the game starts with no portals)
  await t.p.mouse.move(480, 270);
  await t.p.waitForTimeout(2500);
  const d0 = await drawn(t.p);
  ok('default', d0.checked === 'qhi' && d0.shade === 'on', `high is checked at load; shade ${d0.shade} (${d0.shadeinfo})`);
  for (const q of ['qmin', 'qlo', 'qmed', 'qhi', 'qmin', 'qhi']) {
    const s0 = await L.state(t.p, NM);
    await L.press(t, `label[for=${q}]`);
    let top = s0.Y0;
    for (let k = 0; k < 12; k++) { await t.p.waitForTimeout(40); top = Math.min(top, (await L.state(t.p, ['Y0'])).Y0); }
    const s1 = await L.state(t.p, NM), d = await drawn(t.p), w = WANT[q];
    const quiet = s1.WP === s0.WP && s1.PAn === s0.PAn && s1.PBn === s0.PBn && top > s0.Y0 - 2 && Math.hypot(s1.X0 - s0.X0, s1.Z0 - s0.Z0) < 1;
    const looks = d.wins.join() === w.wins.join() && d.rim === w.rim && d.shadow === w.shadow && d.tex === w.tex && d.baked === w.baked && d.qwa === w.qwa &&
                  (d.rover === 'none' || d.rover === w.rover) && d.shade === w.shade && (d.ball === 'n/a' || d.ball === w.ball);
    ok(q, d.checked === q && d.focus === 'app' && quiet && looks,
       `checked ${d.checked}, focus #${d.focus}, ${quiet ? 'no move/shot/gun change' : `MOVED: ${JSON.stringify([s0, s1, top])}`}; ` +
       `windows ${d.wins.join('/')}, rim ${d.rim}, shadows ${d.shadow}, textures ${d.tex}, baked ${d.baked}, budget ${d.qwa || 1}, rover ${d.rover}, ` +
       `shade ${d.shade} (${d.shadeinfo}), balls ${d.ball} (${d.nq} reads on its wrapper)` +
       (looks ? '' : ` (want ${JSON.stringify(w)})`));
  }
  // the keys still reach #app after the picker's clicks: Enter picks the next gun; Space does nothing (no rise, no
  // gun change from its release's click)
  await t.p.mouse.move(480, 270);
  let s0 = await L.state(t.p, NM);
  await L.tap(t, 'Enter'); await t.p.waitForTimeout(250);
  let s1 = await L.state(t.p, NM);
  ok('enter', s1.WP === (s0.WP + 1) % 3, `gun ${s0.WP} -> ${s1.WP}`);
  s0 = await L.state(t.p, NM);
  await L.tap(t, ' ');
  let top = s0.Y0;
  for (let k = 0; k < 20; k++) { await t.p.waitForTimeout(40); top = Math.min(top, (await L.state(t.p, ['Y0'])).Y0); }
  s1 = await L.state(t.p, NM);
  // (Firefox: no :active on Space (bugzilla 68851), so its release's click is the next gun, as Enter's)
  ok('space', top > s0.Y0 - 2 && s1.WP === (s0.WP + (L.FIREFOX ? 1 : 0)) % 3, `rose ${(s0.Y0 - top).toFixed(1)}, gun ${s0.WP} -> ${s1.WP}`);
  await t.p.waitForTimeout(800);
  // the wheel over the picker steps the guns (it is in the wheel's scroller), and doesn't walk
  const r = await t.p.evaluate(() => { const b = document.querySelector('.qp').getBoundingClientRect(); return [b.left + 8, b.top + b.height / 2]; });
  await t.p.mouse.move(r[0], r[1]);
  s0 = await L.state(t.p, NM);
  await L.wheel(t, 100, {stay: true});
  s1 = await L.state(t.p, NM);
  ok('wheel', s1.WP === (s0.WP + 1) % 3 && Math.hypot(s1.X0 - s0.X0, s1.Z0 - s0.Z0) < 1,
     `over the picker: gun ${s0.WP} -> ${s1.WP}, moved ${Math.hypot(s1.X0 - s0.X0, s1.Z0 - s0.Z0).toFixed(1)}`);
  await t.b.close();
  V.done();
})().catch(V.crash);
