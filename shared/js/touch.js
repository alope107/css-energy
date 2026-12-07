// touch.js — real touch input for the harnesses, and the phone a page is opened as (harness only).
// CDP Input.dispatchTouchEvent goes through Chromium's gesture recognizer (touch slop, scroll latching, axis locking,
// flings), as a phone's touches do; Playwright's touchscreen.tap() and scripted scrolls don't.
//   const {PHONE, fingers} = require('../../shared/js/touch.js');
//   const p = await browser.newPage(PHONE); const F = fingers(await p.context().newCDPSession(p));
//   await F.down(0, [x, y]); await F.to(0, [x + 10, y]); await F.lift(0);     // or F.one('touchStart', x, y) …
const PHONE = { viewport: { width: 412, height: 915 }, deviceScaleFactor: 2.625, isMobile: true, hasTouch: true };   // portrait
const PHONE_LANDSCAPE = { ...PHONE, viewport: { width: 915, height: 412 } };

// fingers(cdp): pts[id] = [x, y] for every finger down; each event reports them all (a finger left out is lifted)
function fingers(cdp) {
  const pts = {};
  const send = type => cdp.send('Input.dispatchTouchEvent',
    { type, touchPoints: type === 'touchEnd' ? [] : Object.entries(pts).map(([id, [x, y]]) => ({ x, y, id: +id })) });
  return {
    pts, send,
    down: async (id, q) => { pts[id] = q; await send('touchStart'); },
    to: async (id, q) => { pts[id] = q; await send('touchMove'); },
    lift: async id => { delete pts[id]; await send(Object.keys(pts).length ? 'touchMove' : 'touchEnd'); },
    // one finger, no ids: one('touchStart' | 'touchMove' | 'touchEnd', x, y)
    one: (type, x, y) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: type === 'touchEnd' ? [] : [{ x, y }] }),
  };
}

module.exports = { PHONE, PHONE_LANDSCAPE, fingers };
