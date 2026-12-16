// reading-time.css: the shown minutes follow the documented estimate from the article's size (lines × characters per
// line / 6 / 230), and the estimate is within 35% of the real word count on plain prose.
const shown = cr => { // a format.css ::before's counter-reset → the number it draws
  const g = {}; for (const [, k, v] of cr.matchAll(/pf-f(\d+) (\d+)/g)) g[+k] = +v;
  let s = ''; for (let k = 14; k >= 0; k--) if (g[k] >= 10) s += g[k] - 10; return +s; };
module.exports = {
  page: 'pages/reading-time.html',
  async check(t) {
    const r = await t.eval(() => [...document.querySelectorAll('article.reading')].map(a => {
      const cs = getComputedStyle(a), lh = parseFloat(cs.lineHeight), em = parseFloat(cs.fontSize), b = a.getBoundingClientRect();
      const words = a.innerText.trim().split(/\s+/).length;
      const ti = a.querySelector('.reading-time > i'), wi = a.querySelector('.reading-words > i');
      return { w: b.width, h: b.height, lh, em, words, t: getComputedStyle(ti, '::before').counterReset, wd: getComputedStyle(wi, '::before').counterReset,
        pos: [a.querySelector('.reading-time').getBoundingClientRect().right, a.querySelector('.reading-time').getBoundingClientRect().bottom, a.querySelector('p').getBoundingClientRect().left, a.querySelector('p').getBoundingClientRect().top] };
    }));
    for (const [i, a] of r.entries()) {
      const est = (a.h / a.lh) * (a.w / (0.5 * a.em)) / 6, mins = Math.max(1, Math.round(est / 230)), got = shown(a.t);
      t.ok(`article ${i}: minutes follow the estimate`, got === mins, `${got} min, estimate ${est.toFixed(0)} words → ${mins}`);
      t.ok(`article ${i}: estimate within 35% of the real count`, Math.abs(est - a.words) / a.words < 0.35, `${est.toFixed(0)} vs ${a.words} words`);
      t.ok(`article ${i}: the text starts at the output's place`, Math.abs(a.pos[0] - a.pos[2]) < 1 && Math.abs(a.pos[1] - a.pos[3]) < 1, a.pos.map(Math.round).join(','));
    }
  },
};
