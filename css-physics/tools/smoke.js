// node tools/smoke.js page.html [ms] [--pose] : pass/fail physics check on a PLAIN single-engine page
// Runs the page from load for ms of physics time (default 12000; lib/physics.js waitPhys: on a slow page the engine runs
// in slow motion, so a wall-time run saw less physics), on every frame, and checks (in Chromium on frames the harness
// issues, so load changes nothing: lib/physics.js onFrames):
//   finite    no non-finite state
//   floor     floor penetration <= 3 px in the second half
//   overlap   sphere/sphere overlap <= 4 px in the second half
//   speed     speed <= 5000
//   moves     some body moves 0.01 px (the solver runs: a browser without if() before the @supports fallback passed
//             everything else, every body frozen)
//   float     no body asleep in mid-air (floatcheck.js's test, on every frame from 0.3 s: the scene as loaded; a
//             sleeping body is frozen, so one that starts asleep in the air hangs there)
//   pose      (--pose) what's drawn follows each body's pose for the first 6 s (posecheck.js's test, folded in here to
//             save a page load: the rain scene's bodies tumble as they land)
//   zoom      at the end the page is zoomed (Ctrl +), and back, with one body held and the rest asleep: a sleeping body's
//             registers stay what they are. (Its cells are locked and the page isn't, as something is awake: were their
//             scroller laid out again and not they, they'd read as another place. The zoom is CSS's, on the engine: the
//             browser's own needs an extension)
// The run stops early once every body has been asleep for 1 s (and 1.3 s passed): a sleeping scene is frozen, so the
// rest of the run would see the same state (its frames count as the second half). Exit 1 on a failure, 2 if the
// harness breaks.
const {launch,open,bodyInfo,frameLoop,onFrames,registerNames,engineOf,arena,waitPhys}=require('./lib/physics');onFrames();const fs=require('fs');
const V=require('../../shared/js/verdict.js')();
const args=process.argv.slice(2),POSE=args.includes('--pose'),[f,ms]=args.filter(a=>a!=='--pose');
const T=+(ms||12000),POSE_MS=6000;
(async()=>{const s=fs.readFileSync(f,'utf8');
const info=bodyInfo(s);if(!info)throw new Error('no BODYINFO: build with COUNTS=<n> PLAIN=1');
const b=await launch();
const p=await open(b,f,{viewport:{width:1000,height:760}});
const r=await frameLoop(p,{ms:T,info,smoke:true,float:{from:300,tol:2},pose:POSE&&POSE_MS,sleep:1000,min:1300});
const names=registerNames(s),state=()=>p.evaluate(ns=>{const c=getComputedStyle(document.getElementById('LS'));return Object.fromEntries(ns.map(n=>[n,+c.getPropertyValue('--'+n)]))},names);
// (the held one: the first, from the loneliest on, that a press picks up)
const {SLEEP_K}=await engineOf(p),s1=await state(),at=(c,i)=>['X','Y','Z'].map(k=>c[k+i]),lone=i=>Math.min(...info.map((_,j)=>j===i?1/0:Math.hypot(...at(s1,i).map((v,k)=>v-at(s1,j)[k]))));
const {proj}=await arena(p);let held=null,s0=s1;
if(r.stop==='asleep')for(const i of info.map((_,i)=>i).sort((a,b)=>lone(b)-lone(a))){await p.mouse.move(...proj(at(s1,i)));await waitPhys(p,100);await p.mouse.down();await waitPhys(p,300);
 s0=await state();if(Math.round(s0.GI)===i+1){held=i;break}await p.mouse.up();await waitPhys(p,1500)}
const still=info.map((_,i)=>i).filter(i=>s0['SC'+i]>SLEEP_K+0.5),own=names.filter(n=>/^[A-Z]+\d+$/.test(n)&&still.includes(+n.match(/\d+$/)[0])),zoomed=[];
for(const z of held===null?[]:[1.25,0.8,2,1]){await p.evaluate(z=>{document.getElementById('ENG').style.zoom=z},z);await waitPhys(p,100);
 const c=await state();zoomed.push([z,own.filter(n=>!(Math.abs(c[n]-s0[n])<0.5)).map(n=>`${n} ${s0[n].toFixed(1)} -> ${c[n].toFixed(1)}`)])}
await b.close();
const S=r.smoke,F=r.float;
console.log(`${f}: ${r.frames} frames, ${(r.phys/1000).toFixed(1)} s of physics in ${(r.wall/1000).toFixed(1)} s; `+
 (r.stop==='asleep'?`stopped: every body asleep since ${(r.asleepAt/1000).toFixed(1)} s`:r.stop==='wall'?'stopped: wall-time limit':`${S.asleep} of ${info.length} asleep at the end`));
if(r.stop==='wall')V.ok('time',false,`only ${(r.phys/1000).toFixed(1)} of ${T/1000} s of physics in ${(r.wall/1000).toFixed(0)} s`);
V.ok('finite',!S.bad,S.bad?`${S.bad} non-finite body-frames`:`every value finite`);
V.ok('floor',S.lateFrames>0&&S.floorPen<=3,`deepest floor penetration ${S.floorPen.toFixed(2)} px in the second half (${S.lateFrames} frames; limit 3)`);
V.ok('overlap',S.sphOverlap<=4,`largest sphere overlap ${S.sphOverlap.toFixed(2)} px in the second half (limit 4)`);
V.ok('speed',S.vmax<=5000,`fastest ${Math.round(S.vmax)} px/s (limit 5000)`);
V.ok('moves',S.moved>=0.01,`largest displacement ${S.moved.toFixed(3)} px (at least 0.01: the solver runs)`);
V.ok('float',F.frames>0&&!F.bad.length,F.bad.length?[...new Set(F.bad.map(([t,i,g])=>`t=${t}ms body ${i} asleep ${g}px above the floor, touching nothing`))].slice(0,6).join('; '):
 `no body asleep in mid-air in ${F.frames} frames from 0.3 s`);
if(r.stop==='asleep')V.ok('zoom',held!==null&&still.length>0&&zoomed.every(([,d])=>!d.length),held===null?'no press picked a body up':`body ${held} held, ${still.length} asleep; `+zoomed.map(([z,d])=>`at ${z}: ${d.length} of ${own.length} registers changed${d.length?` (${d.slice(0,4).join(', ')})`:''}`).join('; '));
if(POSE){const P=r.pose;
 // (and a run that checked nothing fails too: too few frames (a hidden window draws one every few seconds) or no body
 // moving (the engine didn't run))
 const idle=P.frames<POSE_MS/1000*10||!P.kinds.rotation[0];
 for(const [k,[m,off,worst]] of Object.entries(P.kinds))
  V.ok(`pose ${k}`,!idle&&off<=Math.max(2,m*0.01),`${off}/${m} moving body-frames with the drawn copy off (worst ${worst.toPrecision(2)}) in ${P.frames} frames`+
   (idle?`: too few frames or none moving, nothing checked`:''));
 if(P.kinds.rotation[1]+P.kinds.shadow[1]+P.kinds.faces[1])for(const e of P.ex)console.log('  '+e)}
V.done()})().catch(V.crash);
