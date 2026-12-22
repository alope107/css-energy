const { launch, fileUrl } = require('../../tools/browser.js');
const page = process.argv[2];
(async () => {
  const b = await launch(); const p = await b.newPage();
  const t0 = Date.now();
  await p.goto(fileUrl(page));
  await p.evaluate(() => document.fonts.ready);
  console.log('load+fonts ms', Date.now() - t0);
  const check = () => p.evaluate(() => {
    let ok = 0, bad = [];
    const srcs = [...document.querySelectorAll('style.src')];
    document.querySelectorAll('.row').forEach((r, k) => {
      const line = srcs[k].textContent.replace(/^[^']*'/, '');
      [...r.children].forEach((c, j) => {
        const w = c.getBoundingClientRect().width, L = line.length;
        const got = j < L ? Math.round(w - 10 * L + 31) : (Math.round(w - 10 * L) === 0 ? -1 : 'x' + w);
        const want = j < L ? line.charCodeAt(j) : -1;
        if (got === want) ok++; else if (bad.length < 5) bad.push([k, j, got, want]);
      });
    });
    return { ok, bad };
  });
  console.log('decode', JSON.stringify(await check()));
  const timeEdit = (rows, reps) => p.evaluate(([rows, reps]) => {
    const srcs = [...document.querySelectorAll('style.src')]; const ts = [];
    for (let r = 0; r < reps; r++) {
      const t = performance.now();
      for (const k of rows) srcs[k].firstChild.appendData(r % 2 ? 'x' : 'y');
      document.body.offsetHeight;
      ts.push(performance.now() - t);
      for (const k of rows) srcs[k].firstChild.deleteData(srcs[k].firstChild.length - 1, 1);
      document.body.offsetHeight;
    }
    ts.sort((a, b) => a - b); return ts[ts.length >> 1].toFixed(2);
  }, [rows, reps]);
  console.log('one line edited, median ms', await timeEdit([2], 30));
  console.log('all 24 lines edited, median ms', await timeEdit([...Array(24).keys()], 10));
  console.log('decode after edits', JSON.stringify(await check()));
  await b.close();
})();
