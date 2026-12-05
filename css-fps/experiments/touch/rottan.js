// node rottan.js: does touch-action on the range input itself override its container's forced pan-y?
// A vertical drag on the slider, with the input's touch-action auto or none: does the scroller around it scroll?
const B=require('../../../shared/js/browser.js').profile('physics');
const VIEW={viewport:{width:915,height:412},deviceScaleFactor:2.625,isMobile:true,hasTouch:true};
(async()=>{const b=await B.launch();
for(const ta of ['auto','none'])for(const [dir,dx,dy] of [['vertical',1,-8],['horizontal',8,1]]){
 const ctx=await b.newContext(VIEW);const p=await ctx.newPage();await p.goto('file://'+__dirname+'/rottan.html?ta='+ta);await p.waitForTimeout(200);const c=await ctx.newCDPSession(p);
 const v0=await p.evaluate(()=>A.value);const T=(type,x,y)=>c.send('Input.dispatchTouchEvent',{type,touchPoints:type==='touchEnd'?[]:[{x,y}]});
 await T('touchStart',400,200);for(let k=1;k<=10;k++){await T('touchMove',400+dx*k,200+dy*k);await p.waitForTimeout(16)}
 const r=await p.evaluate(()=>[S.scrollLeft-innerWidth,S.scrollTop-innerHeight,(+A.value).toFixed(0)]);await T('touchEnd');
 console.log('input touch-action',ta.padEnd(5),dir.padEnd(10),'scroll',r[0],r[1],' slider',(+v0).toFixed(0),'->',r[2]);await ctx.close()}
await b.close()})();
