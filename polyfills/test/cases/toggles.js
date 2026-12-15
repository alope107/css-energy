// Set triggers: 0 → 2 → 1 → 1 → 0, holding through idle time, seen by style queries and .toggle-when-N; a nested
// root sets only itself; "next" from stacked set-triggers cycles 0 → 1 → 2 → 0; Space on a focused trigger.
module.exports = {
  page: 'pages/toggles.html',
  async check(t) {
    const st = id => t.eval(id => getComputedStyle(document.getElementById(id)).getPropertyValue('--toggle-state').trim(), id);
    // a real press lasts tens of milliseconds; page.click() sends down and up at once, which no style change event sees
    const press = async id => { const b = await t.page.locator('#' + id).boundingBox(); await t.page.mouse.move(b.x + 5, b.y + 5);
      await t.page.mouse.down(); await t.page.waitForTimeout(60); await t.page.mouse.up(); await t.page.waitForTimeout(60); };
    const seq = [await st('r')];
    for (const id of ['s2', 's1', 's1', 's0', 's2']) { await press(id); seq.push(await st('r')); }
    t.ok('set', seq.join() === '0,2,1,1,0,2', seq.join());
    await t.page.waitForTimeout(400);
    t.ok('holds when idle', (await st('r')) === '2', await st('r'));
    const r = await t.eval(() => [getComputedStyle(document.getElementById('lamp')).backgroundColor, getComputedStyle(document.getElementById('panel2')).display]);
    t.ok('style query and toggle-when', r[0] === 'rgb(0, 100, 250)' && r[1] === 'block', r.join(', '));
    await press('i1');
    t.ok('nested root sets only itself', (await st('inner')) === '1' && (await st('r')) === '2', `inner ${await st('inner')}, outer ${await st('r')}`);
    const nxt = [await st('n')];
    for (let k = 0; k < 4; k++) { const id = 'n' + (await st('n')); await press(id); nxt.push(await st('n')); }
    t.ok('next from stacked triggers', nxt.join() === '0,1,2,0,1', nxt.join());
    await t.page.focus('#s0'); await t.page.keyboard.down('Space'); await t.page.waitForTimeout(60); await t.page.keyboard.up('Space'); await t.page.waitForTimeout(60);
    if (t.engine === 'firefox') t.skip('keyboard (Space)', `Firefox doesn't make a button :active on Space (documented); state ${await st('r')}`);
    else t.ok('keyboard (Space)', (await st('r')) === '0', await st('r'));
  },
};
