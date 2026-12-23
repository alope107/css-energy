// lid.js page.html: the portals' lids (ui.css .fill), pass/fail (harness only). ~20 s.
//   alone    a portal with no partner is shut, its whirlpool turning; no window drawn
//   first    its partner shot: both shut, then both open together, frame by frame the same hole; then no lid is left
//   move     a pair open, A shot elsewhere: B, which didn't move, shuts and opens again with A
//   rest     once open, nothing of the lids is animated any more
//   blocked  a shot that doesn't land shuts nothing
//   cheap    nothing animated in the opening needs the main thread or a mask: transform, opacity, scale, and visibility
//            or display steps no longer than a frame
//   min      no windows: the pair stays shut
const L = require('./lib.js');
const V = require('../../shared/js/verdict.js')(), ok = V.ok;
const page = process.argv[2] || 'out/cascade.html';
const B_ = {iPBs: 5, iPBx: 300, iPBy: -80, iPBz: -560, ix0: 220, iz0: 60};
// what is drawn now, per portal: the lid, how far its hole is open (its scale), the window
const now = p => p.evaluate(() => Object.fromEntries(['A', 'B'].map(P => { const g = s => document.querySelector(`.cam>.p${P}>${s}`), c = s => getComputedStyle(g(s));
  return [P, {there: getComputedStyle(document.querySelector('.cam>.p' + P)).display !== 'none', lid: c('.fill').visibility === 'visible', hole: c('.fill').display === 'none' ? 99 : new DOMMatrix(c('.fill>.ir').transform).a,
    win: c('.win').display !== 'none' && +c('.win').opacity === 1, turns: g('.fill .v1').getAnimations().some(a => a.playState === 'running')}]; })));
// (a lid that is gone, display: none, has no transform to read: 99)
// every frame from the shot until both lids are gone (300 frames at most: frames, not time, which a loaded machine
// outruns: the compositor starts the opening once the shot's frame is through): [ms, A's hole, B's, A's lid, B's, A's window, B's]
const watch = p => p.evaluate(() => { const at = (P, s) => getComputedStyle(document.querySelector(`.cam>.p${P}>${s}`)), par = () => ['A', 'B'].map(P => Math.round(getComputedStyle(document.getElementById('LS')).getPropertyValue('--P' + P + 'n'))).join();
  const n0 = par(), log = []; let t0 = null; const w = performance.now();
  window.__w = new Promise(res => { const f = () => { const n = performance.now(); if (t0 === null && par() !== n0) t0 = n;
    if (t0 !== null) log.push([n - t0, ...['A', 'B'].map(P => at(P, '.fill').display === 'none' ? 99 : new DOMMatrix(at(P, '.fill>.ir').transform).a), ...['A', 'B'].map(P => at(P, '.fill').visibility === 'visible'), ...['A', 'B'].map(P => +at(P, '.win').opacity)]);
    const e = log.at(-1);
    if (t0 !== null ? !e[3] && !e[4] || log.length > 300 : n - w > 20000) res(log); else requestAnimationFrame(f); }; requestAnimationFrame(f); }); });
const shoot = async (t, pt) => { const [x, y] = await L.aim(t, pt); await t.p.mouse.move(x, y); await t.p.waitForTimeout(150); await watch(t.p); await L.click(t, x, y); return t.p.evaluate(() => window.__w); };
const together = log => { const open = log.filter(r => r[3] && r[4]), shut = log.length && Math.max(log[0][1], log[0][2]);
  const apart = Math.max(0, ...log.map(r => Math.abs(r[1] - r[2]))), e = log.at(-1) || [];
  // (hidden once its hole is past the window's edge; the window drawn by then)
  return [log.length > 1 && shut < 1.5 && log[0][3] && log[0][4] && apart < .01 && !e[3] && !e[4] && e[1] > 14 && e[5] === 1 && e[6] === 1,
    `${log.length} frames, ${open.length} with the lids; at the shot: holes at scale ${[log[0]?.[1], log[0]?.[2]]}; most apart ${apart.toFixed(3)}; at the end: scale ${e[1]}, lids ${e[3]}/${e[4]}, windows ${e[5]}/${e[6]}`]; };
