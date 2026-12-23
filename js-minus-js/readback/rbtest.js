// rbtest.js page.xhtml prog.js [timeoutMs=30000] — type a program into #ed, set Run (the scan reads the editor only then),
// wait until the scan reports --rbready, and print what the latches read, line by line, then whether it matches the file
// (harness only). DSF=n: at that device scale, which is also what the browser's zoom sets (0.5: 50%). rbsweep.js repeats this and counts misses.
const { launch, open } = require(require('path').join(__dirname, '..', 'tools', 'browser.js'));
const { typeLines, latchRows } = require(require('path').join(__dirname, '..', 'tools', 'page.js'));
const fs = require('fs');
(async () => { const b = await launch({ args: ['--no-sandbox'] });
  const p = await open(b, process.argv[2], { viewport: { width: 1300, height: 900 }, deviceScaleFactor: +(process.env.DSF || 1) });
  await p.waitForTimeout(1500);
  const src = fs.readFileSync(process.argv[3], 'utf8').replace(/\n$/, '');
  await p.evaluate(() => { document.getElementById('run').checked = false; }); await p.waitForTimeout(200);
  await typeLines(p, src.split('\n'));
  console.log('editor html:', (await p.evaluate(() => document.querySelector('#ed').innerHTML)).slice(0, 200));
  await p.evaluate(() => { document.getElementById('run').checked = true; });
  const t = Date.now(); let ready = 0;
  while (Date.now() - t < +(process.argv[4] || 30000)) { await p.waitForTimeout(100); ready = await p.evaluate(() => +getComputedStyle(document.querySelector('#app')).getPropertyValue('--rbready')); if (ready === 1) break; }
  console.log(ready === 1 ? `scan done in ${Date.now() - t} ms` : `no --rbready after ${Date.now() - t} ms`);
  const got = await latchRows(p);
  console.log(got.join('\n'));
  const want = src.split('\n').map(l => l.slice(0, 64).replace(/[^ -~]/g, '\x7f').replace(/\s+$/, '')).join('\n');     // (an accent or a symbol reads as code 127)
  console.log('match', got.slice(0, src.split('\n').length).join('\n').replace(/\s+$/, '') === want);
  await b.close(); })();
