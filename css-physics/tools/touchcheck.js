// node tools/touchcheck.js page.html [land,two,…] : dragging by touch on a phone-sized touch screen (PLAIN single-engine page; exit 1
// on failure, 2 if the harness breaks). Chromium, or BROWSER=firefox.
// Real touches: CDP Input.dispatchTouchEvent goes through Chromium's touch and gesture handling as on a phone; Firefox runs by itself,
// and gets them at its window (../../shared/js/marionette.js). ARCHITECTURE.md "Touch" has the mechanism. Which body a finger is on is
// the browser's own hit test of the drawn faces, not the engine's ray; "at the finger" is where the body is held, drawn, against
// where the finger is.
//   mode     a coarse pointer: the hover grid is gone, a finger anywhere in the arena is on the first sensor
//   land     a finger that lands on a body and then sends nothing: held within 3 frames, where it was touched, for as long as
//            the finger is there; nothing moves; the ring is round the finger and wider than it
//   tap      down and up: held in between, nothing moves
//   drag     (a box; drag-sphere: a sphere) the body follows the finger, is dropped within 3 frames of the lift and falls
//   quick    the same with no pause between landing and moving
//   throw    let go while moving fast: dropped as soon, and flies on the way it was going
//   beside   a finger next to a body takes it; one far from all of them takes nothing
//   two      two fingers drag a body each: each stays at its own finger whatever the other does (moves, lifts, lands again on
//            another body), both are highlighted, and a third finger changes nothing
//   both     ... also when they land in one frame
//   turn     two fingers on one body turn it, and it stays calm
//   second   (Firefox, which follows one finger, in place of the last three) a finger that lands beside another takes nothing, whatever
//            it does, and changes nothing for the first, until it lands alone
//   blink    a finger that comes and goes while the page is busy, between two frames: nothing is held after it, and the next one
//            holds; one that lifts and lands on another body between two frames holds that one
//   empty    a drag that starts beside every body grabs nothing on its way, and doesn't scroll a page that could; one from
//            under the arena does
//   shake    a finger on the shake button shakes at once, still does when it drifts off it, and beside a finger that drags
//   taps     quick taps, some between two frames: on the shake button each shakes, on a scene's each starts it over, and neither goes on
//   cancel   touches that the system takes away drop the body
//   turned   the phone turned on its side: the finger still holds what is under it
// Times are in frames and in physics time, so load stretches them and changes nothing. TOUCHCHECK_SHOT=out.png saves the
// arena with two bodies held.
const {launchTouch:launch,fileUrl,bodyInfo,projector,waitPhys}=require('./lib/physics');const fs=require('fs');
const V=require('../../shared/js/verdict.js')();
const {PHONE,PHONE_LANDSCAPE,fingers}=require('../../shared/js/touch.js');
const f=process.argv[2],ONLY=process.argv[3]&&process.argv[3].split(',');const info=bodyInfo(fs.readFileSync(f,'utf8'));
if(!info)throw new Error('no BODYINFO: build with COUNTS=<n> PLAIN=1');
const N=info.length,JOBS=+(process.env.JOBS||3),FIREFOX=process.env.BROWSER==='firefox',sleep=ms=>new Promise(r=>setTimeout(r,ms));
const NEAR=6;     // px: a body is "at the finger" (its spring gives by 1 to 5 units, 0.4 to 0.6 px each, and the emulation rounds touches to whole px)
const line=(dx,dy,n)=>Array.from({length:n},(_,k)=>[dx*(k+1)/n,dy*(k+1)/n]);
const dist=(a,b)=>Math.hypot(...a.map((v,i)=>v-b[i]));

