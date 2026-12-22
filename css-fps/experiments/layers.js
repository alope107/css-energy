// layers.js page.html[+extra.css]: the composited layers (CDP LayerTree) with portals in portalcost.js's corner: count,
// drawn count, and the compositing reasons tallied; LIST=1 prints each layer's node (class) and reasons.
const fs = require('fs');
const L = require('../tools/lib.js');
const INI = process.env.INI ? JSON.parse(process.env.INI) : {ix0: 400, iz0: -400, iYT: 0, iPAs: 5, iPAx: 400, iPAz: -560, iPBs: 4, iPBx: 560, iPBz: -400};
(async () => {
  const [p, css] = process.argv[2].split('+');
  let page = p;
  if (css) { page = p.replace(/\.html$/, '._ly.html'); fs.writeFileSync(page, fs.readFileSync(p, 'utf8').replace('</head>', `<style>${fs.readFileSync(css, 'utf8')}</style></head>`)); }
  const t = await L.openAt(page, INI, {viewport: {width: 1280, height: 720}});
  if (css) fs.unlinkSync(page);
  await L.ready(t);
  await t.cdp.send('DOM.enable');
  let layers = null;
  t.cdp.on('LayerTree.layerTreeDidChange', e => { if (e.layers) layers = e.layers; });
  await t.cdp.send('LayerTree.enable');
  await t.p.waitForTimeout(1500);
  const doc = await t.cdp.send('DOM.getDocument', {depth: -1, pierce: false});
  const byId = new Map();
  (function walk(n, path) { const cls = n.attributes ? (n.attributes[n.attributes.indexOf('class') + 1] || '') : ''; const me = n.nodeName.toLowerCase() + (cls && n.attributes.includes('class') ? '.' + cls.split(' ').join('.') : '');
    byId.set(n.backendNodeId, path.slice(-3).concat(me).join(' > ')); for (const c of n.children || []) walk(c, path.concat(me)); for (const c of n.pseudoElements || []) walk(c, path.concat(me)); })(doc.root, []);
  const tally = {};
  let drawn = 0;
  for (const l of layers) {
    if (l.drawsContent) drawn++;
    const r = await t.cdp.send('LayerTree.compositingReasons', {layerId: l.layerId}).catch(() => ({compositingReasonIds: []}));
    const k = (r.compositingReasonIds || []).join(',') || '(none)';
    tally[k] = (tally[k] || 0) + 1;
    if (process.env.LIST) console.log(`${l.drawsContent ? 'D' : ' '} ${l.width}x${l.height} ${byId.get(l.backendNodeId) || l.backendNodeId} : ${k}`);
  }
  console.log(`layers ${layers.length} drawing ${drawn}`);
  for (const [k, n] of Object.entries(tally).sort((a, b) => b[1] - a[1])) console.log(String(n).padStart(5), k);
  await t.b.close();
})();
