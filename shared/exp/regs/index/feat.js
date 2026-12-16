// feature probes: grid-row calc(var), @function style() on args, anchor-size(var name), calc(100cqh/1px)
const B = require('/workspaces/css-energy/shared/js/browser.js').profile('physics');
(async () => { const b = await B.launch(); const p = await b.newPage();
  await p.setContent(`<style>
@property --k { syntax:"<integer>"; inherits:false; initial-value:0 }
@property --o { syntax:"<number>"; inherits:false; initial-value:-1 }
@property --o2 { syntax:"<number>"; inherits:false; initial-value:-1 }
@property --lo { syntax:"<integer>"; inherits:false; initial-value:0 }
@function --g(--lo <integer>) { result: if(style(--lo: 2): 22; else: 99); }
@function --h() { result: if(style(--lo: 3): 33; else: 98); }
#g { display:grid; grid-template-rows: 5px 7px 11px 13px; grid-template-columns: 1px; }
#r { --k: 2; grid-row: calc(var(--k) + 1); grid-column: 1; container-type: size; }
#o { --o: calc(100cqh / 1px); }
#f { --lo: 3; --o: --g(2); --o2: --h(); }
#rf { position: relative; }
.a { display:block; height:0; }
#ar { position:absolute; top:0; height:1px; --nm: --a2; width: anchor-size(var(--nm) width); container-type: inline-size; }
#ao { --o: calc(100cqw / 1px); }
</style><div id=g><div id=r><i id=o></i></div></div><div id=f></div>
<div id=rf><b class=a style="anchor-name:--a0;width:3px"></b><b class=a style="anchor-name:--a1;width:4px"></b><b class=a style="anchor-name:--a2;width:17.5px"></b><div id=ar><i id=ao></i></div></div>`);
  console.log(await p.evaluate(() => JSON.stringify({grid: getComputedStyle(o).getPropertyValue('--o'), gridrow: getComputedStyle(r).gridRowStart,
     fnArg: getComputedStyle(f).getPropertyValue('--o'), fnElem: getComputedStyle(f).getPropertyValue('--o2'), anchor: getComputedStyle(ao).getPropertyValue('--o')})));
  await b.close(); })();