// a phone with the page, its log and its fingers
async function phone(b,scene='stack'){
 const ctx=await b.newContext(PHONE);const p=await ctx.newPage();await p.goto(fileUrl(f));
 // one entry per frame: per finger, the body it holds + 1 (0: none, N + 1: it missed), whether it's down, and where it holds the
 // body (view units); each body's place. EV: the touch events the page got
 const S=await p.evaluate(N=>{window.TL=[];window.EV=[];const q=s=>getComputedStyle(document.querySelector(s)),ls=q('#LS'),pt=q('.ptr'),l0=q('#L0');
  const S=document.querySelectorAll('input[id^=fg]').length,of=(n,s)=>'--'+n+(s?'_'+s:''),g=(c,n)=>+c.getPropertyValue(n),each=fn=>Array.from({length:S},(_,s)=>fn(s));
  for(const e of ['touchstart','touchmove','touchend','touchcancel'])addEventListener(e,ev=>EV.push([e,performance.now(),[...ev.changedTouches].map(t=>t.identifier)]),true);
  (function fr(){TL.push({t:performance.now(),held:each(s=>Math.round(g(ls,of('GIr',s)))),att:each(s=>g(pt,of('att',s))),pin:each(s=>[g(l0,of('Ngsx',s)),g(l0,of('Ngsy',s))]),kick:g(ls,'--kick'),rst:g(ls,'--rst'),
    B:Array.from({length:N},(_,i)=>['X','Y','Z'].map(a=>g(ls,'--'+a+i)))});if(TL.length>4000)TL.splice(0,2000);requestAnimationFrame(fr)})();return S},N);
 const t={ctx,p,S,F:fingers(await ctx.newCDPSession(p))};
 const now=()=>p.evaluate(()=>performance.now());
 t.now=now;t.wait=ms=>waitPhys(p,ms);
 t.frames=n=>p.evaluate(n=>new Promise(r=>{let k=0;(function fr(){if(++k>n)r();else requestAnimationFrame(fr)})()}),n);
 t.last=()=>p.evaluate(()=>TL[TL.length-1]);t.log=since=>p.evaluate(s=>TL.filter(e=>e.t>s),since);t.events=()=>p.evaluate(()=>EV);
 t.box=async()=>{t.ar=await p.locator('.arena').boundingBox();t.u=t.ar.width/900;t.proj=projector(t.ar);
  t.px=([x,y])=>[t.ar.x+1+(x+450)*t.u,t.ar.y+1+(y+280)*t.u]};     // (view units -> page px)
 // the body that is drawn at each point, -1: none. (The last look brings the styles back at once: Firefox would look up a finger
 // that lands before its next frame with the faces still in the way)
 t.front=pts=>p.evaluate(pts=>{const s=document.createElement('style');s.textContent='.bw .f,.bw .disc{pointer-events:auto!important}';document.head.append(s);
  const r=pts.map(([x,y])=>{const w=document.elementFromPoint(x,y)?.closest('.bw');return w?+w.id.slice(1):-1});s.remove();document.elementFromPoint(0,0);return r},pts);
 // the bodies drawn within each distance of each point: [{q, in: {r: [body, …]}}]
 t.near=async(pts,rs)=>{const ring=(q,r)=>Array.from({length:16},(_,k)=>[q[0]+r*Math.cos(k*Math.PI/8),q[1]+r*Math.sin(k*Math.PI/8)]),M=1+16*rs.length;
  const on=await t.front(pts.flatMap(q=>[q,...rs.flatMap(r=>ring(q,r))]));
  return pts.map((q,i)=>({q,in:Object.fromEntries(rs.map((r,k)=>[r,[...new Set(on.slice(i*M,i*M+17+16*k).filter(v=>v>=0))]]))}))};
 t.settle=async()=>{for(let k=0;k<40;k++){const a=await t.last();await t.wait(120);const c=await t.last();if(a.B.every((q,i)=>dist(q,c.B[i])<0.05))return c}return t.last()};
 // the bodies a finger can take by their middle, the highest first
 t.free=async()=>{const s=await t.last(),at=s.B.map(q=>t.proj(q)),on=await t.front(at);return s.B.map((q,i)=>i).filter(i=>on[i]===i).sort((i,j)=>s.B[i][1]-s.B[j][1]).map(i=>({i,at:at[i],k:info[i].k}))};
 // finger id along a path from where it is, a step a frame
 t.slide=async(id,path)=>{const [x,y]=t.F.pts[id];for(const [dx,dy] of path){await t.F.to(id,[x+dx,y+dy]);await t.frames(1)}};
 // ... at a real finger's pace, whether the page has seen the last event or not, and lifted with the last: an event every 12 ms,
 // or every frame if they are longer (the physics runs slower then, by as much)
 t.flick=async(id,path)=>{const [x,y]=t.F.pts[id],sent=[],a=await now();await t.frames(12);const pace=Math.max(12,(await now()-a)/12),T0=Date.now();
  for(const [k,[dx,dy]] of path.entries()){sent.push(t.F.to(id,[x+dx,y+dy]));await new Promise(r=>setTimeout(r,Math.max(0,T0+(k+1)*pace-Date.now())))}
  sent.push(t.F.lift(id));await Promise.all(sent)};
 // the page is busy while the touches `f` sends come in: it gets them all between two frames (once in a while a frame comes between,
 // and it's done again: false if that happened every time)
 t.between=async f=>{for(let k=0;k<5;k++){const t0=await now();await p.evaluate(()=>{setTimeout(()=>{const t=performance.now();while(performance.now()-t<150);},0)});await f();await t.frames(1);
   const E=(await t.events()).filter(e=>e[1]>t0).map(e=>e[1]);if(E.length&&!(await t.log(E[0])).some(e=>e.t<E.at(-1)))return true;await t.wait(300)}return false};
 // how far the place finger `id` holds its body by is from the finger, px
 t.off=(e,s,id=s)=>dist(t.px(e.pin[s]),t.F.pts[id]);
 // frames from the time t0 until test(entry), and in ms
 t.until=async(t0,test)=>{const L=await t.log(t0),k=L.findIndex(test);return k<0?{n:Infinity,ms:Infinity}:{n:k+1,ms:L[k].t-t0}};
 t.ended=async(id)=>{const E=(await t.events()).filter(e=>e[0]==='touchend');return E[E.length-1][1]};
 t.landed=async()=>{const E=(await t.events()).filter(e=>e[0]==='touchstart');return E[E.length-1][1]};
 await t.box();if(scene!=='tower'){await p.locator(`label[for=sc-${scene}]`).tap()}
 await t.wait(400);await t.settle();return t}
