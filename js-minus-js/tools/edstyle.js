// edstyle.js page.xhtml [secs=6] — press Run and trace secs: how often Chrome restyles each element inside .frame (the editors and
// their radio buttons), StyleResolver::ResolveStyle instants by node (ENGINE_NOTES 34, 79), and why the first hidden editor
// was invalidated. Harness only.
const R = require('path').join(__dirname, '..');
const { launch, fileUrl } = require(R + '/tools/browser.js');
const { record, CATS, durations } = require(R + '/../shared/js/trace.js');
(async () => {
  const [pg, secs = '6'] = process.argv.slice(2);
  const b = await launch({}); const p = await b.newPage({ viewport: { width: 1200, height: 800 } });
  await p.goto(fileUrl(pg)); await p.waitForTimeout(1500);
  const { events } = await record(p, { categories: CATS.invalidation }, async () => { await p.click('.runbtn'); await p.waitForTimeout(+secs * 1000); });
  const cdp = await p.context().newCDPSession(p);
  const { root } = await cdp.send('DOM.getDocument', { depth: 0 });
  const { nodeIds } = await cdp.send('DOM.querySelectorAll', { nodeId: root.nodeId, selector: '.frame, .frame *' });
  const inFrame = new Set(); const names = {};
  for (const nodeId of nodeIds) {
    const { node } = await cdp.send('DOM.describeNode', { nodeId }); const a = node.attributes || [];
    const cl = a.includes('class') ? a[a.indexOf('class') + 1] : '';
    names[node.backendNodeId] = node.localName + (cl ? '.' + cl.split(' ').slice(0, 2).join('.') : ''); inFrame.add(node.backendNodeId);
  }
  const rs = events.filter(e => e.name === 'StyleResolver::ResolveStyle');
  const cnt = {}; let ed = 0;
  for (const e of rs) {
    const id = e.args.data.nodeId; const nm = (names[id] || '?') + (e.args.data.pseudoId ? '::' + e.args.data.pseudoId : '');
    if (inFrame.has(id)) { ed++; cnt[nm] = (cnt[nm] || 0) + 1; }
  }
  const ed1 = [...inFrame].find(id => names[id] === 'div.ed.ed1');
  const why = {};
  for (const e of events) { const d = e.args && e.args.data; if (!d || e.name === 'StyleResolver::ResolveStyle') continue;
    if (d.nodeId === ed1) { const k = e.name + ' | ' + (d.reason || '') + ' | ' + (d.invalidationList ? JSON.stringify(d.invalidationList).slice(0, 200) : '') + (d.changedClass||d.changedId||d.changedAttribute||d.changedPseudo||'');
      why[k] = (why[k] || 0) + 1; } }
  console.log(JSON.stringify(why, null, 1));
  const L = durations(events, 'Layout');
  console.log(JSON.stringify({ page: pg, layouts: L.length, resolves: rs.length, inFrame: ed, perLayout: +(ed / L.length).toFixed(2), frameNodes: inFrame.size, byNode: cnt }));
  await b.close();
})();