(async () => {
  const t = await L.openAt(page, B_); await L.ready(t); await L.gun(t, 1);
  let s = await now(t.p);
  ok('alone', !s.A.there && s.B.lid && s.B.hole === 1 && !s.B.win && s.B.turns, JSON.stringify(s.B));
  let log = await shoot(t, [140, -80, -560]);
  ok('first', ...together(log));
  // (what the shot started: on its first two frames, whatever wasn't there on the frame before it. Not by age: a slow frame
  // is older than any limit)
  await t.p.evaluate(() => { const n = () => Math.round(getComputedStyle(document.getElementById('LS')).getPropertyValue('--PAn')), n0 = n(); let k = 0, was; const got = new Set(); window.__a = null;
    const all = () => document.querySelector('.cam').getAnimations({subtree: true}).filter(a => a.timeline === document.timeline && a.effect.getComputedTiming().endTime !== Infinity);
    const f = () => { if (n() === n0) was = new Set(all()); else { k++; for (const a of all()) if (!was.has(a)) got.add(a); }
      if (k < 2) requestAnimationFrame(f); else window.__a = [...got].map(a => [a.animationName, [...new Set(a.effect.getKeyframes().flatMap(Object.keys))].filter(k => !['offset', 'computedOffset', 'easing', 'composite'].includes(k)), a.effect.getTiming().duration]); };
    requestAnimationFrame(f); });
  log = await shoot(t, [40, -80, -560]);
  ok('move', ...together(log));
  const an = await t.p.evaluate(() => window.__a), bad = (an || []).filter(([, props, d]) => props.some(k => !(['transform', 'opacity', 'scale'].includes(k) || (['visibility', 'display', 'contentVisibility'].includes(k) && d <= 17))));
  ok('cheap', !!an && an.length > 4 && !bad.length, an ? `${an.length} animations: ${[...new Set(an.map(a => a[0]))].join(' ')}${bad.length ? '; not cheap: ' + JSON.stringify(bad) : ''}` : 'none caught');
  // (the lids of the copies seen through a window end 20 ms after the eye's, which is when shoot() returns: a fast machine
  // looked in between)
  await L.frames(t.p, 12);
  // (Firefox takes no display in keyframes: its lids end hidden, which it all but stops animating: 400 such animations
  // took 0.02-0.06 ms of CPU per ms, 2026-12-22. In Chrome hidden isn't enough)
  const left = await t.p.evaluate(ff => [...document.querySelectorAll('.fill')].filter(e => !ff || getComputedStyle(e).visibility !== 'hidden').flatMap(e => e.getAnimations({subtree: true})).filter(a => a.playState === 'running').map(a => a.animationName), process.env.BROWSER === 'firefox');
  ok('rest', !left.length, left.length ? `still running: ${left.join(' ')}` : 'no lid animation runs');
  // (the ledge's front takes no portal)
  const n0 = await L.state(t.p, ['PAn', 'PBn']), [x, y] = await L.aim(t, [0, -208, -440]);
  await L.click(t, x, y); await t.p.waitForTimeout(150); const n1 = await L.state(t.p, ['PAn', 'PBn']); s = await now(t.p);
  ok('blocked', n0.PAn === n1.PAn && n0.PBn === n1.PBn && !s.A.lid && !s.B.lid, `parities ${JSON.stringify(n0)} -> ${JSON.stringify(n1)}; lids ${s.A.lid}/${s.B.lid}`);
  await t.p.evaluate(() => { document.getElementById('qmin').checked = true; }); await L.frames(t.p, 5); s = await now(t.p);
  ok('min', s.A.lid && s.B.lid && s.A.hole === 1 && s.B.hole === 1 && !s.A.win && !s.A.turns, JSON.stringify(s));
  await t.b.close(); V.done();
})().catch(V.crash);
