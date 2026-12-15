// The polyfill against a hand-built reference (outer gradient box, inner fill box) in every engine, and against
// the native value where the engine has it (skipping antialiased outer edges). Square and rounded.
module.exports = {
  page: 'pages/border-area.html',
  async check(t) {
    for (const k of ['1', '2']) {
      const p = await t.shot('#p' + k), r = await t.shot('#r' + k);
      const d = t.diff(p, r, 12, !!process.env.NATIVE); // native antialiases rounded edges differently
      t.ok(`polyfill vs reference ${k === '1' ? 'square' : 'rounded'}`, d < 0.004, `${(d * 100).toFixed(2)}% pixels differ`);
      if (await t.has('background-clip', 'border-area')) {
        const n = await t.shot('#n' + k), dn = t.diff(p, n, 12, true);
        t.ok(`polyfill vs native ${k === '1' ? 'square' : 'rounded'}`, dn < 0.004, `${(dn * 100).toFixed(2)}% pixels differ`);
      }
    }
  },
};
