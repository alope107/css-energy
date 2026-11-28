// keys.js page.html: the keyboard as a person uses it (500 ms OS repeat delay): how the player moves, frame by frame
//   hold W 1.2 s, tap W, hold S, hold Space 1 s, Space + hold A (a diagonal), tap A and hold D (strafing)
const L = require('./lib.js');
const r1 = v => Math.round(v * 10) / 10;
function summary(name, log, t1) {
  // speed per 100 ms window (units/s, rad/s), and where motion starts and stops
  const d = (a, b) => Math.hypot(b[1] - a[1], b[2] - a[2]);
  const at = ms => log.find(r => r[0] >= ms) || log[log.length - 1];
  const win = [];
  for (let ms = 0; ms + 100 <= log[log.length - 1][0]; ms += 100) { const a = at(ms), b = at(ms + 100); win.push(`${Math.round(d(a, b) * 10)}/${r1((b[3] - a[3] + 9.42478) % 6.28319 - 3.14159) * 10}`); }
  const moving = log.filter((r, k) => k && (d(log[k - 1], r) > 0.05 || Math.abs(r[3] - log[k - 1][3]) > 1e-4));
  const first = log[0], last = log[log.length - 1];
  console.log(`${name.padEnd(22)} moved ${r1(d(first, last))} units, turned ${r1(last[3] - first[3])} rad; motion ${moving.length ? moving[0][0] + '-' + moving[moving.length - 1][0] : 'none'} ms (key up at ${t1} ms)`);
  console.log(`${''.padEnd(22)} per 100 ms (dist x10 / turn x10): ${win.join(' ')}`);
}
(async () => {
  const t = await L.open(process.argv[2]);
  await t.p.waitForTimeout(1500);
  const run = async (name, fn, settle = 900) => {
    await L.startLog(t.p);
    const t0 = Date.now(); await fn(); const t1 = Date.now() - t0;
    await t.p.waitForTimeout(settle);
    summary(name, await L.stopLog(t.p), t1);
  };
  await run('hold W 1.2 s', () => L.hold(t, 'w', 1200));
  await run('tap W', () => L.hold(t, 'w', 60));
  await run('hold S 0.8 s', () => L.hold(t, 's', 800));
  await run('hold Space 1 s', () => L.hold(t, ' ', 1000));
  await run('Space + A (diagonal)', () => Promise.all([L.hold(t, ' ', 1300), t.p.waitForTimeout(200).then(() => L.hold(t, 'a', 900))]));
  await run('tap A (strafe)', () => L.hold(t, 'a', 60));
  await run('hold D 1 s (strafe)', () => L.hold(t, 'd', 1000));
  console.log('focus', await t.p.evaluate(() => document.activeElement.id), 'field', await t.p.evaluate(() => kb.value.length), 'chars');
  await t.b.close();
})();
