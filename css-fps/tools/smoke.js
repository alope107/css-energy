// smoke.js page.html [names] [repeat]: the game's behaviours, pass/fail, each in a fresh page of one browser (needs a PLAIN=1 build:
// BODYINFO); names (comma-separated) runs only those checks, each repeat times (a flake hunt: `step 6`)
//   settle    the stack falls asleep, every register reads a number
//   load      the page arriving in parts (the parser stopped inside the gun wheel): no gun change at load, a notch is gun 1
//   scale     a 2x screen (a Mac's), and 6x (one zoomed to 300%): the player stands still at load
//   zoom      two portals open, everything asleep, the page zoomed (Ctrl +) and back: every register stays what it is
//   walk      up arrow held 1 s (with a keyboard's repeat delay) walks at once, without a pause, and stops; the right arrow
//             strafes to the right (and the left one back), not forward
//   slow      at 4 frames a second, up and down held: the walk goes the arrow's way in every frame; at 12 and on uneven frames (one
//             of 100 ms among them) a held arrow walks at full speed all along, and stops
//   space     Space held does nothing: no rise, no walk, no gun change; Enter picks the next gun
//   guns      the wheel: down, down, down, up steps the guns 2, 3, 1, 3; Enter picks the next gun; Space and clicks
//             (they click the button too) don't, nor does a click on the bar (it only shows the gun)
//   step      walking into the step stops at its side, on the floor (no climbing it)
//   look      the middle doesn't turn; the side zones turn and the top zone tilts, only while hovered (leaving the
//             window stops them, no snap back); the cursor is a crosshair, an arrow over a zone
//   tractor   aimed at a box, a click holds it in front of the eye; the next click launches it
//   rift      with the second gun a click on the floor ahead puts portal A there (this and the next three start
//             with two portals, TWO: the game starts with none)
//   throw     a box launched into portal B comes out of portal A
//   fall-in   a portal opened under the sleeping stack: it wakes, falls in and comes out of B
//   through   the player walks into a floor portal and comes out of the wall portal facing the room
//   platform  a portal shot onto the step's top lands there; a shot at the block's side moves nothing and doesn't
//             replay the opening; dropping through a floor portal out of a ceiling one over the step lands on its top
//   ceiling   dropping through a floor portal into a ceiling one: the eye never goes above the ceiling and no portal
//             window is drawn from behind (a stretched view)
//   fit       a portal stays whole: low on a wall it touches the floor, by the step it slides clear of it, between
//             the step and the block it doesn't fit (blocked)
//   snap      a wall portal shot with its bottom a little above the floor (within PSNAP) snaps down onto it; higher
//             up it stays; on the back wall just above the ledge it rests on the ledge; the player walks into the
//             first and comes out of the second, up on the ledge
//   transit   walking through a wall portal: no rim restarts its opening, nothing is hidden, the eye never gets within
//             1.6 of the portal's plane (where the window drew the bare wall or a distorted view: the flash)
//   exit      dropped into a floor portal, out of another: the eye is never drawn just behind the far portal's plane or
//             within EYEP of it (drawn where the crossing puts it, up to PNEAR behind, the lower half of the view looked
//             under the floor: black, faces gone, for a frame); and the camera's input eye 2 under it is drawn EYEP above
//   reset     the reset button puts the room back
//   walk live, guns live   the same in real time, beside the others: smooth scrolling, the wheel on the compositor
// On frames it issues itself (../shared/js/pump.js), several checks at once: load can't fail it, and it can run beside anything.
// FPS=20 or FPS=uneven: as a slow machine draws them. In real time (Firefox, GPU=1, PUMP=0): one check after another, run
// nothing else beside it (../shared/README.md#parallel-runs).
// The long walks repeat the held arrow 10 times a second, not a keyboard's 30: at 20-30 fps (recursion 3 in software
// compositing) 30 keydowns a second kept the harness waiting on the page for seconds, and the player walked on past
// the step or into the box before the check could react.
const L = require('./lib.js'), FRAMES = L.onFrames();
const page = process.argv[2];
const V = require('../../shared/js/verdict.js')();
// (`walk live`, `guns live`: the same check in real time beside the ones on frames, for what frames don't have: the
// arrows' smooth scroll, the wheel scrolled by the compositor)
const live = new (require('async_hooks').AsyncLocalStorage)(), ok = (name, ...a) => V.ok(live.getStore() ? name + ' live' : name, ...a);
const r1 = v => Math.round(v * 10) / 10;
// Firefox doesn't make a button :active while Space holds it (bugzilla 68851), so CSS can't tell Space's release, which
// clicks the button, from Enter's: there Space is the next gun too
const SPACE = L.FIREFOX ? 1 : 0;
// the physics' speed against real time, at most: two steps of 1/RATE s per frame, so a page under 30 fps (a loaded
// machine) runs slow (uneven frames give fewer steps still); the walking checks scale their distances by it (from a
// per-frame log's frame rate) and allow down to 70% of that
// (the page's step rate, BODYINFO's RATE; pages from before it was there ran at 90)
const RATE = (m => m ? +m[1] : 90)(require('fs').readFileSync(process.argv[2] || 'out/cascade.html', 'utf8').match(/<!--BODYINFO .*?"RATE": ?([\d.]+)/));
const SK = (m => m ? +m[1] : 45)(require('fs').readFileSync(process.argv[2] || 'out/cascade.html', 'utf8').match(/<!--BODYINFO .*?"SLEEP_K": ?(\d+)/));     // (asleep above SK + 0.5)
const rate = log => Math.min(1, L.STEPS * (log.length - 1) / ((log[log.length - 1][0] - log[0][0]) / 1000) / RATE);
// each check's page: a new page (own context) in the one browser, used once the room is at rest (every body asleep,
// the player still: ~0.9 s; fixed waits of 1.8-3 s and a browser per check made up ~45 s of the run)
const S = L.shared(), LS = L.shared({live: true});
const fresh = async (ini, opts = {}) => { const o = live.getStore() ? {browser: await LS.browser(), live: true} : {browser: await S.browser(), ...opts}, t = await (ini ? L.openAt(page, ini, o) : L.open(page, o)); t.rest = await L.ready(t);
  if (t.rest === null) throw new Error('the room never came to rest'); return t; };
