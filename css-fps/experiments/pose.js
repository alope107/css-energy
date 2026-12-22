// pose.js page.html name:k=v[,k=v...] ...: screenshots one camera pose, to out/pose/<name>.png. Keys starting with i are
// #INI values (portals: iPAs=1,iPAz=-250,…); ex, ey, ez (the eye, y down), yaw, pitch, roll pin the camera with an
// !important rule on .cam's inputs (and .look), the eye as the registers would give it (so .cam's guards apply), which beats the registers' animations: a frame that lasts one pass in play
// (the eye just through a portal) held still. GPU=1 for GPU compositing. Harness only.
const L = require('../tools/lib.js');
const fs = require('fs');
(async () => {
  fs.mkdirSync('out/pose', {recursive: true});
  const sh = L.shared();
  for (const arg of process.argv.slice(3)) {
    const [name, spec] = arg.split(':');
    const kv = Object.fromEntries(spec.split(',').map(s => s.split('=')).map(([k, v]) => [k, +v]));
    const ini = Object.fromEntries(Object.entries(kv).filter(([k]) => k[0] === 'i'));
    const t = await L.openAt(process.argv[2], ini, {browser: await sh.browser()});
    const A = await L.arena(t);
    await t.p.mouse.move(A.cx, A.cy);
    await t.p.waitForTimeout(1500);
    // (the camera's inputs, the eye before .cam's own guards: --eyc is the player's centre, EYE below the eye)
    const EYE = +(t.info.consts.EYE || 50), inp = {...kv, ...('ey' in kv ? {ey: kv.ey + EYE} : {})};
    const cam = '--cox:0 !important;--coy:0 !important;--coz:0 !important;--yp:0 !important;' +
      [['ex', 'exr'], ['ey', 'eyc'], ['ez', 'ezr'], ['yaw', 'yo']].filter(([k]) => k in kv).map(([k, p]) => `--${p}:${inp[k]} !important;`).join('');
    const look = [['pitch', 'cpt'], ['roll', 'crr']].filter(([k]) => k in kv).map(([k, p]) => `--${p}:${kv[k]} !important;`).join('');
    if (Object.keys(kv).some(k => k[0] !== 'i')) await t.p.addStyleTag({content: `.cam{${cam}${look}}.look{${look}}`});
    await t.p.waitForTimeout(1200);
    await t.p.screenshot({path: `out/pose/${name}.png`});
    console.log(name, await t.p.evaluate(() => { const c = getComputedStyle(document.querySelector('.cam')); return ['ex', 'ey', 'ez', 'vyt', 'cpt'].map(n => c.getPropertyValue('--' + n)).join(' '); }));
    await t.b.close();
  }
  await sh.close();
})();
