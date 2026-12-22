// nestcheck.js a.html b.html: the two pages must draw the same pixels from every view (b a variant meant to be exact,
// e.g. one that culls windows a draws): portal pairs where windows within windows show (facing walls, floor and ceiling, wall and floor, the corner),
// several eye places, each facing three ways (yaw offsets, the cursor in the middle: off it the view turns). Rims, wheels and blinks are stood still and the build stamp hidden on both.
// Prints each view's count of differing pixels (channel > 24) and PASS/FAIL. SAVE=dir keeps the shots that differ.
const fs = require('fs');
const L = require('../tools/lib.js');
const V = require('../../shared/js/verdict.js')();
const FREEZE = '.rim,.rws,.rey,.rant,.rip,.pt>*{animation:none!important}.bid{display:none!important}';
// portal pairs (#INI names) and eye views [x, z, yaw]
const P = {
  facing: {iPAs: 5, iPAx: 100, iPAz: -560, iPBs: 6, iPBx: -100, iPBz: 560},
  floorceil: {iPAs: 1, iPAx: 150, iPAy: 0, iPAz: 150, iPBs: 2, iPBx: -150, iPBy: -440, iPBz: -150},
  wallfloor: {iPAs: 3, iPAx: -560, iPAz: 300, iPBs: 1, iPBx: 300, iPBy: 0, iPBz: 300},
  corner: {iPAs: 5, iPAx: 400, iPAz: -560, iPBs: 4, iPBx: 560, iPBz: -400},
};
const VIEWS = {
  facing: [[100, -250, 0], [0, 0, 0], [-100, 250, Math.PI], [200, -100, -0.4], [100, 300, 0]],
  floorceil: [[150, 0, Math.PI], [0, 300, Math.PI * 0.8], [-150, 100, 0]],
  wallfloor: [[-200, 300, -Math.PI / 2], [300, 100, Math.PI], [0, 300, -Math.PI / 2 + 0.5]],
  corner: [[400, -400, 0], [300, -300, -0.5], [400, -300, -Math.PI / 2]],
};
async function shot(page, ini, look) {
  const html = fs.readFileSync(page, 'utf8').replace('</head>', `<style>${FREEZE}</style></head>`);
  const tmp = page.replace(/\.html$/, `._nc${process.pid}.html`);
  fs.writeFileSync(tmp, html);
  const t = await L.openAt(tmp, ini, {viewport: {width: 960, height: 540}});
  fs.unlinkSync(tmp);
  await L.ready(t);
  const A = await L.arena(t);
  await t.p.mouse.move(A.cx + (look || 0) * A.u, A.cy);
  await t.p.waitForTimeout(1500);
  const buf = await t.p.screenshot();
  const px = await t.p.evaluate(async b64 => {
    const im = new Image(); im.src = 'data:image/png;base64,' + b64; await im.decode();
    const c = document.createElement('canvas'); c.width = im.width; c.height = im.height;
    const x = c.getContext('2d'); x.drawImage(im, 0, 0); return Array.from(x.getImageData(0, 0, c.width, c.height).data);
  }, buf.toString('base64'));
  await t.b.close();
  return {buf, px};
}
(async () => {
  const [a, b] = process.argv.slice(2);

  for (const [name, pp] of Object.entries(P)) {
    for (const [k, [x, z, yaw]] of VIEWS[name].entries()) {
      for (const dy of [0, -0.45, 0.45]) {
        const ini = {...pp, ix0: x, iz0: z, iYT: yaw + dy}, look = 0;
        const sa = await shot(a, ini, look), sb = await shot(b, ini, look);
        let n = 0;
        for (let i = 0; i < sa.px.length; i += 4) if (Math.abs(sa.px[i] - sb.px[i]) > 24 || Math.abs(sa.px[i + 1] - sb.px[i + 1]) > 24 || Math.abs(sa.px[i + 2] - sb.px[i + 2]) > 24) n++;
        const id = `${name}${k}${dy ? (dy > 0 ? 'L' : 'R') : ''}`;
        if (n > 40 && process.env.SAVE) { fs.writeFileSync(`${process.env.SAVE}/${id}.a.png`, sa.buf); fs.writeFileSync(`${process.env.SAVE}/${id}.b.png`, sb.buf); }
        V.ok(id, n <= 40, `${n} px differ`);
      }
    }
  }
  V.done();
})().catch(V.crash);
