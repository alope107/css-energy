// node multitouch.js [url]: what CSS-visible state (scroll offsets, :active, :hover, clicks) two simultaneous fingers give
const B=require('../../../shared/js/browser.js').profile('physics');
const url=process.argv[2]||'file://'+__dirname+'/multitouch.html';
const VIEW={viewport:{width:915,height:412},deviceScaleFactor:2.625,isMobile:true,hasTouch:true};
(async()=>{const b=await B.launch();
const fresh=async()=>{const ctx=await b.newContext(VIEW);const p=await ctx.newPage();await p.goto(url);await p.waitForTimeout(300);
 const c=await ctx.newCDPSession(p);
 await p.evaluate(()=>{window.LOG=[];window.EV=[];
  for(const e of ['click','touchstart','touchend','touchcancel','pointerdown','pointercancel','pointerup'])addEventListener(e,ev=>EV.push([e,ev.target.id||ev.target.tagName,Math.round(performance.now())]),true);
  const ids=e=>[...document.querySelectorAll(e)].map(x=>x.id).filter(Boolean).join(',');
  (function fr(){const L=document.getElementById('L'),R=document.getElementById('R');
   LOG.push({t:Math.round(performance.now()),L:[L.scrollLeft-2000,L.scrollTop-2000].map(Math.round),R:[R.scrollLeft-2000,R.scrollTop-2000].map(Math.round),act:ids(':active'),hov:ids(':hover')});requestAnimationFrame(fr)})()});
 const T=(type,pts)=>c.send('Input.dispatchTouchEvent',{type,touchPoints:pts.map(([x,y],i)=>({x,y,id:i}))});
 return {ctx,p,T}};
const dump=async(p,label)=>{const {LOG,EV}=await p.evaluate(()=>({LOG,EV}));console.log('==',label);
 let prev='';for(const e of LOG){const s=JSON.stringify([e.L,e.R,e.act,e.hov]);if(s!==prev)console.log(' ',e.t,s);prev=s}
 console.log('  events:',EV.map(e=>e.join(':')).join(' '))};
const Lc=[110,302],Rc=[805,302],cell=[457,200],tile=[457,25];
const steps=async(p,T,n,f)=>{for(let k=1;k<=n;k++){await T('touchMove',f(k));await p.waitForTimeout(16)}};
// A: finger 0 drags the left stick up; then finger 1 comes down on the right stick and drags left while finger 0 holds still
{const {ctx,p,T}=await fresh();await T('touchStart',[Lc]);await p.waitForTimeout(150);
 await steps(p,T,10,k=>[[Lc[0],Lc[1]-6*k]]);const L1=[Lc[0],Lc[1]-60];
 await T('touchStart',[L1,Rc]);await p.waitForTimeout(150);
 await steps(p,T,10,k=>[L1,[Rc[0]-6*k,Rc[1]]]);
 await steps(p,T,10,k=>[[L1[0]+6*k,L1[1]],[Rc[0]-60,Rc[1]]]);
 await p.waitForTimeout(100);await T('touchEnd',[L1]);await p.waitForTimeout(100);await T('touchEnd',[]);await p.waitForTimeout(400);
 await dump(p,'A: left drag up 60, then right finger down and left 60 (left still), then left finger right 60');await ctx.close()}
// B: both fingers down at once and moving opposite ways
{const {ctx,p,T}=await fresh();await T('touchStart',[Lc,Rc]);await p.waitForTimeout(150);
 await steps(p,T,10,k=>[[Lc[0],Lc[1]-6*k],[Rc[0]-6*k,Rc[1]]]);await p.waitForTimeout(100);await T('touchEnd',[]);await p.waitForTimeout(400);
 await dump(p,'B: both down at once; left up 60, right left 60');await ctx.close()}
// C: left stick held and dragging, second finger taps a grid cell, then the tool bar
{const {ctx,p,T}=await fresh();await T('touchStart',[Lc]);await p.waitForTimeout(150);
 await steps(p,T,8,k=>[[Lc[0],Lc[1]-6*k]]);const L1=[Lc[0],Lc[1]-48];
 for(const q of [cell,tile]){await T('touchStart',[L1,q]);await p.waitForTimeout(60);await T('touchEnd',[L1]);await p.waitForTimeout(300)}
 await T('touchEnd',[]);await p.waitForTimeout(400);
 await dump(p,'C: left held after a drag; second finger taps a cell, then a tool tile');await ctx.close()}
// D: one finger taps: the right stick, a cell, a tile (how long :active lasts, does :hover stick)
{const {ctx,p,T}=await fresh();for(const q of [Rc,cell,tile]){await T('touchStart',[q]);await p.waitForTimeout(60);await T('touchEnd',[]);await p.waitForTimeout(400)}
 await dump(p,'D: single taps on the right stick, a cell, a tile');await ctx.close()}
// E: a cell held still (show-press), then the left stick dragged by a second finger
{const {ctx,p,T}=await fresh();await T('touchStart',[cell]);await p.waitForTimeout(300);await T('touchStart',[cell,Lc]);
 await steps(p,T,10,k=>[cell,[Lc[0],Lc[1]-6*k]]);await p.waitForTimeout(100);await T('touchEnd',[]);await p.waitForTimeout(400);
 await dump(p,'E: finger on a cell held, then second finger drags the left stick up 60');await ctx.close()}
await b.close()})();
