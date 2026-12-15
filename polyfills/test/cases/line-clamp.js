// --line-clamp: the box is 2 lines tall (inline and by class); --block-ellipsis: 2 lines, and the string shows
// at the bottom right only when the text overflows; an element with neither is untouched.
module.exports = {
  page: 'pages/line-clamp.html',
  async check(t) {
    await t.page.waitForTimeout(200); // scroll timelines can start a frame or two after load (WebKit)
    const r = await t.eval(() => Object.fromEntries(['a', 'b', 'c', 'd', 'e'].map(id => {
      const el = document.getElementById(id), after = getComputedStyle(el, '::after');
      return [id, { h: el.getBoundingClientRect().height, vis: after.visibility, content: after.content, right: after.right, bottom: after.bottom }];
    })));
    t.ok('line-clamp: 2 lines', r.a.h === 40, `${r.a.h}px`);
    t.ok('line-clamp by class', r.d.h === 40, `${r.d.h}px`);
    t.ok('untouched without it', r.e.h > 60, `${r.e.h}px`);
    t.ok('block-ellipsis: 2 lines', r.b.h === 40, `${r.b.h}px`);
    t.ok('custom string shows on overflow', r.b.vis === 'visible' && /more/.test(r.b.content) && r.b.right === '0px' && r.b.bottom === '0px', `${r.b.vis} ${r.b.content} right ${r.b.right} bottom ${r.b.bottom}`);
    if (await t.has('animation-timeline', 'scroll()')) t.ok('custom string hidden without overflow', r.c.vis === 'hidden' && r.c.h === 20, `${r.c.vis}, ${r.c.h}px`);
    else t.skip('custom string hidden without overflow', `no scroll timelines: always shown (documented); ${r.c.vis}`);
  },
};
