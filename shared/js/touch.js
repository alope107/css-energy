// touch.js — real touch input for the harnesses, and the phone a page is opened as (harness only).
// CDP Input.dispatchTouchEvent goes through Chromium's gesture recognizer (touch slop, scroll latching, axis locking,
// flings), as a phone's touches do; Playwright's touchscreen.tap() and scripted scrolls don't.
//   const {PHONE, fingers} = require('../../shared/js/touch.js');
//   const p = await browser.newPage(PHONE); const F = fingers(await p.context().newCDPSession(p));
//   await F.down(0, [x, y]); await F.to(0, [x + 10, y]); await F.lift(0);     // or F.one('touchStart', x, y) …
// What this phone hasn't got: an address bar. CDP's Emulation.setSmallViewportHeightDifferenceOverride is the page with the bar *hidden* (100svh
// and percentages of the page are shorter; 100vh, 100dvh, innerHeight and fixed boxes are all the whole screen; Chromium 153). With the bar shown, 100vh is
// taller than what one sees: css-fps's tools/touch.js (layout, addressbar) adds the bar to 100vh in a copy of the page. A phone's CPU:
// css-fps's SLOW=n (lib.js), n by `node shared/js/lab.js speed PAGE` on the phone itself (../README.md#device-lab).
const PHONE = { viewport: { width: 412, height: 915 }, deviceScaleFactor: 2.625, isMobile: true, hasTouch: true };   // portrait
const PHONE_LANDSCAPE = { ...PHONE, viewport: { width: 915, height: 412 } };

// fingers(cdp): pts[id] = [x, y] for every finger down, `last` where the one that lifted last was. A landing and a move report
// every finger; a touchEnd names the one that lifts (a touchMove that leaves one out lifts nothing)
function fingers(cdp) {
  const pts = {};
  const event = (type, ids) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: ids.map(id => ({ x: pts[id][0], y: pts[id][1], id: +id })) });
  const send = type => event(type, type === 'touchEnd' ? [] : Object.keys(pts));
  const F = {
    pts, send, last: null,
    down: async (id, q) => { pts[id] = q; await send('touchStart'); },
    to: async (id, q) => { pts[id] = q; await send('touchMove'); },
    lift: async id => { const sent = event('touchEnd', [id]); F.last = pts[id]; delete pts[id]; await sent; },
    // the system takes all the touches away (a call comes in, the app switches)
    cancel: async () => { for (const id of Object.keys(pts)) delete pts[id]; await cdp.send('Input.dispatchTouchEvent', { type: 'touchCancel', touchPoints: [] }); },
    // one finger, no ids: one('touchStart' | 'touchMove' | 'touchEnd', x, y)
    one: (type, x, y) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: type === 'touchEnd' ? [] : [{ x, y }] }),
  };
  return F;
}

module.exports = { PHONE, PHONE_LANDSCAPE, fingers };
