// char-count.css: type into the inputs; the outputs' numbers (read from format.css's digit counters) follow the
// value's length, and "left" turns red past the limit.
const shown = cr => { const g = {}; for (const [, k, v] of cr.matchAll(/pf-f(\d+) (\d+)/g)) g[+k] = +v;
  let s = ''; for (let k = 14; k >= 0; k--) if (g[k] >= 10) s += g[k] - 10; const sign = /pf-fsg 1/.test(cr) ? -1 : 1; return sign * +s; };
module.exports = {
  page: 'pages/char-count.html',
  async check(t) {
    // Read after a frame: Firefox's getComputedStyle sometimes returns the ::before style computed for the
    // container's old size (the container is sized by anchor-size(); bugs/firefox-anchor-size-not-updated.html,
    // bugzilla 1985300), right after a change. The
    // next frame has the new value, and that is what is drawn.
    const num = id => t.eval(id => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() =>
      r(getComputedStyle(document.querySelector(`#${id} > i`), '::before').counterReset)))), id).then(shown);
    t.ok('initial value counted', await num('n2') === 11, `${await num('n2')} for "hello world"`);
    t.ok('empty: 10 left', await num('left') === 10, `${await num('left')}`);
    const texts = ['a', 'abc', 'hello', 'hello wor', 'hello world', 'hello world, again'];
    const bad = [];
    for (const s of texts) {
      await t.page.fill('#i1', s); await t.page.fill('#i3', s);
      const [l, n] = [await num('left'), await num('n3')];
      if (l !== 10 - s.length || n !== s.length) bad.push(`"${s}": left ${l}, count ${n}`);
    }
    t.ok('typing: counts follow (two sizes)', !bad.length, bad.join('; ') || `${texts.length} values`);
    const col = await t.eval(() => getComputedStyle(document.querySelector('#left > i'), '::before').color);
    const rgb = col.startsWith('color(srgb') ? col.match(/[\d.]+/g).slice(0, 3).map(v => Math.round(v * 255)) : col.match(/\d+/g).slice(0, 3).map(Number);
    t.ok('over the limit: red', rgb.join() === '207,34,46', col);
    await t.page.fill('#i1', '');
    t.ok('cleared: 10 left again', await num('left') === 10, `${await num('left')}`);
  },
};
