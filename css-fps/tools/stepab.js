// stepab.js [scene] a.html b.html [c.html …]: the cost of a frame in each page, the same frames in each, load-tolerant.
// The pages' clocks (#LT's clk) are paused and moved by hand, one refresh (HZ=60: 16.7 ms) per animation frame, and the
// arrows are scrolled by hand (the root scroller, a fixed step a frame), so every page plays exactly the same frames however
// slow the machine; all pages are open in one browser and take turns, FRAMES (30) frames each, ROUNDS (12) times. Per page:
//   style   ms of thread time of style recalc per frame (UpdateLayoutTree, both passes), and its ratio to the first page's,
//           round by round (median, IQR): give the first page twice for the noise floor
//   main    the same for the whole main thread (every task)
//   elems   elements restyled per frame, passes per frame (counts: load can't change them)
//   state   whether every register was the same as the first page's after every turn (what's simulated is unchanged)
// Scenes (SCENE= or the first argument): walk (default: ↑ ↓ in the lab, no portals), strafe, look (the cursor in a turning
// zone), two (walking, L.TWO's portals placed), corner (strafing before two windows in the free corner), idle, gun (walking
// with the rift gun), hold (walking with a box held), move (every body dropped over two floor portals; the pages are
// reloaded each round). HZ=20: a slow device's frame (two steps of physics a frame). Q=min|lo|med. INI=k=v,…: start values.
// SHOTS=dir: a screenshot of every page after each round, <round>-<page>.png, and how many pixels differ from the first's.
// JSON=1: the numbers as a JSON line. Harness only.
const fs = require('fs'), path = require('path');
const L = require('./lib.js'), T = require('../../shared/js/trace.js');
const E = process.env, HZ = +(E.HZ || 60), FRAMES = +(E.FRAMES || 30);
const CORNER = {ix0: 400, iz0: -400, iYT: 0, iPAs: 5, iPAx: 400, iPAz: -560, iPBs: 4, iPBx: 560, iPBz: -400};
const MOVE = [[-130, 250], [-60, 250], [-100, 300], [150, 250], [110, 210], [190, 290], [-100, 190], [150, 320], [20, 250]];
const SCENES = {      // [start values, scroll per frame x, y (its sign turns every round), gun]
  walk: [{}, 0, -8], strafe: [{}, 8, 0], look: [{}, 0, 0], two: [L.TWO, 0, -8], corner: [CORNER, 8, 0], idle: [{}, 0, 0], gun: [{}, 0, -8, 1],
  hold: [{}, 0, -8], move: [{iPAs: 1, iPAx: -100, iPAy: 0, iPAz: 250, iPBs: 1, iPBx: 150, iPBy: 0, iPBz: 250}, 0, 0]};
const q = (a, p) => { const v = [...a].sort((x, y) => x - y), i = (v.length - 1) * p, k = Math.floor(i); return v.length ? v[k] + (i - k) * (v[Math.min(k + 1, v.length - 1)] - v[k]) : NaN; };

