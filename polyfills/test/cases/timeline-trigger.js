// Progress: below the fold 0 (black); in view it eases to 1 over the duration (red); away, back to 0, except with
// --trigger-once. Keyframes: native triggers in Chrome (the same sequence); elsewhere they play on load.
module.exports = {
  page: 'pages/timeline-trigger.html',
  viewport: { width: 400, height: 600 },
  async check(t) {
    const bg = id => t.eval(id => getComputedStyle(document.getElementById(id)).backgroundColor, id);
    const sda = await t.has('animation-timeline', 'view()');
    // native keyframe triggers only with NATIVE=1 (otherwise the harness strips them); Chrome's fire late on an idle
    // page (bugs/chrome-timeline-trigger-idle-page.html), so only their waiting state is checked
    const native = !!process.env.NATIVE && await t.has('timeline-trigger', '--t view()');
    await t.page.waitForTimeout(300);
    if (!sda) t.ok('no scroll timelines: progress 1', (await bg('af')) === 'rgb(250, 0, 0)', await bg('af'));
    else t.ok('waiting below the fold', (await bg('af')) === 'rgb(0, 0, 0)' && (await bg('bf')) === 'rgb(0, 0, 0)', `${await bg('af')} ${await bg('bf')}`);
    if (native) t.ok('keyframes wait (native)', (await bg('k')) === 'rgb(0, 0, 0)', await bg('k'));
    else t.ok('keyframes play on load', (await bg('k')) === 'rgb(250, 0, 0)', await bg('k'));
    if (!sda) return;
    await t.eval(() => window.scrollTo(0, 700));
    await t.page.waitForTimeout(100);
    const mid = await bg('af');
    await t.page.waitForTimeout(450);
    t.ok('plays when in range', (await bg('af')) === 'rgb(250, 0, 0)' && (await bg('bf')) === 'rgb(250, 0, 0)', `${await bg('af')} ${await bg('bf')}`);
    t.ok('eases over the duration', mid !== 'rgb(250, 0, 0)' && mid !== 'rgb(0, 0, 0)', `after 100 of 200ms: ${mid}`);
    await t.eval(() => window.scrollTo(0, 0));
    await t.page.waitForTimeout(500);
    t.ok('plays backwards when it leaves', (await bg('af')) === 'rgb(0, 0, 0)', await bg('af'));
    t.ok('play-once stays', (await bg('bf')) === 'rgb(250, 0, 0)', await bg('bf'));
  },
};
