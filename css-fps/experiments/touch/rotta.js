// node rotta.js: a drag on a slider (unrotated, rotate(90deg), rotate(45deg)), horizontal-first or vertical-first: does
// the scroller around it scroll (which axes), and does the slider move?
const B=require('../../../shared/js/browser.js').profile('physics');
const VIEW={viewport:{width:915,height:412},deviceScaleFactor:2.625,isMobile:true,hasTouch:true};
(async()=>{const b=await B.launch();
for(const t of ['none','rotate(90deg)','rotate(45deg)','rotate(0deg)'])for(const [dir,dx,dy] of [['horizontal',8,1],['vertical',1,-8],['diagonal',6,-6]]){
 const ctx=await b.newContext(VIEW);const p=await ctx.newPage();await p.goto('file://'+__dirname+'/rotta.html?t='+encodeURIComponent(t));await p.waitForTimeout(200);const c=await ctx.newCDPSession(p);
 const v0=await p.evaluate(()=>A.value);const T=(type,x,y)=>c.send('Input.dispatchTouchEvent',{type,touchPoints:type==='touchEnd'?[]:[{x,y}]});
 await T('touchStart',400,200);for(let k=1;k<=10;k++){await T('touchMove',400+dx*k,200+dy*k);await p.waitForTimeout(16)}
 const r=await p.evaluate(()=>[S.scrollLeft-innerWidth,S.scrollTop-innerHeight,(+A.value).toFixed(0)]);await T('touchEnd');
 console.log(t.padEnd(14),dir.padEnd(10),'scroll',r[0],r[1],' slider',(+v0).toFixed(0),'->',r[2]);await ctx.close()}
await b.close()})();
