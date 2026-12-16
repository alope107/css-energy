const { launch } = require('/workspaces/css-energy/css-physics/tools/lib/physics.js');
const { fileUrl } = require('/workspaces/css-energy/shared/js/browser.js');
(async () => {
  const b = await launch(); const p = await b.newPage(); await p.goto(fileUrl(process.argv[2])); await p.waitForTimeout(1000);
  const st = () => p.evaluate(() => { const E = document.getElementById('E'); const s = E.querySelector('.subj'), i = E.querySelector('.ind');
    return `inset=${getComputedStyle(s).viewTimelineInset} --v=${getComputedStyle(s).getPropertyValue('--v')} ind=${getComputedStyle(i).backgroundColor} anims=${i.getAnimations().map(a => a.timeline && a.timeline.constructor.name + ' ' + (a.timeline.currentTime && a.timeline.currentTime.toString()) + ' prog=' + a.effect.getComputedTiming().progress).join(';')}`; });
  console.log('1 s:', await st());
  await p.evaluate(() => { document.querySelector('#E .ind').style.outline = '1px solid'; }); await p.waitForTimeout(100);
  console.log('after restyling .ind:', await st());
  await p.evaluate(() => { const i = document.querySelector('#E .ind'); i.style.animationName = 'none'; i.offsetWidth; i.style.animationName = ''; }); await p.waitForTimeout(100);
  console.log('after restarting the animation:', await st());
  await b.close();
})();
