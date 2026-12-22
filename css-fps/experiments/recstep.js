// recstep.js captures/<name> [from] [to] [out.jpg]: a capture's camera stepped frame by frame (each captured frame's state
// row pinned on .cam as pose.js does, two animation frames, a screenshot), at the capture's view size, device scale
// (DPR= overrides) and quality (Q=min|lo|med|hi: the picker's radio); the shots tiled into one contact sheet,
// labelled with the capture's frame numbers (default out/recstep.jpg). GPU=1 for GPU compositing; GPU_ARGS adds flags,
// e.g. --enable-features=AllowUndamagedNonrootRenderPassToSkip (Chrome's default on Mac and Windows, not Linux).
// Harness only.
const L = require('../tools/lib.js');
const fs = require('fs'), path = require('path');
(async () => {
  const [dir, from = 1, to = 1e9, out = 'out/recstep.jpg'] = process.argv.slice(2);
  const meta = JSON.parse(fs.readFileSync(path.join(dir, 'frames.json'), 'utf8'));
  const st = JSON.parse(fs.readFileSync(path.join(dir, 'state.json'), 'utf8'));
  const col = n => st.cols.indexOf(n);
  const ini = {};
  st.cols.forEach((c, j) => { const n = st.ini && st.ini[j], v = st.rows[meta.frames[0].st][j]; if (n && v != null) ini[n] = v; });
  const [vw, vh] = meta.view || [1280, 720], dpr = +(process.env.DPR || meta.dpr || 1);
  const t = await L.openAt(meta.page.replace(/^css-fps\//, ''), ini, {page: {viewport: {width: vw, height: vh}, deviceScaleFactor: dpr}});
  const A = await L.arena(t);
  await t.p.mouse.move(A.cx, A.cy);
  if (process.env.Q) await t.p.evaluate(q => { const r = document.getElementById('q' + q); r.checked = true; r.dispatchEvent(new Event('change', {bubbles: true})); }, process.env.Q);
  await t.p.waitForTimeout(1500);
  const EYE = +(t.info.consts.EYE || 50);
  await t.p.evaluate(() => { const s = document.createElement('style'); s.id = 'pose'; document.head.append(s); });
  const shots = [];
  for (const f of meta.frames.filter(f => { const n = +f.f.slice(1, 5); return n >= +from && n <= +to; })) {
    const r = st.rows[f.st], g = n => r[col(n)];
    await t.p.evaluate(c => { document.getElementById('pose').textContent = c; },
      `.cam{--cox:0 !important;--coy:0 !important;--coz:0 !important;--yp:0 !important;--exr:${g('cam.ex')} !important;--eyc:${g('cam.ey') + EYE} !important;--ezr:${g('cam.ez')} !important;--yo:${g('cam.vyt')} !important;--cpt:${g('cam.cpt')} !important;--crr:${g('cam.crr')} !important}.look{--cpt:${g('cam.cpt')} !important;--crr:${g('cam.crr')} !important}`);
    await L.frames(t.p, 2);
    const {data} = await t.cdp.send('Page.captureScreenshot', {format: 'jpeg', quality: 70});
    shots.push([f.f.slice(1, 5), data]);
  }
  // the sheet, drawn in the same page: 6 across, 320 wide each
  const p = t.p;
  await p.setViewportSize({width: 6 * 324, height: 200});
  const html = `<body style="margin:0;background:#000;display:grid;grid-template-columns:repeat(6,320px);gap:4px;font:12px monospace;color:#ff0">` +
    shots.map(([n, d]) => `<div style="position:relative"><img style="width:320px;display:block" src="data:image/jpeg;base64,${d}"><span style="position:absolute;left:3px;top:2px">f${n}</span></div>`).join('') + '</body>';
  await p.setContent(html); await p.waitForTimeout(300);
  await p.screenshot({path: out, fullPage: true, type: 'jpeg', quality: 85});
  await t.b.close();
  console.log(`${shots.length} frames, ${vw}x${vh} at ${dpr}x${process.env.Q ? ', quality ' + process.env.Q : ''}: ${out}`);
})();
