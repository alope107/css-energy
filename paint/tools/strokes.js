// strokes.js — mouse and finger strokes for the tests, paced by the page's frames, not by the clock (harness only).
//
// A stroke timed in milliseconds depends on the machine: with a 1 s frame a 900 ms stroke is over between two frames,
// and no page could draw where it went. Here the pointer never gets more than `lead` cells past the last position the
// page has handled (Chromium answers an input event once the page's main thread has), so a slow machine makes a stroke
// longer, not coarser, and what it paints can be judged the same at any load.
const sleep = ms => new Promise(r => setTimeout(r, ms));

// The point `d` along the polyline P (its lengths in L, cumulative).
function along(P, L, d) {
  let i = 1; while (i < P.length - 1 && L[i] < d) i++;
  const u = Math.min(1, (d - L[i - 1]) / (L[i] - L[i - 1] || 1));
  return [P[i - 1][0] + (P[i][0] - P[i - 1][0]) * u, P[i - 1][1] + (P[i][1] - P[i - 1][1]) * u];
}

// Calls seen(x, y) when the page begins a frame after handling a pointer move to (x, y): one frame is asked for per
// move (a requestAnimationFrame loop made frames long). Returns a function that stops it.
async function onFrames(cdp, seen) {
  const on = e => { if (e.name === 'strokeFrame') seen(...JSON.parse(e.payload)); };
  cdp.on('Runtime.bindingCalled', on);
  await cdp.send('Runtime.enable'); await cdp.send('Runtime.addBinding', { name: 'strokeFrame' });
  await cdp.send('Runtime.evaluate', { expression: `window.strokeMove ||= e => { const p = JSON.stringify([e.clientX, e.clientY]);
    requestAnimationFrame(() => strokeFrame(p)); }; addEventListener('mousemove', strokeMove, true)` });
  return async () => { cdp.off('Runtime.bindingCalled', on);
    await cdp.send('Runtime.evaluate', { expression: `removeEventListener('mousemove', strokeMove, true)` }); };
}

// A stroke along the polyline P (viewport px), a pointer move every 4 ms at `speed` px/ms, sent without waiting for
// each to be handled (Playwright's mouse.move waits, which spaces moves a frame or more apart and hid a bug):
// Chromium coalesces them to one a frame, as it does a real mouse's. It waits only when `lead` px ahead of the last
// frame. (Waiting for the moves to be handled isn't enough: input goes before drawing, and a steady stream of moves
// kept a busy page from drawing for seconds.) A move the page never reports is sent again, half a pixel off, after 1 s
// (one was lost once, and the stroke waited for it for good); no frame for 60 s is an error. Returns the number of frames that saw it move.
async function stream(cdp, P, { speed, lead }) {
  const L = [0]; for (let i = 1; i < P.length; i++) L.push(L[i - 1] + Math.hypot(P[i][0] - P[i - 1][0], P[i][1] - P[i - 1][1]));
  const end = L[L.length - 1], sent = [], at = [[0, ...P[0]]]; let drawn = 0, frames = 0, failed = null, news = Date.now(), again = 0;
  const stop = await onFrames(cdp, (x, y) => { frames++;
    // (d > drawn: a last step of under 1 px was taken for the move before it, and the stroke waited for its end for good)
    const m = at.find(([d, a, b]) => d > drawn && Math.abs(a - x) <= 1 && Math.abs(b - y) <= 1); if (m) { drawn = m[0]; news = Date.now(); again = 0; } });
  const ev = (type, [x, y], buttons = 1) => sent.push(cdp.send('Input.dispatchMouseEvent',
    { type, x, y, button: 'left', buttons, clickCount: type === 'mouseMoved' ? 0 : 1 }).catch(e => { failed = e; }));
  ev('mouseMoved', P[0], 0); ev('mousePressed', P[0]); await Promise.all(sent);
  for (let d = 0, t = Date.now(); drawn < end && !failed;) {
    await sleep(4);
    const now = Date.now(), to = Math.min(end, drawn + lead, d + (now - t) * speed); t = now;
    if (to > d) { const q = along(P, L, d = to); at.push([d, ...q]); ev('mouseMoved', q); }
    else if (now - news > 60000) failed = new Error(`stroke: no frame after the move to ${along(P, L, d)} for 60 s`);
    else if (now - news > 1000 * (again + 1)) { const [x, y] = along(P, L, d), q = [x + (++again % 2 ? 0.5 : -0.5), y]; at.push([d, ...q]); ev('mouseMoved', q); }
  }
  ev('mouseReleased', P[P.length - 1], 0); await Promise.all(sent); await stop();
  if (failed) throw failed;
  return frames;
}

// Waits `n` frames of the page and at least `ms`.
async function frames(pg, n = 2, ms = 0) {
  if (!n) return sleep(ms);
  await Promise.all([sleep(ms), pg.evaluate(n => new Promise(done => { const f = () => n-- > 0 ? requestAnimationFrame(f) : done(); f(); }), n)]);
}

// Between the jumps of a stroke: waits until the page's previous point is the one just reached. The page keeps it in two
// latches that swap every 10 ms (.gx --pz, build.py), as seen at its frames: frames 20 ms apart, or any multiple, see no
// swap, and the next jump's line would start a jump further back and cut the corner. Two swaps after the move has been
// drawn are enough; at most `max` ms (a page whose latches never swap must fail on what it paints, not hang).
async function latched(pg, ms = 0, max = 3000) {
  await frames(pg, 2, ms);
  await pg.evaluate(max => new Promise(done => { const gx = document.querySelector('.gx'), t0 = performance.now(); let was = null, swaps = 0;
    const f = () => { const z = getComputedStyle(gx).getPropertyValue('--pz'); if (was !== null && z !== was) swaps++; was = z;
      if (swaps >= 2 || performance.now() - t0 > max) done(); else requestAnimationFrame(f); }; f(); }), max);
}

module.exports = { stream, frames, latched };
