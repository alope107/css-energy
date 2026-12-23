// physics.js — what css-physics's tools share (harness only): the browser profile, page probes, the camera
// projection, the BODYINFO comment of PLAIN builds, physics time (waitPhys) and the checks' frame loop (frameLoop).
//   const {launch,open,arena,bodyInfo,countFrames,waitPhys,frameLoop}=require('./lib/physics');
// The camera constants must match gen3d.py (PERSP, TILT, CAM_TY, CAM_DIST) and ui3d.css; change them together.
const {profile,fileUrl,envArgs,imageBrowser}=require('../../../shared/js/browser.js');const B=profile('physics');
const {countFrames,vars,pollUntil}=require('../../../shared/js/page.js');
const trace=require('../../../shared/js/trace.js');
const {CLOCK_CSS,CLOCK_ANIMATION,wobble,constant}=require('../../../shared/js/freeze.js');
const [PERSP,TILT,TY,DIST,VW]=[1500,-28,95,-260,900];
// BROWSER=firefox: Playwright's patched Firefox instead (the Chromium flags are dropped), with the scroll-driven
// animations pref the registers need before Firefox 159. FIREFOX=/path picks the build; without it, if Playwright's own
// isn't installed, the newest one in the devcontainer image's /ms-playwright (don't `npx playwright install` there:
// it garbage-collects the image's other browsers, /usr/local/bin/chromium's included). Evaluate-based tools only:
// the tracing ones (tr.js, …) need Chrome's DevTools protocol.
const FF_PREFS={'layout.css.scroll-driven-animations.enabled':true};
async function launchFirefox(o={}){const {args,extraArgs,...rest}=o;
 const ff=require(require.resolve('playwright',{paths:[require.main.path,__dirname]})).firefox;
 const opts={...rest,executablePath:process.env.FIREFOX||undefined,firefoxUserPrefs:FF_PREFS};
 try{return await ff.launch(opts)}catch(e){const alt=imageBrowser('firefox');if(opts.executablePath||!/Executable doesn't exist/.test(e.message)||!alt)throw e;
  console.error(`physics.js: Playwright's own Firefox isn't installed; using ${alt} (set FIREFOX to choose)`);return ff.launch({...opts,executablePath:alt})}}
// BROWSER=webkit: WebKit (headless, the WPE port; the Chromium flags are dropped): WEBKIT=26.4 is the build that stands for
// that Safari (../../../shared/js/webkit.js; `python3 ../shared/webkits.py` lists and fetches them), WEBKIT=/path a build's
// pw_run.sh; without it Playwright's own, else the newest in /ms-playwright: WebKit's trunk of a few months ago, newer than most
// Safaris. Evaluate-based tools only.
const {launch:launchWebkit,picture}=require('../../../shared/js/webkit.js');
// BROWSER=safari: the real Safari on the Mac host through safaridriver (../../../shared/js/safari.js: its setup, the
// repo-root server on :8765 it loads pages from, one page at a time). Evaluate-based tools only.
const launchSafari=()=>require('../../../shared/js/safari.js').launch();
// BROWSER=lab: every browser that has the device lab's page open (`make lab` at the repo root; ../../../shared/js/lab.js): a phone,
// a Mac, a Chrome with a GPU, each in turn. Evaluate-based tools only: no real input.
const LAB=process.env.BROWSER==='lab'&&require('../../../shared/js/lab.js');
const launchers={chromium:B.launch,firefox:launchFirefox,webkit:launchWebkit,safari:launchSafari,lab:()=>require('../../../shared/js/lab.js').launch()};
// onFrames(), called first by a check: its pages run on frames the harness issues (../../../shared/js/pump.js), 60 to a
// second of page time, not on the wall clock: the same registers at any load, and JOBS() pages at once. Not in the other
// browsers, nor with PUMP=0: there it's real time, one page at a time, and the same check has to pass in both. A cost or
// a trace never calls it. FPS=20 (or uneven) issues the frames as a slow machine draws them
const P=require('../../../shared/js/pump.js');let ONFRAMES=false;
const onFrames=()=>(ONFRAMES=!['firefox','webkit','safari','lab'].includes(process.env.BROWSER)&&!!P.available());
const JOBS=()=>ONFRAMES?P.JOBS():1;
const launch=(...a)=>ONFRAMES?P.launch(...a):(launchers[process.env.BROWSER]||B.launch)(...a);
// (ms on the page's clock: page time on frames, else the wall's)
const now=p=>p.now?p.now():Date.now();

// world point -> page coordinates of its screen projection, for the arena's bounding box `ar` (yaw: the view's default)
const projector=ar=>{const sc=ar.width/VW;
 return ([x,y,z],yaw=0.25)=>{const c=Math.cos(yaw),s=Math.sin(yaw),ct=Math.cos(TILT*Math.PI/180),st_=Math.sin(TILT*Math.PI/180);
  const x1=x*c+z*s,z1=-x*s+z*c,y3=y*ct-z1*st_+TY,z3=y*st_+z1*ct-DIST,k=PERSP/(PERSP-z3);return [ar.x+ar.width/2+x1*k*sc, ar.y+ar.height/2+y3*k*sc]}};
// the arena's box and its projector
const arena=async p=>{const ar=await p.locator('.arena').boundingBox();return {ar,proj:projector(ar)}};
// world point -> the engine's own pointer coordinates (--sx/--sy: view units from the view's centre) and its depth
// (larger is nearer the camera), for a frozen page's pointer (grabtest.js)
const viewPoint=([x,y,z],yaw=0.25)=>{const [sx,sy]=projector({x:-VW/2,y:0,width:VW,height:0})([x,y,z],yaw);
 const z1=-x*Math.sin(yaw)+z*Math.cos(yaw);return [sx,sy,y*Math.sin(TILT*Math.PI/180)+z1*Math.cos(TILT*Math.PI/180)-DIST]};

// The page's step rate and sleep count, {RATE, SLEEP_K} (asleep: SC > SLEEP_K + 0.5), from a PLAIN build's <!--ENGINE--> comment
// (css-fps's pages: BODYINFO's consts); a page without either ran at 90
const engineOf=p=>p.evaluate(()=>{for(const n of document.body.childNodes){if(n.nodeType!==8)continue;
  if(n.data.startsWith('ENGINE '))return JSON.parse(n.data.slice(7));
  if(n.data.startsWith('BODYINFO {')){const c=JSON.parse(n.data.slice(9)).consts;if(c&&c.RATE)return {RATE:c.RATE,SLEEP_K:c.SLEEP_K}}}
  return {RATE:90,SLEEP_K:45}});

// Physics time. The engine steps 1/RATE s at most once per style pass: two passes a frame in Chromium, one in Firefox and
// WebKit (ARCHITECTURE.md §1, §6, §7). Frames longer than that run in slow motion, so on a loaded machine a fixed wall
// time sees less physics. A frame of dt ms advances the physics by about min(dt, steps per frame × 1000/RATE) ms: wait
// in that, not in wall time, for something physical to happen.
// (BROWSER may hold something else: VS Code points it at a helper script; that's Chromium, as for launch)
const STEPS_PER_FRAME=['firefox','webkit','safari'].includes(LAB?LAB.engine():process.env.BROWSER)?1:2;
const physCap=e=>STEPS_PER_FRAME*1000/e.RATE;
// wait until about `ms` of physics time has passed (counted in the page, frame by frame); {phys, frames, wall}
const waitPhys=async(p,ms)=>{const e=await engineOf(p);return p.evaluate(([ms,cap])=>new Promise(res=>{let phys=0,frames=0;const t0=performance.now();let last=t0;
 (function f(){const now=performance.now();phys+=Math.min(now-last,cap);last=now;frames++;
  if(phys<ms)requestAnimationFrame(f);else res({phys,frames,wall:now-t0})})()}),[ms,physCap(e)])};

// The checks' frame loop (smoke.js, floatcheck.js, posecheck.js): one in-page rAF loop, run for `ms` of physics time,
// reading on every frame what the options ask for. Returns what each probe found.
//   info        BODYINFO (bodies probes need it)
//   smoke       state sanity: non-finite values, floor penetration and sphere overlap in the second half, top speed,
//               largest displacement from the first frame
//   float: from bodies asleep (sleep counter > SLEEP_K) in mid-air: the lowest point over `tol` px above the floor and the
//               bounding sphere touching no other body, on every frame from `from` ms of physics time
//   pose: ms    the drawn copies of each body's pose against its wrapper's (posecheck.js), for the first `ms`
//   sleep: ms   stop once every body has been asleep for `ms` of physics time (and at least `min` ms passed): a
//               sleeping scene is frozen, so the rest of the run would see the same state. Frames of an all-asleep
//               scene count as the second half for the smoke probe (the state the rest of the run would show).
//   maxWall     give up after this many ms of wall time (default 10 × ms)
async function frameLoop(p,o){const e=await engineOf(p);return p.evaluate(o=>new Promise(res=>{
 const ASLEEP=o.asleep,T=o.ms,info=o.info,N=info?info.length:0,ls=document.getElementById('LS');
 // the registers' orientation as a quaternion (orient.js, here in the page)
 const quatOf=(a,b,c)=>{const d=1/(1+a*a+b*b+c*c);return[2*d-1,2*a*d,2*b*d,2*c*d]};
 const R={frames:0,phys:0,wall:0,stop:'time'};const t0=performance.now();let last=t0,asleepSince=null;
 const S=o.smoke&&(R.smoke={bad:0,floorPen:-1e9,sphOverlap:0,vmax:0,moved:0,lateFrames:0});let B0=null;
 const F=o.float&&(R.float={frames:0,bad:[]});
 // the pose probe (posecheck.js): wrapper .bw's --Ri --Rj --Rk against .bd's, .bw's --Ry against .sh's, .bd's face
 // colours --k0…--k5 against each face's; [moving body-frames, off, worst] per kind, while the body moves
 let P=null;if(o.pose){const E=[...document.querySelectorAll('.bw')].map(w=>{const b=w.querySelector(':scope > .bd');
   return {w,b,s:w.querySelector(':scope > .sh'),f:b.classList.contains('bx')?[0,1,2,3,4,5].map(k=>b.querySelector('.f'+k)):[]}});
  P=R.pose={bodies:E.length,frames:0,kinds:{rotation:[0,0,0],shadow:[0,0,0],faces:[0,0,0]},ex:[]};P.E=E;P.prev=null}
 // a computed colour's channels (color(srgb r g b) or rgb(r, g, b), 0–1 either way)
 const ch=s=>{const m=s.match(/[-\d.e]+/g)||[];const v=m.slice(0,3).map(Number);return /^rgb/.test(s)?v.map(x=>x/255):v};
 const num=(st,k)=>+st.getPropertyValue(k);
 const pose=()=>{P.frames++;const cur=[];
  const note=(kind,i,moving,d,a,c)=>{const q=P.kinds[kind];if(!moving)return;q[0]++;q[2]=Math.max(q[2],d);
   if(d>1e-3){q[1]++;if(P.ex.length<8)P.ex.push(`frame ${P.frames} body ${i} ${kind}: wrapper ${a} drawn ${c}`)}};
  P.E.forEach((e,i)=>{const sw=getComputedStyle(e.w),sb=getComputedStyle(e.b);
   const q=['--Ri','--Rj','--Rk'].map(k=>num(sw,k)),y=num(sw,'--Ry');cur.push([...q,y]);
   const moving=P.prev&&Math.max(...cur[i].map((v,j)=>Math.abs(v-P.prev[i][j])))>1e-4;
   const qb=['--Ri','--Rj','--Rk'].map(k=>num(sb,k));
   note('rotation',i,moving,Math.max(...q.map((v,j)=>Math.abs(v-qb[j]))),q.map(v=>v.toFixed(4)),qb.map(v=>v.toFixed(4)));
   const ys=num(getComputedStyle(e.s),'--Ry');note('shadow',i,moving,Math.abs(y-ys)/Math.max(1,Math.abs(y)),y.toFixed(2),ys.toFixed(2));
   e.f.forEach((fe,k)=>{const a=sb.getPropertyValue('--k'+k).trim(),c=getComputedStyle(fe).getPropertyValue('--k'+k).trim();
    const A=ch(a),C=ch(c);note('faces',i,moving,Math.max(...A.map((v,j)=>Math.abs(v-C[j]))),a,c)})});
  P.prev=cur};
 const bodies=()=>{const st=getComputedStyle(ls);const g=k=>parseFloat(st.getPropertyValue('--'+k));
  return info.map((bi,i)=>{const o={i,x:g('X'+i),y:g('Y'+i),z:g('Z'+i),v:Math.hypot(g('VX'+i),g('VY'+i),g('VZ'+i)),sc:g('SC'+i)};
   let w;[w,o.qx,o.qy,o.qz]=quatOf(g('OA'+i),g('OB'+i),g('OC'+i));
   // lowest point below the centre (ext) and bounding radius
   if(bi.k==='sph'){o.ext=o.R=bi.r}else{
    const ay=[2*(o.qx*o.qy+w*o.qz),1-2*(o.qx*o.qx+o.qz*o.qz),2*(o.qy*o.qz-w*o.qx)];o.ext=ay.reduce((a,v,j)=>a+Math.abs(v)*bi.h[j],0);o.R=Math.hypot(...bi.h)}
   o.asleep=o.sc>ASLEEP;return o})};
 function f(){const now=performance.now();R.phys+=Math.min(now-last,o.cap);last=now;R.frames++;const ph=R.phys;
  let all=false;
  if(N){const B=bodies();all=B.every(b=>b.asleep);asleepSince=all?(asleepSince??ph):null;
   if(S){B0=B0||B;const late=ph>T*0.5||all;if(late)S.lateFrames++;
    for(let i=0;i<N;i++){const b=B[i];if(![b.x,b.y,b.z,b.v].every(Number.isFinite))S.bad++;
     S.vmax=Math.max(S.vmax,b.v||0);S.moved=Math.max(S.moved,Math.hypot(b.x-B0[i].x,b.y-B0[i].y,b.z-B0[i].z)||0);
     if(late){S.floorPen=Math.max(S.floorPen,b.y+b.ext);
      if(info[i].k==='sph')for(let j=i+1;j<N;j++)if(info[j].k==='sph')S.sphOverlap=Math.max(S.sphOverlap,info[i].r+info[j].r-Math.hypot(b.x-B[j].x,b.y-B[j].y,b.z-B[j].z))}}
    S.asleep=B.filter(b=>b.asleep).length}
   if(F&&ph>=o.float.from){F.frames++;for(const a of B){if(!a.asleep)continue;const gap=-(a.y+a.ext);if(gap<=o.float.tol)continue;
     if(!B.some(c=>c!==a&&Math.hypot(a.x-c.x,a.y-c.y,a.z-c.z)<a.R+c.R+1)&&F.bad.length<50)F.bad.push([Math.round(ph),a.i,+gap.toFixed(1)])}}}
  if(P&&ph<=o.pose)pose();
  const done=ph>=T?'time':o.sleep&&asleepSince!==null&&ph-asleepSince>=o.sleep&&ph>=(o.min||0)?'asleep':now-t0>=(o.maxWall||10*T)?'wall':null;
  if(!done)return requestAnimationFrame(f);
  R.stop=done;R.wall=now-t0;R.asleepAt=asleepSince;if(P){delete P.E;delete P.prev}res(R)}
 requestAnimationFrame(f)}),{...o,cap:physCap(e),asleep:e.SLEEP_K+0.5})}

// the bodies' shapes from a PLAIN single-engine build's <!--BODYINFO--> comment (null if the page has none)
const bodyInfo=src=>{const m=src.match(/<!--BODYINFO (.*?)-->/);return m?JSON.parse(m[1]):null};

// freezing (freeze3.js, freezegrab.js): the state registers are the properties the page's @keyframes q<k> animate on #LS
// and the readers above it (#LR1 …), read from #LS
const registerNames=s=>[...s.matchAll(/@keyframes q\d+\{from\{--([A-Za-z0-9_]+):/g)].map(m=>m[1]);
// page source s with the registers `names` baked in at `vals` (as read from #LS) on a static clock (../../../shared/js/freeze.js):
// wobbling constants, except the sleep counters and grab state, which gate rules and stay exact, and with ONLYAWAKE=1
// every register of a sleeping body; TP and DB (the clock's) are dropped. The register scrollers' timelines are removed.
// exact: every register a constant (nothing recomputes after the first passes: xcheck.js compares engines on it).
function bakeRegisters(s,names,vals,exact=false){
// (css-fps's #LS runs the last of the read-backs; css-physics's runs none: the readers above have them all)
s=/#LS\{\s*animation-name:/.test(s)?s.replace(/#LS\{\s*animation-name:[^;]*;\s*animation-duration:[^;]*;\s*animation-iteration-count:[^;]*;\s*animation-timing-function:[^;]*;\s*animation-fill-mode:[^;]*;\s*animation-timeline:[^;]*;/,'#LS{'+CLOCK_ANIMATION+';'):s.replace('#LS{','#LS{'+CLOCK_ANIMATION+';');
if(!s.includes('#LS{animation:clk2'))throw new Error('LS pattern');
// (the readers above #LS run the other read-backs: stopped; #LS's constants override what it would inherit)
s=s.replace(/(#LR\d+\{)animation-name:[^;]*;/g,'$1animation-name:none;');
const sleepK=+(s.match(/<!--ENGINE .*?"SLEEP_K": ?(\d+)/)||[0,45])[1]+0.5;
const asleep=new Set();names.forEach((n,i)=>{const m=n.match(/^SC(\d+)$/);if(m&&+vals[i]>sleepK&&process.env.ONLYAWAKE)asleep.add(m[1])});
const consts=names.map((n,i)=>{if(n==='TP'||n==='DB')return '';const bi=(n.match(/^[A-Z]+(\d+)$/)||[])[1];if(exact||/^(SC\d+|GI|GT|GYP)$/.test(n)||(bi!==undefined&&asleep.has(bi)))return constant(n,vals[i]);return wobble(n,vals[i])}).join('');
s=s.replace(/(#LS\{animation:clk2[^}]*)\}/,`$1;${consts}}`);
s=s.replace('<style>','<style>'+CLOCK_CSS);
return s.replace(/(#w\d+\{)animation-name:[^;]*;animation-timeline:[^;]*;/g,'$1')}

module.exports={onFrames,JOBS,now,launch,launchers,picture,open:B.open,viewPoint,STEPS_PER_FRAME,engineOf,waitPhys,frameLoop,profile:B,fileUrl,envArgs,countFrames,vars,pollUntil,...trace,projector,arena,bodyInfo,registerNames,bakeRegisters};
