// smoke.js page.html [names] [repeat]: the game's behaviours, pass/fail, each in a fresh page of one browser (needs a PLAIN=1 build:
// BODYINFO); names (comma-separated) runs only those checks, each repeat times (a flake hunt: `jump 6`)
//   settle    the stack falls asleep, every register reads a number
//   load      the page arriving in parts (the parser stopped inside the gun wheel): no gun change at load, a notch is gun 1
//   walk      up arrow held 1 s (with a keyboard's repeat delay) walks without a pause and stops; the right arrow strafes
//             to the right (and the left one back), not forward
//   space     a Space press jumps (once while held): no walk, no gun change; Enter picks the next gun
//   guns      the wheel: down, down, down, up steps the guns 2, 3, 1, 3; Enter picks the next gun; Space (a jump) and
//             clicks (they click the button too) don't, nor does a click on the bar (it only shows the gun)
//   jump      Space jumps ~105 up and lands; walking into the step stops at its side; square on to it, walking and Space
//             lands on top (the arrow let go once over it)
//   box-jump  a box dropped from the tractor (the wheel's gun change drops it): a running jump onto it, and a jump from it
//   look      the middle doesn't turn; the side zones turn and the top zone tilts, only while hovered (leaving the
//             window stops them, no snap back); the cursor is a crosshair, an arrow over a zone
//   tractor   aimed at a box, a click holds it in front of the eye; the next click launches it
//   rift      with the second gun a click on the floor ahead puts portal A there
//   throw     a box launched into portal B comes out of portal A
//   fall-in   a portal opened under the sleeping stack: it wakes, falls in and comes out of B
//   through   the player walks into a floor portal and comes out of the wall portal facing the room
//   platform  a portal shot onto the step's top lands there; a shot at the block's side moves nothing and doesn't
//             replay the opening; a running jump into a floor portal brings the player up through the step's top
//   ceiling   dropping through a floor portal into a ceiling one: the eye never goes above the ceiling and no portal
//             window is drawn from behind (the stretch it used to make)
//   fit       a portal stays whole: low on a wall it touches the floor, by the step it slides clear of it, between
//             the step and the block it doesn't fit (blocked)
//   transit   walking through a wall portal: no rim restarts its opening, nothing is hidden, the eye never gets within
//             1.6 of the portal's plane (where the window drew the bare wall or a distorted view: the flash)
//   reset     the reset button puts the room back
// Real time, one check after another: run nothing else beside it (../shared/README.md#parallel-runs).
// The long walks repeat the held arrow 10 times a second, not a keyboard's 30: at 20-30 fps (recursion 3 in software
// compositing) 30 keydowns a second kept the harness waiting on the page for seconds, and the player walked on past
// the step or into the box before the check could react.
const L = require('./lib.js');
const page = process.argv[2];
const V = require('../../shared/js/verdict.js')(), ok = V.ok;
const r1 = v => Math.round(v * 10) / 10;
// the physics' speed against real time, at most: two steps of 1/90 s per frame, so a page under 45 fps (a loaded
// machine) runs slow (uneven frames give fewer steps still); the walking checks scale their distances by it (from a
// per-frame log's frame rate) and allow down to 70% of that
const rate = log => Math.min(1, 2 * (log.length - 1) / ((log[log.length - 1][0] - log[0][0]) / 1000) / 90);
// each check's page: a new page (own context) in the one browser, used once the room is at rest (every body asleep,
// the player still: ~0.9 s; fixed waits of 1.8-3 s and a browser per check made up ~45 s of the run)
const S = L.shared();
let rest = null;
const fresh = async () => { const t = await L.open(page, {browser: await S.browser()}); rest = await L.ready(t);
  if (rest === null) throw new Error('the room never came to rest'); return t; };
// each check runs in check(): a harness error (an aim that can't be reached, a page that crashed) is that check's FAIL,
// and the checks after it still run (one throw used to end the run, losing every later verdict); browsers it left open
// are closed (the shared browser stays, or is relaunched if it died). `smoke.js page [names] [repeat]` runs only the named checks (comma-separated), each `repeat` times.
const ONLY = process.argv[3] ? process.argv[3].split(',') : null, REPEAT = +(process.argv[4] || 1);
const ran = new Set();
async function check(name, fn) {
  if (ONLY && !ONLY.includes(name)) return;
  ran.add(name);
  for (let r = 0; r < REPEAT; r++) {
    try { await fn(); } catch (e) { ok(name, false, `harness error: ${String(e && e.message || e).split('\n')[0]}`); }
    finally { await L.closeAll(); }
  }
}