const moved=(a,b)=>Math.max(...a.B.map((q,i)=>dist(q,b.B[i])));
const say=e=>e.n===Infinity?'never':`${e.ms.toFixed(0)} ms (${e.n} frame${e.n>1?'s':''})`;

// drag, drag-sphere, quick, throw. (A body stops at the tray's walls, 176 units behind the middle, and under its ceiling: the
// sphere is one from the middle, and the throw goes sideways)
async function drag(t,ok,kind){const {F}=t;const free=await t.free(),B=(await t.last()).B;
 const b=kind==='drag-sphere'?free.filter(b=>b.k==='sph').sort((a,b)=>Math.abs(B[a.i][2])-Math.abs(B[b.i][2]))[0]:free.find(b=>b.k==='box');
 if(!b)return ok(`${kind} held`,false,'no body to drag');
 const s0=await t.last();await F.down(0,b.at);if(kind!=='quick')await t.wait(150);
 const fast=kind==='throw';let e,off;
 if(fast)await t.flick(0,line(-60,-20,8));
 else{await t.slide(0,kind==='drag-sphere'?line(25,-60,14):line(-50,-70,14));await t.wait(500);e=await t.last();off=t.off(e,0);await F.lift(0)}
 await t.wait(fast?250:500);
 const t0=await t.landed(),other=(await t.log(t0)).filter(e=>e.held[0]&&e.held[0]!==b.i+1).length,got=await t.until(t0,e=>e.held[0]===b.i+1);
const t1=await t.ended(),drop=await t.until(t1,e=>!e.held[0]),s1=await t.last();
 ok(`${kind} held`,got.n<=3&&!other,`body ${b.i} (${b.k}) from ${say(got)} after the finger landed${other?`, another in ${other} frames`:''}`);
 if(!fast)ok(`${kind} follow`,off<NEAR,`held ${off.toFixed(1)} px from the finger, which moved ${dist(F.last,b.at).toFixed(0)} px`);
 ok(`${kind} drop`,drop.n<=3,`${say(drop)} after the lift`);
 if(!fast)return ok(`${kind} falls`,s1.B[b.i][1]>e.B[b.i][1]+5,`y ${e.B[b.i][1].toFixed(0)} to ${s1.B[b.i][1].toFixed(0)}`);
 const X=(await t.log(t1)).map(e=>t.proj(e.B[b.i])[0]),on=X[0]-Math.min(...X);
 ok('throw flies',on>10,`${on.toFixed(0)} px on after the lift, the way the finger went`)}

