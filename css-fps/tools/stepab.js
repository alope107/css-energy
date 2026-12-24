// stepab.js [scene] a.html b.html [c.html …]: the cost of a frame in each page, the same frames in each, load-tolerant.
// The pages' clocks (#LC's clk) are paused and moved by hand, one refresh (HZ=60: 16.7 ms) per animation frame, and the
// arrows are scrolled by hand (the root scroller, a fixed step a frame), so every page plays exactly the same frames however
// slow the machine; all pages are open in one browser and take turns of TURN (5) frames, FRAMES (30) a round, ROUNDS (12). Per page:
//   style   ms of thread time of style recalc per frame (UpdateLayoutTree, both passes), and its ratio to the first page's:
//           the median over the frames, each against the same frame there, ± two standard errors. Give the first page twice
//           for the noise floor
//   main    the same for the whole main thread (every task)
//   elems   elements restyled per frame, passes per frame (counts: load can't change them)
//   state   whether every register was the same as the first page's after every turn (what's simulated is unchanged; the
//           times aside: TP, TF, the latches' L and R); "same to 0.001": a register reads back up to 1/64 px off
// Scenes (SCENE= or the first argument): walk (default: ↑ ↓ in the lab, no portals), strafe, look (the cursor in a turning
// zone), two (walking, L.TWO's portals placed), corner (strafing before two windows in the free corner), idle, gun (walking
// with the rift gun), hold (walking with a box held), move (every body dropped over two floor portals; the pages are
// reloaded each round). HZ=20: a slow device's frame (two steps of physics a frame). Q=min|lo|med. INI=k=v,…: start values.
// SHOTS=dir: a screenshot of every page after each round, <round>-<page>.png, and how many pixels differ from the first's.
// JSON=1: the numbers as a JSON line. Harness only.
const fs = require('fs'), path = require('path');
const L = require('./lib.js'), T = require('../../shared/js/trace.js');
const E = process.env, HZ = +(E.HZ || 60), TURN = +(E.TURN || 5), FRAMES = Math.ceil(+(E.FRAMES || 30) / TURN) * TURN;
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
    const ls = getComputedStyle(document.getElementById('LS')), clk = document.getAnimations().find(a => a.animationName === 'clk');
    clk.pause(); clk.currentTime = 20000;
    window.__state = () => regs.map(n => n + ' ' + ls.getPropertyValue('--' + n)).join();
    // n frames in a row, each marked: the scroll and the clock moved before each (as the compositor's scroll reaches a
    // frame; the scroll first, or its script API would lay the page out with the clock's change), in a task after the last
    window.__step = (n, dt, sx, sy) => new Promise(r => { let k = 0; const ch = new MessageChannel();
      ch.port1.onmessage = () => { performance.mark('STEP' + (k < n ? 0 : 1)); if (k++ === n) { ch.port1.close(); return r(); }
        if (sx || sy) window.scrollBy({left: sx, top: sy, behavior: 'instant'}); clk.currentTime += dt; requestAnimationFrame(() => ch.port2.postMessage(0)); };
      ch.port2.postMessage(0); });
  // (the times aside: a page's clock may start elsewhere)
  }, t.info.regs ? t.info.regs.filter(n => !/^(TP|TF|[LR][WX])$/.test(n)) : ['X0', 'Y0', 'Z0', 'VX0', 'VZ0', 'YT', 'PT', 'X1', 'Y1', 'Z1', 'X2', 'Y2', 'Z2', 'X3', 'Y3', 'Z3', 'X4', 'Y4', 'Z4', 'X5', 'Y5', 'Z5', 'X6', 'Y6', 'Z6', 'SC1', 'SC2', 'SC3', 'SC4', 'SC5', 'SC6', 'GI', 'PAx', 'PBx']);
  return t;
}

