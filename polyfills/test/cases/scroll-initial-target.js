// The scroller opens at the target: item 10 at the top (500px), item 13 centred (650 - 75 = 575px); a scroller
// without a target stays at 0; after the half second the user can scroll freely; and the native property agrees.
module.exports = {
  page: 'pages/scroll-initial-target.html',
  async check(t) {
    await t.page.waitForTimeout(700);
    const r = await t.eval(() => Object.fromEntries(['a', 'b', 'c', 'na', 'nb'].map(id => [id, document.getElementById(id).scrollTop])));
    t.ok('start', Math.abs(r.a - 500) <= 1, `${r.a}px`);
    t.ok('center', Math.abs(r.b - 575) <= 1, `${r.b}px`);
    t.ok('no target', r.c === 0, `${r.c}px`);
    await t.eval(() => { document.getElementById('a').scrollTop = 123; });
    await t.page.waitForTimeout(150);
    const after = await t.eval(() => document.getElementById('a').scrollTop);
    t.ok('free afterwards', Math.abs(after - 123) <= 1, `${after}px`);
    if (await t.has('scroll-initial-target', 'nearest')) t.ok('same as native', Math.abs(r.na - r.a) <= 1 && Math.abs(r.nb - r.b) <= 1, `native ${r.na}, ${r.nb}`);
  },
};
