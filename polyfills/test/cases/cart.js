// form.css + reduce.css + format.css as a cart: the steppers' − and + change the quantity (--qty on the row), the
// line totals and the subtotal follow; the configurator's checked options add up (--option). Line totals are
// compared as drawn text (Unifont) with a reference span; the outputs by their size (the total in cents, the count).
module.exports = {
  page: 'pages/cart.html',
  async check(t) {
    // a line total, moved to whole-pixel coordinates (its row puts it at a fractional x), against a reference span
    const text = async (id, want) => {
      await t.eval(([id, want]) => { const e = document.getElementById(id), r = document.createElement('span');
        r.id = 'ref'; r.textContent = want; r.style.cssText = 'position: fixed; left: 500px; top: 300px; white-space: pre'; document.body.append(r);
        e.style.cssText = 'position: fixed; left: 300px; top: 300px; width: auto'; }, [id, want]);
      const [a, b] = [await t.shot('#' + id), await t.shot('#ref')];
      await t.eval(id => { document.getElementById('ref').remove(); document.getElementById(id).style.cssText = ''; }, id);
      return t.diff(a, b, 24) === 0;
    };
    const plus = s => t.page.click(`#${s} > label:has(> :checked) + label`);
    const minus = s => t.page.click(`#${s} > label:has(+ label > :checked)`);
    const out = id => t.eval(id => { const r = document.getElementById(id).getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; }, id);
    // --qty is a token list (calc(start + position × step)): read it through a registered probe
    await t.eval(() => { const s = document.createElement('style'); s.textContent = "@property --probe { syntax: '<number>'; inherits: false; initial-value: -1 } .row { --probe: var(--qty) }"; document.head.append(s); });
    const qty = id => t.eval(id => getComputedStyle(document.getElementById(id)).getPropertyValue('--probe').trim(), id);
    const steps = [
      ['start', null, 1, 0],
      ['apples +', () => plus('sa'), 2, 0],
      ['saffron + +', async () => { await plus('sb'); await plus('sb'); }, 2, 2],
      ['apples −', () => minus('sa'), 1, 2],
      ['apples − (to 0)', () => minus('sa'), 0, 2],
      ['saffron + (to 3, the end)', () => plus('sb'), 0, 3],
    ];
    for (const [name, act, qa, qb] of steps) {
      if (act) await act();
      const [ra, rb] = [await qty('a'), await qty('b')];
      const cents = Math.round(qa * 450 + qb * 1225);
      const fmt = v => '$' + v.toFixed(2);
      const sub = await out('sub'), tax = await out('tax');
      t.ok(`${name}: --qty on the rows`, +ra === qa && +rb === qb, `${ra} ${rb}`);
      t.ok(`${name}: line totals drawn`, await text('la', fmt(qa * 4.5)) && await text('lb', fmt(qb * 12.25)), `${fmt(qa * 4.5)} ${fmt(qb * 12.25)}`);
      t.ok(`${name}: subtotal`, sub[0] === cents && sub[1] === 2 && tax[0] === cents, `${sub} (want ${cents},2)`);
    }
    const plusEnd = await t.eval(() => getComputedStyle(document.querySelector('#sb > label:last-child')).gridColumnStart);
    t.ok('at the end, the last label is the value, not a +', plusEnd === '2', plusEnd);
    const taxW = await t.eval(() => { const i = document.querySelector('#tax > i'); return getComputedStyle(i, '::before').getPropertyValue('--_fg2') + ',' + getComputedStyle(i, '::before').counterReset.match(/pf-f[0-4] \d+/g).join(' '); });
    // 3 × 12.25 × 1.08 = 39.69: digits 9, 6, 9, 3 (counter = 10 + digit)
    t.ok('the tax output: subtotal × 1.08', /pf-f0 19 pf-f1 16 pf-f2 19 pf-f3 13 pf-f4 0/.test(taxW), taxW);
    const conf = [[null, 30, 1], ['#pro', 75, 1], ['#extra', 80, 2], ['#basic', 35, 2], ['#extra', 30, 1]];
    for (const [click, w, h] of conf) {
      if (click) await t.page.click(click);
      const p = await out('price');
      t.ok(`configurator ${click || 'start'}: ${w}`, p[0] === w && p[1] === h, `${p}`);
    }
  },
};
