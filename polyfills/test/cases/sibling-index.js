// sibling-index / sibling-count / of-type variants / child-count against the DOM, every element of every list.
module.exports = {
  page: 'pages/sibling-index.html',
  async check(t) {
    const r = await t.eval(() => {
      const bad = [];
      let n = 0;
      const num = (el, p) => getComputedStyle(el).getPropertyValue(p).trim();
      for (const list of document.querySelectorAll('body > div')) {
        const kids = [...list.children];
        if (num(list, '--child-count') !== String(kids.length)) bad.push(`${list.id} child-count ${num(list, '--child-count')} != ${kids.length}`);
        kids.forEach((el, k) => {
          n++;
          const same = kids.filter(e => e.tagName === el.tagName);
          const want = { '--sibling-index': k + 1, '--sibling-count': kids.length,
            '--sibling-index-of-type': same.indexOf(el) + 1, '--sibling-count-of-type': same.length, '--child-count': 0 };
          for (const [p, v] of Object.entries(want)) if (num(el, p) !== String(v)) bad.push(`${list.id}[${k}] ${p} ${num(el, p)} != ${v}`);
        });
      }
      return { n, bad };
    });
    t.ok('all values', r.bad.length === 0, `${r.n} elements` + (r.bad.length ? `; ${r.bad.length} wrong, e.g. ${r.bad.slice(0, 3).join('; ')}` : ''));
  },
};