(async () => {
  const args = process.argv.slice(2), scene = args[0] in SCENES ? args.shift() : E.SCENE || 'walk', pages = args;
  if (!pages.length) { console.error('usage: stepab.js [scene] a.html [b.html …]'); process.exit(2); }
  const ROUNDS = Math.ceil(+(E.ROUNDS || 12) / pages.length) * pages.length, [, sx, sy] = SCENES[scene], dt = 1000 / HZ;
  const br = await L.B.launch(); let ts = [];
  const open = async () => { for (const t of ts) await t.b.close(); ts = []; for (const p of pages) ts.push(await load(br, p, scene)); };
  await open();
  const rows = pages.map(() => []), differ = pages.map(() => 0), off = pages.map(() => ({})), px = pages.map(() => []); let states = 0;
  // the pages take turns of TURN frames (each its own process), so a busy machine slows them alike
  const step = async (n, sx, sy) => { for (let i = 0; i < n; i += TURN) for (let j = 0; j < ts.length; j++) await ts[(i / TURN + j) % ts.length].p.evaluate(a => window.__step(...a), [TURN, dt, sx, sy]); };
  await step(6, 0, 0);
  if (E.SHOTS) fs.mkdirSync(E.SHOTS, {recursive: true});
  for (let r = 0; r < ROUNDS; r++) {
    if (scene === 'move' && r) { await open(); await step(6, 0, 0); }
    const sg = r % 2 ? -1 : 1, st = [];
    const {events} = await T.record(ts[0].p, {browser: true, categories: 'toplevel,devtools.timeline,blink.user_timing'}, () => step(FRAMES, sx * sg, sy * sg));
    for (const t of ts) st.push(await t.p.evaluate(() => window.__state()));
    // the frames, in the order they ran, each from its mark to the next one on its page's main thread
    const marks = events.filter(e => /^STEP[01]$/.test(e.name) && e.ph !== 'e').sort((a, b) => a.ts - b.ts), ends = FRAMES / TURN * pages.length;
    if (marks.length !== FRAMES * pages.length + ends) throw new Error(`${marks.length} marks`);
    const thread = new Map(); for (const e of events) if (e.ph === 'X' && (e.name === 'UpdateLayoutTree' || e.name === 'ThreadControllerImpl::RunTask')) { const k = e.pid + '/' + e.tid; if (!thread.has(k)) thread.set(k, []); thread.get(k).push(e); }
    const row = pages.map(() => ({per: [], main: [], elems: 0, passes: 0}));
    marks.forEach((a, n) => {
      if (a.name === 'STEP1') return;
      const turn = Math.floor(n / (TURN + 1)), i = Math.floor(turn / pages.length), k = (i + turn % pages.length) % pages.length, b = marks[n + 1];
      if (a.pid !== b.pid) throw new Error('marks out of order');
      const X = thread.get(a.pid + '/' + a.tid).filter(e => e.ts + e.dur > a.ts && e.ts < b.ts), sty = X.filter(e => e.name === 'UpdateLayoutTree'), sum = (v, f) => v.reduce((p, e) => p + f(e), 0);
      row[k].per.push(sum(sty, e => e.tdur / 1000)); row[k].main.push(sum(X.filter(e => e.name !== 'UpdateLayoutTree'), e => (e.tdur || 0) / 1000));
      row[k].elems += sum(sty, e => (e.args && e.args.elementCount) || 0) / FRAMES; row[k].passes += sty.length / FRAMES;
    });
    row.forEach((x, k) => rows[k].push(x));
    states++;
    const sorted = x => x.split(',').sort().join();
    for (let k = 1; k < pages.length; k++) if (sorted(st[k]) !== sorted(st[0])) {
      differ[k]++;
      const a = st[0].split(','), B = Object.fromEntries(st[k].split(',').map(v => v.split(' ')));     // (by name: a build may order its registers its own way)
      a.forEach((v, i) => { const [n, x] = v.split(' '), d = Math.abs(x - B[n]); if (d) off[k][n] = Math.max(off[k][n] || 0, d); });
    }
    if (E.SHOTS) {
      // (what turns by itself, the rims, held at one moment; no build stamp)
      const still = () => { const b = document.querySelector('.bid'); if (b) b.style.display = 'none'; for (const a of document.getAnimations()) if (a.timeline === document.timeline && a.playState === 'running' && a.effect.getComputedTiming().endTime === Infinity) { a.pause(); a.currentTime = 1000; } };
      const shot = []; for (let k = 0; k < pages.length; k++) { await ts[k].p.bringToFront(); await ts[k].p.evaluate(still); shot.push(await ts[k].p.screenshot({path: path.join(E.SHOTS, `${String(r).padStart(2, '0')}-${k}.png`), animations: 'allow'})); }
      for (let k = 1; k < pages.length; k++) px[k].push(await ts[0].p.evaluate(async ([a, b]) => { const im = s => new Promise(r => { const i = new Image(); i.onload = () => r(i); i.src = 'data:image/png;base64,' + s; });
        const [x, y] = [await im(a), await im(b)], c = new OffscreenCanvas(x.width, x.height).getContext('2d'); c.drawImage(x, 0, 0); const p = c.getImageData(0, 0, x.width, x.height).data; c.drawImage(y, 0, 0); const q = c.getImageData(0, 0, x.width, x.height).data;
        let n = 0, mx = 0; for (let i = 0; i < p.length; i += 4) { const d = Math.max(Math.abs(p[i] - q[i]), Math.abs(p[i + 1] - q[i + 1]), Math.abs(p[i + 2] - q[i + 2])); if (d > 0) n++; mx = Math.max(mx, d); } return [n, mx]; }, [shot[0].toString('base64'), shot[k].toString('base64')]));
    }
  }
  await br.close();
  // the ratio: each frame against the same frame of the first page; the median, ± two standard errors
  const rat = (k, f) => rows[k].flatMap((x, r) => x[f].map((v, i) => v / rows[0][r][f][i])).filter(isFinite), se = v => (q(v, .75) - q(v, .25)) / 1.349 * 1.2533 / Math.sqrt(v.length);
  const ms = (k, f) => q(rows[k].flatMap(x => x[f]), .5).toFixed(2), rs = (k, f) => k ? ` ${q(rat(k, f), .5).toFixed(3)}±${(2 * se(rat(k, f))).toFixed(3)}` : '', cnt = (k, f) => q(rows[k].map(x => x[f]), .5);
  const w = Math.max(...pages.map(p => p.length));
  console.log(`${scene}, ${HZ} Hz, ${ROUNDS} x ${FRAMES} frames${E.Q ? ', q ' + E.Q : ''}: thread ms per frame (median; ratio to ${pages[0]}, frame by frame)`);
  for (let k = 0; k < pages.length; k++) console.log(`${pages[k].padEnd(w)}  style ${ms(k, 'per')}${rs(k, 'per')}  main ${ms(k, 'main')}${rs(k, 'main')}  elems ${cnt(k, 'elems').toFixed(0)}  passes ${cnt(k, 'passes').toFixed(2)}` +
    (k ? `  state ${differ[k] ? `${Math.max(...Object.values(off[k])) < 1e-3 ? 'same to 0.001' : 'DIFFERS'} after ${differ[k]} of ${states} turns: ` + Object.entries(off[k]).sort((x, y) => y[1] - x[1]).slice(0, 8).map(([n, d]) => `${n} by ${d.toPrecision(2)}`).join(', ') : 'same'}` : '') + (px[k].length ? `  pixels differing ${q(px[k].map(x => x[0]), .5)} (max ${Math.max(...px[k].map(x => x[0]))}, by up to ${Math.max(...px[k].map(x => x[1]))})` : ''));
  if (E.JSON) console.log(JSON.stringify({scene, HZ, pages, rows}));
})().catch(e => { console.error(e); process.exit(1); });
