// The registers' orientation (src/solver/orient.py: OA OB OC = v / (1 + w) of the unit quaternion, w >= 0) for the
// tools, css-fps's too. Quaternions are [w, x, y, z].
const FIELDS = ['OA', 'OB', 'OC'];
const fromRegisters = (a, b, c) => { const d = 1 / (1 + a * a + b * b + c * c); return [2 * d - 1, 2 * a * d, 2 * b * d, 2 * c * d]; };
const toRegisters = q => { const l = Math.hypot(...q) * (q[0] < 0 ? -1 : 1), [w, x, y, z] = q.map(c => c / l); return [x, y, z].map(c => c / (1 + w)); };
// start values with body i's orientation given as a quaternion (iqw<i>, and iqx<i> iqy<i> iqz<i>, 0 if left out: a
// harness's cases, captures from before 2026-12-22) as #INI's own names, ioa<i> iob<i> ioc<i>
function startValues(ini) {
  const out = {...ini};
  for (const k of Object.keys(ini)) {
    const m = k.match(/^iq[wxyz](\d+)$/); if (!m) continue;
    const i = m[1]; if (ini[`iqw${i}`] === undefined) throw new Error(`start values: ${k} without iqw${i}`);
    toRegisters(['w', 'x', 'y', 'z'].map(c => +(ini[`iq${c}${i}`] ?? 0))).forEach((v, j) => { out[`io${'abc'[j]}${i}`] = +v.toFixed(6); });
    delete out[k];
  }
  return out;
}
module.exports = {FIELDS, fromRegisters, toRegisters, startValues};