async function load(br, src, scene) {
  const [ini0] = SCENES[scene], ini = {...ini0, ...Object.fromEntries((E.INI || '').split(',').filter(Boolean).map(kv => kv.split('=')).map(([k, v]) => [k, +v]))};
  if (scene === 'move') {
    const nb = fs.readFileSync(src, 'utf8').match(/#INI\{[^}]*\}/)[0].match(/--ix\d+:/g).length - 1;
    MOVE.slice(0, nb).forEach(([x, z], j) => Object.assign(ini, {[`ix${j + 1}`]: x, [`iy${j + 1}`]: -80 - 40 * j, [`iz${j + 1}`]: z, [`isc${j + 1}`]: 0}));
  }
  const t = await L.openAt(src, ini, {browser: br, page: {viewport: {width: +(E.VW || 960), height: +(E.VW || 960) * 9 / 16}}});
  if (E.Q) await t.p.evaluate(q => { document.getElementById('q' + q).checked = true; }, E.Q);
  const A = await L.arena(t); await t.p.mouse.move(A.cx, A.cy);
  // (from the page's first frames on for the drop: the clock is taken over at once, or the pages would start apart)
  if (scene !== 'move') { await L.ready(t, 60000); if (SCENES[scene][3]) await L.gun(t, SCENES[scene][3]); }
  if (scene === 'hold') { await L.face(t, [-150, -40, 60]).catch(() => {}); const [x, y] = await L.aim(t, [-150, -40, 60]); await L.click(t, x, y); await L.waitPhys(t, 0.5); }
  if (scene === 'look') await t.p.mouse.move(A.cx + 330 * A.u, A.cy - 60 * A.u);
  await t.p.evaluate(regs => {
    const LT = document.getElementById('LT'), ls = getComputedStyle(document.getElementById('LS')), clk = LT.getAnimations().find(a => a.animationName === 'clk');
    clk.pause(); clk.currentTime = 20000;
    window.__state = () => regs.map(n => ls.getPropertyValue('--' + n)).join();
    window.__step = (n, dt, sx, sy) => new Promise(r => { let k = 0;
      const f = () => { if (k++ >= n) { performance.mark('STEP1'); return r(window.__state()); } if (k === 1) performance.mark('STEP0');
        clk.currentTime += dt; if (sx || sy) window.scrollBy({left: sx, top: sy, behavior: 'instant'}); requestAnimationFrame(f); };
      requestAnimationFrame(f); });
  }, t.info.regs || ['X0', 'Y0', 'Z0', 'VX0', 'VZ0', 'YT', 'PT', 'X1', 'Y1', 'Z1', 'X2', 'Y2', 'Z2', 'X3', 'Y3', 'Z3', 'X4', 'Y4', 'Z4', 'X5', 'Y5', 'Z5', 'X6', 'Y6', 'Z6', 'SC1', 'SC2', 'SC3', 'SC4', 'SC5', 'SC6', 'GI', 'PAx', 'PBx']);
  return t;
}

(async () => {
  const args = process.argv.slice(2), scene = args[0] in SCENES ? args.shift() : E.SCENE || 'walk', pages = args;
  if (!pages.length) { console.error('usage: stepab.js [scene] a.html [b.html …]'); process.exit(2); }
  const ROUNDS = Math.ceil(+(E.ROUNDS || 12) / pages.length) * pages.length, [, sx, sy] = SCENES[scene], dt = 1000 / HZ;
  const br = await L.B.launch(); let ts = [];
  const open = async () => { for (const t of ts) await t.b.close(); ts = []; for (const p of pages) ts.push(await load(br, p, scene)); };
  await open();
  const rows = pages.map(() => []), differ = pages.map(() => 0), px = pages.map(() => []); let states = 0;
  for (const t of ts) await t.p.evaluate(([dt]) => window.__step(6, dt, 0, 0), [dt]);
  if (E.SHOTS) fs.mkdirSync(E.SHOTS, {recursive: true});
  for (let r = 0; r < ROUNDS; r++) {
    if (scene === 'move' && r) { await open(); for (const t of ts) await t.p.evaluate(([dt]) => window.__step(6, dt, 0, 0), [dt]); }
    const sg = r % 2 ? -1 : 1, st = new Array(pages.length);
    const {events} = await T.record(ts[0].p, {browser: true, categories: 'toplevel,devtools.timeline,blink.user_timing'}, async () => {
      for (let j = 0; j < pages.length; j++) { const k = (r + j) % pages.length; await ts[k].p.bringToFront(); st[k] = await ts[k].p.evaluate(a => window.__step(...a), [FRAMES, dt, sx * sg, sy * sg]); }
    });
    const m0 = events.filter(e => e.name === 'STEP0' && e.ph !== 'e').sort((a, b) => a.ts - b.ts), m1 = events.filter(e => e.name === 'STEP1' && e.ph !== 'e').sort((a, b) => a.ts - b.ts);
    if (m0.length !== pages.length || m1.length !== pages.length) throw new Error(`marks ${m0.length}/${m1.length}`);
    for (let j = 0; j < pages.length; j++) {
      const k = (r + j) % pages.length, a = m0[j], b = m1[j], X = events.filter(e => e.ph === 'X' && e.pid === a.pid && e.tid === a.tid && e.ts + e.dur > a.ts && e.ts < b.ts);
      const sty = X.filter(e => e.name === 'UpdateLayoutTree'), sum = (v, f) => v.reduce((p, e) => p + f(e), 0);
      rows[k].push({style: sum(sty, e => e.tdur / 1000) / FRAMES, main: sum(X.filter(e => e.name === 'ThreadControllerImpl::RunTask'), e => (e.tdur || 0) / 1000) / FRAMES,
        elems: sum(sty, e => (e.args && e.args.elementCount) || 0) / FRAMES, passes: sty.length / FRAMES, wall: (b.ts - a.ts) / 1000 / FRAMES});
    }
    states++;
    for (let k = 1; k < pages.length; k++) if (st[k] !== st[0]) differ[k]++;
    if (E.SHOTS) {
      const shot = []; for (let k = 0; k < pages.length; k++) { await ts[k].p.bringToFront(); shot.push(await ts[k].p.screenshot({path: path.join(E.SHOTS, `${String(r).padStart(2, '0')}-${k}.png`), animations: 'allow'})); }
      for (let k = 1; k < pages.length; k++) px[k].push(await ts[0].p.evaluate(async ([a, b]) => { const im = s => new Promise(r => { const i = new Image(); i.onload = () => r(i); i.src = 'data:image/png;base64,' + s; });
        const [x, y] = [await im(a), await im(b)], c = new OffscreenCanvas(x.width, x.height).getContext('2d'); c.drawImage(x, 0, 0); const p = c.getImageData(0, 0, x.width, x.height).data; c.drawImage(y, 0, 0); const q = c.getImageData(0, 0, x.width, x.height).data;
        let n = 0, mx = 0; for (let i = 0; i < p.length; i += 4) { const d = Math.max(Math.abs(p[i] - q[i]), Math.abs(p[i + 1] - q[i + 1]), Math.abs(p[i + 2] - q[i + 2])); if (d > 0) n++; mx = Math.max(mx, d); } return [n, mx]; }, [shot[0].toString('base64'), shot[k].toString('base64')]));
    }
  }
  await br.close();
  const med = (k, f) => q(rows[k].map(x => x[f]), 0.5), rat = (k, f, p) => q(rows[k].map((x, r) => x[f] / rows[0][r][f]), p);
  const w = Math.max(...pages.map(p => p.length));
  console.log(`${scene}, ${HZ} Hz, ${ROUNDS} rounds of ${FRAMES} frames${E.Q ? ', q ' + E.Q : ''}: per frame, thread ms (ratio to ${pages[0]}, median and IQR)`);
  for (let k = 0; k < pages.length; k++) console.log(`${pages[k].padEnd(w)}  style ${med(k, 'style').toFixed(2)} ${rat(k, 'style', .5).toFixed(3)} (${rat(k, 'style', .25).toFixed(3)}-${rat(k, 'style', .75).toFixed(3)})` +
    `  main ${med(k, 'main').toFixed(2)} ${rat(k, 'main', .5).toFixed(3)} (${rat(k, 'main', .25).toFixed(3)}-${rat(k, 'main', .75).toFixed(3)})  elems ${med(k, 'elems').toFixed(0)}  passes ${med(k, 'passes').toFixed(2)}` +
    (k ? `  state ${differ[k] ? `DIFFERS after ${differ[k]} of ${states} turns` : 'same'}` : '') + (px[k].length ? `  pixels differing ${q(px[k].map(x => x[0]), .5)} (max ${Math.max(...px[k].map(x => x[0]))}, by up to ${Math.max(...px[k].map(x => x[1]))})` : ''));
  if (E.JSON) console.log(JSON.stringify({scene, HZ, pages, rows}));
})().catch(e => { console.error(e); process.exit(1); });
