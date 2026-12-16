const B = require('/workspaces/css-energy/shared/js/browser.js').profile('physics');
(async () => { const b = await B.launch(); console.log(b.version()); const p = await b.newPage();
  await p.setContent(`<style>@function --f(--x) { result: calc(var(--x) * 2); } #a { --y: --f(3); --z: if(style(--q: 1): yes; else: no); --q: 1; --s: sibling-index(); }</style><div id=a></div>`);
  console.log(await p.evaluate(() => { const s = getComputedStyle(a); return ['--y','--z','--s'].map(n=>n+'='+s.getPropertyValue(n)).join(' ') + ' inherit()=' + CSS.supports('width','inherit(--q)') + ' attrtype=' + CSS.supports('width','attr(x type(<length>))'); }));
  await b.close(); })();
