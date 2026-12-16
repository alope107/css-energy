// node experiments/orient/settle.js page.html [maxPhysS=25] : run the page from its start, no input, until every body
// but the player has slept for 1 s (or maxPhysS of physics time), and print one JSON line: asleepAt (physics s when
// they last all fell asleep, null: never), wakes (sleep -> awake transitions), awake (the bodies still awake at the
// end) and their sleep counters. For the orientation encodings (experiments/orient/flipped.css: boxes upside down;
// css-physics/experiments/orient/REPORT.md).
const L = require('../../tools/lib');
(async () => {
  const page = process.argv[2], T = +(process.argv[3] || 25);
  const t = await L.open(page);
  const n = t.info.bodies.length;
  const r = await t.p.evaluate(([n, T]) => new Promise(res => {
    const s = getComputedStyle(document.getElementById('LS'));
    let pt = 0, last = performance.now(), since = null, wakes = 0, prev = null;
    const f = () => {
      const now = performance.now(); pt += Math.min(now - last, 2000 / 90) / 1000; last = now;
      const sc = Array.from({length: n - 1}, (_, i) => +s.getPropertyValue('--SC' + (i + 1)));
      const asleep = sc.map(v => v > 45.5);
      if (prev) asleep.forEach((a, i) => { if (prev[i] && !a) wakes++; });
      prev = asleep;
      since = asleep.every(Boolean) ? (since ?? pt) : null;
      if ((since !== null && pt - since >= 1) || pt >= T)
        return res({asleepAt: since === null ? null : +since.toFixed(2), wakes, phys: +pt.toFixed(1),
                    awake: asleep.map((a, i) => a ? null : i + 1).filter(x => x !== null), sc: sc.map(Math.round)});
      requestAnimationFrame(f);
    };
    requestAnimationFrame(f);
  }), [n, T]);
  console.log(JSON.stringify({page, ...r}));
  await t.b.close();
})();
