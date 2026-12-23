// node tools/hintcheck.js page.html : the drag hint (ui3d.css "Drag hint"; exit 1 on failure, 2 if the harness breaks)
// PLAIN single-engine page. The hand that shows how to drag appears 3 s after the page loads and stays until the user
// drags a body, for good:
//   delay      its animation starts at 3 s and it can't be seen before (the animation is stopped and set to times on
//              either side, so nothing here waits for a wall-clock moment)
//   place      it is on the body it points at (HINT_BODY in gen3d.py), and still is once that body has been moved
//   empty      a drag where there is no body leaves it there
//   click      a press on a body without moving leaves it there
//   drag       a drag of a body takes it away; it stays away after the release and through a scene change
//   early      a drag within the 3 s: it never shows, whatever its animation's time
//   touch      a finger's drag takes it away too (Chromium only: touch gestures over CDP)
const {launch,fileUrl,bodyInfo,arena,waitPhys,projector,pollUntil,onFrames,JOBS}=require('./lib/physics');onFrames();const fs=require('fs');
const V=require('../../shared/js/verdict.js')();const BODY=3;
const f=process.argv[2];const src=fs.readFileSync(f,'utf8');if(!bodyInfo(src))throw new Error('no BODYINFO: build with COUNTS=<n> PLAIN=1');
const chromium=!['firefox','webkit','safari'].includes(process.env.BROWSER);
// the hand at time t of its animations (null: as it is now): its opacity (the wrapper's fade times the loop's), its
// centre at rest, how many of its animations still have time to run, and --seen
const hand=(p,t=null)=>p.evaluate(t=>{const q=s=>document.querySelector('.hint'+s),hw=q('>.hw'),hm=q(' .hm');
 const an=[hm,...hm.children].flatMap(e=>e.getAnimations());
 if(t!==null)an.forEach(a=>{a.pause();a.currentTime=t});
 const o=+getComputedStyle(hw).opacity*+getComputedStyle(hm).opacity,r=q('').getBoundingClientRect();
 return {o,x:r.x,y:r.y,delay:an.map(a=>a.effect.getTiming().delay),live:an.filter(a=>a.effect.getComputedTiming().activeDuration>0).length,seen:+getComputedStyle(q('')).getPropertyValue('--seen')}},t);
const body=(p,i)=>p.evaluate(i=>{const c=getComputedStyle(document.getElementById('LS'));return ['X','Y','Z'].map(a=>+c.getPropertyValue('--'+a+i))},i);
const held=p=>p.evaluate(()=>Math.round(+getComputedStyle(document.getElementById('LS')).getPropertyValue('--GI')));
const UP=4000;                                                       // ms: in the loop's part where the hand is opaque
(async()=>{const b=await launch();
const fresh=async()=>{const p=await b.newPage({viewport:{width:1000,height:800}});await p.goto(fileUrl(f));return p};
const drag=async(p,x,y)=>{await p.mouse.move(x,y);await p.mouse.down();await waitPhys(p,150);const g=await held(p);
 for(let k=1;k<=6;k++){await p.mouse.move(x-12*k,y-8*k);await waitPhys(p,40)}await p.mouse.up();await waitPhys(p,100);return g};
const once=async()=>{const p=await fresh();const {ar,proj}=await arena(p);
 const a=await hand(p,2900),c=await hand(p,UP);
 V.ok('delay',a.delay.length===3&&a.delay.every(d=>d===3000)&&a.o===0&&c.o===1,`the animations start at ${a.delay.join(', ')} ms; opacity ${a.o} at 2.9 s, ${c.o} at ${UP/1000} s`);
 await waitPhys(p,3000);
 const at=async n=>{const h=await hand(p),[x,y]=proj(await body(p,BODY));return {d:Math.hypot(h.x-x,h.y-y),x,y}};
 const p0=await at();
 // an empty spot: up in the air, left of everything
 const g1=await drag(p,ar.x+ar.width*.3,ar.y+ar.height*.12);const h1=await hand(p,UP);
 V.ok('empty',h1.o===1&&h1.seen===0,`a drag of nothing (GI ${g1}): opacity ${h1.o}`);
 await p.mouse.move(p0.x,p0.y);await p.mouse.down();await waitPhys(p,400);const g2=await held(p);await p.mouse.up();await waitPhys(p,100);const h2=await hand(p,UP);
 V.ok('click',g2===BODY+1&&h2.o===1&&h2.seen===0,`body ${g2-1} pressed for 400 ms without moving: opacity ${h2.o}`);
 const g3=await drag(p,p0.x,p0.y);
 await pollUntil(p,async()=>{const h=await hand(p);return h.o===0&&!h.live},{interval:50,timeout:5000});       // (the fade: 0.25 s)
 const h3=await hand(p,UP);
 V.ok('drag',g3===BODY+1&&h3.o===0&&h3.seen===1&&h3.live===0,`body ${g3-1} dragged: opacity ${h3.o}, --seen ${h3.seen}, ${h3.live} animations left running`);
 await waitPhys(p,1500);const p1=await at();
 V.ok('place',p0.d<2&&p1.d<2,`${p0.d.toFixed(1)} px from body ${BODY}'s centre, ${p1.d.toFixed(1)} px once it was dragged ${Math.hypot(p1.x-p0.x,p1.y-p0.y).toFixed(0)} px away`);
 const l=await p.locator('#lb-rain').boundingBox();await p.mouse.move(l.x+8,l.y+8);await p.mouse.down();await waitPhys(p,150);await p.mouse.up();await waitPhys(p,1500);
 const h4=await hand(p,UP);V.ok('stays away',h4.o===0&&h4.seen===1,`1.5 s after the release, then another scene: opacity ${h4.o}`);
 await p.close()};
const early=async()=>{const p=await fresh();await hand(p,0);                                // (its clock stopped at 0: the drag is early on any machine)
 await waitPhys(p,1000);const {proj}=await arena(p);const [x,y]=proj(await body(p,BODY));const g=await drag(p,x,y);
 await waitPhys(p,400);const h=await hand(p,UP);V.ok('early',g>0&&h.o===0,`body ${g-1} dragged before the hand shows: opacity ${h.o} at ${UP/1000} s`);await p.close()};
const touch=async()=>{const {PHONE,fingers}=require('../../shared/js/touch.js');const ctx=await b.newContext(PHONE);const p=await ctx.newPage();await p.goto(fileUrl(f));
 const T=fingers(await ctx.newCDPSession(p)).one;await waitPhys(p,3000);const h0=await hand(p,UP);
 const pj=projector(await p.locator('.arena').boundingBox());const [x,y]=pj(await body(p,BODY));
 await T('touchStart',x,y);await p.waitForTimeout(100);let g=0;
 for(let k=1;k<=10;k++){await T('touchMove',x-5*k,y-6*k);await waitPhys(p,30);g=Math.max(g,await held(p))}
 await T('touchEnd');await waitPhys(p,500);const h=await hand(p,UP);
 V.ok('touch',h0.o===1&&g>0&&h.o===0,`opacity ${h0.o}, body ${g-1} dragged by a finger: ${h.o}`);await ctx.close()};
await V.run([once,early,...(chromium?[touch]:[])],f=>f(),JOBS());
await b.close();V.done()})().catch(V.crash);
