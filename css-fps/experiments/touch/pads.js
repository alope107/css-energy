// node pads.js [page]: two fingers on pads.html's two pads at once, along known paths; prints, per frame, each
// slider's value and phase and the registers' x, y (0-1 across the pad) against where the fingers are
const B=require('../../../shared/js/browser.js').profile('physics');
const VIEW={viewport:{width:915,height:412},deviceScaleFactor:2.625,isMobile:true,hasTouch:true};
(async()=>{const b=await B.launch();const ctx=await b.newContext(VIEW);const p=await ctx.newPage();
await p.goto('file://'+__dirname+'/'+(process.argv[2]||'pads.html'));await p.waitForTimeout(300);const c=await ctx.newCDPSession(p);
await p.evaluate(()=>{window.LOG=[];const s=getComputedStyle(document.body);const g=n=>(+s.getPropertyValue('--'+n)).toFixed(3);
 (function f(){LOG.push([Math.round(performance.now()),(+A.value).toFixed(0),g('va'),'|',g('xa'),g('ya'),'||',(+B.value).toFixed(0),g('vb'),'|',g('xb'),g('yb'),getComputedStyle(A).getPropertyValue('--ph')].join(' '));requestAnimationFrame(f)})()});
const r=async s=>p.evaluate(s=>{const q=document.querySelector(s).getBoundingClientRect();return [q.left,q.top]},s);
const a=await r('#pA'),bb=await r('#pB');const pts={};
const send=type=>c.send('Input.dispatchTouchEvent',{type,touchPoints:Object.entries(pts).map(([id,[x,y]])=>({x,y,id:+id}))});
const at=(o,u,v)=>[o[0]+u*200,o[1]+v*200];
pts[0]=at(a,0.3,0.7);pts[1]=at(bb,0.8,0.2);await send('touchStart');await p.waitForTimeout(150);
for(let k=1;k<=20;k++){pts[0]=at(a,0.3+0.02*k,0.7-0.025*k);pts[1]=at(bb,0.8-0.03*k,0.2+0.02*k);await send('touchMove');await p.waitForTimeout(16)}
await p.waitForTimeout(150);
const lg=await p.evaluate(()=>LOG);for(const l of lg.slice(-40))console.log(l);
console.log('fingers end at: A (0.70, 0.20), B (0.20, 0.60); started A (0.30, 0.70), B (0.80, 0.20)');
await send('touchEnd');await b.close()})();
