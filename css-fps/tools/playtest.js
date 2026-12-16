// playtest.js: the playtest page (RTB, out/playtest.html) takes the level editor's blocks from a paste, pass/fail (~1 min):
//   node tools/playtest.js [out/playtest.html] [out/editor.html]
// In the editor: a new block from the palette, a cube dropped on its top, a ball removed, the Level CSS copied. In the
// playtest page: the start screen (reset held), pasted (the clipboard, Control+v) into its box, play: the new block is
// drawn, the cube rests on it, a moved block moves, the removed ball stays parked and undrawn; "level" brings the
// screen back and play starts again; the same paste with that block's slot off (--iB4on: 0): the cube falls to the floor.
// Then a portal on a pasted wall's side (#INI values): the other window hides the faces wholly behind its plane, keeps the rest.
const L = require('./lib.js');
const B = require('../../shared/js/browser.js').profile('physics');
const V = require('../../shared/js/verdict.js')();
const PAGE = process.argv[2] || 'out/playtest.html', ED = process.argv[3] || 'out/editor.html';
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function main() {
  const S = L.shared(), b = await S.browser();
  // --- the editor: a block at cells 20..22 (x, z 200..280, 80 tall), cube 1 on its top, block 2 moved ---
  const e = await B.open(b, ED, {viewport: {width: 1500, height: 900}});
  await e.context().grantPermissions(['clipboard-read', 'clipboard-write']).catch(() => {});
  await sleep(500);
  const ctr = sel => e.$eval(sel, x => { const r = x.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; });
  async function drag(a, target) {
    await e.mouse.move(...a); await e.mouse.down(); await e.mouse.move(a[0] + 3, a[1] + 3); await sleep(60);
    const z = typeof target === 'string' ? await ctr(target) : target;
    for (let s = 1; s <= 10; s++) { await e.mouse.move(a[0] + (z[0] - a[0]) * s / 10, a[1] + (z[1] - a[1]) * s / 10); await sleep(25); }
    await sleep(40); await e.mouse.up(); await sleep(150);
  }
  await drag(await ctr('.ph.s4.ty0'), '.fl .r20 .c20');
  let top = null;                                   // a visible cell of the new block's top (its cells take the
  for (const [r, c] of [[0, 0], [0, 1], [1, 0], [1, 1]]) {  // pointer only during a drag: probe the top face under them)
    const pt = await e.$eval(`.b4 .tp .r${r} .c${c}`, x => { const q = x.getBoundingClientRect(); return [q.x + q.width / 2, q.y + q.height / 2]; });
    if (await e.evaluate(([x, y]) => !!document.elementFromPoint(x, y).closest('.b4>.f.t'), pt)) { top = pt; break; }
  }
  if (!top) throw new Error('no cell of the new block\'s top visible');
  await drag(await ctr('.ob3.q1 .f.t'), top);
  await e.mouse.click(...await ctr('.b1 .f.fz')); await sleep(100);         // block 2 (slot 1): moved to cells 20, 6
  await drag(await ctr('.b1 .hm'), '.fl .r6 .c20');
  await e.mouse.click(...await ctr('.ob3.q6 .ball')); await sleep(100);  // ball 6 taken out
  await e.mouse.click(...await ctr('.is.q6 .orm')); await sleep(150);
  await e.click('pre'); await sleep(100);
  await e.keyboard.press('Control+c'); await sleep(100);
  const clip = await e.evaluate(() => navigator.clipboard.readText());
  const iB = k => Object.fromEntries([...clip.matchAll(new RegExp(`--iB${k}(\\w+):\\s*(-?[\\d.]+)`, 'g'))].map(m => [m[1], +m[2]]));
  const b4 = iB(4), b1 = iB(1), c1 = clip.match(/--ix1:\s*(-?[\d.]+);\s*--iy1:\s*(-?[\d.]+);\s*--iz1:\s*(-?[\d.]+)/).slice(1).map(Number);
  V.ok('the editor\'s #INI carries the blocks', b4.on === 1 && b4.x0 === 200 && b4.x1 === 280 && b4.y1 === 80 && b1.on === 1 && iB(9).on === 0 && c1[1] === -105,
       `block 5 ${JSON.stringify(b4)}, cube 1 at ${c1}`);
  V.ok('the editor\'s #INI takes a removed body out', /--iO6on:\s*0;/.test(clip) && /--iO5on:\s*1;/.test(clip) && /--ix6:\s*710;/.test(clip) &&
       !/lv-body[^}]*#ff8fb1/.test(clip), (clip.match(/--ix6:[^\n]*/) || [''])[0]);
  await e.context().close();

  // --- the playtest page: the start screen, paste, play ---
  const vis = (t, sel) => t.p.$eval(sel, x => { const r = x.getBoundingClientRect(); return getComputedStyle(x).display !== 'none' && r.width * r.height > 0; }).catch(() => false);
  const cube = t => L.state(t.p, ['X1', 'Y1', 'Z1']);
  async function play(text, first) {
    const t = await L.open(PAGE, {browser: b, startScreen: true});
    await t.p.context().grantPermissions(['clipboard-read', 'clipboard-write']).catch(() => {});
    await sleep(300);
    if (first) V.ok('the page opens on the start screen, reset held, no "click to play"',
                    await vis(t, '.pts') && await vis(t, '.lcss style') && await vis(t, '.ptplay') && !(await vis(t, '.lcsst')) &&
                    await t.p.$eval('#app', x => getComputedStyle(x).getPropertyValue('--rst').trim() === '1') &&
                    await t.p.$eval('.fz', x => getComputedStyle(x).visibility === 'hidden'));
    await t.p.evaluate(s => navigator.clipboard.writeText(s), text);
    await t.p.click('.lcss style'); await t.p.keyboard.press('Control+v'); await sleep(200);
    if (first) { const lx = await t.p.$eval('.cam .pq1t', x => parseFloat(getComputedStyle(x).getPropertyValue('--lbx1')));
                 const c0 = await cube(t), fz = await t.p.$eval('.fz', x => getComputedStyle(x).visibility);
                 V.ok('the paste shows behind the start screen (reset held): the moved block and the cube there before play, no "click to play" with the box focused',
                      Math.abs(lx - (b1.x0 + b1.x1) / 2) < 1 && Math.abs(c0.Y1 + 105) < 2 && fz === 'hidden', `block 2 at x ${lx}, cube ${JSON.stringify(c0)}, .fz ${fz}`); }
    await L.press(t, '.ptplay'); await sleep(500);  // (its press focuses #app: one click; a press within 0.3 s is the click's: --mph)
    if (first) V.ok('play: the screen and the box go, the game has the focus, reset is let go',
                    !(await vis(t, '.pts')) && !(await vis(t, '.lcss')) && await vis(t, '.lcsst') && await t.p.evaluate(() => document.activeElement.id === 'app') &&
                    await t.p.$eval('#app', x => getComputedStyle(x).getPropertyValue('--rst').trim() === '0') && await t.p.$eval('.fz', x => getComputedStyle(x).visibility === 'hidden'),
                    `active ${await t.p.evaluate(() => document.activeElement.id || document.activeElement.tagName)}`);
    await L.waitPhys(t, 3);
    return t;
  }
  // a slot's top face in the eye's view: its box on the screen
  const face = (t, k) => t.p.evaluate(k => { const f = [...document.querySelectorAll(`.cam .pq${k}t`)].find(x => getComputedStyle(x).display !== 'none');
    if (!f) return null; const r = f.getBoundingClientRect(); return r.width * r.height > 0 ? [r.x, r.y, r.width, r.height].map(Math.round) : null; }, k);
  let t = await play(clip, true);
  let c = await cube(t);
  V.ok('the cube rests on the pasted block', Math.abs(c.Y1 + 105) < 2 && c.X1 > 195 && c.X1 < 285 && c.Z1 > 195 && c.Z1 < 285, JSON.stringify(c));
  const f4 = await face(t, 4);
  V.ok('the pasted block is drawn', !!f4, JSON.stringify(f4));
  const lb = await t.p.evaluate(() => { const s = getComputedStyle(document.querySelector('.cam .pq1t')); return ['--lbx1', '--lbz1'].map(n => parseFloat(s.getPropertyValue(n))); });
  // the removed ball: parked where #INI puts it, through the reset (which wakes every other body), and not drawn
  const o6 = await L.state(t.p, ['X6', 'Y6', 'Z6']), shown6 = await t.p.evaluate(() => [...document.querySelectorAll('.w6,.d6')].filter(x => getComputedStyle(x).display !== 'none').length);
  V.ok('a removed body stays out: never wakes, not drawn', Math.abs(o6.X6 - 710) < 1 && Math.abs(o6.Y6 + 100) < 1 && Math.abs(o6.Z6 - 710) < 1 && shown6 === 0,
       `${JSON.stringify(o6)}, ${shown6} drawn`);
  V.ok('the moved block moved', Math.abs(lb[0] - (b1.x0 + b1.x1) / 2) < 1 && Math.abs(lb[1] - (b1.z0 + b1.z1) / 2) < 1 && lb[0] !== -420, `centre ${lb} (was -420,-380)`);
  // "level" (top left) brings the start screen back with the paste in the box; play again starts from it
  await t.p.click('.lcsst'); await sleep(200);
  const back = await vis(t, '.pts') && await t.p.$eval('.lcss style', x => x.textContent.includes('--iB4on'));
  await L.press(t, '.ptplay'); await sleep(500); await L.waitPhys(t, 2);
  c = await cube(t);
  V.ok('"level" shows the start screen again, the paste kept; play starts from it again', back && Math.abs(c.Y1 + 105) < 2 && await t.p.evaluate(() => document.activeElement.id === 'app'), JSON.stringify(c));
  await t.b.close();
  t = await play(clip.replace(/--iB4on:\s*1/, '--iB4on: 0'));
  c = await cube(t);
  V.ok('with its slot off the cube falls to the floor', Math.abs(c.Y1 + 25) < 2, JSON.stringify(c));
  V.ok('a slot that\'s off isn\'t drawn', !(await face(t, 4)));
  await t.b.close();
  // --- a portal on a pasted wall's side: in the other window (the view out of it) the faces wholly behind its plane
  // are hidden (they'd come out in front of that window and cover it), those in front and crossing it stay ---
  const blk = (k, on, x0, y0, z0, x1, y1, z1, p) => ({[`iB${k}on`]: on, [`iB${k}x0`]: x0, [`iB${k}y0`]: y0, [`iB${k}z0`]: z0,
    [`iB${k}x1`]: x1, [`iB${k}y1`]: y1, [`iB${k}z1`]: z1, [`iB${k}p`]: p});
  const geo = {...blk(4, 1, -360, 0, -80, -80, 440, -40, 1), ...blk(1, 1, -520, 0, -480, 40, 120, -280, 0), ...blk(3, 1, 200, 140, 40, 360, 160, 200, 0),
    iPAs: 5, iPAx: -220, iPAy: -80, iPAz: -40, iPAg: 5, iPAd: 40, iPBs: 6, iPBx: -220, iPBy: -80, iPBz: 560, iPBg: 0, iPBd: 90,
    ix0: -100, iz0: 100, iYT: Math.PI};
  const shown = (t, P, names) => t.p.evaluate(([P, names]) => Object.fromEntries(names.map(n => [n,
    [...document.querySelectorAll(`.cam>.p${P}>.win>.vc>.room>.${n}`)].some(x => getComputedStyle(x).display !== 'none') ? 1 : 0])), [P, names]);
  const NB = ['pq4f', 'pq4b', 'pq4l', 'pq4t', 'pq1t', 'pq1f', 'k5'], NF = ['pq3t', 'pq3u', 'k1', 'k3', 'k4'];
  t = await L.openAt(PAGE, geo, {browser: b}); await sleep(1500);
  let wb = await shown(t, 'B', [...NB, ...NF]), wa = await shown(t, 'A', [...NB, ...NF]);
  V.ok('a portal on a pasted wall: faces behind it hidden in the other window, the rest drawn',
       NB.every(n => wb[n] === 0) && NF.every(n => wb[n] === 1) && NB.slice(1).every(n => wa[n] === 1), `B's window ${JSON.stringify(wb)}; A's ${JSON.stringify(wa)}`);
  await t.b.close();
  t = await L.openAt(PAGE, {...geo, iPAs: 5, iPAz: -560, iPAg: 0}, {browser: b}); await sleep(1500);
  wb = await shown(t, 'B', NB.slice(1));
  V.ok('... and with that portal on a room wall, nothing hidden', NB.slice(1, -1).every(n => wb[n] === 1), JSON.stringify(wb));
  await t.b.close();
  await S.close();
}
main().then(V.done, V.crash);
