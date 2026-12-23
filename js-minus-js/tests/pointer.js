// pointer.js page.xhtml [case …] — the page answers the pointer while it compiles and runs (harness only). Nothing here is a
// time: the cases check what is under the pointer, what a press changes and what each frame holds, so load can't fail them
// (tools/latency.js has the times). Prints `PASS case: {json}` or `FAIL case: {json}`, then `PASS n/n` or
// `FAIL k of n: cases` (../../shared/js/verdict.js); exit 1 on a failure, 2 if the harness crashed. SHARDS=N: N browsers.
const path = require('path'), { launch, fileUrl } = require(path.join(__dirname, '..', 'tools', 'browser.js'));
const V = require(path.join(__dirname, '..', '..', 'shared', 'js', 'verdict.js'))();
const mid = (p, s) => p.evaluate(s => { const q = document.querySelector(s).getBoundingClientRect(); return [q.x + q.width / 2, q.y + Math.min(q.height / 2, 60)]; }, s);
const running = p => p.waitForFunction(() => +getComputedStyle(document.querySelector('#cpu')).getPropertyValue('--steps') > 40, null, { polling: 50, timeout: 120000 });
const halted = p => p.waitForFunction(() => getComputedStyle(document.querySelector('#cpu')).getPropertyValue('--isHALT') === '1', null, { polling: 50, timeout: 120000 });
const clock = p => p.evaluate(() => document.querySelector('#clk').getAnimations().map(a => a.playState).join());
const on = p => p.evaluate(() => document.querySelector('#run').checked);
const frames = (p, n) => p.evaluate(n => new Promise(r => (function f() { n-- ? requestAnimationFrame(f) : r(); })()), n);
const pick = async (p, k) => { await p.click(`label[for=pk${k}]`); await frames(p, 2); };
const PRIMES = 2;     // the sample that runs for seconds (~340 passes), so the cases find it running

