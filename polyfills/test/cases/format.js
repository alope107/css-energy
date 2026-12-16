// Formatted numbers against Intl.NumberFormat: each row draws the polyfill's ::before next to a span holding
// Intl's string, and the two must match pixel for pixel. Firefox computes in 32-bit floats: rows whose scaled
// integer is above 2^24 are skipped there. Unifont: whole-pixel advances, so separate text runs draw like one.
const intl = (loc, o) => v => new Intl.NumberFormat(loc, o).format(v);
const fixed = (d, loc = 'en-US') => intl(loc, { minimumFractionDigits: d, maximumFractionDigits: d });
const ROWS = [
  // value, css options, expected
  [1234567.891, '--format-decimals: 2', fixed(2)],
  [0, '', fixed(0)],
  [7, '--format-pad: 3', () => '007'],
  [5.5, '--format-pad: 2; --format-decimals: 2', () => '05.50'],
  [-1234.5, '--format-decimals: 1', fixed(1)],
  [-1234.5, '--format-decimals: 2; --format-prefix: "$"', intl('en-US', { style: 'currency', currency: 'USD' })],
  [-0.001, '--format-decimals: 2', () => '0.00'],
  [999.5, '', fixed(0)],
  [12.5, '--format-decimals: 3; --format-trim: 1', intl('en-US', { maximumFractionDigits: 3 })],
  [12, '--format-decimals: 3; --format-trim: 1', intl('en-US', { maximumFractionDigits: 3 })],
  [0.25, '--format-decimals: 4; --format-trim: 1', intl('en-US', { maximumFractionDigits: 4 })],
  [1234567, '--format-group: 0', () => '1234567'],
  [1234567.5, '--format-decimals: 1; --format-locale: de', fixed(1, 'de-DE')],
  [1234567.25, '--format-decimals: 2; --format-locale: fr', fixed(2, 'fr-FR')],
  [1234567.5, '--format-decimals: 1; --format-locale: ch', v => fixed(1, 'de-CH')(v).replace(/['’]/g, '’')],  // CLDR 42+ uses ’; older ICU (Node's) '
  [123456789, '--format-locale: in', fixed(0, 'en-IN')],
  [1234567.5, '--format-decimals: 1; --format-locale: plain', () => '1234567.5'],
  [0.4567, '--format-decimals: 1; --format-suffix: "%"; --format: calc(0.4567 * 100)', () => '45.7%'],
  ...[999, 999.4, 999.5, 1234, 9950, 12345, 99999, 999499, 999500, 1500000, 25e6, 7.1e9, 3.2e12].map(v =>
    [v, '--format-compact: 1', intl('en-US', { notation: 'compact' })]),
  [98765432109876, '', fixed(0)],
];
module.exports = {
  page: 'pages/format.html',
  async check(t) {
    const rows = ROWS.map(([v, css, f], i) => {
      const scaled = Math.round(Math.abs(v) * 10 ** (+(/decimals: (\d)/.exec(css) || [0, 0])[1]));
      return { i, v, css, want: f(v), big: scaled > 2 ** 24 };
    });
    await t.eval(rows => { document.getElementById('cases').innerHTML = rows.map(r =>
      `<div><span id=f${r.i} style='--format: ${r.v}; ${r.css}'></span><span id=r${r.i}></span></div>`).join('');
      rows.forEach(r => { document.getElementById('r' + r.i).textContent = r.want; }); }, rows);
    await t.eval(() => document.fonts.ready);
    const bad = [];
    let n = 0;
    for (const r of rows) {
      if (r.big && t.engine === 'firefox') { t.skip(`${r.v} ${r.css}`, 'Firefox: 32-bit floats hold 24 bits'); continue; }
      n++;
      const [a, b] = [await t.shot('#f' + r.i), await t.shot('#r' + r.i)];
      if (t.diff(a, b, 24) > 0) bad.push(`${r.v} {${r.css}} want ${JSON.stringify(r.want)} (${a.width} vs ${b.width} px)`);
    }
    t.ok('rows match Intl.NumberFormat', !bad.length, `${n - bad.length}/${n}` + (bad.length ? '; ' + bad.slice(0, 4).join('; ') : ''));
    const w = await t.eval(() => ['calc', 'kid'].map(id => document.getElementById(id).getBoundingClientRect().width));
    const kidBefore = await t.eval(() => getComputedStyle(document.getElementById('kid'), '::before').content);
    t.ok('the formatted element\'s children get nothing', kidBefore === 'none' || kidBefore === 'normal', kidBefore);
    await t.eval(() => { const p = document.createElement('span'); p.id = 'ref';  p.textContent = '$13.50';
      document.getElementById('calc').after(p); document.getElementById('calc').style.display = 'inline-block'; p.style.display = 'inline-block'; });
    const [c, ref] = [await t.shot('#calc'), await t.shot('#ref')];
    t.ok('a calc() of custom properties', t.diff(c, ref, 24) === 0, `${c.width} vs ${ref.width} px`);
  },
};
