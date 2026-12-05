// node sliders.js: two range inputs (A rotated 90deg, B plain) under two fingers at once: what each gives
const B=require('../../../shared/js/browser.js').profile('physics');
const VIEW={viewport:{width:915,height:412},deviceScaleFactor:2.625,isMobile:true,hasTouch:true};
(async()=>{const b=await B.launch();const ctx=await b.newContext(VIEW);const p=await ctx.newPage();
await p.goto('file://'+__dirname+'/sliders.html');await p.waitForTimeout(300);const c=await ctx.newCDPSession(p);
await p.evaluate(()=>{window.LOG=[];const P=document.getElementById('P'),x0=P.scrollLeft,y0=P.scrollTop;
 const pc=s=>['active','hover','focus','user-valid'].filter(k=>document.querySelector(s+':'+k)).join('+');
 (function f(){LOG.push([Math.round(performance.now()),A.value,B.value,P.scrollLeft-x0,P.scrollTop-y0,pc('#A'),pc('#B'),document.querySelector('#P:active')?'Pact':''].join(' '));requestAnimationFrame(f)})()});
const rect=async s=>p.evaluate(s=>{const r=document.querySelector(s).getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]},s);
const a=await rect('#A'),bb=await rect('#B');console.log('A centre',a,'B centre',bb);
const pts={};const send=(type)=>c.send('Input.dispatchTouchEvent',{type,touchPoints:Object.entries(pts).map(([id,[x,y]])=>({x,y,id:+id}))});
const mark=s=>p.evaluate(s=>LOG.push('-- '+s),s);
const step=async(n,f)=>{for(let k=1;k<=n;k++){f(k);await send('touchMove');await p.waitForTimeout(16)}};
await mark('finger 0 down on A');pts[0]=[...a];await send('touchStart');await p.waitForTimeout(100);
await mark('finger 0 moves up 60 (along A)');await step(10,k=>pts[0]=[a[0],a[1]-6*k]);
await mark('finger 1 down on B');pts[1]=[...bb];await send('touchStart');await p.waitForTimeout(100);
await mark('finger 1 moves right 80 (along B), finger 0 still');await step(10,k=>pts[1]=[bb[0]+8*k,bb[1]]);
await mark('both move: 0 down 40, 1 up 50');await step(10,k=>{pts[0]=[a[0],a[1]-60+4*k];pts[1]=[bb[0]+80,bb[1]-5*k]});
await mark('finger 0 moves right 50 (across A)');await step(10,k=>pts[0]=[a[0]+5*k,a[1]-20]);
await mark('finger 0 lifts');delete pts[0];await send('touchEnd');await p.waitForTimeout(150);
await mark('finger 1 moves left 40');await step(10,k=>pts[1]=[bb[0]+80-4*k,bb[1]-50]);
await mark('finger 0 down again on A (lower)');pts[0]=[a[0],a[1]+50];await send('touchStart');await p.waitForTimeout(100);
await mark('all lift');for(const k in pts)delete pts[k];await send('touchEnd');await p.waitForTimeout(400);
const lg=await p.evaluate(()=>LOG);let prev='';for(const l of lg){const k=l.startsWith('--')?l:l.split(' ').slice(1).join(' ');if(k!==prev)console.log(l);prev=k}
await b.close()})();