// the game starts with no portals; the checks that shoot one and use the other start with two (lib.js TWO)
const TWO = L.TWO;
// walk forward until something stops the player: z still at `face` for 0.3 s, or anywhere for 0.8 s, so a slow page
// doesn't look stopped between two frames. seen(state) gets every reading; returns the last place it moved to.
async function walkToStop(t, face = Infinity, seen = () => {}) {
  const NM = ['X0', 'Y0', 'Z0'];
  let s1 = await L.state(t.p, NM), since = L.now(t);
  await L.walkUntil(t, 'ArrowUp', async () => {
    const s = await L.state(t.p, NM); seen(s);
    if (Math.abs(s.Z0 - s1.Z0) > 0.2) { since = L.now(t); s1 = s; return false; }
    return L.now(t) - since > (Math.abs(s.Z0 - face) < 2 ? 300 : 800);
  }, 12, 60);
  return s1;
}
// check() lists a check, the end of the file runs them: a harness error (an aim that can't be reached, a page that crashed)
// is that check's FAIL, and the others still run; pages it left open
// are closed (the shared browser stays, or is relaunched if it died). `smoke.js page [names] [repeat]` runs only the named checks (comma-separated), each `repeat` times.
const ONLY = process.argv[3] ? process.argv[3].split(',') : null, REPEAT = +(process.argv[4] || 1);
// (opts.live: in real time too, as `<name> live`, when the check runs on frames)
const ran = new Set(), todo = [];
function check(name, fn, opts = {}) {
  for (const [n, f] of [[name, fn], ...(opts.live && FRAMES ? [[name + ' live', () => live.run(true, fn)]] : [])]) {
    if (ONLY && !ONLY.includes(n)) continue;
    ran.add(n);
    for (let r = 0; r < REPEAT; r++) todo.push([n, f]);
  }
}

