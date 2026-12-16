// scantime.js page.xhtml [prog.js] — the editor scan's time on the page (harness only): load, optionally type prog.js,
// press Run, then read #app's --rbready once a frame (requestAnimationFrame: a style read, no forced layout, so it adds no
// layout pass of its own) until it is 1 (PRE ms after load first, default 6000: Chrome captures the page text at the first
// layout after load, ~330 ms here), then the compile status until "compiled". Prints one JSON line: scanMs (Run ->
// the sweep's end), frames (in the sweep), compiledMs (Run -> compiled). For ../../shared/js/ab.js -p scanMs.
const { launch, fileUrl } = require(require('path').join(__dirname, '..', 'tools', 'browser.js'));
const { typeLines } = require(require('path').join(__dirname, '..', 'tools', 'page.js'));
const fs = require('fs');
(async () => {
  const [pg, prog] = process.argv.slice(2);
  const b = await launch(); const p = await b.newPage({ viewport: { width: 1300, height: 950 } });
  await p.goto(fileUrl(pg), { timeout: 600000 }); await p.evaluate(() => document.fonts.ready); await p.waitForTimeout(+(process.env.PRE || 6000));
  if (prog) await typeLines(p, fs.readFileSync(prog, 'utf8').replace(/\n$/, '').split('\n'));
  await p.waitForTimeout(300);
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