(async () => {
  const c = (await L.open(page, {browser: await S.browser()}).then(async t => { const i = t.info; await t.b.close(); return i; })).consts;
  const WV = c.WALKV || 260;     // the walking speed (units/s)
  await check('settle', async () => {
    const t = await fresh(); await L.waitPhys(t, 0.5);
    const regs = t.info.regs;
    const s = await L.state(t.p, regs);
    const bad = regs.filter(n => !Number.isFinite(s[n]));
    ok('settle', bad.length === 0 && s.SC3 > 45.5 && Math.abs(s.Y3 + 125) < 3,
       `at rest after ${rest} ms; ${bad.length} registers not numbers${bad.length ? ' (' + bad.slice(0, 5) + ')' : ''}; top box y ${r1(s.Y3)}, sleep counter ${r1(s.SC3)}`);
    await t.b.close();
  });
  await check('load', async () => {
    // the page arriving in parts (a slow network, or a loaded machine's parser yielding): the parser stops 150 and 152
    // slots into the gun wheel for 0.4 s. No gun change at load, and a notch is the next gun (the wheel's scroll range
    // grew under a still scroll and read as wheel steps: smoke's rift check found gun 2 after one notch; ui.css .gw>.ext)
    const res = [];
    for (const slot of [150, 152]) {
      const t = await L.openParts(page, slot, 400, {browser: await S.browser()}); await L.ready(t); await t.p.waitForTimeout(300);
      const w0 = (await L.state(t.p, ['WP'])).WP; await L.wheel(t, 100); const w1 = (await L.state(t.p, ['WP'])).WP;
      res.push([slot, w0, w1]); await t.b.close();
    }
    ok('load', res.every(([, w0, w1]) => w0 === 0 && w1 === 1), res.map(([s, w0, w1]) => `parser stopped at slot ${s}: gun ${w0} at load, ${w1} after a notch`).join('; '));
  });
  await check('walk', async () => {
    // the arrow keys as a keyboard sends them (one keydown, 500 ms repeat delay, repeats): no pause, and they stop
    const t = await fresh();
    const NM = ['Z0', 'X0', 'yt'];
    const s0 = await L.state(t.p, NM);
    await L.startLog(t.p);
    await L.hold(t, 'ArrowUp', 1000);
    await t.p.waitForTimeout(400);
    const log = await L.stopLog(t.p);
    const s1 = await L.state(t.p, NM);
    // the longest stretch of frames without motion between the first motion and the key's release (~1000 ms)
    let gap = 0, last = null;
    for (let k = 1; k < log.length; k++) {
      if (Math.abs(log[k][2] - log[k - 1][2]) > 0.05) { if (last !== null) gap = Math.max(gap, log[k][0] - last); last = log[k][0]; }
      if (log[k][0] > 1000) break;
    }
    const tail = log.filter(r => r[0] > 1000).reduce((m, r, k, a) => k && Math.abs(r[2] - a[k - 1][2]) > 0.05 ? r[0] : m, 1000);
    await t.p.waitForTimeout(600); const s1b = await L.state(t.p, NM);     // (the walk settled: a slow page slides on)
    await L.hold(t, 'ArrowRight', 1000); await t.p.waitForTimeout(600);
    const s2 = await L.state(t.p, NM);
    await L.hold(t, 'ArrowLeft', 1000); await t.p.waitForTimeout(600);
    const s3 = await L.state(t.p, NM);
    const k = rate(log);
    const frame = (log[log.length - 1][0] - log[0][0]) / (log.length - 1);     // (ms per frame: a slow page pauses longer; the repeat delay would be a pause of 250+ ms)
    ok('walk', s0.Z0 - s1.Z0 > 180 * Math.min(1, 0.7 * k / 0.9) && Math.abs(s1.X0 - s0.X0) < 5 && gap < 100 + 3 * frame && tail < 1300 + 6 * frame &&
       s2.X0 - s1b.X0 > 180 * Math.min(1, 0.7 * k / 0.9) && Math.abs(s2.Z0 - s1b.Z0) < 5 && s2.X0 - s3.X0 > 180 * Math.min(1, 0.7 * k / 0.9) && Math.abs(s3.Z0 - s2.Z0) < 5,
       `forward ${r1(s0.Z0 - s1.Z0)} (sideways ${r1(s1.X0 - s0.X0)}), longest pause while held ${gap} ms, last motion ${tail} ms (key up ~1000); the right arrow strafed ${r1(s2.X0 - s1b.X0)} right (forward ${r1(s1b.Z0 - s2.Z0)}), the left ${r1(s2.X0 - s3.X0)} back; physics at up to ${r1(k * 100)}% of real time`);
    await t.b.close();
  });
  await check('space', async () => {
    // Space: a press jumps, once while held (it lands and stays down); it neither walks nor picks a gun, nor does its
    // release (it clicks the page's button, as Enter does); Enter picks the next gun
    const t = await fresh();
    const NM = ['Z0', 'X0', 'Y0', 'WP'];
    // (standing still on the floor first: on a loaded page the player can still be dropping in from the start, and a
    // press in the air is only kept JBUF)
    for (let k = 0, n = 0; k < 100 && n < 4; k++) { await t.p.waitForTimeout(60); const v = await L.state(t.p, ['Y0', 'VY0']); n = Math.abs(v.VY0) < 1 && Math.abs(v.Y0 + 22) < 1 ? n + 1 : 0; }
    const s0 = await L.state(t.p, NM);
    // held until it has risen, landed, and 0.6 s more (by state: on a loaded machine physics runs slower than real time)
    // (the height watched in the page every frame: polled from here on a loaded machine, the samples were far enough
    // apart to miss the top)
    await t.p.evaluate(() => { const s = getComputedStyle(document.getElementById('LS')); const w = window.__j = {hi: 0, late: 0, landed: 0};
      const f = () => { if (window.__j !== w) return; const y = +s.getPropertyValue('--Y0'), vy = +s.getPropertyValue('--VY0'); w.hi = Math.min(w.hi, y);
        if (!w.landed && w.hi < -60 && y > -23 && Math.abs(vy) < 1) w.landed = performance.now();
        if (w.landed) w.late = Math.min(w.late, y); requestAnimationFrame(f); }; requestAnimationFrame(f); });
    const ctl = {}, p = L.hold(t, ' ', 20000, {ctl});
    await t.p.waitForFunction(() => window.__j.landed && performance.now() - window.__j.landed > 600, null, {polling: 100, timeout: 20000}).catch(() => {});
    ctl.stop = true; await p; await t.p.waitForTimeout(400);
    const {hi, late, landed} = await t.p.evaluate(() => { const w = window.__j; window.__j = null; return w; });
    const s1 = await L.state(t.p, NM);
    await L.tap(t, 'Enter'); await t.p.waitForTimeout(250);
    const s2 = await L.state(t.p, NM);
    ok('space', s1.WP === 0 && s2.WP === 1 && Math.hypot(s1.X0 - s0.X0, s1.Z0 - s0.Z0) < 1 && hi < -22 - 90 && landed && late > -24 && Math.abs(s1.Y0 + 22) < 1,
       `held: rose ${r1(-22 - hi)}, ${landed ? `landed, then rose ${r1(-22 - late)} in 0.6 s still held` : 'never landed'}, moved ${r1(Math.hypot(s1.X0 - s0.X0, s1.Z0 - s0.Z0))}, gun ${s0.WP} -> ${s1.WP}; Enter: gun ${s2.WP}`);
    await t.b.close();
  });
  await check('guns', async () => {
    // the gun wheel and Enter step the guns; Space (a jump) and clicks don't, the bar's tiles included
    const t = await fresh();
    const wp = [];
    const gun = async () => wp.push((await L.state(t.p, ['WP'])).WP);
    for (const dy of [100, 100, 100, -100]) { await L.wheel(t, dy); await gun(); }
    for (let k = 0; k < 2; k++) { await L.tap(t, 'Enter'); await t.p.waitForTimeout(200); await gun(); }
    await L.tap(t, ' '); await t.p.waitForTimeout(900); await gun();
    const A = await L.arena(t); await L.click(t, A.cx, A.cy); await t.p.waitForTimeout(300); await gun();
    await L.press(t, '.bar .wp0'); await t.p.waitForTimeout(300); await gun();     // (the bar only shows the gun)
    ok('guns', wp.join() === '1,2,0,2,0,1,1,1,1', `the wheel picked guns ${wp.slice(0, 4)}; Enter, Enter: ${wp.slice(4, 6)}; after Space, a click and a click on the bar's first tile: ${wp.slice(6)} (unchanged)`);
    await t.b.close();
  });
  await check('jump', async () => {
    // Space jumps and lands; walking into the step stops at its side; walking and Space lands on its top
    const t = await fresh();
    const NM = ['X0', 'Y0', 'Z0'];
    let top = 0;
    await L.tap(t, ' ');
    for (let k = 0; k < 25; k++) { top = Math.min(top, (await L.state(t.p, ['Y0'])).Y0); await t.p.waitForTimeout(40); }
    const settle = async () => { let s, n = 0; for (let k = 0; k < 60 && n < 4; k++) { await t.p.waitForTimeout(80); const v = await L.state(t.p, ['VY0', 'Y0']); n = Math.abs(v.VY0) < 1 ? n + 1 : 0; } };
    await settle();
    const s0 = await L.state(t.p, NM);
    const P = t.info.plats[0];
    await L.face(t, [P.x, -40, P.z]);       // walking goes the way the view faces
    // walk (up arrow) until the step's front face stops the player (z stops), then let go
    // (stopped: z still at the face for 0.3 s, or anywhere for 0.8 s, so a slow page doesn't look stopped between two
    // frames. The walk meets the face ~34 degrees off square and slides along it towards the corner, which a fast page
    // reached within the 0.8 s it used to wait.)
    const face = P.z + P.hz + 22;
    const ctl = {}, walk1 = L.hold(t, 'ArrowUp', 30000, {ctl, rate: 10});
    let s1 = await L.state(t.p, NM), since = Date.now();
    for (let k = 0; k < 400; k++) {
      await t.p.waitForTimeout(60); const s = await L.state(t.p, NM);
      if (Math.abs(s.Z0 - s1.Z0) > 0.2) { since = Date.now(); s1 = s; } else if (Date.now() - since > (Math.abs(s.Z0 - face) < 2 ? 300 : 800)) break;
    }
    ctl.stop = true; await walk1; await settle();
    // then square on to the face (no slide), walking into it, jump: it lands on the step's top. The arrow is let go as
    // soon as the player is over the top, as a keyboard stops an arrow's repeats once Space is pressed: in the air the
    // jump keeps its velocity, and the landing stops it. (Walking on until it stood on the top, the latch's ~0.25 s
    // and a loaded harness's lag walked it off the far side: seen at x -462 on the floor.)
    { const x = Math.max(P.x - P.hx + 40, Math.min(P.x + P.hx - 40, (await L.state(t.p, ['X0'])).X0));
      await L.face(t, [x, -40, P.z - P.hz]); }
    const c2 = {}, walk2 = L.hold(t, 'ArrowUp', 12000, {ctl: c2, rate: 10});
    await t.p.waitForTimeout(300);
    await L.tap(t, ' ');
    await t.p.waitForFunction(`(() => { const s = getComputedStyle(document.getElementById('LS')), g = n => +s.getPropertyValue('--' + n);
      return g('Y0') < ${-P.top - 22} && Math.abs(g('X0') - ${P.x}) < ${P.hx} && Math.abs(g('Z0') - ${P.z}) < ${P.hz - 10}; })()`, null, {polling: 'raf', timeout: 6000}).catch(() => {});
    c2.stop = true; await walk2; await settle();
    const s2 = await L.state(t.p, NM);
    const onTop = Math.abs(s2.Y0 + P.top + 22) < 2 && Math.abs(s2.X0 - P.x) < P.hx && Math.abs(s2.Z0 - P.z) < P.hz;
    ok('jump', top < -22 - 90 && Math.abs(s0.Y0 + 22) < 1 && Math.abs(s1.Z0 - face) < 6 && Math.abs(s1.Y0 + 22) < 1 && onTop,
       `Space: up to ${r1(-22 - top)} above the floor, landed at y ${r1(s0.Y0)}; walking into the step stopped at ${r1(s1.X0)}, ${r1(s1.Z0)} (its side + r: z ${face}); walk + Space: at ${[s2.X0, s2.Y0, s2.Z0].map(r1)} (on top: y ${-P.top - 22})`);
    await t.b.close();
  });
  await check('box-jump', async () => {
    // (a scripted run-up and jump: on a loaded machine the harness's timing can miss it, so one retry on a fresh page)
    const attempt = async () => {
      // a box carried with the tractor and dropped (a gun change drops it); jump onto it from beside it, and from it
      const t = await fresh();
      const NM = ['X0', 'Y0', 'Z0', 'VY0', 'X6', 'Y6', 'Z6'];
      const st = () => L.state(t.p, NM);
      let s = await st();
      let [x, y] = await L.aim(t, [s.X6, s.Y6, s.Z6]);
      await L.click(t, x, y); await t.p.waitForTimeout(1000);
      const A = await L.arena(t);
      await t.p.mouse.move(x, A.cy); await t.p.waitForTimeout(600);     // a level look: the box hangs ahead at eye height
      await L.wheel(t, 100, {stay: true}); await t.p.waitForTimeout(600); await L.wheel(t, -100, {stay: true}); await t.p.waitForTimeout(300);
      s = await st();
      await L.face(t, [s.X6, -40, s.Z6]);
      // back off (a run-up), walk at it (up arrow), jump (Space) ~135 units out, where a jump at walking speed comes down
      // on its top. The held arrow walks it off a box 60 wide within ~0.1 s of landing, so jump again on the way down over
      // it: the press is kept JBUF s and jumps as it lands. From the box's top that peaks ~105 above it (y ~ -187); from
      // the floor at y ~ -127.
      // (backed off by distance, 230 from the box: 1.1 s of it was ~260 at full speed, and less than 135 at half; both
      // distances at 260 units/s, scaled by the walking speed WV: a jump's reach grows with it)
      const dist = () => { const s = getComputedStyle(document.getElementById('LS')), g = n => +s.getPropertyValue('--' + n);
        return Math.hypot(g('X6') - g('X0'), g('Z6') - g('Z0')); };
      { const bc = {}, back = L.hold(t, 'ArrowDown', 6000, {ctl: bc, rate: 10});
        await t.p.waitForFunction(`(${dist})() > ${230 * WV / 260}`, null, {polling: 'raf', timeout: 6000}).catch(() => {}); bc.stop = true; await back; }
      await t.p.waitForTimeout(700);
      s = await st(); await L.face(t, [s.X6, -40, s.Z6]);
      const ctl = {}, walk = L.hold(t, 'ArrowUp', 30000, {ctl, rate: 10});
      // (watched in the page each frame: polling from here lagged ~50 ms, and at 30 fps the jump came late, onto the
      // box's far edge, and slid off)
      await t.p.waitForFunction(`(${dist})() < ${160 * WV / 260}`, null, {polling: 'raf', timeout: 20000}).catch(() => {});
      await L.tap(t, ' ');
      const over = await t.p.waitForFunction(() => { const s = getComputedStyle(document.getElementById('LS')), g = n => +s.getPropertyValue('--' + n);
        return g('VY0') > 0 && g('Y0') < -84 && Math.hypot(g('X6') - g('X0'), g('Z6') - g('Z0')) < 55 &&
          Object.fromEntries(['X0', 'Y0', 'Z0', 'X6', 'Z6'].map(n => [n, g(n)])); }, null, {polling: 'raf', timeout: 4000}).then(h => h.jsonValue()).catch(() => null);
      // coming down over it: tap Space every 120 ms (in the air a press only renews the 0.2 s jump buffer) until it jumps
      let top = 0;
      for (let k = 0; over && k < 20; k++) {
        await L.tap(t, ' ', 90); await t.p.waitForTimeout(150);     // (a gap past Space's 0.12 s hold: ui.css)
        const v = await st(); top = Math.min(top, v.Y0); if (v.VY0 < -100 && v.Y0 < -100) break;
      }
      for (let k = 0; k < 30; k++) { await t.p.waitForTimeout(30); top = Math.min(top, (await st()).Y0); }
      ctl.stop = true; await walk;
      const P = s.Y6 - 30 - 22;     // the box's top + r
      const res = {pass: !!over && top < P - 90, msg: over ? `over the box at ${[over.X0, over.Y0, over.Z0].map(r1)} (box at ${[over.X6, over.Z6].map(r1)}), jumping again as it landed: up to y ${r1(top)} (from its top, y ${r1(P)}: ~${r1(P - 105)}; from the floor ~-127)` : 'never came down over the box'};
      await t.b.close();
      return res;
    };
    const r1st = await attempt(), r2nd = r1st.pass ? null : await attempt();
    ok('box-jump', r1st.pass || r2nd.pass, r1st.msg + (r2nd ? ` | retry: ${r2nd.msg}` : ''));
  });

  await check('look', async () => {
    // the mouse: in the middle it doesn't turn; the right zone turns right, the top zone tilts up, and both stop when
    // the cursor leaves them (or the window: no snap back); the cursor is a crosshair, an arrow over a zone
    const t = await fresh();
    const A = await L.arena(t), c = t.info.consts;
    const at = (vx, vy) => t.p.mouse.move(A.cx + vx * A.u, A.cy + vy * A.u);
    await at(40, 20); await t.p.waitForTimeout(500);
    const l0 = await L.look(t);
    await t.p.waitForTimeout(400);
    const l1 = await L.look(t);
    await at(c.VW / 2 - 15, 0); await t.p.waitForTimeout(800);
    await at(0, 0); await t.p.waitForTimeout(150);
    const l2 = await L.look(t);
    await t.p.waitForTimeout(400);
    const l3 = await L.look(t);
    await at(0, -(c.VH / 2 - 15)); await t.p.waitForTimeout(500);
    await at(0, 0); await t.p.waitForTimeout(150);
    const l4 = await L.look(t);
    await t.p.mouse.move(-40, A.cy); await t.p.waitForTimeout(400);     // off the window
    const l5 = await L.look(t);
    const cur = await t.p.evaluate(([x1, y1, x2, y2]) => [getComputedStyle(document.elementFromPoint(x1, y1)).cursor, getComputedStyle(document.elementFromPoint(x2, y2)).cursor],
                                   [A.cx, A.cy, A.cx + (c.VW / 2 - 5) * A.u, A.cy]);
    const d = (a, b) => Math.abs(a - b);
    ok('look', d(l1.yt, l0.yt) < 0.01 && d(l1.pitch, l0.pitch) < 0.01 && l2.yt - l1.yt > 0.4 && d(l3.yt, l2.yt) < 0.02 && l4.pitch - l3.pitch > 0.1 &&
       d(l5.yt, l4.yt) < 0.02 && d(l5.pitch, l4.pitch) < 0.02 && cur[0] === 'crosshair' && cur[1] === 'e-resize',
       `in the middle: turned ${r1(l1.yt - l0.yt)}; 0.8 s in the right zone turned ${r1(l2.yt - l1.yt)} rad, then ${r1(l3.yt - l2.yt)} in 0.4 s; ` +
       `0.5 s in the top zone tilted ${r1(l4.pitch - l3.pitch)} rad up; off the window: ${r1(l5.yt - l4.yt)}, ${r1(l5.pitch - l4.pitch)}; cursor ${cur[0]}, ${cur[1]} in the zone`);
    await t.b.close();
  });
  await check('tractor', async () => {
    const t = await fresh();
    const NM = ['X3', 'Y3', 'Z3', 'VX3', 'VY3', 'VZ3', 'GI', 'X0', 'Y0', 'Z0'];
    let s = await L.state(t.p, NM);
    const [x, y] = await L.aim(t, [s.X3, s.Y3, s.Z3]);
    await L.click(t, x, y);
    await L.waitPhys(t, 0.9);
    s = await L.state(t.p, NM);
    const d = Math.hypot(s.X3 - s.X0, s.Y3 - (s.Y0 - c.EYE), s.Z3 - s.Z0);
    const R = Math.hypot(25, 25, 25);
    const held = s.GI === 4 && Math.abs(d - (R + 110)) < 40;
    const A = await L.arena(t);
    await L.click(t, x, y - 80 * A.u);     // launched over the rest of the stack
    await t.p.waitForTimeout(60);
    const s2 = await L.state(t.p, NM);
    const v = Math.hypot(s2.VX3, s2.VY3, s2.VZ3);
    ok('tractor', held && s2.GI === 0 && v > 600, `held ${s.GI} at ${r1(d)} from the eye (want ${r1(R + 110)}); after the second click held ${s2.GI}, speed ${r1(v)}`);
    await t.b.close();
  });
  await check('rift', async () => {
    const t = await fresh();
    await L.wheel(t, 100);
    const w = await L.state(t.p, ['WP']);
    const [x, y] = await L.aim(t, [0, 0, 200]);
    await L.click(t, x, y);
    await L.waitPhys(t, 0.3);
    const s = await L.state(t.p, ['PAs', 'PAx', 'PAy', 'PAz', 'PBs']);
    ok('rift', w.WP === 1 && s.PAs === 1 && Math.abs(s.PAy) < 0.5 && s.PAz > 0 && s.PAz < 380 && s.PBs === 5,
       `weapon ${w.WP}; portal A on surface ${s.PAs} at ${[s.PAx, s.PAy, s.PAz].map(r1)}; B still on ${s.PBs}`);
    await t.b.close();
  });
  await check('throw', async () => {
    const t = await fresh();
    const NM = ['X4', 'Y4', 'Z4', 'VX4', 'VY4', 'VZ4', 'GI', 'PBx', 'PBy', 'PBz', 'PAx', 'yt', 'PT'];
    let s = await L.state(t.p, NM);
    let [x, y] = await L.aim(t, [s.X4, s.Y4, s.Z4]);
    await L.click(t, x, y);
    await L.waitPhys(t, 0.9);
    // aimed above B's middle by the fall on the way (launched at gen.py's LAUNCH, 1500/s, ~0.55 s to B): aimed at the
    // middle, it landed short and slid into B's lower edge, or, a few px lower, beside it (393.9,-18,-460.6: 1 run in 3-8)
    const h = await L.state(t.p, ['X4', 'Z4']), fl = Math.hypot(s.PBx - h.X4, s.PBz - h.Z4) / 1500;
    [x, y] = await L.aim(t, [s.PBx, s.PBy - 0.5 * +c.GRAV * fl * fl, s.PBz]);
    await t.p.mouse.move(x, y); await L.waitPhys(t, 0.6);     // (the held box swings after the view, in physics steps)
    const pre = await L.state(t.p, NM);
    await L.click(t, x, y);
    const post = await L.state(t.p, NM);
    // (in physics time: under load a 1.6 s wall-clock wait ended with the box still on its way, near B)
    const out = await L.until(t, async () => { s = await L.state(t.p, NM); return s.X4 < s.PAx + 100 && s; }, 2);
    ok('throw', !!out, out ? `box 4 came out of portal A at ${[out.X4, out.Y4, out.Z4].map(r1)}` : `box 4 never came out of A (last at ${[s.X4, s.Y4, s.Z4].map(r1)}; before the launch held ${pre.GI}, box at ${[pre.X4, pre.Y4, pre.Z4].map(r1)}, view ${r1(pre.yt)},${r1(pre.PT)}, cursor ${r1(x)},${r1(y)}; after it held ${post.GI}, box velocity ${[post.VX4, post.VY4, post.VZ4].map(r1)})`);
    await t.b.close();
  });
  await check('fall-in', async () => {
    // a portal opened under the sleeping stack: the shot wakes it, it falls in and comes out of B
    const t = await fresh();
    const s0 = await L.state(t.p, ['SC1', 'Y1', 'PBz']);
    await L.gun(t, 1);
    const [x, y] = await L.aim(t, [-60, 0, -120]);
    await L.click(t, x, y);
    const out = await L.until(t, async () => { const s = await L.state(t.p, ['X1', 'Y1', 'Z1', 'PAs']);
      return s.Z1 > s0.PBz && s.Z1 < s0.PBz + 200 && s.X1 > 100 && s; }, 2.5);
    ok('fall-in', s0.SC1 > 45.5 && !!out, out ? `the stack's bottom box (asleep: ${r1(s0.SC1)}) fell through A and came out of B at ${[out.X1, out.Y1, out.Z1].map(r1)}` : `box 1 never came out of B (asleep at the start: ${r1(s0.SC1)})`);
    await t.b.close();
  });
  await check('through', async () => {
    const t = await fresh();
    await L.gun(t, 1);
    const [x, y] = await L.aim(t, [0, 0, 180]);
    await L.click(t, x, y);
    await t.p.waitForTimeout(300);
    const a = await L.state(t.p, ['PAs', 'PAz', 'PBx', 'PBz']);
    const A = await L.arena(t);
    await t.p.mouse.move(A.cx, A.cy);      // look straight ahead, so walking goes straight
    const ctl = {}, walk = L.hold(t, 'ArrowUp', 15000, {ctl, rate: 10});
    const out = await L.until(t, async () => { const s = await L.state(t.p, ['X0', 'Y0', 'Z0', 'yt']);
      return Math.abs(s.X0 - a.PBx) < 30 && s.Z0 < 0 && s; }, 10, 30);     // (out of B: x jumps to B's)
    ctl.stop = true; await walk;
    ok('through', a.PAs === 1 && !!out && Math.abs(((out.yt % 6.2832) + 6.2832) % 6.2832 - Math.PI) < 0.05,
       out ? `portal A on the floor at z ${r1(a.PAz)}; the player came out at ${[out.X0, out.Y0, out.Z0].map(r1)}, facing ${r1(out.yt)} rad` : 'the player never came out of B');
    await t.b.close();
  });
  await check('platform', async () => {
    // portals on platforms: from right in front of the step (from the start the eye is only 12 above its top, too flat
    // to reach it), a shot onto its top lands there (a floor portal on platform 1); one at the block's side moves
    // nothing and doesn't replay the opening (PAn); a running jump into a floor portal B brings the player up through
    // the step's top. (Walking in doesn't: a floor portal into a floor portal keeps the player's energy, and it settles
    // half in each, like any body. On main to 2026-12-06 it rose 2 EYE a crossing and walked in; ARCHITECTURE §3.)
    const t = await fresh();
    const P = t.info.plats[0], Q = t.info.plats[1];
    const PA = ['PAs', 'PAx', 'PAy', 'PAz', 'PAg', 'PAn'];
    await L.face(t, [P.x, -40, P.z]);
    { const ctl = {}, w = L.hold(t, 'ArrowUp', 20000, {ctl, rate: 10}); let s1 = await L.state(t.p, ['Z0']), since = Date.now();
      for (let k = 0; k < 400; k++) { await t.p.waitForTimeout(60); const s = await L.state(t.p, ['Z0']); if (Math.abs(s.Z0 - s1.Z0) > 0.2) { since = Date.now(); s1 = s; } else if (Date.now() - since > 800) break; }
      ctl.stop = true; await w; await t.p.waitForTimeout(600); }
    await L.gun(t, 1);
    let [x, y] = await L.aim(t, [P.x, -P.top, P.z + 20]); await L.click(t, x, y); await L.waitPhys(t, 0.4);
    const a1 = await L.state(t.p, PA);
    [x, y] = await L.aim(t, [Q.x + Q.hx * 0.5, -Q.top / 2, Q.z + Q.hz]); await L.click(t, x, y); await L.waitPhys(t, 0.4);
    const a2 = await L.state(t.p, PA);
    await L.gun(t, 2);
    // B on the floor ~470 ahead of the step's front (a run-up: the walk is at full speed by the jump)
    await L.face(t, [-200, -40, 420]); [x, y] = await L.aim(t, [-200, 0, 420]); await L.click(t, x, y); await L.waitPhys(t, 0.4);
    const pb = await L.state(t.p, ['PBx', 'PBz']);
    await L.face(t, [pb.PBx, 0, pb.PBz]);
    const ctl = {}, walk = L.hold(t, 'ArrowUp', 20000, {ctl, rate: 10});
    // Space where the jump brings the centre down to the floor's plane ~15 short of B's middle: the time that takes
    // (up JUMPV, down to the plane from r above it) times the horizontal speed now (which varies with the frame pacing),
    // watched in the page each frame (as box-jump does)
    const T = (+c.JUMPV + Math.sqrt(c.JUMPV ** 2 + 2 * c.GRAV * 22)) / c.GRAV + 0.03;
    await t.p.waitForFunction(`(() => { const s = getComputedStyle(document.getElementById('LS')), g = n => +s.getPropertyValue('--' + n);
      return Math.hypot(${pb.PBx} - g('X0'), ${pb.PBz} - g('Z0')) < Math.hypot(g('VX0'), g('VZ0')) * ${T} + 15; })()`, null, {polling: 'raf', timeout: 20000}).catch(() => {});
    await L.tap(t, ' ');
    const sj = await L.state(t.p, ['X0', 'Y0', 'Z0', 'VX0', 'VZ0']);
    // (for a failure's message: the highest and deepest the player went, per frame)
    await t.p.evaluate(() => { const s = getComputedStyle(document.getElementById('LS')); const w = window.__pf = {hi: 1e9, lo: -1e9};
      const f = () => { if (window.__pf !== w) return; const y = +s.getPropertyValue('--Y0'); w.hi = Math.min(w.hi, y); w.lo = Math.max(w.lo, y); requestAnimationFrame(f); }; f(); });
    let out = null, se = null;
    for (let k = 0; k < 200 && !out; k++) { const s = se = await L.state(t.p, ['X0', 'Y0', 'Z0']); if (s.Y0 < -P.top - 10 && Math.abs(s.X0 - P.x) < P.hx && Math.abs(s.Z0 - P.z) < P.hz) out = s; await t.p.waitForTimeout(30); }
    ctl.stop = true; await walk;
    const pf = await t.p.evaluate(() => { const w = window.__pf; window.__pf = null; return w; });
    ok('platform', a1.PAs === 1 && a1.PAg === 1 && Math.abs(a1.PAy + P.top) < 0.5 && PA.every(n => Math.abs(a2[n] - a1[n]) < 0.01) && !!out,
       `on the step's top: surface ${a1.PAs}, platform ${a1.PAg - 1}, at ${[a1.PAx, a1.PAy, a1.PAz].map(r1)}; after a shot at the block's side: ${PA.every(n => Math.abs(a2[n] - a1[n]) < 0.01) ? 'unchanged (opening not replayed)' : 'moved: ' + JSON.stringify(a2)}; ` +
       (out ? `out of the step's top at ${[out.X0, out.Y0, out.Z0].map(r1)}` : `never came out of the step (Space at ${[sj.X0, sj.Z0].map(r1)}, ${r1(Math.hypot(pb.PBx - sj.X0, pb.PBz - sj.Z0))} from B's middle at ${[pb.PBx, pb.PBz].map(r1)}, ` +
        `speed ${r1(Math.hypot(sj.VX0, sj.VZ0))}; y from ${r1(pf.hi)} up to ${r1(pf.lo)} down; ended at ${[se.X0, se.Y0, se.Z0].map(r1)})`));
    await t.b.close();
  });
  await check('ceiling', async () => {
    // floor portal under the player, ceiling portal B: per frame (in the page), the eye stays below the ceiling and
    // B's window isn't drawn while the eye is behind its plane
    const t = await fresh();
    const A = await L.arena(t), c = t.info.consts;
    await L.gun(t, 2);
    let [x, y] = await L.aim(t, [0, -c.CEIL, -150]); await L.click(t, x, y); await L.waitPhys(t, 0.3);
    await L.gun(t, 1);
    await t.p.mouse.move(A.cx, A.cy + (c.VH / 2 - 5) * A.u);     // look all the way down (as long as that takes)
    for (let k = 0; k < 150 && (await L.state(t.p, ['PT'])).PT > -0.95; k++) await t.p.waitForTimeout(100);
    await t.p.mouse.move(A.cx, A.cy + 200 * A.u); await t.p.waitForTimeout(100);
    await t.p.evaluate(() => { const ls = getComputedStyle(document.getElementById('LS')), w = document.querySelector('.cam>.pB>.win'), cam = document.querySelector('.cam');
      const log = window.__j = []; const f = () => { const s = getComputedStyle(w); log.push([parseFloat(ls.getPropertyValue('--Y0')), parseFloat(getComputedStyle(cam).getPropertyValue('--ey')), parseFloat(s.getPropertyValue('--xn')), s.display]); if (log.length < 2000 && !window.__stop) requestAnimationFrame(f); }; requestAnimationFrame(f); });
    const before = await L.state(t.p, ['PT', 'PBs', 'PBy', 'Z0']);
    await L.click(t, A.cx, A.cy + 200 * A.u);       // portal A on the floor under the player
    await L.waitPhys(t, 0.2); const pa = await L.state(t.p, ['PAs', 'PAz']);
    await t.p.mouse.move(A.cx, A.cy);
    // until it has come out of the ceiling and landed (or 12 s: a slow page)
    { let out = false; await L.until(t, async () => { const s = await L.state(t.p, ['Y0', 'VY0']); if (s.Y0 < -c.CEIL / 2) out = true; return out && s.Y0 > -30 && Math.abs(s.VY0) < 1; }, 8, 100); }
    const j = await t.p.evaluate(() => { window.__stop = 1; return window.__j; });
    const through = j.some(r => r[0] < -c.CEIL / 2), topEye = Math.min(...j.map(r => r[1])), behind = j.filter(r => r[2] < 0.6 && r[3] !== 'none').length;
    ok('ceiling', through && topEye > -c.CEIL && behind === 0,
       `${through ? 'came out of the ceiling' : `never came out of the ceiling (pitch ${r1(before.PT)}, B on ${before.PBs} at y ${r1(before.PBy)}, A on ${pa.PAs} at z ${r1(pa.PAz)}, the player at z ${r1(before.Z0)})`}; the eye's highest: y ${r1(topEye)} (the ceiling: ${-c.CEIL}); frames with B's window drawn from behind: ${behind}`);
    await t.b.close();
  });
  await check('fit', async () => {
    // a portal is never cut off: low on a wall it sits on the floor's line (no sinking); on the floor by the step it
    // slides clear of the step's footprint; between the step and the block there's no room: blocked, nothing moves
    const t = await fresh();
    const PA = ['PAs', 'PAx', 'PAy', 'PAz', 'PAn'];
    const P = t.info.plats[0], c = Object.fromEntries(Object.entries(t.info.consts).map(([k, v]) => [k, +v]));
    await L.gun(t, 1);
    const shot = async pt => { const [x, y] = await L.aim(t, pt); await L.click(t, x, y); await L.waitPhys(t, 0.4); return L.state(t.p, PA); };
    const w = await shot([-c.WX, -15, 100]);
    const f = await shot([P.x + P.hx + 30, 0, P.z + P.hz + 30]);
    const b = await shot([-350, 0, -255]);
    const same = PA.every(n => Math.abs(b[n] - f[n]) < 0.01);
    ok('fit', w.PAs === 3 && Math.abs(w.PAy + c.PH) < 0.5 && f.PAs === 1 && f.PAx >= P.x + P.hx + c.PW - 0.5 && same,
       `low on the left wall: centre y ${r1(w.PAy)} (bottom on the floor: -${c.PH}); on the floor by the step: x ${r1(f.PAx)} (clear of it from ${P.x + P.hx + c.PW}); between the step and the block: ${same ? 'blocked, nothing moved' : 'moved: ' + JSON.stringify(b)}`);
    await t.b.close();
  });
  await check('transit', async () => {
    // through wall portal A: per frame (in the page), no portal rim on the page (the view's, the windows') restarts its
    // opening animation, and none is hidden: a window that vanished for a frame by the plane was a flash of the wall
    const t = await fresh();
    const s0 = await L.state(t.p, ['PAx', 'PAz', 'PBx', 'PBz']);
    await L.face(t, [s0.PAx, -40, s0.PAz]);
    await t.p.evaluate(() => {
      const rims = [...document.querySelectorAll('.rim')];
      const st = e => { const a = e.getAnimations().find(a => /popen/.test(a.animationName)); return a ? a.currentTime : -1; };
      let prev = rims.map(st); window.__ev = 0; window.__hid = 0; window.__near = 1e9;
      const wa = document.querySelector('.cam>.pA>.win'), ls = getComputedStyle(document.getElementById('LS'));
      const f = () => { const now = rims.map(st); now.forEach((x, i) => { if (x >= 0 && prev[i] >= 0 && x < prev[i] - 1) window.__ev++; }); prev = now;
        const xn = parseFloat(getComputedStyle(wa).getPropertyValue('--xn')); if (xn > 0) window.__near = Math.min(window.__near, xn);
        // (A, the portal walked into, is never hidden while it's in front of the eye)
        const ws = getComputedStyle(wa); if (xn > 0 && xn < 400 && (ws.display === 'none' || ws.visibility === 'hidden')) window.__hid++;
        if (!window.__stop) requestAnimationFrame(f); };
      requestAnimationFrame(f); });
    const ctl = {}, walk = L.hold(t, 'ArrowUp', 30000, {ctl, rate: 10});
    let out = null;
    for (let k = 0; k < 600 && !out; k++) { const v = await L.state(t.p, ['X0', 'Z0']); if (Math.abs(v.X0 - s0.PBx) < 60 && v.Z0 < 0) out = v; await t.p.waitForTimeout(40); }
    await t.p.waitForTimeout(600); ctl.stop = true; await walk;
    const [ev, hid, near] = await t.p.evaluate(() => { window.__stop = 1; return [window.__ev, window.__hid, window.__near]; });
    ok('transit', !!out && ev === 0 && hid === 0 && near > 1.6, `${out ? 'through A, out of B' : 'never came out of B'}; openings restarted: ${ev}; frames with A's window hidden: ${hid}; ` +
       `the eye's closest to A's plane: ${r1(near)} (the window draws wrong within 1.6: the flash)`);
    await t.b.close();
  });
  await check('reset', async () => {
    const t = await fresh();
    const s0 = await L.state(t.p, ['Z0', 'Y3', 'PAs']);
    await L.hold(t, 'ArrowUp', 600);
    await L.gun(t, 1);
    const [x, y] = await L.aim(t, [0, 0, 100]);
    await L.click(t, x, y); await L.waitPhys(t, 0.3);
    const s1 = await L.state(t.p, ['Z0', 'PAs']);
    await L.press(t, '.gr .q.qr', 200); await L.waitPhys(t, 0.4);
    const s2 = await L.state(t.p, ['Z0', 'Y3', 'PAs']);
    ok('reset', s1.Z0 < s0.Z0 - 30 && s1.PAs === 1 && Math.abs(s2.Z0 - s0.Z0) < 1 && s2.PAs === s0.PAs,
       `player z ${r1(s0.Z0)} -> ${r1(s1.Z0)} -> ${r1(s2.Z0)}; portal A surface ${s0.PAs} -> ${s1.PAs} -> ${s2.PAs}`);
    await t.b.close();
  });
  for (const n of ONLY || []) if (!ran.has(n)) ok(n, false, 'no such check');
  await S.close();
  V.done();
})().catch(V.crash);