const CASES = {
  // the CPU's fill stage (fixed boxes as wide as RAM words) must not take the pointer from the page
  'under the pointer while it runs': async p => {
    await pick(p, PRIMES); await p.click('.runbtn'); await running(p);
    const pts = [[await mid(p, '.runbtn'), 'pointer'], [await mid(p, '.ed2'), 'text'], [await mid(p, '#app h1'), 'auto']];
    const got = await p.evaluate(async pts => { const bad = {}; let n = 0, stage = 0;
      for (let i = 0; i < 40; i++) { await new Promise(r => requestAnimationFrame(r));
        if (document.querySelector('[class^=sr2_]').getBoundingClientRect().width > 1e6) stage++;
        for (const [[x, y], cur] of pts) { n++; const e = document.elementFromPoint(x, y), c = e && getComputedStyle(e).cursor;
          if (!e || !e.closest('#app') || !(c === cur || cur === 'text' && c === 'auto')) { const k = `${cur}: ${e ? e.tagName + '.' + e.className : null} ${c}`; bad[k] = (bad[k] || 0) + 1; } } }
      return { bad, n, stage }; }, pts);
    return [!Object.keys(got.bad).length && got.stage > 0 && await on(p), got];     // (stage: the boxes did cover the page in some frames)
  },
  // a press as long as a person's, three times on a running program: each one stops it
  'every click on Edit counts': async p => {
    const at = await mid(p, '.runbtn'); await pick(p, PRIMES); let lost = 0;
    for (let i = 0; i < 3; i++) {
      await p.click('.runbtn'); if (!await on(p)) { lost++; continue; } await running(p); await frames(p, i);
      await p.mouse.move(...at); await p.mouse.down(); await p.waitForTimeout(80); await p.mouse.up();
      if (await on(p)) { lost++; await p.evaluate(() => document.querySelector('#run').click()); }
      await frames(p, 3);
    }
    return [lost === 0, { lost }];
  },
  // a press shows before the release, holds the program still, and a drag off the button lets it go on to the right end
  'a press shows, and can be taken back': async p => {
    const at = await mid(p, '.runbtn'), look = () => p.evaluate(() => { const c = getComputedStyle(document.querySelector('.runbtn')); return c.backgroundColor + c.boxShadow; });
    await p.mouse.move(...at); await frames(p, 2); const o = {}, idle = await look();
    await p.mouse.down(); await frames(p, 2); o.runPressed = await look() !== idle; await p.mouse.up();
    await running(p); await frames(p, 2); const ran = await look(); await p.mouse.down(); await frames(p, 6);
    o.editPressed = await look() !== ran; o.held = await clock(p);
    const s = () => p.evaluate(() => getComputedStyle(document.querySelector('#cpu')).getPropertyValue('--steps')), s0 = await s(); await frames(p, 6); o.still = await s() === s0;
    await p.mouse.move(at[0] + 400, at[1]); await p.mouse.up(); o.on = await on(p); await frames(p, 2); await halted(p); o.end = await s();
    return [o.runPressed && o.editPressed && o.held === 'paused' && o.still && o.on, o];
  },
  // the frame of Run's release shows "compiling…" and none of the chain, which starts in a later one. (A real press, from a focused
  // editor: its mousedown reads the editor, so without the gate the release's frame ran the chain.)
  'Run paints before it compiles': async p => {
    await p.click('#ed'); await frames(p, 3); await p.mouse.move(...await mid(p, '.runbtn')); await p.mouse.down(); await frames(p, 6);
    await p.evaluate(() => { window.seen = new Promise(done => { const run = document.querySelector('#run'), st = document.querySelector('.cstv'), cc = document.querySelector('#cc'); const seen = [];
      const live = () => cc.querySelector('.lvA').getClientRects().length + [...cc.querySelectorAll(':scope .tr')].slice(0, 200).filter(e => e.getClientRects().length).length;
      run.addEventListener('change', () => { let n = 0; (function f() { const s = getComputedStyle(st, '::before').content;
        seen.push([s.includes('compiling'), live()]); if (/compiled|error/.test(s) || n++ > 600) return done(seen); requestAnimationFrame(f); })(); }, { once: true }); }); }); await p.mouse.up(); const r = await p.evaluate(() => window.seen);
    const first = r.findIndex(x => x[1] > 0), o = { shown: r[0][0], firstTokenFrame: first, frames: r.length };
    return [r[0][0] && first >= 2, o];     // (0: in the click; 1: the frame painted next)
  },
  // after HALT the CPU's clock stands still and the page asks for no frames; Edit and Run start it again
  'quiet after HALT, and runs again': async p => {
    const o = {}, out = () => p.evaluate(() => [...document.querySelectorAll('.oc > b')].map(e => Math.round(e.parentElement.getBoundingClientRect().width)).join());
    await p.click('.runbtn'); await halted(p); await frames(p, 4); o.halted = await clock(p); const a = await out();
    await p.click('.runbtn'); await frames(p, 4); await p.click('.runbtn'); await running(p); o.running = await clock(p); await halted(p); await frames(p, 4);
    o.same = await out() === a; o.again = await clock(p);
    return [o.halted === 'paused' && o.running === 'running' && o.again === 'paused' && o.same, o];
  },
  // the first gate starts in the frame that renders it: a compositor animation starting with it in the same document (a spinner) would hold it until
  // the compositor answers (ENGINE_NOTES 120)
  'the compile waits for no other animation': async p => {
    const o = await p.evaluate(() => new Promise(done => { let n = 0; document.querySelector('#run').click(); (function f() {
      const all = document.getAnimations(), g = all.filter(a => a.animationName === 'kgate')[0], c = all.filter(a => a.animationName === 'krel');
      if (g || n++ > 300) return done({ gate: !!g, waits: !!g && g.pending, clear: c.length, clearWaits: c.some(a => a.pending) }); requestAnimationFrame(f); })(); }));
    return [o.gate && !o.waits && o.clear > 0 && !o.clearWaits, o];
  },
  // the compositor turns the spinner: it moves while the main thread does nothing else for 1.5 s, as in a long frame of the compile
  // (a page that turns it itself shows at most the frame or two already on their way)
  'the spinner turns while the page is busy': async p => {
    const c = await p.context().newCDPSession(p), seen = [];
    c.on('Page.screencastFrame', e => { seen.push([e.metadata.timestamp * 1000, e.data]); c.send('Page.screencastFrameAck', { sessionId: e.sessionId }).catch(() => {}); });
    await c.send('Page.startScreencast', { format: 'png', everyNthFrame: 1 });
    const [t0, t1, shown] = await p.evaluate(() => new Promise(done => { document.querySelector('#run').click(); let n = 0; (function f() { if (n++ < 2) return requestAnimationFrame(f);     // (Run's frame is painted, the chain not begun)
      const s = getComputedStyle(document.querySelector('.cstv'), '::before').content, t0 = Date.now(); while (Date.now() - t0 < 1500); done([t0, Date.now(), s.includes('compiling')]); })(); }));
    await frames(p, 2); await c.send('Page.stopScreencast');
    const pictures = new Set(seen.filter(([t]) => t > t0 && t < t1).map(x => x[1])).size;
    return [shown && pictures > 4, { shown, pictures }];
  },
  // Edit clears RAM a frame after its own answer: a Run one frame after it must still find every cell as on the first Run
  'Edit, then Run a frame later, clears RAM': async p => {
    const cells = () => p.evaluate(() => [...document.querySelectorAll('#memw .cell, .cons .cell')].map(e => Math.round(e.getBoundingClientRect().width)));
    const out = () => p.evaluate(() => [...document.querySelectorAll('.oc > b')].map(e => Math.round(e.parentElement.getBoundingClientRect().width)).join());
    const differ = (a, b) => a.filter((x, i) => x !== b[i]).length, o = {};
    // the cells two frames after Run: cleared, let go of, and the CPU not started (it writes some of them)
    const run = edit => p.evaluate(edit => new Promise(r => { const run = document.querySelector('#run'), raf = requestAnimationFrame;
      const go = () => { run.click(); raf(() => raf(() => r([...document.querySelectorAll('#memw .cell, .cons .cell')].map(e => Math.round(e.getBoundingClientRect().width))))); };
      if (edit) raf(() => { run.click(); raf(go); }); else go(); }), edit);
    const first = await run(false); await halted(p); await frames(p, 2); const end = await out(); o.written = differ(await cells(), first);
    o.left = differ(await run(true), first); o.on = await on(p); await running(p); await halted(p); await frames(p, 2); o.same = await out() === end;
    return [o.written > 20 && o.left === 0 && o.on && o.same, o];
  },
};

(async () => {
  const [pg, ...only] = process.argv.slice(2), names = Object.keys(CASES).filter(n => !only.length || only.includes(n));
  const put = V.inOrder(); let next = 0;
  const shard = async () => { const b = await launch();
    for (let i; (i = next++) < names.length;) {
      const p = await b.newPage({ viewport: { width: 1300, height: 950 } }); await p.goto(fileUrl(pg), { timeout: 600000 }); await p.waitForTimeout(1000);
      const [ok, o] = await CASES[names[i]](p); put(i, names[i], ok, JSON.stringify(o)); await p.close();
    }
    await b.close(); };
  await Promise.all(Array.from({ length: Math.max(1, Math.min(+(process.env.SHARDS || 1), names.length)) }, shard));
})().then(V.done, V.crash);
