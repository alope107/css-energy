// Block trims (both ends, start only, end only, none) by geometry, inline trim on a flex row, and the native
// value where the engine lays it out.
module.exports = {
  page: 'pages/margin-trim.html',
  async check(t) {
    const g = await t.eval(() => Object.fromEntries(['p1', 'n1', 'p2', 'p3', 'p0', 'p4'].map(id => {
      const c = document.getElementById(id), r = c.getBoundingClientRect(), k = [...c.children].map(e => e.getBoundingClientRect());
      return [id, { h: r.height, w: r.width, firstTop: k[0].top - r.top, lastBottom: r.bottom - k[k.length - 1].bottom, firstLeft: k[0].left - r.left, lastRight: r.right - k[k.length - 1].right }];
    })));
    const lh = g.p0.h - 60; // one line of text: p0 is 20 + line + 20 + line + 20 with collapsed margins
    t.ok('block', g.p1.firstTop === 0 && g.p1.lastBottom === 0, `first child at +${g.p1.firstTop}, last ends ${g.p1.lastBottom} from the bottom`);
    t.ok('block-start', g.p2.firstTop === 0 && g.p2.lastBottom === 20, `+${g.p2.firstTop}, ${g.p2.lastBottom}`);
    t.ok('block-end', g.p3.firstTop === 20 && g.p3.lastBottom === 0, `+${g.p3.firstTop}, ${g.p3.lastBottom}`);
    t.ok('none', g.p0.firstTop === 20 && g.p0.lastBottom === 20, `+${g.p0.firstTop}, ${g.p0.lastBottom}`);
    t.ok('inline (flex row)', g.p4.firstLeft === 0 && g.p4.lastRight === g.p4.w - 3 * 40 - 4 * 15, `first at +${g.p4.firstLeft}, last ends ${g.p4.lastRight} from the right`);
    if (await t.has('margin-trim', 'block')) t.ok('same as native', g.p1.h === g.n1.h && g.p1.firstTop === g.n1.firstTop, `polyfill ${g.p1.h}px, native ${g.n1.h}px`);
  },
};
