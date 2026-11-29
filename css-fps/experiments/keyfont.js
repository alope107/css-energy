// keyfont.js: the key font in a text field inside the page's button: the field's width (the last glyph's state) and the
// view timeline's reading of it, per typed key and after arrow keys move the caret; Space still holds the button :active.
// (As type=password the field showed discs: Chrome's UA sheet forces -webkit-text-security: disc !important.) (harness only)
const B = require('../../shared/js/browser.js').profile('physics');
const fs = require('fs'), os = require('os'), path = require('path'), {execFileSync} = require('child_process');
// the page: a text field in the font experiments/keyfont.py builds now (written to experiments/keyfont.html, not kept)
const fontFile = path.join(os.tmpdir(), `keyfont-${process.pid}.woff`);
execFileSync('python3', [path.join(__dirname, 'keyfont.py'), fontFile]);
const font = fs.readFileSync(fontFile).toString('base64'); fs.unlinkSync(fontFile);
fs.writeFileSync(path.join(__dirname, 'keyfont.html'), `<!doctype html><style>
@font-face{font-family:RiftKeys;src:url(data:font/woff;base64,${font})}
@property --kx{syntax:'<number>';inherits:true;initial-value:-1}
@keyframes kbk{from{--kx:1000}to{--kx:0}}
#app{all:unset;position:fixed;inset:0;display:block;timeline-scope:--kbt}
.kbx{position:absolute;left:0;top:0;width:1000px;height:40px;overflow:hidden;display:flex;opacity:0;pointer-events:none}
#kb{all:unset;field-sizing:content;font:32px/40px RiftKeys;-webkit-text-security:none;white-space:pre;min-width:0;flex:none}
.km{flex:none;width:0;height:10px;view-timeline:--kbt x}
#rd{position:absolute;left:0;top:100px;animation:kbk linear both;animation-timeline:--kbt}
.c{position:absolute;left:100px;top:200px;width:200px;height:200px;background:#ccc}
</style>
<button id=app type=button><span class=kbx><input id=kb type=text autofocus autocomplete=off spellcheck=false><i class=km></i></span>
<label for=kb><i class=c id=cell></i></label><div id=rd>x</div></button>
`);
const VK = {' ': 32, '1': 49, '2': 50, '3': 51, w: 87, a: 65, s: 83, d: 68, e: 69, x: 88, ArrowLeft: 37, Home: 36};
(async () => {
  const b = await B.launch(); const p = await B.open(b, 'experiments/keyfont.html');
  const cdp = await p.context().newCDPSession(p);
  const code = k => k === ' ' ? 'Space' : /^\d$/.test(k) ? 'Digit' + k : k.length === 1 ? 'Key' + k.toUpperCase() : k;
  const key = async (k, rep) => { const t = k.length === 1;
    await cdp.send('Input.dispatchKeyEvent', {type: t ? 'keyDown' : 'rawKeyDown', key: k, code: code(k), windowsVirtualKeyCode: VK[k], autoRepeat: !!rep, text: t ? k : undefined});
    await cdp.send('Input.dispatchKeyEvent', {type: 'keyUp', key: k, code: code(k), windowsVirtualKeyCode: VK[k]}); };
  await p.waitForTimeout(500);
  const st = () => p.evaluate(() => { const w = kb.getBoundingClientRect().width, kx = parseFloat(getComputedStyle(rd).getPropertyValue('--kx'));
    return {w: Math.round(w * 100) / 100, kx: Math.round(kx * 100) / 100, s: Math.round((kx - 6) / 3), value: kb.value, caret: kb.selectionStart, focus: document.activeElement.id,
      active: [...document.querySelectorAll(':active')].map(e => e.id || e.tagName).join(',') || '-'}; });
  console.log('start', JSON.stringify(await st()));
  for (const k of ['w', 'w', 'a', 's', 'd', 'e', '1', '2', '3', ' ', 'x', 'ArrowLeft', 'ArrowLeft', 'w', 'Home', 'd']) {
    await key(k); await p.waitForTimeout(80);
    console.log(JSON.stringify(k).padEnd(12), JSON.stringify(await st()));
  }
  await cdp.send('Input.dispatchKeyEvent', {type: 'keyDown', key: ' ', code: 'Space', windowsVirtualKeyCode: 32, text: ' '}); await p.waitForTimeout(100);
  console.log('Space held', JSON.stringify(await st()));
  await cdp.send('Input.dispatchKeyEvent', {type: 'keyUp', key: ' ', code: 'Space', windowsVirtualKeyCode: 32});
  await p.mouse.click(200, 300); await p.waitForTimeout(100);
  console.log('after click', JSON.stringify(await st()));
  await b.close();
})();
