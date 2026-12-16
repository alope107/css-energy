// scantime.js page.xhtml [prog.js] — the editor scan's time on the page (harness only): load, optionally type prog.js,
// press Run, then read #app's --rbready once a frame (requestAnimationFrame: a style read, no forced layout, so it adds no
// layout pass of its own) until it is 1 (PRE ms after load first, default 6000: Chrome captures the page text at the first
// layout after load, ~330 ms here), then the compile status until "compiled". Prints one JSON line: scanMs (Run ->
// the sweep's end), frames (in the sweep), compiledMs (Run -> compiled). For ../../shared/js/ab.js -p scanMs.
// PRESS=ms: press Run as a user does instead (mousedown, PRESS ms, mouseup) after focusing the editor; compiledMs is from
// the mouseup (its event's time stamp: a frame that runs past it delays the click, not the stamp), readAtUp whether the scan had
// read the text by then (the editor's page reads while it's blurred), downFrameMs mousedown -> the end of its frame (the read).
// BLURMS=ms (with PRESS): click the page's heading that long before the press, as a user who clicked elsewhere first.
const { launch, fileUrl } = require(require('path').join(__dirname, '..', 'tools', 'browser.js'));
const { typeLines } = require(require('path').join(__dirname, '..', 'tools', 'page.js'));
const fs = require('fs');
(async () => {
  const [pg, prog] = process.argv.slice(2);
  const b = await launch(); const p = await b.newPage({ viewport: { width: 1300, height: 950 } });
  await p.goto(fileUrl(pg), { timeout: 600000 }); await p.evaluate(() => document.fonts.ready); await p.waitForTimeout(+(process.env.PRE || 6000));
  if (prog) await typeLines(p, fs.readFileSync(prog, 'utf8').replace(/\n$/, '').split('\n'));
  await p.waitForTimeout(300);
  const PRESS = process.env.PRESS;
  if (PRESS) {     // a user's press: the editor has focus (as after typing); mousedown on Run (which blurs it), PRESS ms, mouseup
    if (!prog) await p.click('#ed');
    await p.waitForTimeout(300);
    if (process.env.BLURMS) { await p.click('header h1'); await p.waitForTimeout(+process.env.BLURMS); }   // blurred earlier (a click elsewhere)
    const r0 = await (await p.$('.runbtn')).boundingBox(); await p.mouse.move(r0.x + r0.width / 2, r0.y + r0.height / 2);
    await p.evaluate(() => { window.__t = new Promise(res => document.addEventListener('mouseup', e => res(e.timeStamp), { once: true, capture: true })); window.__d = new Promise(res => document.addEventListener('mousedown', e => requestAnimationFrame(() => requestAnimationFrame(t => res(Math.round(t - e.timeStamp)))), { once: true, capture: true })); });
    await p.mouse.down(); await p.waitForTimeout(+PRESS);
    const readAtUp = await p.evaluate(() => +getComputedStyle(document.getElementById('app')).getPropertyValue('--rbready'));
    await p.mouse.up();
    const r = await p.evaluate(() => window.__t.then(t0 => new Promise(res => { const cst = document.querySelector('.cstv');
      const tick = () => { const t = performance.now() - t0;
        if (/compiled|error/.test(getComputedStyle(cst, '::before').content)) return res({ compiledMs: Math.round(t) });
        if (t > 60000) return res({ compiledMs: null, timeout: true });
        requestAnimationFrame(tick); };
      requestAnimationFrame(tick); })));
    console.log(JSON.stringify({ ...r, readAtUp, downFrameMs: await p.evaluate(() => window.__d) })); await b.close(); return;
  }
  const r = await p.evaluate(() => new Promise(res => {
    const app = document.getElementById('app'), cst = document.querySelector('.cstv'); let frames = 0, scanMs = null; const t0 = performance.now();
    const tick = () => { const t = performance.now() - t0;
      if (scanMs === null) { frames++; if (+getComputedStyle(app).getPropertyValue('--rbready') === 1) scanMs = t; }
      else if (/compiled|error/.test(getComputedStyle(cst, '::before').content)) return res({ scanMs: Math.round(scanMs), frames, compiledMs: Math.round(t) });
      if (t > 60000) return res({ scanMs, frames, compiledMs: null, timeout: true });
      requestAnimationFrame(tick); };
    document.querySelector('.runbtn').click(); requestAnimationFrame(tick); }));
  console.log(JSON.stringify(r)); await b.close();
})();
