// Closed is 0 tall and hidden; open is the content's height; halfway through a 1s linear transition the height is
// about half; a nested .expand stays closed inside an open one; closed content is out of the tab order.
module.exports = {
  page: 'pages/expand.html',
  async check(t) {
    const h = id => t.eval(id => document.getElementById(id).getBoundingClientRect().height, id);
    const vis = id => t.eval(id => getComputedStyle(document.getElementById(id)).visibility, id);
    t.ok('closed: 0 tall, hidden', (await h('a')) === 0 && (await vis('a')) === 'hidden', `${await h('a')} ${await vis('a')}`);
    t.ok('open from details[open]', Math.abs((await h('b')) - 61) < 0.5 && (await vis('b')) === 'visible', `${await h('b')}`);
    t.ok('open from ancestor class; nested stays closed', Math.abs((await h('c')) - 50) < 0.5 && (await h('n')) === 0, `${await h('c')} ${await h('n')}`);
    await t.page.focus('#btn').catch(() => {});
    t.ok('closed content not focusable', await t.eval(() => document.activeElement.id !== 'btn'), '');
    await t.eval(() => document.getElementById('pa').classList.add('open'));
    await t.page.waitForTimeout(500);
    const mid = await h('a');
    t.ok('opening: about halfway at 0.5s', mid > 137 * 0.25 && mid < 137 * 0.75, mid.toFixed(1));
    await t.page.waitForTimeout(700);
    t.ok('opened', Math.abs((await h('a')) - 137) < 0.5 && (await vis('a')) === 'visible', `${await h('a')}`);
    await t.eval(() => document.getElementById('pa').classList.remove('open'));
    await t.page.waitForTimeout(500);
    const mid2 = await h('a');
    t.ok('closing: still visible halfway', mid2 > 137 * 0.25 && mid2 < 137 * 0.75 && (await vis('a')) === 'visible', mid2.toFixed(1));
    await t.page.waitForTimeout(700);
    t.ok('closed again', (await h('a')) === 0 && (await vis('a')) === 'hidden', `${await h('a')}`);
  },
};
