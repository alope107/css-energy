// node experiments/touch/fingers-android.js [both,order,still,taps]: the touch input alone (fingers-page.py, out/fingers.html) in Chromium
// on the Android emulator (../../../shared/android; from the checkout's root: SERVE_DIR=$PWD bash shared/android/start.sh
// http://127.0.0.1:8790/css-physics/out/fingers.html): touches from the kernel, through Android's own input path, two of them
// in one report. A slow emulator can't decide a check: shared/android/page.js says how. Each finger must get a sensor of its own
// (the first that's free, the cover if none is), and every frame show it where the page was told it was. A sensor is free again
// once a frame has been drawn since its finger lifted: here that can be 0.1 s, so a landing is judged by the frames before it:
//   both:  two fingers landing together, ten times, moving apart, lifting in either order;
//   order: the first lifts and lands again while the second is down; a third finger comes and goes (nothing is its);
//   still: a finger still for 6 s (a long press: Chrome tells it and takes nothing away), then moving; another beside it meanwhile;
//   taps:  taps of 10-30 ms beside a finger, and alone: none stays on.
// BROWSER=firefox: the same in Firefox for Android (after shared/android/firefox.sh with the page's address). It has one pointer, for a
// finger that lands alone: every frame must show that one, and none of the others.
const V = require('../../../shared/js/verdict.js')();
const {FIREFOX, open, told} = require('../../../shared/android/page.js');
const PAGE = process.env.PAGE || 'http://127.0.0.1:8790/css-physics/out/fingers.html';
(async () => {
  const middle = `(()=>{const e=document.querySelector('.arena'),r=e.getBoundingClientRect(),u=r.width/900;return [r.x+e.clientLeft+450*u,r.y+e.clientTop+280*u]})()`;     // (the view's: inside the arena's border)
  const p = await open(PAGE, {tap: [360, 1000], pointers: [0, 1].map(k => ({is: el => el === 'fg' + k, at: middle})),
    read: `() => { const g = getComputedStyle(document.querySelector('.ptr')), u = document.querySelector('.arena').getBoundingClientRect().width / 900;
      return () => ['', '_1'].map(s => +g.getPropertyValue('--att' + s) > .5 ? ['--sx', '--sy'].map(n => +(g.getPropertyValue(n + s) * u).toFixed(2)) : null); }`});
  const box = await p.ev(`(()=>{const r=document.querySelector('.arena').getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height}})()`);
  let seed = 7; const rnd = () => (seed = seed * 48271 % 2147483647) / 2147483647;
  const spot = away => { for (;;) { const q = [box.x + 8 + (box.w - 16) * rnd(), box.y + 8 + (box.h - 16) * rnd()]; if (!away || Math.hypot(q[0] - away[0], q[1] - away[1]) > 50) return q; } };
  // which sensor each landing found, and which it should have: the first with no finger on it, its last one's lift drawn; the cover if there is none
  const sensors = r => { const on = [null, null], up = [-1, -1], got = [], want = []; let early = 0;
    for (const [t, k, c] of r.log) for (const [id, el] of c) {
      if (k === 'touchstart') { const free = s => on[s] === null && (up[s] < 0 || r.s.some(q => q[0] > up[s] && q[0] < t)), s = [0, 1].find(free);
        got.push(/^fg/.test(el) ? el : 'none'); want.push(s === undefined ? 'none' : 'fg' + s); early += [0, 1].some(s => on[s] === null && !free(s)); if (/^fg/.test(el)) on[+el[2]] = id;
      } else if (k === 'touchend' || k === 'touchcancel') { const s = on.indexOf(id); if (s >= 0) { on[s] = null; up[s] = t; } } }
    return {ok: got.join() === want.join(), got: got.join(' '), want: want.join(' '), early}; };
  const down = (t, k, q) => [t, 'down', k, ...p.scr(...q)], move = (t, k, q) => [t, 'move', k, ...p.scr(...q)], up = (t, k) => [t, 'up', k];
  const glide = (E, t0, ms, k, a, b) => { for (let t = 40; t <= ms; t += 40) E.push(move(t0 + t, k, [0, 1].map(c => a[c] + (b[c] - a[c]) * t / ms))); };
  const check = async (name, E) => { const r = await p.run(E), v = p.verdict(r, E), q = sensors(r), some = q.got.includes('fg0 fg1');
    const own = FIREFOX || q.ok && some;     // (in Firefox the others may land anywhere)
    V.ok(name, v.ok && own, `${FIREFOX ? `landings on ${q.got}` : q.ok ? `each its own sensor (${q.got})` : `ON ${q.got}, not ${q.want}`}${q.early ? `, ${q.early} landing(s) before a lift was drawn` : ''}; ${v.say}; ${r.said}`); if (!v.ok || !own) console.log('  told: ' + told(r.log)); };
  const only = (process.argv[2] || 'both,order,still,taps').split(',');
  if (only.includes('both')) {
    const E = [];
    for (let k = 0; k < 10; k++) { const t = k * 1500, a = spot(), b = spot(a), c = spot(), d = spot(c); E.push(down(t, 0, a), down(t, 1, b)); glide(E, t + 300, 320, 0, a, c); glide(E, t + 300, 320, 1, b, d); E.push(up(t + 760, k % 2), up(t + (k % 3 ? 860 : 760), 1 - k % 2)); }
    await check('both', E);
  }
  if (only.includes('order')) {
    const a = spot(), b = spot(a), c = spot(b), d = spot(b), E = [down(0, 0, a), down(700, 1, b), up(1600, 0), down(2300, 0, c), up(3200, 1), down(3900, 1, d), down(4600, 2, spot(d)), up(5600, 2), up(6300, 0), up(6900, 1)];
    glide(E, 750, 700, 1, b, spot(a)); glide(E, 4650, 800, 2, spot(), spot()); await check('order', E);
  }
  if (only.includes('still')) {
    const a = spot(), b = spot(a), E = [down(0, 0, a), up(7600, 0), down(2500, 1, b), up(4500, 1)]; glide(E, 2600, 1200, 1, b, spot(a)); glide(E, 6200, 800, 0, a, spot()); await check('still', E);
  }
  if (only.includes('taps')) {
    const a = spot(), E = [down(0, 0, a), up(5200, 0)]; [10, 20, 30, 10].forEach((ms, k) => E.push(down(800 + 1000 * k, 1, spot(a)), up(800 + 1000 * k + ms, 1)));
    [10, 30].forEach((ms, k) => E.push(down(6200 + 900 * k, 0, spot()), up(6200 + 900 * k + ms, 0))); await check('taps', E);
  }
  p.close(); V.done();
})().catch(e => { console.error(e); process.exit(1); });