const CHECKS={
 async land(t,ok){const {p,F}=t;
  const m=await p.evaluate(()=>{const r=document.querySelector('.arena').getBoundingClientRect(),hit=(x,y)=>document.elementFromPoint(r.x+r.width*x,r.y+r.height*y)?.id;
   return {grid:getComputedStyle(document.querySelector('.gr')).display,on:[[.02,.03],[.5,.5],[.98,.97],[.03,.96]].map(q=>hit(...q)),fine:matchMedia('(pointer: coarse)').matches}});
  ok('mode',m.fine&&m.grid==='none'&&m.on.every(i=>i==='fg0'),`the grid's display: ${m.grid}; a finger in the arena is on ${[...new Set(m.on)]}`);
  const b=(await t.free())[0],at=[b.at[0]+7,b.at[1]+2],s0=await t.last(),want=(await t.front([at]))[0];
  await F.down(0,at);await t.wait(1000);
  const t0=await t.landed(),L=await t.log(t0),got=await t.until(t0,e=>e.held[0]===want+1),after=L.slice(got.n-1),e=L[L.length-1];
  const ring=await p.evaluate(()=>{const r=document.querySelector('#ENG .ring'),b=r.getBoundingClientRect();return {c:[b.x+b.width/2,b.y+b.height/2],w:b.width,o:+getComputedStyle(r).opacity}});
  ok('land held',got.n<=3&&after.every(e=>e.held[0]===want+1),`body ${want}, ${say(got)} after the landing, and in ${after.length} frames of a finger that sends nothing`);
  ok('land place',t.off(e,0)<NEAR,`held ${t.off(e,0).toFixed(1)} px from the finger, ${dist(at,b.at).toFixed(0)} px beside the body's middle`);
  // (Firefox makes a mousemove of a finger that lies still for half a second, and the slider follows it: up to a device px off, which
  // a box resting on others gives way to by 2 units)
  ok('land still',moved(s0,e)<(FIREFOX?3:1.5),`the furthest any body moved: ${moved(s0,e).toFixed(2)} units`);
  ok('land ring',dist(ring.c,at)<3&&ring.w>=80&&ring.o===1,`${ring.w.toFixed(0)} px wide, ${dist(ring.c,at).toFixed(1)} px from the finger, opacity ${ring.o}`);
  await F.lift(0);await t.wait(100);const drop=await t.until(await t.ended(),e=>!e.held[0]);ok('land drop',drop.n<=3,`${say(drop)} after the lift`)},

 async tap(t,ok){const {F}=t;const b=(await t.free())[0],s0=await t.last();await F.down(0,b.at);await t.frames(4);await F.lift(0);await t.wait(500);
  const L=await t.log(await t.landed()),s1=L[L.length-1];
  ok('tap',L.some(e=>e.held[0]===b.i+1)&&!s1.held[0]&&moved(s0,s1)<1.5,`held for ${L.filter(e=>e.held[0]===b.i+1).length} frames, let go, moved ${moved(s0,s1).toFixed(2)} units`)},

 drag:(t,ok)=>drag(t,ok,'drag'),'drag-sphere':(t,ok)=>drag(t,ok,'drag-sphere'),quick:(t,ok)=>drag(t,ok,'quick'),throw:(t,ok)=>drag(t,ok,'throw'),

 async beside(t,ok){const {F}=t;
  // a point just above a body that is free to rise to it, and no other near; and one far from all
  const {ar}=t,pts=[];for(let x=.06;x<.95;x+=.02)for(let y=.1;y<.92;y+=.03)pts.push([ar.x+x*ar.width,ar.y+y*ar.height]);
  const near=await t.near(pts,[7,14,20,28,42]),B=await t.free(),z=(await t.last()).B.map(q=>Math.abs(q[2]));
  const one=near.filter(n=>{const b=!n.in[7].length&&n.in[20].length===1&&n.in[28].length===1&&B.find(b=>b.i===n.in[20][0]);return b&&b.at[1]-n.q[1]>2*Math.abs(b.at[0]-n.q[0])}).sort((a,b)=>z[a.in[20][0]]-z[b.in[20][0]])[0],none=near.find(n=>!n.in[42].length);
  if(!one||!none)return ok('beside',false,'no such place in this scene');
  const k=one.in[20][0];await F.down(0,one.q);await t.wait(400);let e=await t.last();
  ok('beside takes',e.held[0]===k+1&&t.off(e,0)<NEAR,`a finger 7 to 20 px above body ${k}: holds ${e.held[0]===N+1?'nothing':'body '+(e.held[0]-1)}, now ${t.off(e,0).toFixed(1)} px from it`);
  await F.lift(0);await t.wait(300);await F.down(0,none.q);await t.wait(200);e=await t.last();
  ok('beside misses',e.held[0]===N+1,`a finger over 42 px from every body holds ${e.held[0]===N+1?'nothing':'body '+(e.held[0]-1)}`);await F.lift(0)},

 two:(t,ok)=>two(t,ok,false),both:(t,ok)=>two(t,ok,true),

 async turn(t,ok){if(t.S<2)return;const {p,F}=t;
  // the widest box a finger can take at both ends
  const s=await t.last();let best=null;
  for(const b of await t.free())for(let d=34;d>=12;d-=2){const q=[[b.at[0]-d,b.at[1]],[b.at[0]+d,b.at[1]]];if((!best||d>best.d)&&(await t.front(q)).every(i=>i===b.i)){best={...b,d,q};break}}
  if(!best)return ok('turn',false,'no body is wide enough');
  best.d*=.75;best.q=[[best.at[0]-best.d,best.at[1]],[best.at[0]+best.d,best.at[1]]];     // (not at its very edges)
  await F.down(0,best.q[0]);await t.frames(2);await F.down(1,best.q[1]);await t.wait(150);
  const mid=best.at,at=(k,a)=>{const s=k?1:-1;return [mid[0]+s*best.d*Math.cos(a),mid[1]-45*Math.min(1,a*2)+s*best.d*Math.sin(a)]};
  for(let k=1;k<=30;k++){const a=k/30*.9;await F.to(0,at(0,a));await F.to(1,at(1,a));await t.frames(1)}
  const t1=await t.now();await t.wait(700);const L=await t.log(t1),e=L[L.length-1],ang=q=>Math.atan2(q[1][1]-q[0][1],q[1][0]-q[0][0]);
  const pins=e.pin.slice(0,2).map(t.px),a=ang(pins)*180/Math.PI,want=ang([F.pts[0],F.pts[1]])*180/Math.PI,late=L.slice(-20);
  const calm=Math.max(...late.map(e=>dist(e.B[best.i],late[0].B[best.i])));
  ok('turn',L.every(e=>e.held[0]===best.i+1&&e.held[1]===best.i+1)&&Math.abs(a-want)<15,`body ${best.i} held by both, ${(best.d*2).toFixed(0)} px apart: at ${a.toFixed(0)} degrees, the fingers at ${want.toFixed(0)}`);
  ok('turn calm',calm<1.5,`it moves ${calm.toFixed(2)} units in its last ${late.length} frames`);
  await F.lift(0);await t.wait(150);const e1=await t.last();ok('turn one left',e1.held[0]===0&&e1.held[1]===best.i+1,`one finger lifted: the other still holds it`);await F.lift(1);
  await t.wait(100);const e2=await t.last();ok('turn dropped',!e2.held[0]&&!e2.held[1],`both lifted: let go`)},

 async second(t,ok){const {F}=t,free=await t.free(),a=free[0],b=free.find(b=>dist(b.at,a.at)>55),one=(L,i)=>L.every(e=>e.held[0]===i+1&&!e.held[1]);
  await F.down(0,a.at);await t.slide(0,line(-15,-30,6));const t0=await t.now();await F.down(1,b.at);await t.frames(4);await t.slide(1,line(20,-30,6));await t.slide(0,line(-15,-15,6));await t.wait(300);let L=await t.log(t0),e=L.at(-1);
  ok('second beside',one(L,a.i)&&t.off(e,0)<NEAR,`it lands on body ${b.i} and moves: ${one(L,a.i)?`only body ${a.i} is held`:'held: '+[...new Set(L.map(e=>e.held.map(h=>h-1)+''))].join(' then ')}, ${t.off(e,0).toFixed(1)} px from the first finger, which moved on`);
  await F.lift(0);await t.wait(150);await t.slide(1,line(10,20,6));await t.wait(150);L=await t.log(await t.ended());const n=L.findIndex(e=>!e.held[0]&&!e.held[1]);
  ok('second left',n>=0&&n<3&&L.slice(n).every(e=>!e.held[0]&&!e.held[1]),`the first lifts: dropped after ${n+1} frames, and the second still takes nothing as it moves`);
  await F.lift(1);await t.settle();const c=(await t.free())[0];await F.down(1,c.at);await t.slide(1,line(-20,-30,8));await t.wait(300);e=await t.last();
  ok('second alone',e.held[0]===c.i+1&&t.off(e,0,1)<NEAR,`it lands alone: holds body ${e.held[0]-1} (touched: ${c.i}), ${t.off(e,0,1).toFixed(1)} px from it`);await F.lift(1)},

 async blink(t,ok){const {F}=t,free=await t.free(),a=free[0],b=free.find(b=>dist(b.at,a.at)>55),nothing=e=>e.held.every(h=>!h)&&e.att.every(v=>!v);
  let once=true,left=0;for(let k=0;k<3;k++){once&=await t.between(()=>Promise.all([F.down(0,[a.at[0]+k*2,a.at[1]]),F.lift(0)]));await t.frames(5);left+=!nothing(await t.last())}
  ok('blink gone',once&&!left,`${once?'':'(never between two frames) '}held after ${left} of 3 taps between two frames`);
  await F.down(0,[a.at[0]-3,a.at[1]+2]);await t.frames(6);let e=await t.last();const got=await t.until(await t.landed(),e=>e.held[0]===a.i+1);ok('blink next',got.n<=3&&e.held[0]===a.i+1&&t.off(e,0)<NEAR,`the next finger holds body ${e.held[0]-1} from ${say(got)} on, ${t.off(e,0).toFixed(1)} px from it`);
  // (then it moves, as a finger does: a landing in the frame of a lift can be seen by that alone, and Chromium holds a tap's moves back)
  once=await t.between(()=>Promise.all([F.lift(0),F.down(0,b.at)]));await t.slide(0,line(8,-22,8));await t.wait(300);e=await t.last();const s=e.held.indexOf(b.i+1);
  ok('blink again',once&&s>=0&&e.held.filter(h=>h).length===1&&t.off(e,s,0)<NEAR,`${once?'':'(never between two frames) '}up from it and down on body ${b.i} between two frames: holds ${e.held.filter(h=>h).map(h=>h-1)||'nothing'}${s<0?'':`, ${t.off(e,s,0).toFixed(1)} px from the finger`}`);
  await F.lift(0);await t.frames(5);ok('blink dropped',nothing(await t.last()),'let go')},

 async empty(t,ok){const {p,F}=t;await p.addStyleTag({content:'body{padding-bottom:1500px}'});await t.wait(100);await t.box();await t.settle();
  const b=(await t.free())[0],{ar}=t;
  // (a finger's --pad is up to 32 px on the screen, and 1.4 times that off a corner. What it's on is looked up a frame or two after it
  // lands, so it rests that long: Chromium wouldn't show the page its first px anyway)
  const pts=[];for(let x=.05;x<.95;x+=.03)for(let y=.06;y<.5;y+=.05)pts.push([ar.x+x*ar.width,ar.y+y*ar.height]);
  const d=q=>dist(q,b.at),from=(await t.near(pts,[12,24,36,48])).filter(n=>!n.in[48].length).map(n=>n.q).sort((a,b)=>d(a)-d(b))[0];
  if(!from)return ok('empty',false,'no such place in this scene');
  await F.down(0,from);await t.frames(5);await t.slide(0,line(b.at[0]-from[0],b.at[1]-from[1],12));await t.slide(0,line(0,-40,6));await t.wait(200);
  const L=await t.log(await t.landed()),y=await p.evaluate(()=>scrollY);
  const took=L.filter(e=>e.held[0]&&e.held[0]!==N+1).length;
  ok('empty',!took&&L.at(-1).held[0]===N+1&&y===0,`from ${d(from).toFixed(0)} px away over body ${b.i}: holds something in ${took} of ${L.length} frames, the page scrolled ${y} px`);
  await F.lift(0);await t.frames(3);await F.down(0,[ar.x+ar.width/2,ar.y+ar.height+300]);await t.slide(0,line(0,-120,10));await F.lift(0);await t.wait(300);const y1=await p.evaluate(()=>scrollY);
  ok('scroll',y1>50,`a drag from under the arena scrolls it ${y1.toFixed(0)} px`)},

 async shake(t,ok){const {p,F}=t;const c=await p.locator('#shake').boundingBox(),q=[c.x+c.width/2,c.y+c.height/2];
  await F.down(0,q);await t.wait(60);const t0=await t.landed(),got=await t.until(t0,e=>e.kick===1);
  await t.slide(0,line(60,40,8));await t.wait(300);const L=(await t.log(t0)).slice(got.n-1);await F.lift(0);await t.wait(400);const off=await t.until(await t.ended(),e=>e.kick===0);
  ok('shake',got.n<=3&&L.every(e=>e.kick===1),`${say(got)} after the finger lands, still after it drifted 72 px (${L.length} frames)`);
  ok('shake stops',off.ms<400||off.n<=(FIREFOX?5:3),`${say(off)} after the lift`);
  if(t.S<2)return;await t.settle();const b=(await t.free())[0];await F.down(0,b.at);await t.slide(0,line(-30,-60,8));await F.down(1,q);await t.wait(300);const e=await t.last();
  ok('shake while dragging',e.kick===1&&e.held[0]===b.i+1,`shaking ${e.kick}, body ${e.held[0]-1} still held`);await F.lift(1);await F.lift(0)},

 // (each kind of tap twice. One counts if a frame was drawn within 0.15 s of the lift: longer ones could miss what it does)
 async taps(t,ok){const {p,F}=t;for(const [name,sel,flag] of [['shake','#shake','kick'],['scene','label[for=sc-rain]','rst']]){const c=await p.locator(sel).boundingBox(),q=[c.x+c.width/2,c.y+c.height/2],n=[];let left=0;
   for(let k=0;k<4||(k<12&&!n.length);k++){if(k%2)await t.between(()=>Promise.all([F.down(0,q),F.lift(0)]));else{await F.down(0,q);await sleep(30);await F.lift(0)}
    await t.wait(700);const t0=await t.landed(),t1=await t.ended(),L=await t.log(t0);if(L.some(e=>e.t>t1&&e.t<t1+150))n.push(L.filter(e=>e[flag]===1).length);left+=L.at(-1)[flag]}
   const on=name==='scene'&&await p.evaluate(()=>document.querySelector('#sc-rain').checked);
   ok(`taps ${name}`,n.length&&n.every(v=>v>0)&&!left&&(name==='shake'||on),`${name==='shake'?'it shakes':'the scene starts over'} for ${n.join(', ')} frames after a tap, and in ${left} of them for good`)}},

 async cancel(t,ok){const {F}=t;const b=(await t.free())[0];await F.down(0,b.at);await t.slide(0,line(-20,-40,6));const e0=await t.last();await F.cancel();await t.frames(6);const e=await t.last();
  ok('cancel',e0.held[0]===b.i+1&&!e.held[0]&&!e.att[0],`held ${e0.held[0]-1}, then ${e.held[0]?'still '+(e.held[0]-1):'nothing'}`)},

 async turned(t,ok){const {p,F}=t;await p.setViewportSize(PHONE_LANDSCAPE.viewport);await t.wait(200);await t.box();await t.settle();
  const b=(await t.free())[0];await F.down(0,b.at);await t.slide(0,line(-50,-40,10));await t.wait(400);const e=await t.last();
  ok('turned',e.held[0]===b.i+1&&t.off(e,0)<NEAR,`an arena of ${t.ar.width.toFixed(0)}x${t.ar.height.toFixed(0)} px: body ${e.held[0]-1} held ${t.off(e,0).toFixed(1)} px from the finger`);await F.lift(0)},
};

