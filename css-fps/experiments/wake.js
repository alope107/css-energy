// which bodies are awake before and during a mouse sweep (harness only)
const L = require('../tools/lib.js');
(async () => {
  const t = await L.open(process.argv[2]);
  await t.p.waitForTimeout(5000);
  const NM = [...Array(10).keys()].flatMap(i => [`SC${i}`, `X${i}`, `Y${i}`]).concat(['YT', 'GI']);
  const show = async w => { const s = await L.state(t.p, NM); console.log(w.padEnd(8), [...Array(10).keys()].map(i => `${i}:${Math.round(s['SC' + i])}@${s['X' + i].toFixed(1)},${s['Y' + i].toFixed(1)}`).join(' '), 'YT', s.YT.toFixed(4)); };
  await show('before');
  const A = await L.arena(t);
  for (let k = 0; k < 40; k++) { await t.p.mouse.move(A.cx + 300 * Math.sin(k / 8) * A.u, A.cy + 100 * Math.cos(k / 11) * A.u); await t.p.waitForTimeout(16); if (k % 10 === 9) await show('k' + k); }
  await t.b.close();
})();
