// The widgets art style (art3d.py): do the controls on the moving faces take real clicks and typing, do the wired ones
// reach the engine, and do their effects stop when another style is picked? Prints pass/fail per check
// (shared/js/verdict.js), exit 1 on a failure, 2 if the harness breaks; SHOT=dir saves screenshots.
//   node tools/widgetcheck.js out/p16.html          (any build; the check picks the style itself)
const {launch, fileUrl, arena} = require('./lib/physics');
const path = require('path');
const f = process.argv[2];
const shot = process.env.SHOT;
const V = require('../../shared/js/verdict.js')();
// (the check's name: its message up to the first colon)
const ok = (c, msg) => { const i = msg.indexOf(': '); return i > 0 ? V.ok(msg.slice(0, i), c, msg.slice(i + 2)) : V.ok(msg, c); };
(async () => {
  const b = await launch();
  const p = await b.newPage({viewport: {width: 1000, height: 900}});
  await p.goto(fileUrl(f));
  await p.waitForTimeout(1500);
  const {ar} = await arena(p);
  const snap = async name => shot && p.screenshot({path: path.join(shot, name + '.png'), clip: {x: ar.x, y: ar.y, width: ar.width, height: ar.height}});
  const app = k => p.evaluate(k => getComputedStyle(document.getElementById('app')).getPropertyValue(k).trim(), k);
  // the topmost element at an element's centre must be that element (or inside it): hit testing through the 3D faces
  const hit = sel => p.evaluate(sel => {
    const e = document.querySelector(sel), r = e.getBoundingClientRect();
    if (!r.width) return {self: false, top: '(not shown)'};
    const t = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
    return {self: e.contains(t), top: t && (t.id || t.className || t.tagName)};
  }, sel);
  ok(!(await p.locator('#wg-shake').isVisible()), 'the widgets are hidden in the original style');
  await p.click('label[for=a-widgets]');
  await p.waitForTimeout(2500);
  ok(await p.locator('#wg-shake').isVisible(), 'picking "widgets" shows them');
  await snap('load');
  const g0 = await app('--gy');
  // the magic word, typed into the brick's front face (focus: a moving box is never "stable" for a click)
  await p.locator('#wg-word').focus();
  await p.keyboard.type('float', {delay: 40});
  ok(await app('--gy') === '0', `typed "float": --gy ${g0} -> ${await app('--gy')}`);
  await p.keyboard.press('Backspace');
  ok(await app('--gy') === g0, `deleted a letter: --gy back to ${await app('--gy')}`);
  // the note under the book takes typing wherever it is (focus, not position)
  await p.locator('.wf textarea').focus(); await p.keyboard.type('hi');
  ok(await p.locator('.wf textarea').inputValue() === 'hi', 'the textarea takes typing');
  // page-wide toggles: checkboxes among #app's children, labelled on the faces (clicked here through the label)
  await p.evaluate(() => document.querySelector('label[for=wg-zg]').click()); await p.waitForTimeout(100);
  ok(await app('--gy') === '0', `"zero g": --gy ${await app('--gy')}`);
  await p.evaluate(() => document.querySelector('label[for=wg-disco]').click()); await p.waitForTimeout(300);
  const disco = () => p.evaluate(() => getComputedStyle(document.querySelector('.bx')).animationName);
  ok(/wg-disco/.test(await disco()), `"disco": the boxes run ${await disco()}`);
  await snap('disco');
  // the cube's SHAKE button: hold it, --kick is 1
  if ((await hit('#wg-shake')).self) {
    const bb = await p.locator('#wg-shake').boundingBox();
    await p.mouse.move(bb.x + bb.width / 2, bb.y + bb.height / 2);
    await p.mouse.down(); await p.waitForTimeout(150);
    ok(await app('--kick') === '1', 'SHAKE held: --kick is 1');
    await p.mouse.up(); await p.waitForTimeout(80);
    ok(await app('--kick') === '0', 'SHAKE released: --kick is 0');
      } else ok(false, `SHAKE isn't under the pointer (topmost: ${(await hit('#wg-shake')).top})`);
  // another style: the toggles' effects stop (they're gated by the style's radio), the widgets hide
  await p.click('label[for=a-original]'); await p.waitForTimeout(300);
  ok(await app('--gy') === g0 && !/wg-disco/.test(await disco()), `original picked: --gy ${await app('--gy')}, boxes run ${await disco() || 'none'}`);
  ok(!(await p.locator('#wg-shake').isVisible()), 'original picked: the widgets are hidden again');
  await b.close();
  V.done();
})().catch(V.crash);
