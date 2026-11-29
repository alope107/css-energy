// the sleep state after load (harness only)
const L = require('../tools/lib.js');
(async () => {
  const t = await L.open(process.argv[2]);
  await t.p.waitForTimeout(3000);
  console.log(await L.state(t.p, ['SC0', 'SC1', 'SC3', 'SC7', 'aw0', 'any', 'SWl', 'GI']));
  console.log(await t.p.evaluate(() => { const s = getComputedStyle(document.getElementById('LT')); return ['live', 'mix', 'anyrd', 'ac0', 'as0', 'fW', 'fX', 'NYT', 'YT', 'NAP', 'NKW', 'KW'].map(n => n + '=' + s.getPropertyValue('--' + n)).join(' '); }));
  await t.b.close();
})();