async function two(t,ok,once){if(t.S<2)return;const {p,F}=t,name=once?'both':'two';
 const free=await t.free(),a=free[0],far=(b,...o)=>o.every(c=>dist(b.at,c.at)>55),b=free.find(b=>far(b,a));
 if(!b)return ok(name,false,'no second body');
 if(once){     // (the page is busy while they land: it sees both in one frame)
  await p.evaluate(()=>{setTimeout(()=>{const t=performance.now();while(performance.now()-t<150);},0)});
  await Promise.all([F.down(0,a.at),F.down(1,b.at)])}
 else{await F.down(0,a.at);await t.slide(0,line(-15,-30,5));await F.down(1,b.at)}
 await t.frames(5);const E=(await t.events()).filter(e=>e[0]==='touchstart'),e0=await t.last();
 // (which finger has which body: by where they landed, not by the sensors' order)
 ok(`${name} held`,e0.held[0]===a.i+1&&e0.held[1]===b.i+1,`bodies ${e0.held.map(h=>h-1)} (touched: ${a.i}, ${b.i})${once?`, ${(E.at(-1)[1]-E.at(-2)[1]).toFixed(1)} ms between the landings`:''}`);
 const t0=await t.now(),A=line(-30,-45,14),B=line(25,-40,14),pa=[...F.pts[0]],pb=[...F.pts[1]];
 for(let k=0;k<14;k++){await F.to(0,[pa[0]+A[k][0],pa[1]+A[k][1]]);await F.to(1,[pb[0]+B[k][0],pb[1]+B[k][1]]);await t.frames(1)}
 await t.wait(500);let e=await t.last(),L=await t.log(t0);const steady=L=>L.every(e=>e.held[0]===a.i+1&&e.held[1]===b.i+1);
 ok(`${name} follow`,steady(L)&&t.off(e,0)<NEAR&&t.off(e,1)<NEAR,`held ${t.off(e,0).toFixed(1)} and ${t.off(e,1).toFixed(1)} px from their fingers`);
 if(once){await F.lift(0);await F.lift(1);await t.frames(4);const e=await t.last();return ok('both dropped',!e.held[0]&&!e.held[1],'let go one after the other')}
 const sel=await p.evaluate(()=>[...document.querySelectorAll('.bd')].map((e,i)=>[i,+getComputedStyle(e).getPropertyValue('--sel')]).filter(q=>q[1]>.5).map(q=>q[0]));
 ok('two highlighted',''+sel===''+[a.i,b.i].sort((x,y)=>x-y),`bodies ${sel}`);
 if(process.env.TOUCHCHECK_SHOT)await p.screenshot({path:process.env.TOUCHCHECK_SHOT,clip:t.ar});
 // a third finger, on another body
 const c=(await t.free()).find(c=>c.i!==a.i&&c.i!==b.i&&far(c,{at:F.pts[0]},{at:F.pts[1]}));
 if(t.S===2){const t2=await t.now();await F.down(2,c.at);await t.slide(2,line(20,-30,6));await t.wait(150);await F.lift(2);await t.wait(150);const L=await t.log(t2),e=L[L.length-1];
  ok('two and a third',steady(L)&&t.off(e,0)<NEAR&&t.off(e,1)<NEAR,`landing, moving and lifting on body ${c.i}: both still held (${L.length} frames)`)}
 // the first lifts: its body falls, the other one stays; then it lands again
 const y=(await t.last()).B[a.i][1],t3=await t.now();await F.lift(0);await t.wait(400);L=await t.log(await t.ended());e=L[L.length-1];const drop=L.findIndex(e=>!e.held[0])+1;
 ok('two one lifts',drop>0&&drop<=3&&e.B[a.i][1]>y+5&&(await t.log(t3)).every(e=>e.held[1]===b.i+1)&&t.off(e,1)<NEAR,`body ${a.i} dropped after ${drop} frames, falls ${(e.B[a.i][1]-y).toFixed(0)}; body ${b.i} ${t.off(e,1).toFixed(1)} px from its finger`);
 await t.slide(1,line(-12,14,8));await t.wait(300);e=await t.last();ok('two the other drags on',e.held[1]===b.i+1&&t.off(e,1)<NEAR,`body ${b.i} ${t.off(e,1).toFixed(1)} px from its finger, which moved on`);
 await t.wait(300);const d=(await t.free()).find(c=>c.i!==b.i&&far(c,{at:F.pts[1]}));await F.down(0,d.at);await t.slide(0,line(-10,-35,8));await t.wait(300);e=await t.last();
 ok('two lands again',e.held[0]===d.i+1&&e.held[1]===b.i+1&&t.off(e,0)<NEAR&&t.off(e,1)<NEAR,`bodies ${e.held.map(h=>h-1)}, ${t.off(e,0).toFixed(1)} and ${t.off(e,1).toFixed(1)} px from their fingers`);
 await F.lift(1);await t.wait(150);e=await t.last();ok('two other lifts',e.held[0]===d.i+1&&!e.held[1],`body ${e.held[0]-1} still held, the other let go`);
 await F.lift(0);await t.wait(100);e=await t.last();const cancels=(await t.events()).filter(e=>e[0]==='touchcancel').length;
 ok('two dropped',!e.held[0]&&!e.held[1]&&!cancels,`nothing held; ${cancels} touches were taken away`)}

(async()=>{const b=await launch();const names=Object.keys(CHECKS).filter(n=>ONLY?ONLY.includes(n):!(FIREFOX?['two','both','turn']:['second']).includes(n));
if(ONLY)for(const n of ONLY)if(!CHECKS[n])throw new Error(`no check called ${n}`);
// (each check on a page of its own, JOBS at once; their results print in order)
const done=names.map(()=>[]);let next=0;const T0=Date.now();
await Promise.all(Array.from({length:Math.min(JOBS,names.length)},async()=>{while(next<names.length){const k=next++;const t=await phone(b);
 await CHECKS[names[k]](t,(...a)=>done[k].push(a));if(process.env.V)console.log(`(${names[k]}: ${((Date.now()-T0)/1000).toFixed(1)} s)`);await t.ctx.close()}}));
await b.close();for(const rs of done)for(const r of rs)V.ok(...r);V.done()})().catch(V.crash);
