// firstpress.js page.html ... : an arrow pressed once (400 ms, no OS repeats) D ms after the room has come to rest (D=0; N=12
// pages each, interleaved), the state read once before and once after, nothing watching in between: how far it walked.
// Right after the start a press is sometimes lost (14-21 units, not ~110): the latch's direction register (SW) keeps
// reading its old value though its element (#r2) has moved: its view timeline's startOffset is stale, its neighbour's on
// the same element is not. At RATE 60 too; not from 1 s on (2026-12-22). Cause not found: smoke's walk check waits it
// out, and a notch of the gun wheel right after the start was lost once the same way. Harness only.
const L = require('../tools/lib.js');
(async () => {
  const S = L.shared(), res = {}, D = +(process.env.D || 0), pages = process.argv.slice(2);
  for (let k = 0; k < +(process.env.N || 12); k++) for (const p of pages) {
    const t = await L.open(p, {browser: await S.browser()});
    await L.ready(t); await t.p.waitForTimeout(D);
    const a = await L.state(t.p, ['Z0']);
    await L.hold(t, 'ArrowUp', 400); await t.p.waitForTimeout(900);
    const b = await L.state(t.p, ['Z0']);
    (res[p] = res[p] || []).push(Math.round(a.Z0 - b.Z0));
    await L.closeAll();
  }
  for (const p of pages) console.log(`${p} ${D} ms after rest: walked ${res[p].join(' ')}; lost ${res[p].filter(d => d < 50).length} of ${res[p].length}`);
  process.exit(0);
})().catch(e => { console.error(e); process.exit(2); });