(async () => {
  const c = (await L.open(page, {browser: await S.browser()}).then(async t => { const i = t.info; await t.b.close(); return i; })).consts;
  const WV = c.WALKV || 260;     // the walking speed (units/s)
  check('settle', async () => {
    const t = await fresh(); await L.waitPhys(t, 0.5);
    const regs = t.info.regs;
    const s = await L.state(t.p, regs);
    const bad = regs.filter(n => !Number.isFinite(s[n]));
    ok('settle', bad.length === 0 && s.SC3 > SK + 0.5 && Math.abs(s.Y3 + 125) < 3,
       `at rest after ${t.rest} ms; ${bad.length} registers not numbers${bad.length ? ' (' + bad.slice(0, 5) + ')' : ''}; top box y ${r1(s.Y3)}, sleep counter ${r1(s.SC3)}`);
    await t.b.close();
  });
  check('load', async () => {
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
  check('scale', async () => {
    // Chrome clamps a length at 2^25 physical px: past it the root's scroll range was cut, its middle was no whole number
    // of the arrows' periods, and the player stepped back and to the right at load (gen.py SROWS). Only the browser's own
    // scale does it, not Playwright's deviceScaleFactor (so a browser each; Firefox has no such flag, and a range of its own)
    if (L.FIREFOX || L.WEBKIT) return ok('scale', true, `skipped: no scale flag in ${L.FIREFOX ? 'Firefox' : 'WebKit'}`);
    const start = ['x', 'z'].map(a => +require('fs').readFileSync(page, 'utf8').match(new RegExp(`#INI\\{[^}]*--i${a}0:([-\\d.]+)`))[1]);
    const res = [];
    for (const [scale, width, height] of [[2, 960, 540], [6, 320, 180]]) {     // (6: a small window, software raster)
      const t = await L.open(page, {viewport: {width, height}, launch: {extraArgs: [`--force-device-scale-factor=${scale}`]}});
      const atRest = await L.ready(t); await L.waitPhys(t, 1);
      const s = await L.state(t.p, ['X0', 'Z0']);
      res.push([scale, atRest !== null && Math.hypot(s.X0 - start[0], s.Z0 - start[1]) < 1, s.X0 - start[0], s.Z0 - start[1]]);
      await t.b.close();
    }
    ok('scale', res.every(r => r[1]), res.map(([k, , x, z]) => `${k}x: moved ${r1(x)} right, ${r1(z)} back at load`).join('; '));
  });
  check('zoom', async () => {
    // Everything is laid out again and nothing has moved: the registers must read what they did. (A cell locked while its
    // body sleeps kept its place in a scroller that had grown: portals, bodies and player somewhere else at once, gen.py
    // "Register cells asleep". The same for a window moved to a screen of another density.) CSS's zoom, on the engine: the
    // browser's own needs an extension, and the root's would move its scrollers too, the arrows'
    const t = await fresh(TWO), regs = t.info.regs;
    await L.waitPhys(t, 0.5);
    const s0 = await L.state(t.p, regs), res = [];
    for (const z of [1.25, 0.8, 2, 1]) {
      await t.p.evaluate(z => { document.getElementById('ENG').style.zoom = z; }, z); await L.frames(t.p, 6);
      const s = await L.state(t.p, regs); res.push([z, regs.filter(n => !(Math.abs(s[n] - s0[n]) < 0.5)).map(n => `${n} ${r1(s0[n])} -> ${r1(s[n])}`)]);
    }
    ok('zoom', s0.PAs > 0 && s0.PBs > 0 && res.every(([, d]) => !d.length), `portals on surfaces ${s0.PAs} and ${s0.PBs}; ` +
       res.map(([z, d]) => `at ${z}: ${d.length} of ${regs.length} registers changed${d.length ? ` (${d.slice(0, 4).join(', ')})` : ''}`).join('; '));
    await t.b.close();
  });
  check('walk', async () => {
    // the arrow keys as a keyboard sends them (one keydown, 500 ms repeat delay, repeats): no pause, and they stop
    const t = await fresh();
    // (the first press comes in the clock's first second, where until 2026-12 the latch could take a time it had just written
    // for one 100 s ago and let the arrow go, until the OS's repeats: at some phases of the clock, pump.js's among them)
    // (the strafes first, on the clear floor at the start: after the walk the player stood beside the brick, and a strafe
    // ran into it or not by where the walk had stopped)
    const NM = ['Z0', 'X0', 'yt'];
    const s1b = await L.state(t.p, NM);
    // a hold of 1 s of physics time (a frame is two steps at most: at 4 fps a second of the wall's had 4 frames, and the walk
    // starts 2 to 4 after the key goes down): n, its frames; and, in physics time too (a machine that stalled for 190 ms
    // isn't a player that stood still), start: from the press to the first motion; gap: the longest stretch without motion
    // from there to the key's release, while the page got the keys a keyboard sends (the first, a repeat 500 ms later, then 30 a
    // second: a harness that came late with one let the arrow go itself); tail: from the release to the last motion; up: the release;
    // c: the log's column, 1 for x, 2 for z.
    // In real time all three count by the root's scroll, not the keys (start from its first move, tail from its last, gap in the frames it
    // moves in): under load Chrome's smooth scroll started up to 0.8 s after the press, stood still for 2.7 s under a repeating key, and went on
    // as long after the release, and the page can only follow it. walks: the hold's frames that should walk
    const real = !!live.getStore() || !FRAMES;
    const held = async (key, c) => {
      const ctl = {}; await L.startLog(t.p); const hold = L.hold(t, key, 1e9, {ctl});
      await L.waitPhys(t, 1); ctl.stop = true; await hold; await L.waitPhys(t, 0.4); const log = await L.stopLog(t.p);
      const up = log[log.length - 1][6]; let start = null, still = 0, gap = 0, n = 0, walks = 0, scrolled = !real, since = 0, after = 0, tail = 0;
      for (let k = 1; k < log.length; k++) {
        const [ms, , , , down, keys] = log[k]; if (!keys) continue;     // (not pressed yet)
        const step = Math.min(ms - log[k - 1][0], L.STEPS * 1000 / RATE), moved = Math.abs(log[k][c] - log[k - 1][c]) > 0.05, scrolls = log[k][c + 6] !== log[k - 1][c + 6];
        if (ms > up) { after = real && scrolls ? 0 : after + step; if (moved) tail = after; continue; }
        n++; since = scrolls ? 0 : since + 1; if (!real || scrolled && since < 3) walks++;
        if (start === null ? scrolled : real ? scrolls : ms - down < (keys < 2 ? 600 : 100)) still += step;
        if (moved) { if (start === null) start = still; else gap = Math.max(gap, still); still = 0; }
        scrolled = scrolled || scrolls;
      }
      return {k: rate(log), n, walks, start: start === null ? Infinity : start, gap: Math.max(gap, start === null ? 0 : still), tail, down: (log.find(r => r[5]) || [0, 0, 0, 0, 0])[4], log};
    };
    // (the least such a hold moves: the walk starts 2 to 4 frames after the key goes down)
    const least = h => Math.max(5, 180 * Math.min(1, 0.7 * Math.max(0, h.walks - 4) / h.n / 0.9));
    const kr = await held('ArrowRight', 1); await L.waitPhys(t, 0.2);
    const s2 = await L.state(t.p, NM);
    const kl = await held('ArrowLeft', 1); await L.waitPhys(t, 0.2);
    const s0 = await L.state(t.p, NM);
    const w = await held('ArrowUp', 2);
    const s1 = await L.state(t.p, NM);
    const all = [kr, kl, w], start = Math.max(...all.map(h => h.start)), gap = Math.max(...all.map(h => h.gap)), tail = Math.max(...all.map(h => h.tail));
    const good = ok('walk', s0.Z0 - s1.Z0 > least(w) && Math.abs(s1.X0 - s0.X0) < 5 && start < 200 && gap < 100 && tail < 300 &&
       s2.X0 - s1b.X0 > least(kr) && Math.abs(s2.Z0 - s1b.Z0) < 5 && s2.X0 - s0.X0 > least(kl) && Math.abs(s0.Z0 - s2.Z0) < 5,
       `forward ${r1(s0.Z0 - s1.Z0)} (sideways ${r1(s1.X0 - s0.X0)}); the right arrow strafed ${r1(s2.X0 - s1b.X0)} right (forward ${r1(s1b.Z0 - s2.Z0)}), the left ${r1(s2.X0 - s0.X0)} back; ` +
       `in physics time: moving ${all.map(h => Math.round(h.start))} ms after ${real ? 'the scroll starts' : 'the press'}, longest pause while ${real ? 'it moves' : 'held'} ${Math.round(gap)} ms, the last motion ${all.map(h => Math.round(h.tail))} ms after ${real ? 'it ends' : 'the release'}; physics at up to ${all.map(h => r1(h.k * 100) + '%')} of real time in ${all.map(h => h.n)} frames${real ? `, ${all.map(h => h.walks)} of them scrolling` : ''}`);
    if (!good) for (const [key, h, c] of [['right', kr, 1], ['left', kl, 1], ['up', w, 2]])     // (what came late: the scroll, Chrome's, or the walk after it, ours)
      V.log(`  ${key}, frame by frame: ms since the press, the player, the root's scroll: ` + h.log.filter(r => r[5]).map(r => `${Math.round(r[0] - h.down)} ${r1(r[c])} ${Math.round(r[c + 6])}${r[6] !== null ? 'u' : ''}`).join('; '));
    await t.b.close();
  }, {live: true});
  check('slow', async () => {
    // a quarter of a second a frame (a loaded machine; one hitch does it too): a held arrow scrolls 300 px in one. Until 2026-12 Chrome's walk
    // was read from the scroll modulo 400 px, where more than half of that is the other way: the player went to and fro
    // (4 s at 4 fps walk 190; in real time or at FPS= they'd reach the room's end, which pushes the player back a little: 2 s)
    const t = await fresh(null, {fps: 4}), res = [], ms = FRAMES && !process.env.FPS ? 4000 : 2000;
    for (const [key, way] of [['ArrowUp', -1], ['ArrowDown', 1]]) {
      await L.startLog(t.p); await L.hold(t, key, ms); await L.waitPhys(t, 0.3); const log = await L.stopLog(t.p);
      const d = log.slice(1).map((r, k) => (r[2] - log[k][2]) * way), sc = Math.max(...log.slice(1).map((r, k) => Math.abs(r[8] - log[k][8])));
      res.push([key, d.reduce((a, b) => a + b, 0), -Math.min(...d), sc, d.filter(x => x > 0.05).length]);
    }
    await t.b.close();
    // (falters: frames that walked less than a step's way at full speed, from 0.75 s after the press, repeats well under way, to the release. Until
    // 2026-12 one frame longer than RELEASE in which the scroll stood still, as it does in some, let the arrow go: the walk
    // fell to a third of its speed, and the arrow let go soon after walked on for half a second. Now it takes three frames: at 12 fps
    // the player stands still 500 ms after the release, of which 170 are the scroll's)
    const even = [], step = WV / RATE;
    for (const fps of FRAMES ? [12, 'uneven'] : [0]) {
      const u = await fresh(null, {fps}); await L.startLog(u.p); await L.hold(u, 'ArrowRight', 1500); await L.waitPhys(u, 0.6);     // (2 s reach the wall)
      const log = await L.stopLog(u.p);
      const up = log[log.length - 1][6], d = log.slice(1).map((r, k) => [r[0], r[1] - log[k][1]]);
      const held = d.filter(([ms]) => ms > 750 && ms < up).map(r => r[1]), after = d.filter(([ms, x]) => ms > up && x > 0.05);
      even.push([fps, held.length, held.filter(x => x < 0.9 * step).length, after.length ? after[after.length - 1][0] - up : 0]);
      await u.b.close();
    }
    ok('slow', res.every(([, sum, back, sc]) => sum > 60 && back < 0.5 && (sc > 200 || !FRAMES || process.env.FPS)) && (!FRAMES || even.every(([, n, bad, tail]) => n > 6 && !bad && tail < 600)),
       res.map(([key, sum, back, sc, n]) => `${key === 'ArrowUp' ? 'up' : 'down'}: ${r1(sum)} its way in ${n} frames, ${back < 0.05 ? 'never' : r1(back) + ' in one frame'} the other; the scroll up to ${Math.round(sc)} px a frame`)
         .concat(even.map(([fps, n, bad, tail]) => `${fps ? fps === 'uneven' ? 'uneven' : fps + ' fps' : 'in real time'}: slower than full speed in ${bad} of ${n} frames held, still ${Math.round(tail)} ms after the release`)).join('; '));
  });
  check('space', async () => {
    // Space does nothing: held, no rise, no walk, no gun change, nor from its release
    // (it clicks the page's button, as Enter does); Enter picks the next gun
    const t = await fresh();
    const NM = ['Z0', 'X0', 'Y0', 'WP'];
    const s0 = await L.state(t.p, NM);
    // (the height watched in the page every frame: polled from here, a short rise could fall between two samples)
    await t.p.evaluate(() => { const s = getComputedStyle(document.getElementById('LS')); const w = window.__j = {hi: 0};
      const f = () => { if (window.__j !== w) return; w.hi = Math.min(w.hi, +s.getPropertyValue('--Y0')); requestAnimationFrame(f); }; requestAnimationFrame(f); });
    await L.hold(t, ' ', 1000); await L.waitPhys(t, 0.6);
    const {hi} = await t.p.evaluate(() => { const w = window.__j; window.__j = null; return w; });
    const s1 = await L.state(t.p, NM);
    await L.tap(t, 'Enter'); await t.p.waitForTimeout(250);
    const s2 = await L.state(t.p, NM);
    ok('space', s1.WP === SPACE && s2.WP === SPACE + 1 && Math.hypot(s1.X0 - s0.X0, s1.Z0 - s0.Z0) < 1 && hi > -25 && Math.abs(s1.Y0 + 22) < 1,
       `held 1 s: highest y ${r1(hi)} (on the floor: -22), moved ${r1(Math.hypot(s1.X0 - s0.X0, s1.Z0 - s0.Z0))}, gun ${s0.WP} -> ${s1.WP}; Enter: gun ${s2.WP}`);
    await t.b.close();
  });
  check('guns', async () => {
    // the gun wheel and Enter step the guns; Space and clicks don't, the bar's tiles included
    const t = await fresh();
    const wp = [];
    // (read some frames later too: at 4 fps the waits below are over in one)
    const gun = async () => { await L.frames(t.p, 6); wp.push((await L.state(t.p, ['WP'])).WP); };
    for (const dy of [100, 100, 100, -100]) { await L.wheel(t, dy); await gun(); }
    for (let k = 0; k < 2; k++) { await L.tap(t, 'Enter'); await t.p.waitForTimeout(200); await gun(); }
    await L.tap(t, ' '); await t.p.waitForTimeout(900); await gun();
    const A = await L.arena(t); await L.click(t, A.cx, A.cy); await t.p.waitForTimeout(300); await gun();
    await L.press(t, '.bar .wp0'); await t.p.waitForTimeout(300); await gun();     // (the bar only shows the gun)
    ok('guns', wp.join() === (SPACE ? '1,2,0,2,0,1,2,2,2' : '1,2,0,2,0,1,1,1,1'), `the wheel picked guns ${wp.slice(0, 4)}; Enter, Enter: ${wp.slice(4, 6)}; after Space, a click and a click on the bar's first tile: ${wp.slice(6)} (${SPACE ? 'Space the next gun (Firefox), then ' : ''}unchanged)`);
    await t.b.close();
  }, {live: true});
  check('step', async () => {
    // walking into the step stops at its side, on the floor: there's no climbing it (no jump)
    const t = await fresh();
    const P = t.info.plats[0];
    await L.face(t, [P.x, -40, P.z]);       // walking goes the way the view faces
    // walk until the step's front face stops the player (z stops), then let go (the walk meets the face ~34 degrees off
    // square and slides along it towards the corner)
    const face = P.z + P.hz + 22;
    let top = 0;
    const s1 = await walkToStop(t, face, s => { top = Math.min(top, s.Y0); });
    ok('step', Math.abs(s1.Z0 - face) < 6 && Math.abs(s1.Y0 + 22) < 1 && top > -25,
       `walking into the step stopped at ${r1(s1.X0)}, ${r1(s1.Z0)} (its side + r: z ${face}), y ${r1(s1.Y0)}; highest y on the way ${r1(top)} (the floor: -22)`);
    await t.b.close();
  });

  check('look', async () => {
    // the mouse: in the middle it doesn't turn; the right zone turns right, the top zone tilts up, and both stop when
    // the cursor leaves them (or the window: no snap back); the cursor is a crosshair, an arrow over a zone
    const t = await fresh();
    const A = await L.arena(t), c = t.info.consts;
    const at = (vx, vy) => t.p.mouse.move(A.cx + vx * A.u, A.cy + vy * A.u);
    await at(40, 20); await t.p.waitForTimeout(500);
    const l0 = await L.look(t);
    await t.p.waitForTimeout(400);
    const l1 = await L.look(t);
    await at(c.VW / 2 - 15, 0);
    // (until it has turned enough, not 0.8 s of wall time: Firefox on a slow machine turned 0.4 to 0.6 rad in that)
    await L.until(t, async () => (await L.look(t)).yt - l1.yt > 0.45, 3);
    await at(0, 0); await t.p.waitForTimeout(150);
    const l2 = await L.look(t);
    await t.p.waitForTimeout(400);
    const l3 = await L.look(t);
    await at(0, -(c.VH / 2 - 15)); await L.until(t, async () => (await L.look(t)).pitch - l3.pitch > 0.12, 3);
    await at(0, 0); await t.p.waitForTimeout(150);
    const l4 = await L.look(t);
    await t.p.mouse.move(-40, A.cy); await t.p.waitForTimeout(400);     // off the window
    const l5 = await L.look(t);
    const cur = await t.p.evaluate(([x1, y1, x2, y2]) => [getComputedStyle(document.elementFromPoint(x1, y1)).cursor, getComputedStyle(document.elementFromPoint(x2, y2)).cursor],
                                   [A.cx, A.cy, A.cx + (c.VW / 2 - 5) * A.u, A.cy]);
    const d = (a, b) => Math.abs(a - b);
    ok('look', d(l1.yt, l0.yt) < 0.01 && d(l1.pitch, l0.pitch) < 0.01 && l2.yt - l1.yt > 0.4 && d(l3.yt, l2.yt) < 0.02 && l4.pitch - l3.pitch > 0.1 &&
       d(l5.yt, l4.yt) < 0.02 && d(l5.pitch, l4.pitch) < 0.02 && cur[0] === 'crosshair' && cur[1] === 'e-resize',
       `in the middle: turned ${r1(l1.yt - l0.yt)}; the right zone turned ${r1(l2.yt - l1.yt)} rad, then ${r1(l3.yt - l2.yt)} in 0.4 s; ` +
       `the top zone tilted ${r1(l4.pitch - l3.pitch)} rad up; off the window: ${r1(l5.yt - l4.yt)}, ${r1(l5.pitch - l4.pitch)}; cursor ${cur[0]}, ${cur[1]} in the zone`);
    await t.b.close();
  });
  check('tractor', async () => {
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
  check('rift', async () => {
    const t = await fresh(TWO);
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
  check('throw', async () => {
    const t = await fresh(TWO);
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
    const out = await L.seen(t, NM, s => s.X4 < s.PAx + 100, null, 2); s = await L.state(t.p, NM);
    ok('throw', !!out, out ? `box 4 came out of portal A at ${[out.X4, out.Y4, out.Z4].map(r1)}` : `box 4 never came out of A (last at ${[s.X4, s.Y4, s.Z4].map(r1)}; before the launch held ${pre.GI}, box at ${[pre.X4, pre.Y4, pre.Z4].map(r1)}, view ${r1(pre.yt)},${r1(pre.PT)}, cursor ${r1(x)},${r1(y)}; after it held ${post.GI}, box velocity ${[post.VX4, post.VY4, post.VZ4].map(r1)})`);
    await t.b.close();
  });
  check('fall-in', async () => {
    // a portal opened under the sleeping stack: the shot wakes it, it falls in and comes out of B
    const t = await fresh(TWO);
    const s0 = await L.state(t.p, ['SC1', 'Y1', 'PBz']);
    await L.gun(t, 1);
    const [x, y] = await L.aim(t, [-60, 0, -120]);
    await L.click(t, x, y);
    const out = await L.seen(t, ['X1', 'Y1', 'Z1'], (s, z) => s.Z1 > z && s.Z1 < z + 200 && s.X1 > 100, s0.PBz, 2.5);
    ok('fall-in', s0.SC1 > SK + 0.5 && !!out, out ? `the stack's bottom box (asleep: ${r1(s0.SC1)}) fell through A and came out of B at ${[out.X1, out.Y1, out.Z1].map(r1)}` : `box 1 never came out of B (asleep at the start: ${r1(s0.SC1)})`);
    await t.b.close();
  });
  check('through', async () => {
    const t = await fresh(TWO);
    await L.gun(t, 1);
    const [x, y] = await L.aim(t, [0, 0, 180]);
    await L.click(t, x, y);
    await t.p.waitForTimeout(300);
    const a = await L.state(t.p, ['PAs', 'PAz', 'PBx', 'PBz']);
    const A = await L.arena(t);
    await t.p.mouse.move(A.cx, A.cy);      // look straight ahead, so walking goes straight
    const out = await L.walkUntil(t, 'ArrowUp', async () => { const s = await L.state(t.p, ['X0', 'Y0', 'Z0', 'yt']);
      return Math.abs(s.X0 - a.PBx) < 30 && s.Z0 < 0 && s; }, 10, 30);     // (out of B: x jumps to B's)
    ok('through', a.PAs === 1 && !!out && Math.abs(((out.yt % 6.2832) + 6.2832) % 6.2832 - Math.PI) < 0.05,
       out ? `portal A on the floor at z ${r1(a.PAz)}; the player came out at ${[out.X0, out.Y0, out.Z0].map(r1)}, facing ${r1(out.yt)} rad` : 'the player never came out of B');
    await t.b.close();
  });
  check('platform', async () => {
    // portals on platforms: from right in front of the step (from the start the eye is only 12 above its top, too flat
    // to reach it), a shot onto its top lands there (a floor portal on platform 1); one at the block's side moves
    // nothing and doesn't replay the opening (PAn). Then the way up without a jump: portal B on the ceiling over the
    // step (shot from the start: from the step it's past the highest look), A on the floor under the player, who drops
    // in, out of B and onto the step's top. (Walking in doesn't do: the walk's speed carries it past the step.)
    const t = await fresh();
    const P = t.info.plats[0], Q = t.info.plats[1], c = t.info.consts, A = await L.arena(t);
    const PA = ['PAs', 'PAx', 'PAy', 'PAz', 'PAg', 'PAn'];
    await L.gun(t, 2);
    let [x, y] = await L.aim(t, [P.x, -c.CEIL, P.z]); await L.click(t, x, y); await L.waitPhys(t, 0.4);
    const pb = await L.state(t.p, ['PBs', 'PBx', 'PBy', 'PBz']);
    await L.face(t, [P.x, -40, P.z]);
    await walkToStop(t); await t.p.waitForTimeout(600);
    await L.gun(t, 1);
    [x, y] = await L.aim(t, [P.x, -P.top, P.z + 20]); await L.click(t, x, y); await L.waitPhys(t, 0.4);
    const a1 = await L.state(t.p, PA);
    [x, y] = await L.aim(t, [Q.x + Q.hx * 0.5, -Q.top / 2, Q.z + Q.hz]); await L.click(t, x, y); await L.waitPhys(t, 0.4);
    const a2 = await L.state(t.p, PA);
    // back off from the step (a floor portal against it would slide clear of it, out from under the player), look all
    // the way down, and put A under the player (as the ceiling check does)
    await L.face(t, [P.x, -40, P.z]);
    await L.walkUntil(t, 'ArrowDown', async () => (await L.state(t.p, ['Z0'])).Z0 > P.z + P.hz + 120, 6, 60);
    await L.until(t, async () => Math.abs((await L.state(t.p, ['VX0', 'VZ0'])).VZ0) < 1, 3, 60);
    await t.p.mouse.move(A.cx, A.cy + (c.VH / 2 - 5) * A.u);
    for (let k = 0; k < 150 && (await L.state(t.p, ['PT'])).PT > -0.95; k++) await t.p.waitForTimeout(100);
    await t.p.mouse.move(A.cx, A.cy + 200 * A.u); await t.p.waitForTimeout(100);
    // (the height watched in the page every frame, from before the shot: polled from here, the moment near the ceiling
    // fell between two reads in Firefox, where each read is a long style pass, and the drop onto the step passed for none)
    await t.p.evaluate(() => { const s = getComputedStyle(document.getElementById('LS')); const w = window.__hy = {hi: 0};
      const f = () => { if (window.__hy !== w) return; w.hi = Math.min(w.hi, +s.getPropertyValue('--Y0')); requestAnimationFrame(f); }; requestAnimationFrame(f); });
    await L.click(t, A.cx, A.cy + 200 * A.u); await L.waitPhys(t, 0.2);
    const pa = await L.state(t.p, ['PAs', 'PAx', 'PAz', 'X0', 'Z0']);
    await t.p.mouse.move(A.cx, A.cy);
    // until it has come out of the ceiling and come to rest (or 12 s of physics: a slow page)
    let out = false, se = null;
    await L.until(t, async () => { const s = se = await L.state(t.p, ['X0', 'Y0', 'Z0', 'VY0']); if (await t.p.evaluate(() => window.__hy.hi) < -c.CEIL / 2) out = true; return out && Math.abs(s.VY0) < 1 && s.Y0 > -c.CEIL / 2; }, 12, 60);
    await t.p.evaluate(() => { window.__hy = null; });
    const onTop = out && Math.abs(se.Y0 + P.top + 22) < 2 && Math.abs(se.X0 - P.x) < P.hx && Math.abs(se.Z0 - P.z) < P.hz;
    ok('platform', a1.PAs === 1 && a1.PAg === 1 && Math.abs(a1.PAy + P.top) < 0.5 && PA.every(n => Math.abs(a2[n] - a1[n]) < 0.01) && pb.PBs === 2 && onTop,
       `on the step's top: surface ${a1.PAs}, platform ${a1.PAg - 1}, at ${[a1.PAx, a1.PAy, a1.PAz].map(r1)}; after a shot at the block's side: ${PA.every(n => Math.abs(a2[n] - a1[n]) < 0.01) ? 'unchanged (opening not replayed)' : 'moved: ' + JSON.stringify(a2)}; ` +
       `B on surface ${pb.PBs} at ${[pb.PBx, pb.PBy, pb.PBz].map(r1)}, A on surface ${pa.PAs} at ${[pa.PAx, pa.PAz].map(r1)} (the player 0.2 s later at ${[pa.X0, pa.Z0].map(r1)}): ` +
       (out ? `came out of the ceiling, ended at ${[se.X0, se.Y0, se.Z0].map(r1)} (the step's top: y ${-P.top - 22})` : `never came out of the ceiling (at ${[se.X0, se.Y0, se.Z0].map(r1)})`));
    await t.b.close();
  });
  check('ceiling', async () => {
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
  check('fit', async () => {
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
  check('snap', async () => {
    // a lip under a wall portal stops the player for good (its centre, 22 up, must be inside the hole; no jump): a shot
    // whose bottom lands within PSNAP of the floor snaps down onto it (gen.py PSNAP), and the player walks in at A and
    // a shot higher up stays where it was aimed; on the back wall just above the ledge (a platform against it) the
    // portal rests on the ledge's top. The player walks in at A, on the floor, and comes out of B, up on the ledge.
    const t = await fresh();
    const PA = ['PAs', 'PAx', 'PAy', 'PAz'], c = Object.fromEntries(Object.entries(t.info.consts).map(([k, v]) => [k, +v]));
    const E = t.info.plats[2];      // the ledge
    const shot = async (g, pt) => { await L.gun(t, g); const [x, y] = await L.aim(t, pt); await L.click(t, x, y); await L.waitPhys(t, 0.4);
      return L.state(t.p, g === 1 ? PA : PA.map(n => n.replace('A', 'B'))); };
    const ed = await shot(2, [0, -(E.top + c.PH + 30), -c.WZ]);
    const hi = await shot(1, [-c.WX, -(c.PH + c.PSNAP + 20), 300]);
    const lo = await shot(1, [-c.WX, -(c.PH + 30), 300]);
    await L.face(t, [lo.PAx, -40, lo.PAz]);
    const out = await L.walkUntil(t, 'ArrowUp', async () => { const s = await L.state(t.p, ['X0', 'Y0', 'Z0']);
      return Math.abs(s.X0 - ed.PBx) < 60 && s.Z0 < -c.WZ + 200 && s.Y0 < -E.top && s; }, 10, 30);
    ok('snap', Math.abs(lo.PAy + c.PH) < 0.5 && hi.PAy < -(c.PH + c.PSNAP) && !!out && ed.PBs === 5 && Math.abs(ed.PBy + E.top + c.PH) < 0.5,
       `aimed ${c.PSNAP + 20} above the lowest: centre y ${r1(hi.PAy)} (stays); 30 above: ${r1(lo.PAy)} (on the floor: -${c.PH}); ` +
       (out ? `walked in and came out of B at ${[out.X0, out.Y0, out.Z0].map(r1)}` : 'the player never came out of B') +
       `; just above the ledge: surface ${ed.PBs}, centre y ${r1(ed.PBy)} (on its top: ${-E.top - c.PH})`);
    await t.b.close();
  });
  check('transit', async () => {
    // through wall portal A: per frame (in the page), no portal rim on the page (the view's, the windows') restarts its
    // opening animation, and none is hidden: a window that vanished for a frame by the plane was a flash of the wall
    const t = await fresh(TWO);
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
    // (and 0.3 s past the crossing, still walking)
    let out = null;
    await L.walkUntil(t, 'ArrowUp', async () => {
      if (!out) { const v = await L.state(t.p, ['X0', 'Z0']); if (Math.abs(v.X0 - s0.PBx) < 60 && v.Z0 < 0) out = v; return false; }
      await L.waitPhys(t, 0.3); return true; }, 10);
    const [ev, hid, near] = await t.p.evaluate(() => { window.__stop = 1; return [window.__ev, window.__hid, window.__near]; });
    ok('transit', !!out && ev === 0 && hid === 0 && near > 1.6, `${out ? 'through A, out of B' : 'never came out of B'}; openings restarted: ${ev}; frames with A's window hidden: ${hid}; ` +
       `the eye's closest to A's plane: ${r1(near)} (the window draws wrong within 1.6: the flash)`);
    await t.b.close();
  });
  check('exit', async () => {
    // per frame (in the page): B's --xn is the drawn eye's height over B's plane; frames with it in (-EYEB, EYEP)
    // are the eye drawn outside the room (or too close to B's window). Then a pose pinned on .cam's inputs.
    const EYEB = +(c.EYEB || 3), EYEP = +(c.EYEP || 1.6);     // (defaults: a build before them)
    const t = await L.openAt(page, {ix0: 0, iy0: -250, iz0: -250, iPAs: 1, iPAx: 0, iPAy: 0, iPAz: -250, iPBs: 1, iPBx: 300, iPBy: 0, iPBz: 250}, {browser: await S.browser()});
    await t.p.evaluate(() => { const w = document.querySelector('.cam>.pB>.win'), ls = getComputedStyle(document.getElementById('LS'));
      const log = window.__x = []; const f = () => { log.push([parseFloat(ls.getPropertyValue('--X0')), parseFloat(getComputedStyle(w).getPropertyValue('--xn'))]);
        if (log.length < 3000 && !window.__stop) requestAnimationFrame(f); }; requestAnimationFrame(f); });
    let out = false;
    await L.until(t, async () => { const s = await L.state(t.p, ['X0', 'Y0']); if (Math.abs(s.X0 - 300) < 60) out = true; return out && s.Y0 < -60; }, 6, 50);
    await L.waitPhys(t, 0.3);
    const j = await t.p.evaluate(() => { window.__stop = 1; return window.__x; });
    const bad = j.filter(r => r[1] > -EYEB && r[1] < EYEP - 0.05), low = Math.min(...j.filter(r => r[1] > -EYEB).map(r => r[1]));
    await t.p.addStyleTag({content: '.cam{--exr:300 !important;--eyc:' + (2 + +c.EYE) + ' !important;--ezr:250 !important;--cox:0 !important;--coy:0 !important;--coz:0 !important}'});
    await t.p.waitForTimeout(300);
    const ey = await t.p.evaluate(() => parseFloat(getComputedStyle(document.querySelector('.cam')).getPropertyValue('--ey')));
    ok('exit', out && bad.length === 0 && Math.abs(ey + EYEP) < 0.05,
       `${out ? 'dropped through A, out of B' : 'never came out of B'}; frames with the eye drawn within (-${EYEB}, ${EYEP}) of B's plane: ${bad.length} ` +
       `(lowest drawn over B: ${r1(low)}); the eye 2 under B drawn at y ${r1(ey)} (want ${-EYEP})`);
    await t.b.close();
  });
  check('reset', async () => {
    const t = await fresh();
    const s0 = await L.state(t.p, ['Z0', 'Y3', 'PAs']);
    // (walked by distance, not time: 600 ms moved the player 26 on a slow page, too little, and with the key's release
    // late it can end on top of the point aimed at, which is then out of the look's reach)
    await L.walkUntil(t, 'ArrowUp', async () => (await L.state(t.p, ['Z0'])).Z0 < s0.Z0 - 40, 6); await L.waitPhys(t, 0.4);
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
  await V.run(todo, ([name, fn]) => L.own(async () => { const t0 = Date.now();
    try { await fn(); } catch (e) { ok(name, false, `harness error: ${String(e && e.message || e).split('\n')[0]}`); }
    if (process.env.V) V.log(`(${name}: ${((Date.now() - t0) / 1000).toFixed(1)} s)`); }), L.JOBS());
  for (const n of ONLY || []) if (!ran.has(n)) ok(n, false, 'no such check');
  await S.close(); await LS.close();
  V.done();
})().catch(V.crash);
